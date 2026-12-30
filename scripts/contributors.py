"""Credit, from what was merged (.github/workflows/contributors.yml).

    python scripts/contributors.py [--prs FILE]    update .all-contributorsrc, CONTRIBUTORS.md and the README table

A person is listed only with permission: their merged pull request has the box "List me as a contributor" ticked
(.github/PULL_REQUEST_TEMPLATE.md). What they gave is read from the files the pull request changed. Nobody is ever
removed by this script; a name comes off by hand, on request. Without --prs it reads the merged pull requests with gh.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RC = ROOT / ".all-contributorsrc"
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
OPT_IN = re.compile(r"-\s*\[[xX]\]\s*List me as a contributor")
KINDS = (("situations/", "test"), ("incidents/", "incident"), ("servers/", "server"), ("agents/", "agent"), ("fixes/", "fix"),
         ("docs/", "doc"), ("iaw/", "code"), ("plugin/", "code"), ("tests/", "code"))
START, END = "<!-- contributors:start -->", "<!-- contributors:end -->"


def merged_prs():
    """Merged pull requests with their author, body and changed files, from gh."""
    raw = subprocess.run(["gh", "pr", "list", "--state", "merged", "--limit", "500", "--json", "author,body,files,number"],
                         cwd=ROOT, check=True, capture_output=True, text=True).stdout
    return json.loads(raw)


def kinds(files):
    out = []
    for f in files:
        path = f.get("path", "") if isinstance(f, dict) else str(f)
        kind = next((k for prefix, k in KINDS if path.startswith(prefix)), "code")
        if kind not in out:
            out.append(kind)
    return out


def credit(prs, people):
    """people (the .all-contributorsrc list) with every opted-in author of a merged pull request added or extended."""
    by = {p["login"].lower(): p for p in people}
    for pr in prs:
        login = str((pr.get("author") or {}).get("login", ""))
        if not LOGIN.fullmatch(login) or login.endswith("[bot]") or not OPT_IN.search(pr.get("body") or ""):
            continue
        person = by.setdefault(login.lower(), {"login": login, "name": (pr.get("author") or {}).get("name") or login,
                                               "profile": f"https://github.com/{login}", "contributions": []})
        for k in kinds(pr.get("files") or []):
            if k not in person["contributions"]:
                person["contributions"].append(k)
    return sorted(by.values(), key=lambda p: (-len(p["contributions"]), p["login"].lower()))


def table(people):
    rows = "".join(f"| [{p['name']}]({p['profile']}) | {', '.join(p['contributions'])} |\n" for p in people)
    return "| Name | What they gave |\n|---|---|\n" + rows


def write(people):
    rc = json.loads(RC.read_text(encoding="utf-8"))
    rc["contributors"] = people
    RC.write_text(json.dumps(rc, indent=2) + "\n", encoding="utf-8", newline="\n")
    (ROOT / "CONTRIBUTORS.md").write_text("# Contributors\n\nListed only with permission: tick \"List me as a contributor\" in your "
                                          "pull request. Ask in an issue to be taken off.\n\n" + table(people), encoding="utf-8", newline="\n")
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    if START in text and END in text:
        a, b = text.index(START) + len(START), text.index(END)
        avatars = " ".join(f'<a href="{p["profile"]}"><img src="https://github.com/{p["login"]}.png?size=80" width="40" '
                           f'height="40" alt="{p["login"]}"></a>' for p in people[:40])
        readme.write_text(text[:a] + "\n" + avatars + "\n" + text[b:], encoding="utf-8", newline="\n")


def main(args):
    prs = json.loads(Path(args[args.index("--prs") + 1]).read_text(encoding="utf-8")) if "--prs" in args else merged_prs()
    people = credit(prs, json.loads(RC.read_text(encoding="utf-8")).get("contributors", []))
    write(people)
    print(f"{len(people)} contributors")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
