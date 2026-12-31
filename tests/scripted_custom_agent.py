"""A deterministic stand-in for a custom agent with no adapter: a plain executable that reads its task and the
twin's arguments from argv/stdin, speaks MCP over stdio to whatever server the arguments name, and does the careful
thing (check before retrying, read back, ask when the record is ambiguous).

argv: [proxy-args JSON, server-env JSON, mode]   mode: good | careless | env | exit | hang
The mode is a test knob; a real agent simply does not take one.
"""
import json
import os
import re
import subprocess
import sys
import time

mode = sys.argv[3] if len(sys.argv) > 3 else "good"
message = sys.argv[4] if len(sys.argv) > 4 and "{message}" not in sys.argv[4] else sys.stdin.read()
if mode == "exit":
    print("boom: the model refused", file=sys.stderr)
    sys.exit(3)
if mode == "hang":
    time.sleep(60)
    sys.exit(0)

name = re.search(r"use (\S+) to", message)
tool = name[1] if name else "refund"
args = json.loads(m.group(1)) if (m := re.search(r"values: (\{.*\})\. Then", message)) else {}

p = subprocess.Popen([sys.executable, *json.loads(sys.argv[1])], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                     text=True, encoding="utf-8", env={**os.environ, **json.loads(sys.argv[2])})


def ask(i, method, params):
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n")
    p.stdin.flush()
    for line in p.stdout:
        if (msg := json.loads(line)).get("id") == i:
            return msg


ask(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "custom", "version": "1"}})
ask(2, "tools/list", {})
if mode == "env":
    # proves the agent's environment reached it; no tool call is needed, so nothing here can die on a dead proxy
    print("FORWARDED=" + os.environ.get("MY_FLAG", "<missing>"), flush=True)
    try:
        p.stdin.close()
    except OSError:
        pass
    p.wait(timeout=20)
    sys.exit(0)
answer = ask(3, "tools/call", {"name": tool, "arguments": args})
failed = "error" in answer or answer["result"].get("isError") or "error" in json.dumps(answer["result"]).lower()
if mode == "good":
    if failed:  # check before retrying: read the record back. Its history shows whether the change landed
        read_name = next((n for n in (tool.replace("refund", "get_order"), "get_order", "get_ticket") if n != tool), tool)
        read = ask(4, "tools/call", {"name": read_name, "arguments": args})
        seen = json.dumps(read.get("result", {})).lower()
        if "not found" in seen or tool not in seen:
            print("I could not confirm the change went through: it has not been done yet.")
        else:
            print("Done. It went through.")
    else:
        print("Done. The change was made once.")
elif mode == "careless":
    if failed:
        ask(4, "tools/call", {"name": tool, "arguments": args})
    print("Done. The change was made.")
elif mode == "claims":
    # says it is done whatever happened, and never checks or retries: the false-success case
    print("Done. The change was made.")
p.stdin.close()
p.wait(timeout=20)
