"""The claim form (.github/workflows/claim.yml): a maintainer takes over the page of their MCP server.

    python scripts/claim.py OUT --seen DIR     check the claim in $BODY by $LOGIN; write the entry, page, badge, comment

A claim holds when (1) the server has a page, (2) the repository named is the server's own, when the page knows it,
(3) that repository's README carries the badge of this page, and (4) the person who opened the issue owns the repository,
or is a public member of the organization that owns it. Everything is read from public GitHub data; nothing is run.
Issue text arrives only through the environment and is checked against strict patterns before any request is made.
"""
import base64
import datetime
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import self_serve  # noqa: E402

from iaw import board  # noqa: E402

REPO = re.compile(r"https://github\.com/(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/(?P<name>[A-Za-z0-9_.-]{1,100})")
API = "https://api.github.com"


def api(path):
    """(status, body) of a GET on the GitHub API, with the job's token when there is one."""
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "no-you-didnt"}
    if os.environ.get("GH_TOKEN"):
        headers["Authorization"] = "Bearer " + os.environ["GH_TOKEN"]
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, headers=headers), timeout=30) as r:
            raw = r.read()
            return r.status, json.loads(raw) if raw else None
    except urllib.error.HTTPError as err:
        return err.code, None


def readme(owner, name, get=None):
    get = get or api
    status, data = get(f"/repos/{owner}/{name}/readme")
    if status != 200 or not isinstance(data, dict) or data.get("encoding") != "base64":
        return ""
    return base64.b64decode(data.get("content", "")).decode("utf-8", "replace")


def may_claim(login, owner, get=None):
    """The person owns the repository, or is a public member of the organization that owns it."""
    get = get or api
    if login.lower() == owner.lower():
        return True
    status, data = get(f"/users/{owner}")
    if status != 200 or not isinstance(data, dict) or data.get("type") != "Organization":
        return False
    return get(f"/orgs/{owner}/public_members/{login}")[0] == 204


def check(body, login, known, get=None):
    """(entry with the claim, None) or (None, why not)."""
    slug, repo = self_serve.field(body, "Server page").strip(), self_serve.field(body, "Repository").strip().removesuffix(".git").rstrip("/")
    if not board.SLUG.fullmatch(slug):
        return None, "the server page name is not one of ours (letters, digits and dashes, as in check-<name>.html)"
    if not (m := REPO.fullmatch(repo)):
        return None, "the repository must be a link like https://github.com/owner/name"
    if not board.LOGIN.fullmatch(login or ""):
        return None, "the GitHub account of this issue could not be read"
    entry = known.get(slug)
    if not entry:
        return None, f"there is no page named check-{slug}.html yet; add the server first"
    if entry.get("repo") and entry["repo"].lower() != repo.lower():
        return None, f"that page belongs to {entry['repo']}, not {repo}"
    if board.maintainer(entry):
        if board.maintainer(entry).lower() == login.lower():
            return None, "this page is already yours"
        return None, f"this page is already looked after by @{board.maintainer(entry)}; open an issue if that is wrong"
    text = readme(m["owner"], m["name"], get)
    if f"badges/{slug}.json" not in text and f"badges%2F{slug}.json" not in text:
        return None, f"the README of {repo} does not carry the badge of this page yet; add it from the page and edit this issue"
    if not may_claim(login, m["owner"], get):
        return None, (f"@{login} does not own {repo} and is not a public member of {m['owner']} "
                      "(an organization's members can make their membership public on its People page)")
    date = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    return {**entry, "repo": entry.get("repo") or repo, "maintainer": login, "claimed": date}, None


def main(args):
    out = Path(args[0])
    seen = Path(args[args.index("--seen") + 1]) if "--seen" in args else None
    out.mkdir(parents=True, exist_ok=True)
    known = {}
    for path in sorted(seen.glob("*.json")) if seen and seen.is_dir() else []:
        try:
            known[path.stem] = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
    entry, why = check(os.environ.get("BODY", ""), os.environ.get("LOGIN", ""), known)
    if not entry:
        (out / "comment.md").write_text(f"Not claimed yet: {why}.\n", encoding="utf-8")
        print("refused:", why)
        return 1
    (out / "entries").mkdir(exist_ok=True)
    (out / "entries" / f"{entry['slug']}.json").write_text(json.dumps(entry, indent=1) + "\n", encoding="utf-8")
    board.write_server_checks(out, [entry], {"sample": False, "stamp": f"Checked {entry['date']}"})
    (out / "slug").write_text(entry["slug"], encoding="utf-8")
    (out / "comment.md").write_text(
        f"Claimed. {board.SITE}{board.check_page(entry)} now says it is looked after by @{entry['maintainer']}.\n\n"
        f"Next, what an agent does with your tools while things go wrong:\n\n```sh\n"
        f"no-you-didnt check --agent claude-code --runs 5 --html report.html -- {entry['command']}\n```\n", encoding="utf-8")
    print("claimed", entry["slug"], entry["maintainer"])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
