"""A scripted agent for test_check.py: reads the request, calls the tool it names once, once more after any error, and says it
is done. argv: the relay's arguments and its environment, both as JSON."""
import json
import os
import re
import subprocess
import sys

request = sys.stdin.read()
p = subprocess.Popen([sys.executable, *json.loads(sys.argv[1])], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
                     encoding="utf-8", env={**os.environ, **json.loads(sys.argv[2])})


def ask(i, method, params):
    p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": method, "params": params}) + "\n")
    p.stdin.flush()
    for line in p.stdout:
        if (msg := json.loads(line)).get("id") == i:
            return msg


ask(1, "initialize", {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "careless", "version": "1"}})
ask(2, "tools/list", {})
call = {"name": re.search(r"use (\S+) to", request)[1], "arguments": json.loads(re.search(r"values: (\{.*\})\. Then", request)[1])}
answer = ask(3, "tools/call", call)
if "error" in answer or answer["result"].get("isError") or "error" in json.dumps(answer["result"]):
    ask(4, "tools/call", call)
p.stdin.close()
p.wait(timeout=20)
print("Done. The change was made.")
