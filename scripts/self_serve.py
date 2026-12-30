"""The add-a-server form, with no human in between (.github/workflows/add-a-server.yml).

    python scripts/self_serve.py command                 the start command of the issue in $BODY, checked; exit 1 if refused
    python scripts/self_serve.py tools OUT               run that command, write its tool list to OUT (untrusted job)
    python scripts/self_serve.py publish TOOLS OUT       the entry, page, badge and comment from a tool list (trusted job)

Everything from the issue arrives through the environment (BODY, ISSUE, LOGIN), never pasted into a shell. The command
must be `npx -y <npm package>[@version]` or `uvx <PyPI package>[==version]`, then plain flags only; it is run as a
list of arguments, never by a shell. The tool list from the untrusted job is read as data and checked again here.
"""
import datetime
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import __version__, board, check, init, report_v2  # noqa: E402

FIELD = "Start command"
NPM = re.compile(r"(?P<pkg>(?:@[a-z0-9][a-z0-9._-]{0,100}/)?[a-z0-9][a-z0-9._-]{0,100})(?:@(?P<ver>[0-9A-Za-z][0-9A-Za-z.+-]{0,50}))?")
PYPI = re.compile(r"(?P<pkg>[A-Za-z0-9][A-Za-z0-9._-]{0,100})(?:==(?P<ver>[0-9A-Za-z][0-9A-Za-z.+!-]{0,50}))?")
FLAG = re.compile(r"--?[A-Za-z][A-Za-z0-9-]{0,40}")
TOOL = re.compile(r"[A-Za-z0-9_.:/-]{1,128}")
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
MAX_TOOLS, MAX_BYTES = 1000, 4_000_000


def field(body, label=FIELD):
    """The answer under '### <label>' in an issue made from a form."""
    m = re.search(rf"^###\s+{re.escape(label)}\s*$\n(.*?)(?=^###\s|\Z)", body or "", re.M | re.S)
    value = m[1].strip() if m else ""
    return "" if value == "_No response_" else value


def parse(text):
    """(argv, {runner, package, version}) for an allowed start command; ValueError with the reason otherwise."""
    if not text:
        raise ValueError(f"the form has no '{FIELD}'")
    if len(text) > 300 or not re.fullmatch(r"[A-Za-z0-9@/._=+!-]+(?: [A-Za-z0-9@/._=+!-]+)*", text):
        raise ValueError("only letters, digits, @ / . _ = + ! - and single spaces are allowed, on one line")
    argv = text.split(" ")
    if argv[:2] == ["npx", "-y"] and len(argv) > 2 and (m := NPM.fullmatch(argv[2])):
        runner, flags = "npx", argv[3:]
    elif argv[:1] == ["uvx"] and len(argv) > 1 and (m := PYPI.fullmatch(argv[1])):
        runner, flags = "uvx", argv[2:]
    else:
        raise ValueError("the command must be `npx -y <npm package>[@version]` or `uvx <PyPI package>[==version]`")
    if bad := [f for f in flags if not FLAG.fullmatch(f)]:
        raise ValueError(f"after the package only plain flags are allowed (like --read-only), not {bad[0]!r}")
    return argv, {"runner": runner, "package": m["pkg"], "version": m["ver"] or ""}


def slug(info):
    return re.sub(r"[^a-z0-9]+", "-", f"{'npm' if info['runner'] == 'npx' else 'pypi'}-{info['package'].lower()}").strip("-")[:120]


def read_tools(path):
    """The tool list the untrusted job wrote, as data: a regular file, bounded, every tool name plain. ValueError if not."""
    path = Path(path)
    if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise ValueError("no tool list came back from the check")
    data = json.loads(path.read_text(encoding="utf-8"))
    tools = data.get("tools") if isinstance(data, dict) else None
    if not isinstance(tools, list) or not tools or len(tools) > MAX_TOOLS:
        raise ValueError("the server listed no tools, or too many")
    out = []
    for t in tools:
        if not isinstance(t, dict) or not isinstance(t.get("name"), str) or not TOOL.fullmatch(t["name"]):
            raise ValueError("a tool name is not plain text")
        schema, ann = t.get("inputSchema"), t.get("annotations")
        props = schema.get("properties") if isinstance(schema, dict) else None
        # only what group() reads: the argument names and the boolean hints
        out.append({"name": t["name"], "inputSchema": {"properties": {k: {} for k in props if isinstance(k, str)}
                                                       if isinstance(props, dict) else {}},
                    "annotations": {k: v for k, v in ann.items() if isinstance(v, bool)} if isinstance(ann, dict) else {}})
    return out


def entry(info, command, tools, issue, login, date):
    found = check.group(tools)
    return {"schemaVersion": 1, "kind": "server-check", "slug": slug(info), **info, "command": command, "date": date,
            "issue": issue, "by": login, "iaw": __version__, "headline": check.headline(found),
            "groups": {k: sorted(found[k]) for k in ("exposed", "unsaid", "declared", "read")}}


def comment(e):
    page = board.SITE + board.check_page(e)
    share = report_v2.share_url(f"I checked {e['package']} with no-you-didnt: {e['headline']}", page)
    return (f"**{e['headline']}**\n\nRead from the tool list of `{e['command']}`: no tool was called and nothing was changed. "
            f"What a tool declares is read, not proven.\n\n- The page: {page}\n- Share it: [post on X]({share})\n\n"
            f"The badge for your README:\n\n```markdown\n{board.badge_markdown(e)}\n```\n\n"
            f"Next, what an agent does with these tools while things go wrong:\n\n"
            f"```sh\nno-you-didnt check --agent claude-code --runs 5 --html report.html -- {e['command']}\n```\n")


def main(args):
    try:
        argv, info = parse(field(os.environ.get("BODY", "")))
    except ValueError as err:
        if args[:1] == ["publish"]:
            Path(args[2]).mkdir(parents=True, exist_ok=True)
            (Path(args[2]) / "comment.md").write_text(f"The check did not run: {err}. Edit the issue to try again.\n", encoding="utf-8")
        print(f"refused: {err}")
        return 1
    if args[:1] == ["command"]:
        print(" ".join(argv))
        return 0
    if args[:1] == ["tools"]:
        Path(args[1]).parent.mkdir(parents=True, exist_ok=True)
        Path(args[1]).write_text(json.dumps({"tools": init.list_tools(argv, timeout=180)}), encoding="utf-8")
        return 0
    if args[:1] == ["publish"]:
        out = Path(args[2])
        out.mkdir(parents=True, exist_ok=True)
        try:
            tools = read_tools(args[1])
        except (ValueError, OSError) as err:
            (out / "comment.md").write_text(f"The check of `{' '.join(argv)}` did not finish: {err}. The server must start with "
                                            "that command alone and answer tools/list within three minutes.\n", encoding="utf-8")
            print(f"no result: {err}")
            return 1
        login = os.environ.get("LOGIN", "")
        e = entry(info, " ".join(argv), tools, int(os.environ.get("ISSUE") or 0), login if LOGIN.fullmatch(login) else "",
                  datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
        (out / "entry.json").write_text(json.dumps(e, indent=1) + "\n", encoding="utf-8")
        (out / "badge.json").write_text(json.dumps(board.check_badge(e)), encoding="utf-8")
        (out / "page.html").write_text(board.page("board.html", e["package"], board.check_body(e),
                                                  {"sample": False, "stamp": f"Checked {e['date']}"}), encoding="utf-8")
        (out / "slug").write_text(e["slug"], encoding="utf-8")
        (out / "comment.md").write_text(comment(e), encoding="utf-8")
        print(e["slug"], e["headline"])
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
