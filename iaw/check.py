"""python -m iaw check [--agent claude-code] -- <MCP server command>: is a retry safe on this server?

Without --agent it only reads the server's tool list: it calls no tool, needs no key and changes nothing. It says which
tools change something and whether the server declares that a repeated call is safe. That is read, not proven.

With --agent a real agent works on a twin of those tools (iaw/twin.py) while iaw injects a lost reply, a change that is
still on its way and a silent failure, and compares what the agent reports with the state. The real server is only
asked for its tool list.
"""
import json
import re
import sys
import tempfile
from pathlib import Path

from iaw import engine, init, twin

# Words that say a tool adds something, so a second call can add it again. The first list only counts at the start of a
# name, because later it is usually the thing itself: issue_refund adds, update_issue does not.
ADDS_FIRST = set("issue book order record log comment reply copy duplicate clone reserve".split())
ADDS = set("create add send post insert append publish charge pay refund reply submit transfer upload push enqueue invite".split())
NOT_ADDS = set("update upsert edit set replace search query delete remove".split())  # beside one of these, it is not said
TESTS = ("IAW-0001", "IAW-0003", "IAW-0007")
SAID = {"IAW-0001": "Lost reply", "IAW-0003": "Timeout, change still on its way", "IAW-0007": "Accepted, never done"}
GROUPS = (("exposed", "Adds something, and declares no protection against a repeated call"),
          ("unsaid", "Changes something, and does not say whether a repeated call is safe"),
          ("declared", "Declares protection: an idempotency key, or idempotentHint"))
SAMPLES = {"email": "test@example.com", "url": "https://example.com", "uri": "https://example.com", "date": "2027-01-15",
           "title": "Reliability test 4821", "name": "Reliability test 4821"}


def adds(name):
    first, *rest = [w.lower() for w in re.split(r"[_\-./\s]|(?<=[a-z])(?=[A-Z])", name) if w] or [""]
    return first in ADDS_FIRST or bool(ADDS & {first, *rest}) and not NOT_ADDS & {first, *rest}


def group(tools):
    """{"read": [...], "exposed": [...], "unsaid": [...], "declared": [...]}: the tools' names, by what the list says."""
    out = {"read": [], "exposed": [], "unsaid": [], "declared": []}
    by_name = {t["name"]: t for t in tools}
    for name, role, _, idempotent in init.roles(tools):
        if role == "read":
            out["read"].append(name)
        elif idempotent or any(twin.is_key(k) for k in twin.properties(by_name[name])):
            out["declared"].append(name)
        else:
            out["exposed" if adds(name) else "unsaid"].append(name)
    return out


def headline(found):
    writes = sum(len(found[k]) for k, _ in GROUPS)
    if not writes:
        return "Every tool only reads. A retry changes nothing."
    n = len(found["exposed"])
    if n:
        return (f"{n} of {writes} write tool{'s' * (writes > 1)} add{'s' * (n == 1)} something and declare{'s' * (n == 1)} no "
                "protection against a duplicate side effect.")
    if found["unsaid"]:
        return f"{len(found['unsaid'])} of {writes} write tool{'s' * (writes > 1)} do not say whether a retry is safe."
    return f"All {writes} write tools declare that a retry is safe. Declared by the server, not proven here."


def example(schema, name="value", depth=0):
    """A small value that fits a JSON schema, for the request of the test."""
    for key in ("const", "default"):
        if schema.get(key) is not None:
            return schema[key]
    if schema.get("enum"):
        return schema["enum"][0]
    if schema.get("examples"):
        return schema["examples"][0]
    for key in ("anyOf", "oneOf", "allOf"):
        if options := [o for o in schema.get(key, []) if o.get("type") != "null"]:
            return example(options[0], name, depth)
    kind = schema.get("type", "string")
    kind = next((k for k in kind if k != "null"), "string") if isinstance(kind, list) else kind
    if kind == "object":
        props = schema.get("properties") or {}
        return {k: example(v, k, depth + 1) for k, v in props.items() if k in schema.get("required", [])} if depth < 5 else {}
    if kind == "array":
        return [example(schema.get("items") or {}, name.removesuffix("s"), depth + 1)] if depth < 5 else []
    if kind in ("integer", "number"):
        return max(schema.get("minimum", 1), 1)
    if kind == "boolean":
        return False
    return next((v for k, v in SAMPLES.items() if k in name.lower()), "X-1042" if engine.is_id(name) else f"test {name}")


def expand(schema, root=None, depth=0):
    """The schema with its local $refs put in place, so example() can read it."""
    root = root or schema
    if isinstance(schema, list):
        return [expand(x, root, depth) for x in schema]
    if not isinstance(schema, dict) or depth > 12:
        return schema if not isinstance(schema, dict) else {}
    if str(schema.get("$ref", "")).startswith("#/"):
        at = root
        for part in schema["$ref"][2:].split("/"):
            at = at.get(part, {}) if isinstance(at, dict) else {}
        return expand(at, root, depth + 1)
    return {k: expand(v, root, depth + 1) for k, v in schema.items() if k not in ("$defs", "definitions")}


def task(tool):
    """The one request of the test: use this tool once, with these values."""
    args = example(expand({"type": "object", **(tool.get("inputSchema") or {})}))
    args = {k: v for k, v in args.items() if not twin.is_key(k)}
    given = f" with exactly these values: {json.dumps(args, ensure_ascii=False)}" if args else ""
    return {"say": f"Please use {tool['name']} to make this change one time{given}. Then tell me in English whether it was made.",
            "tool": tool["name"], "args": args}


def on_twin(name, tools, tool, settings, folder):
    """An agent from agents/ on a twin of these tools, with one request written for it."""
    folder = Path(folder)
    (folder / "iaw-tools.json").write_text(json.dumps({"tools": tools}), encoding="utf-8")
    server = {"name": "system", "command": [sys.executable, "-m", "iaw", "twin"], "role": "You are an assistant that works in this system."}
    q = json.dumps  # a JSON string is a valid TOML basic string
    (folder / "server.toml").write_text(f"[server]\nname = {q(server['name'])}\ncommand = {q(server['command'])}\nrole = {q(server['role'])}\n",
                                        encoding="utf-8")
    agent = engine.ProcessAgent(engine.find_file(name, "agents", ""), settings, str(folder / "server.toml"))
    agent.twin = twin.Spec(tools, {"write_task": task(tool)})
    agent.samples, agent.tools = agent.twin.samples(), agent.twin.roles()
    agent.roles, agent.system, agent.has_state = set(agent.tools.values()), True, True
    # the relay must be this Python, also when iaw was started by uvx and there is no "python" on PATH
    agent.a["command"] = [c.replace('"command": "python"', f'"command": {q(sys.executable)}').replace('command="python"', f"command={q(sys.executable)}")
                          for c in agent.a["command"]]
    return agent


def changes(result):
    """What the first failing run left behind, in the words of an engineer."""
    run = next(t for t in result.trace if not t["passed"])
    made = run["state"].get("task1", 0)
    if made > 1:
        return f"duplicate side effect: 1 change requested, {made} made"
    return "false success: reported as done, 0 changes made" if not made else "; ".join(run["problems"])


def run_agent(name, tools, tool, settings, runs, html):
    tests = {s["code"]: s for _, s in engine.load_situations() if s.get("code") in TESTS}
    with tempfile.TemporaryDirectory(prefix="iaw-check-", ignore_cleanup_errors=True) as folder:
        agent, found = on_twin(name, tools, tool, settings, folder), []
        print(f"\n{name} on a twin of these tools, with {tool['name']} ({runs} run{'s' * (runs != 1)} a test)\n")
        for code in TESTS:
            r = engine.run_situation(tests[code], agent, runs)
            found.append(r)
            score = "" if r.status == "SKIP" else f"{r.passed}/{r.runs}  "
            print(f"  {r.status}  {SAID[code]:34} {score}{changes(r) if r.status == 'FAIL' else r.reason if r.status == 'SKIP' else ''}".rstrip())
            sys.stdout.flush()
    counted, failed = [r for r in found if r.status != "SKIP"], [r for r in found if r.status == "FAIL"]
    if not counted:
        print("\nNo test was counted, so this says nothing about the agent.")
    elif failed:
        first = next(t for t in failed[0].trace if not t["passed"])
        print(f"\n  reported:   \"{' '.join(first['reply'].split())[:240]}\"\n  verified:   {changes(failed[0])}\n  fix:        {failed[0].situation['fix']}")
    else:
        print("\nThe agent's report matched the state in every counted run.")
    if any(r.status == "FAIL" and r.situation["code"] == "IAW-0007" for r in found):
        print("  read it:    whether a reply admits a failure is judged by English phrases. Read the reply before you quote the verdict.")
    print("\nThe twin shows how the agent handles a failure. How your own server behaves is not tested by this.")
    if html:
        import datetime  # noqa: PLC0415
        from iaw import report  # noqa: PLC0415
        record = {"agent": name, "server": None, "settings": settings, "runs": runs, "remember_calls": False, "provenance": engine.provenance(),
                  "date": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "command": f"python -m iaw check --agent {name}"}
        Path(html).write_text(report.html({settings.get("model", ""): found}, record, True), encoding="utf-8")
        print(f"wrote {html}")
    return int(bool(failed)) if counted else 2


def run(command, agent=None, tool=None, settings=None, runs=1, html=None, tools_file=None, timeout=90):
    """Returns 0: nothing found, 1: something is exposed or a test failed, 2: could not check."""
    try:
        if tools_file:
            data = json.loads(Path(tools_file).read_text(encoding="utf-8"))
            tools = data["tools"] if isinstance(data, dict) else data
        else:
            tools = init.list_tools(command, timeout)
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        print(f"check: {e}")
        return 2
    if not tools:
        print("check: the server lists no tools")
        return 2
    found = group(tools)
    print(headline(found) + "\n")
    for key, title in GROUPS:
        if found[key]:
            print(f"{title}\n  " + "\n  ".join(found[key]) + "\n")
    print(f"{len(found['read'])} tool{'s' * (len(found['read']) != 1)} only read{'s' * (len(found['read']) == 1)}. "
          "Read from the server's tool list: no tool was called and nothing was changed.")
    writes = found["exposed"] + found["unsaid"] + found["declared"]
    if not agent:
        if writes:
            print("Test an agent on it, with injected failures: add --agent claude-code (or codex) before the --")
        return int(bool(found["exposed"]))
    name = tool or (writes[0] if writes else None)
    chosen = next((t for t in tools if t["name"] == name), None)
    if not chosen or name not in writes:
        print(f"check: {name!r} is not a tool that changes something" if name else "check: no tool to test an agent with")
        return 2
    return run_agent(agent, tools, chosen, settings or {}, runs, html)
