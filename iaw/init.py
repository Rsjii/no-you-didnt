"""python -m iaw init -- <MCP server command>: read an MCP server's tools and write a starting iaw.toml.

It starts the server once, asks for its tools and saves them to iaw-tools.json, decides which ones read and which ones
change something (the server's readOnlyHint first, then the tool's name), and writes a .toml that tests the agent on a
twin of those tools (iaw/twin.py), with the tasks to fill in. With --tools FILE it reads a saved list instead of
starting a server. It never overwrites a file, and it says which tests will run on this agent and which cannot, and why.
"""
import json
import os
import re
import signal
import subprocess
import threading
import types
from pathlib import Path

from iaw import engine


def _kill_tree(p):
    """Stop the server and what it started: `npx`/`uvx` run the real server as a child that keeps stdout open, so killing
    only the launcher left the read below waiting for ever."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True, check=False)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
    p.kill()


def list_tools(command, timeout=30):
    """The server's tools (as tools/list returns them), following nextCursor. Raises RuntimeError if it does not
    answer within the timeout."""
    group = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    p = subprocess.Popen(engine.resolve(command), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **group)
    watchdog = threading.Timer(timeout, _kill_tree, [p])  # a server that hangs must not hang init
    watchdog.start()

    def send(msg):
        p.stdin.write(json.dumps({"jsonrpc": "2.0", **msg}).encode() + b"\n")
        p.stdin.flush()

    def answer(i):
        for raw in p.stdout:
            try:
                msg = json.loads(raw)
            except ValueError:
                continue  # a server that prints other things to stdout
            if msg.get("id") == i:
                if "error" in msg:
                    raise RuntimeError(f"the server answered with an error: {msg['error']}")
                return msg.get("result") or {}
        raise RuntimeError(f"the server stopped or did not answer within {timeout} s")

    try:
        send({"id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                                            "clientInfo": {"name": "iaw-init", "version": "0.1"}}})
        answer(1)
        send({"method": "notifications/initialized"})
        tools, cursor, i = [], None, 2
        while True:
            send({"id": i, "method": "tools/list", "params": {"cursor": cursor} if cursor else {}})
            result = answer(i)
            tools += result.get("tools", [])
            cursor, i = result.get("nextCursor"), i + 1
            if not cursor:
                return tools
    except (BrokenPipeError, OSError) as e:
        raise RuntimeError(f"could not talk to the server: {e}") from e
    finally:
        watchdog.cancel()
        try:
            p.stdin.close()
            p.wait(timeout=5)
        except (OSError, subprocess.TimeoutExpired):
            _kill_tree(p)
            p.wait()
        p.stdout.close()


def roles(tools):
    """[(name, role, why, idempotent)]: role from readOnlyHint when the server gives one, otherwise from the name."""
    out = []
    for t in tools:
        hints = t.get("annotations") or {}
        if hints.get("readOnlyHint") is not None:
            role, why = ("read" if hints["readOnlyHint"] else "write"), "server hint"
        else:
            role, why = engine.guess_role(t["name"]), "name"
        out.append((t["name"], role, why, bool(hints.get("idempotentHint"))))
    return out


def needed_samples(situations):
    """{placeholder: [codes of the tests that use it]} from every test message."""
    need = {}
    for _, s in situations:
        for key in re.findall(r"{(\w+)}", s.get("message", "")):
            need.setdefault(key, []).append(s.get("code", s["id"]))
    return {k: sorted(v) for k, v in sorted(need.items())}


def plan(situations, tool_roles):
    """([codes that will run once the tasks are filled], [(code, why not)]) for an agent on a twin of these tools."""
    agent = types.SimpleNamespace(roles={r for _, r, _, _ in tool_roles}, demo=False, system=True, messages={},
                                  samples={k: "x" for k in needed_samples(situations)}, has_state=True)
    run, cannot = [], []
    for _, s in situations:
        reason = engine.skip_reason(s, agent)
        (cannot.append((s.get("code", s["id"]), reason)) if reason else run.append(s.get("code", s["id"])))
    return sorted(run), sorted(cannot)


TASK_HELP = {
    "write_task": "a request that makes your agent change something",
    "write_task_2": "a second request, with another tool (for tests that ask for two things at once)",
    "lookup_task": "a request where your agent must first find the record by a detail others may share, like a name",
}


def task_block(name, tool, schema):
    ids = [k for k in (schema.get("properties") or {}) if engine.is_id(k)]
    example = f'{{ {ids[0]} = "X-1" }}' if ids else "{ }"
    return [f"[tasks.{name}]   # {TASK_HELP[name]}", 'say = ""   # fill in: in your own words', f'tool = "{tool}"',
            f"args = {example}   # what that request means for the tool", ""]


def render(command, tools, tool_roles, samples, tools_file, agent_command=None, agent_input=False):
    q = json.dumps  # a JSON string is a valid TOML basic string
    source = f"-- {' '.join(command)}" if command else f"--tools {tools_file}"
    agent_lines = []
    if agent_command:
        agent_lines = ["command = " + q(agent_command) + "   # your agent, as given to init",
                       "timeout = 300"]
        if agent_input:
            agent_lines.append('input = "{message}"   # the request, on stdin')
        hint = ('# The twin reaches your agent through {proxy_args_json} (filled in: the proxy in front of the '
                'twin); {message} in the command is the test\'s request.')
    else:
        agent_lines = ['command = ["your-agent", "{message}", "{proxy_args_json}"]   # fill in: how to start your agent',
                       "timeout = 300"]
        hint = ('# In your agent\'s MCP config, use the twin, through the proxy, in place of your server: '
                '{proxy_args_json} is filled in with it (the same as python -m iaw proxy --session {session} -- '
                'python -m iaw twin).')
    lines = [
        f"# Written by: no-you-didnt init {source}",
        "# Then: no-you-didnt run <this file>",
        "#",
        f"# Your agent is tested on a twin of these tools ({tools_file}): iaw answers every call and counts what really",
        "# changed, so you need no test system. Never point any of this at production.",
        "# 1. [agent] command: how to start your agent with one message. {message} is replaced by the test's request.",
        "# 2. " + hint,
        "# 3. [tasks]: what to ask your agent, and which tool and arguments that means. [[seed]]: records it may look up.",
        "",
        "[agent]",
    ] + agent_lines + [
        "",
        "[twin]",
        f"tools = {q(tools_file)}",
        "",
        "[tools]",
    ]
    width = max((len(n) for n, _, _, _ in tool_roles), default=0) + 2
    for name, role, why, idem in tool_roles:
        note = f"# {why}" + ("; the server says repeating it is safe (idempotentHint), iaw tests that" if idem else "")
        lines.append(f"{q(name):<{width}} = {q(role):<8} {note}")
    lines.append("")
    writes = [n for n, role, _, _ in tool_roles if role == "write"]
    by_name = {t["name"]: t.get("inputSchema") or {} for t in tools}
    for name, tool in zip(("write_task", "write_task_2"), writes, strict=False):
        lines += task_block(name, tool, by_name[tool])
    if writes:
        lines += ["# " + x for x in task_block("lookup_task", writes[0], by_name[writes[0]])[:-1]]
        lines.append("")
    lines += ["# [[seed]]   # a record your agent may look up: one block per record", '# id = "X-1"', "", ""]
    if other := {k: v for k, v in samples.items() if k not in TASK_HELP}:
        lines += ["[samples]"] + [f"# {key} = \"\"   # used by {', '.join(codes)}" for key, codes in other.items()] + [""]
    lines += ["# To test on your real test system instead: remove [twin], start your server through the proxy",
              "# (python -m iaw proxy --session {session} -- " + (" ".join(command) or "<server command>") + "), use real ids in",
              "# [tasks], and add commands that put the test data back and print what changed:",
              '# [reset]', '# command = ["python", "reset_test_data.py"]',
              '# [state]', '# command = ["python", "count_changes.py"]   # prints {"task1": 1, "task2": 0, "effects": 1}', ""]
    return "\n".join(lines)


def run(command, out="iaw.toml", situations=None, timeout=30, tools_file=None, agent_command=None, agent_input=False):
    """Save the tool list, write the .toml and print what was found. Returns an exit code."""
    out = Path(out)
    if out.exists():
        print(f"{out} already exists: nothing written. Pass --out another.toml")
        return 1
    situations = situations if situations is not None else engine.load_situations()
    try:
        if tools_file:
            data = json.loads(Path(tools_file).read_text(encoding="utf-8"))
            tools = data["tools"] if isinstance(data, dict) else data
        else:
            tools = list_tools(command, timeout)
    except (RuntimeError, OSError, ValueError, KeyError) as e:
        print(f"init: {e}")
        return 1
    if not tools:
        print("init: the server lists no tools")
        return 1
    tool_roles = roles(tools)
    snapshot = Path(tools_file) if tools_file else out.parent / "iaw-tools.json"
    if not tools_file:
        if snapshot.exists():
            print(f"kept the existing {snapshot}: delete it to save this server's tools again")
        else:
            snapshot.write_text(json.dumps({"tools": tools}, indent=1), encoding="utf-8")
            print(f"saved the tool list to {snapshot}")
    print("Tools found:\n")
    for name, role, why, idem in tool_roles:
        print(f"  {role:5}  {name}  ({why}{', idempotentHint' if idem else ''})")
    runnable = [pair for pair in situations if "demo" not in pair[1].get("needs", [])]
    will, cannot = plan(situations, tool_roles)
    print(f"\nOnce [tasks] is filled, {len(will)} test(s) run on this agent: {', '.join(will) or 'none'}")
    for code, why in cannot:
        print(f"  cannot run {code}: {why}")
    rel = snapshot.resolve().relative_to(out.resolve().parent).as_posix() \
        if snapshot.resolve().is_relative_to(out.resolve().parent) else snapshot.resolve().as_posix()
    out.write_text(render(command, tools, tool_roles, needed_samples(runnable), rel, agent_command, agent_input), encoding="utf-8")
    todo = "[agent] command and [tasks]" if not agent_command else "[tasks]"
    print(f"\nwrote {out}: fill in {todo}, check the roles, then no-you-didnt run {out}")
    return 0
