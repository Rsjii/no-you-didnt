"""Put MCP servers on the board before anyone asks: the free check on every server that starts without a secret
(.github/workflows/seed-scan.yml). Each one gets an "unclaimed" page and a badge; its maintainer can claim it.

    python scripts/seed_scan.py candidates OUT.json [--csv FILE] [--no-registry] [--seen DIR] [--cap N] [--days D]
        servers from the official MCP Registry (and a CSV with a start_command column), checked against the allowed
        commands of the add-a-server form; those checked in the last D days (default 30) are left out
    python scripts/seed_scan.py tools CANDIDATES.json OUT_DIR    run each command, save its tool list (untrusted job)
    python scripts/seed_scan.py publish CANDIDATES.json TOOLS_DIR OUT [--seen DIR]
        entries, pages, badges from the tool lists, read as data (trusted job); a claim already made is kept

The commands come from strangers (registry entries, a CSV): every one passes self_serve.parse, the same allowlist as the
form, and is run as a list of arguments, never by a shell. Text from the registry is shortened and escaped on the page.
"""
import argparse
import csv
import datetime
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))
import self_serve  # noqa: E402

from iaw import board, init  # noqa: E402

REGISTRY = "https://registry.modelcontextprotocol.io/v0/servers"
REPO_URL = re.compile(r"https://github\.com/[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}")
MAX_TEXT = 300


def today():
    return datetime.datetime.now(datetime.timezone.utc).date()


def text(value):
    """Registry text, one line, bounded."""
    return re.sub(r"\s+", " ", str(value or "")).strip()[:MAX_TEXT]


def repo_url(value):
    value = str(value or "").strip().removesuffix(".git").rstrip("/")
    return value if REPO_URL.fullmatch(value) else ""


def from_registry(get=None, pages=1000):
    """(command, repo, description, name), one at a time, for every latest registry server with an npm or PyPI package over stdio that
    needs no secret: no required environment variable and no required argument."""
    get = get or (lambda url: json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "no-you-didnt"}), timeout=60)))
    cursor, used = None, set()
    for _ in range(pages):
        data = get(REGISTRY + "?" + urllib.parse.urlencode({"limit": 100, "version": "latest", **({"cursor": cursor} if cursor else {})}))
        for item in data.get("servers", []):
            server = item.get("server", {})
            official = (item.get("_meta") or {}).get("io.modelcontextprotocol.registry/official", {})
            if official.get("isLatest") is False or official.get("status", "active") != "active":
                continue
            for pkg in server.get("packages") or []:
                kind, ident = pkg.get("registryType"), pkg.get("identifier")
                if kind not in ("npm", "pypi") or not ident or (pkg.get("transport") or {}).get("type", "stdio") != "stdio":
                    continue
                if any(e.get("isRequired") for e in pkg.get("environmentVariables") or []) or \
                        any(a.get("isRequired") for a in (pkg.get("packageArguments") or []) + (pkg.get("runtimeArguments") or [])):
                    continue
                command = f"npx -y {ident}" if kind == "npm" else f"uvx {ident}"
                yield (command, repo_url((server.get("repository") or {}).get("url")), text(server.get("description")),
                       text(server.get("title") or server.get("name")))
                break
        cursor = (data.get("metadata") or {}).get("nextCursor")
        if not cursor or cursor in used:  # the last page, or a cursor seen before: stop
            break
        used.add(cursor)


def from_csv(path):
    """Rows of a list with start_command (and repo_url, one_liner, needs_secret) columns, as ChatGPT writes it."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if (row.get("needs_secret") or "").strip().lower() == "yes" or not (row.get("start_command") or "").strip():
                continue
            yield (row["start_command"].strip(), repo_url(row.get("repo_url")), text(row.get("one_liner")), text(row.get("server_name")))


def seen(folder, days):
    """Slugs checked in the last `days` days, from the checks/<slug>.json the site publishes."""
    out = {}
    for path in sorted(Path(folder).glob("*.json")) if folder and Path(folder).is_dir() else []:
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
            out[path.stem] = entry
        except (OSError, ValueError):
            continue
    if days is None:
        return out
    limit = today() - datetime.timedelta(days=days)
    return {k: v for k, v in out.items() if re.fullmatch(r"\d{4}-\d\d-\d\d", str(v.get("date", ""))) and
            datetime.date.fromisoformat(v["date"]) >= limit}


def candidates(sources, recent, cap):
    """The first `cap` allowed, not recently checked, one per package."""
    out, slugs = [], set()
    for command, repo, desc, name in sources:
        try:
            argv, info = self_serve.parse(command)
        except ValueError:
            continue
        slug = self_serve.slug(info)
        if slug in slugs or slug in recent:
            continue
        slugs.add(slug)
        out.append({"slug": slug, "command": " ".join(argv), "repo": repo_url(repo), "description": text(desc), "name": text(name)})
        if len(out) >= cap:
            break
    return out


def load_candidates(path):
    """The candidates file, re-checked: in the trusted job it is data from the untrusted one."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    out = []
    for c in data if isinstance(data, list) else []:
        try:
            argv, info = self_serve.parse(str(c.get("command", "")))
        except (ValueError, AttributeError):
            continue
        if c.get("slug") != self_serve.slug(info):
            continue
        out.append({"slug": c["slug"], "command": " ".join(argv), "info": info, "repo": repo_url(c.get("repo")),
                    "description": text(c.get("description"))})
    return out


def run_tools(cands, out, timeout=60):  # 20 a run x 60 s stays under the 70-minute step
    out.mkdir(parents=True, exist_ok=True)
    failed = {}
    for c in cands:
        argv, _ = self_serve.parse(c["command"])
        try:
            (out / f"{c['slug']}.json").write_text(json.dumps({"tools": init.list_tools(argv, timeout=timeout)}), encoding="utf-8")
        except Exception as err:  # noqa: BLE001  a server that does not start is a row in failed.json, not a stop
            failed[c["slug"]] = type(err).__name__ + ": " + text(err)[:160]
        print(c["slug"], "failed" if c["slug"] in failed else "ok", flush=True)
    (out / "failed.json").write_text(json.dumps(failed, indent=1), encoding="utf-8")
    return failed


def publish(cands, tools_dir, out, known):
    """entries/, check-<slug>.html, badges/, checks/ under `out`. Returns the entries written."""
    date, written = today().isoformat(), []
    for c in cands:
        try:
            tools = self_serve.read_tools(Path(tools_dir) / f"{c['slug']}.json")
        except (ValueError, OSError):
            continue
        e = self_serve.entry(c["info"], c["command"], tools, 0, "", date)
        e.update(source="registry", repo=c["repo"], description=c["description"])
        old = known.get(c["slug"]) or {}
        if board.LOGIN.fullmatch(str(old.get("maintainer", ""))):  # a claim stays with the server
            e.update(maintainer=old["maintainer"], claimed=old.get("claimed", ""))
        written.append(e)
    (out / "entries").mkdir(parents=True, exist_ok=True)
    for e in written:
        (out / "entries" / f"{e['slug']}.json").write_text(json.dumps(e, indent=1) + "\n", encoding="utf-8")
    board.write_server_checks(out, written, {"sample": False, "stamp": f"Checked {date}"})
    index = {k: v for k, v in known.items() if isinstance(v, dict) and v.get("kind") == "server-check" and board.SLUG.fullmatch(k)}
    index.update({e["slug"]: e for e in written})
    (out / "server-index.json").write_text(json.dumps(board.server_index(index.values()), indent=1), encoding="utf-8")
    return written


def main(argv):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("candidates")
    a.add_argument("out")
    a.add_argument("--csv")
    a.add_argument("--no-registry", action="store_true")
    a.add_argument("--seen")
    a.add_argument("--cap", type=int, default=50)
    a.add_argument("--days", type=int, default=30)
    t = sub.add_parser("tools")
    t.add_argument("candidates")
    t.add_argument("out")
    p = sub.add_parser("publish")
    p.add_argument("candidates")
    p.add_argument("tools")
    p.add_argument("out")
    p.add_argument("--seen")
    args = ap.parse_args(argv)
    if args.cmd == "candidates":
        import itertools  # noqa: PLC0415
        sources = itertools.chain(from_csv(args.csv) if args.csv else (), () if args.no_registry else from_registry())
        found = candidates(sources, seen(args.seen, args.days), max(1, min(args.cap, 500)))  # stops reading at the cap
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps(found, indent=1), encoding="utf-8")
        print(f"{len(found)} servers to check")
        return 0
    if args.cmd == "tools":
        cands = load_candidates(args.candidates)
        failed = run_tools(cands, Path(args.out))
        print(f"{len(cands) - len(failed)} answered, {len(failed)} did not")
        return 0
    written = publish(load_candidates(args.candidates), args.tools, Path(args.out), seen(args.seen, None))
    print(f"{len(written)} pages written")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
