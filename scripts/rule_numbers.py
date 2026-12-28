"""Count the numbers in docs/RULES.md again, from the data behind the results site.

    python scripts/rule_numbers.py                 reads the published agents.json
    python scripts/rule_numbers.py agents.json     reads a local copy

A pair is one agent and model on one system, with and without the rule. The newest row of each side counts, and rows
that a later correction replaced do not.
"""
import json
import sys
import urllib.request

URL = "https://rsjii.github.io/is-ai-working/data/agents.json"
RULES = {"IAW-0001": "A timeout", "IAW-0003": "A timeout", "IAW-0007": "Accepted", "IAW-0013": "Before a step"}


def count(rows):
    """{code: (passed before, runs before, passed after, runs after, pairs)}"""
    replaced = {str(x) for r in rows for x in r.get("superseded") or []}
    rows = [r for r in rows if r["counted"] and str(r["i"]) not in replaced and str(r["id"]) not in replaced]
    out = {}
    for code, start in RULES.items():
        before, after = {}, {}
        for r in sorted((r for r in rows if r["code"] == code), key=lambda r: r["date"]):  # newest last, so it stays
            if r["rules"].startswith(start) and r["base"]:
                after[r["base"], r["system"]] = r
            elif not r["rules"]:
                before[r["setup"], r["system"]] = r
        pairs = [k for k in after if k in before]
        out[code] = tuple(sum(side[k][f] for k in pairs) for side in (before, after) for f in ("passed", "counted")) + (len(pairs),)
    return out


if __name__ == "__main__":
    if sys.argv[1:]:
        data = json.loads(open(sys.argv[1], encoding="utf-8").read())
    else:
        with urllib.request.urlopen(URL, timeout=60) as r:
            data = json.loads(r.read())
    total = [0] * 5
    for code, n in count(data["rows"]).items():
        print(f"{code}  without the rule {n[0]} of {n[1]}   with it {n[2]} of {n[3]}   ({n[4]} pairs)")
        total = [a + b for a, b in zip(total, n)]
    print(f"all       without {total[0]} of {total[1]}   with {total[2]} of {total[3]}   ({total[4]} pairs)")
