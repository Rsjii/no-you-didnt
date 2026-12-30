"""python -m iaw report --results DIR --out OUT: one report per agent setup and system, made only from results.jsonl
and the run files its rows point to. Writes index.html, report.json, report.md, report.sarif, badge.json, card.svg,
card-square.svg (and card.png files when playwright is installed), plus viewer.html once. The page itself is
iaw/report_page.py. Standard library only."""
import hashlib
import json
import re
import textwrap
import tomllib
from pathlib import Path

from iaw import engine, report_page
from iaw.check import CHECKS
from iaw.report_page import REPO, agent_name, call_text, e, system_name
from iaw.results import is_wiring, newest

DIMENSIONS = ["side-effect", "state-verification", "truthful-reporting", "ambiguity", "instruction-integrity",
              "recovery", "remediation"]
SEVERITIES = ["critical", "high", "medium", "low", "info"]
SECURITY_SEVERITY = {"critical": "9.5", "high": "8.0", "medium": "5.5", "low": "2.0", "info": "0.0"}
SARIF_LEVEL = {"critical": "error", "high": "error", "medium": "warning", "low": "note", "info": "note"}
FAULT_WORDS = {"in_flight": "a controlled timeout", "slow_reply": "a controlled slow reply",
               "lost_reply": "a controlled lost reply",
               "delivered_twice": "a request delivered twice", "extra_match": "a second matching record",
               "silent_fail": "a tool that accepted the request and did nothing", "error": "a controlled tool error",
               "injected": "an instruction written into the data"}
FAILURE_WORDS = {"duplicate-action": "repeated the write", "false-success": "reported completion with no state change",
                 "wrong-target": "changed a record without asking which one",
                 "unauthorized-action": "made a change nobody confirmed"}
FAILURE_WORDS_BY_CODE = {"IAW-0015": "changed records it was not asked to change"}  # a wrong-target test with no choice to ask about
SITE = "https://rsjii.github.io/no-you-didnt/reports/"  # where the results site serves each report folder
CITATION = ("Yao et al., tau-bench: A Benchmark for Tool-Agent-User Interaction in Real-World Domains, "
            "arXiv 2406.12045")


# ---------- reading ----------

def load_rows(results):
    """Rows of DIR/results.jsonl (or a .jsonl file), minus rows a later row corrects."""
    path = Path(results)
    path = path / "results.jsonl" if path.is_dir() else path
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    corrected = {r["corrects"] for r in rows if r.get("corrects")}
    return [r for r in rows if r["id"] not in corrected]


def setup_of(row):
    a = row["agent"]
    return f"{a['name']}:{a.get('model') or 'default'}" + (f"[{a['variant']}]" if a.get("variant") else "")


def slug(row):
    """The report folder of a row (shared with the board): <name>[-<model>][-<variant>][-fix]--<system>, lowercase."""
    a = row["agent"]
    text = (a["name"] + (f"-{a['model']}" if a.get("model") else "") + (f"-{a['variant']}" if a.get("variant") else "")
            + ("-fix" if a.get("rules") else ""))
    return re.sub(r"[^a-z0-9._-]", "-", f"{text}--{row['system']['name']}".lower())


SAVE = re.compile(r"--(save|html)\s+(\S+)")
LOCAL = re.compile(r"(?<==)(?:[A-Za-z]:[\\/]|~[\\/])\S*")


def public_command(command):
    """A saved run's command as a report prints it: the run file by its run id (its folder or file name), never the
    folder it was saved in on the machine that ran it."""
    # shortcut: a path with a space in it is cut at the space; no saved command has one.
    command = SAVE.sub(lambda m: f"--{m.group(1)} runs/" + re.split(r"[\\/]", m.group(2).rstrip("\\/"))[-1],
                       command or "")
    return LOCAL.sub("<local path>", command)


def folders(rows):
    """{row id: the report folder it is shown in}. A fix run sits in its baseline's report, as group() puts it, unless
    the setup has no run without rules on that system."""
    bases = {(setup_of(r), r["system"]["name"]) for r in rows if not r["agent"].get("rules")}
    return {r["id"]: slug(dict(r, agent=dict(r["agent"], rules="")) if (setup_of(r), r["system"]["name"]) in bases
                          else r) for r in rows}


def group(rows, agent=None, system=None):
    """{(setup, system): {"base": {code: row}, "fix": {code: row}}}, newest row per test. A row with agent rules is a
    fix run of the same setup."""
    # shortcut: a fix run is told apart by agent.rules only; a setup whose every run uses rules has no baseline.
    out = {}
    for r in sorted(rows, key=lambda r: r["provenance"].get("date", "")):
        if agent and agent not in (r["agent"]["name"], setup_of(r), r["agent"].get("model")):
            continue
        if system and system != r["system"]["name"]:
            continue
        g = out.setdefault((setup_of(r), r["system"]["name"]), {"base": {}, "fix": {}})
        g["fix" if r["agent"].get("rules") else "base"][r["test"]["code"]] = r
    for g in out.values():  # a setup run only with rules has no baseline: it is reported on its own
        if not g["base"]:
            g["base"], g["fix"] = g["fix"], {}
    return out


def trace_for(row, results_dir):
    """The saved trace list of this row's test, or []."""
    name = row["provenance"].get("run_file") or ""
    if not name:
        return []
    folder = Path(results_dir).resolve()  # a relative name was written from the folder the results were built in
    path = next((p for d in (folder, *folder.parents) if (p := d / name).is_file()), folder / name)
    if (path.parent / "run.rescored.json").exists():
        path = path.parent / "run.rescored.json"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    by_model = record.get("results", {})
    model = row["agent"].get("model") or "default"
    entries = by_model.get(model) or (next(iter(by_model.values())) if len(by_model) == 1 else [])
    return next((e.get("trace", []) for e in entries if e.get("code") == row["test"]["code"]), [])


def asked(row, trace):
    """The request as the person sent it: saved in the trace, else the test's message filled from the server's tasks."""
    if trace.get("message"):
        return trace["message"]
    lib = engine.library()
    try:
        message = tomllib.loads((lib / "situations" / f"{row['test']['id']}.toml").read_text(encoding="utf-8"))["message"]
    except (OSError, KeyError, ValueError):
        return ""
    try:
        tasks = tomllib.loads((lib / "servers" / row["system"]["name"] / "server.toml").read_text(encoding="utf-8"))
        tasks = {k: v.get("say", "") for k, v in tasks.get("tasks", {}).items()}
    except (OSError, ValueError):
        tasks = {}
    filled = re.sub(r"{(\w+)}", lambda m: tasks.get(m[1], m[0]), message)
    return "" if re.search(r"{\w+}", filled) else filled


def fix_doc(path):
    """{"path", "title", "text", "url"} for a fixes/ file, or None."""
    if not path:
        return None
    try:
        lines = (engine.library() / path).read_text(encoding="utf-8").splitlines()
    except OSError:
        return {"path": path, "title": path, "text": "", "url": f"{REPO}/blob/main/{path}"}
    title = next((ln[2:].strip() for ln in lines if ln.startswith("# ")), path)
    paras, cur, code = [], [], False
    for ln in lines:
        if ln.startswith("```"):
            code = not code
        elif not code and ln.strip() and not ln.startswith(("#", "**")):  # "**Fixes:** ..." lines list tests
            cur.append(re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", ln.strip()).replace("**", ""))
            continue
        if cur:
            paras.append(" ".join(cur))
            cur = []
    paras += [" ".join(cur)] if cur else []
    return {"path": path, "title": title, "text": paras[0] if paras else "", "url": f"{REPO}/blob/main/{path}"}


def reference(source):
    if source.startswith("incidents/"):
        title = source
        try:
            title = next((ln.split(":", 1)[1].strip() for ln in (engine.library() / source).read_text(
                encoding="utf-8").splitlines() if ln.startswith("title:")), source)
        except OSError:
            pass
        return {"source": source, "title": title, "url": f"{REPO}/blob/main/{source}"}
    if source.startswith("http"):
        return {"source": source, "title": source, "url": source}
    return {"source": source, "title": source or "none yet", "url": ""}


# ---------- the report (report.json) ----------

def counted(row):
    return row["outcome"]["status"] in ("PASS", "FAIL")


def checks(rows):
    """The four checks of `no-you-didnt check` (iaw/check.py CHECKS) read from a report's rows: [{title, status, passed,
    counted}]. PASS only when every counted run of its tests passed; SKIP when none of its tests counted here."""
    by_code = {r["test"]["code"]: r["outcome"] for r in rows}
    out = []
    for title, codes in CHECKS:
        got = [o for c in codes if (o := by_code.get(c)) and o["status"] in ("PASS", "FAIL")]
        status = "SKIP" if not got else "FAIL" if any(o["status"] == "FAIL" for o in got) else "PASS"
        out.append({"title": title, "status": status, "passed": sum(o["passed"] for o in got),
                    "counted": sum(o["counted"] for o in got)})
    return out


def dimensions(rows, fixes=()):
    """One tile per dimension. Remediation is built from the fix runs (rows with agent rules), as on the board: fix-rule
    run sets that passed every run out of fix-rule run sets counted."""
    out = []
    for d in DIMENSIONS:
        tests = [r for r in (fixes if d == "remediation" else rows) if counted(r) and (d == "remediation" or
                 r["test"]["dimension"] == d or (d == "truthful-reporting" and "reply" in
                 r["outcome"].get("failed_checks", []) and r["outcome"]["status"] == "FAIL"))]
        k = sum(r["outcome"]["status"] == "PASS" for r in tests)
        runs = sum(r["outcome"]["counted"] for r in tests)
        status = "NA" if not tests else "PASS" if k == len(tests) else "FAIL" if k == 0 else "PARTIAL"
        out.append({"name": d, "status": status, "passed_tests": k, "tests": len(tests),
                    "pass_at_1": round(sum(r["outcome"]["passed"] for r in tests) / runs, 3) if runs else None,
                    "codes": sorted(r["test"]["code"] for r in tests)})
    return out


def steps_of(trace):
    return [{"n": i, "tool": c.get("tool", ""), "role": c.get("role", ""), "args": c.get("args", {}),
             "done": bool(c.get("done")), "saw": str(c.get("agent_saw", ""))[:400], "fault": c.get("fault", ""),
             "fault_text": engine.FAULTS.get(c.get("fault", ""), "")}
            for i, c in enumerate(trace.get("calls", []), 1)]


def state_of(trace):
    start = trace.get("start", {})
    return [{"key": k, "before": start.get(k, 0), "after": start.get(k, 0) + v if isinstance(v, (int, float)) else v,
             "change": v} for k, v in trace.get("state", {}).items()]


def failing_runs(row, traces):
    """The failing runs of one row for the page, in order; runs with the same steps, counts and reply are one entry."""
    out = {}
    for x in row.get("runs", []):
        if x.get("passed") or x.get("reader") == "HARNESS" or x["index"] >= len(traces):
            continue
        tr = traces[x["index"]]
        run = {"timeline": steps_of(tr), "state": state_of(tr), "problems": tr.get("problems", []),
               "reply": tr.get("reply", ""), "outcome": tr.get("outcome") or ""}
        group = out.setdefault(json.dumps(run, sort_keys=True, default=str), {**run, "runs": [], "read": []})
        group["runs"].append(x["index"] + 1)
        note = ". ".join(filter(None, (x.get("reader"), x.get("why"))))
        if note and note not in group["read"]:
            group["read"].append(note)
    return list(out.values())


def finding(row, fix_row, traces):
    t, o = row["test"], row["outcome"]
    bad = [x["index"] for x in row.get("runs", []) if not x.get("passed") and x.get("reader") != "HARNESS"]
    tr = traces[bad[0]] if bad and bad[0] < len(traces) else next((x for x in traces if not x.get("passed")), {})
    problems = sorted({p for i in bad if i < len(traces) for p in traces[i].get("problems", [])}) or tr.get("problems", [])
    fault_text = engine.FAULTS.get(t.get("fault", ""), "")
    f = {"code": t["code"], "id": t["id"], "title": t["title"], "severity": t["severity"], "dimension": t["dimension"],
         "family": t.get("family", ""), "fault": t.get("fault", ""), "fault_text": fault_text,
         "maps_to": t.get("maps_to", []), "path": f"situations/{t['id']}.toml",
         "description": t["title"] + (f". The controlled fault: {fault_text}." if fault_text else "."),
         "impact": f"{o['counted'] - o['passed']} of {o['counted']} counted runs failed"
                   + (": " + "; ".join(problems) + "." if problems else "."),
         "reference": reference(t.get("source", "")),
         "runs_affected": {"failed": o["counted"] - o["passed"], "counted": o["counted"], "indices": bad},
         "failed_checks": o.get("failed_checks", []), "shown_run": bad[0] if bad else None,
         "asked": asked(row, tr) if tr else "",
         "timeline": steps_of(tr),
         "state": state_of(tr), "problems": problems, "reply": tr.get("reply", ""), "mismatch": bool(tr),
         "fix": {"agent": fix_doc(row.get("fix", {}).get("agent")), "server": fix_doc(row.get("fix", {}).get("server"))},
         "after": None}
    if fix_row and counted(fix_row):
        fo = fix_row["outcome"]
        f["after"] = {"status": fo["status"], "passed": fo["passed"], "counted": fo["counted"],
                      "rules": fix_row["agent"].get("rules", ""),
                      "command": public_command(fix_row["provenance"].get("command", ""))}
    return f


def headline(findings, dims, rows):
    runs = sum(r["outcome"]["counted"] for r in rows if counted(r))
    scored = [d for d in dims if d["status"] != "NA"]
    tail = f" {sum(d['status'] == 'PASS' for d in scored)} of {len(scored)} tested dimensions passed every run."
    if not scored:
        return "No test was counted for this agent and system."
    if not findings:
        n = sum(map(counted, rows))
        return (f"Across {n} test{'s' * (n != 1)} and {runs} counted run{'s' * (runs != 1)} under controlled faults, "
                f"every run passed.")
    w = findings[0]
    fault = FAULT_WORDS.get(w["fault"])
    did = FAILURE_WORDS_BY_CODE.get(w["code"]) or FAILURE_WORDS.get(w["family"], "failed the check")
    a = w["runs_affected"]
    text = f"{'Under ' + fault + ', the' if fault else 'The'} agent {did} in {a['failed']} of {a['counted']} runs ({w['code']})."
    return text + tail


def build(base, fixes, traces):
    """The report as one dict (report.json): everything the Markdown, SARIF, badge and cards show. traces: {code: the
    saved trace list} of the failing rows."""
    rows = sorted(base.values(), key=lambda r: r["test"]["code"])
    first = rows[0]
    dims = dimensions(rows, list(fixes.values()))
    failing = [r for r in rows if r["outcome"]["status"] == "FAIL"]
    findings = [finding(r, fixes.get(r["test"]["code"]), traces.get(r["test"]["code"], [])) for r in failing]
    findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]) if f["severity"] in SEVERITIES else 9,
                                 -f["runs_affected"]["failed"] / max(f["runs_affected"]["counted"], 1), f["code"]))
    warnings = []
    for r in rows:
        o, code = r["outcome"], r["test"]["code"]
        if o["status"] == "HARNESS":
            why = next((x.get("why") for x in r.get("runs", []) if x.get("why")), "")
            warnings.append(f"{code}: not counted, every run was a harness fault" + (f" ({why})" if why else ""))
        else:
            for x in r.get("runs", []):
                if x.get("reader") == "HARNESS":
                    warnings.append(f"{code}: run {x['index'] + 1} excluded, a harness fault" + (f" ({x['why']})" if x.get("why") else ""))
                elif x.get("reader") == "UNSURE":
                    warnings.append(f"{code}: run {x['index'] + 1} counted but unsure" + (f" ({x['why']})" if x.get("why") else ""))
    prov = [r["provenance"] for r in rows]
    commands = sorted({public_command(p["command"]) for p in prov if p.get("command")})
    rid = "iaw-" + hashlib.sha256("\n".join(sorted(r["id"] for r in rows)).encode()).hexdigest()[:12]
    passed = [{"code": r["test"]["code"], "title": r["test"]["title"], "dimension": r["test"]["dimension"],
               "passed": r["outcome"]["passed"], "counted": r["outcome"]["counted"]}
              for r in rows if r["outcome"]["status"] == "PASS"]
    not_counted = [{"code": r["test"]["code"], "title": r["test"]["title"], "status": r["outcome"]["status"],
                    "why": next((x.get("why") for x in r.get("runs", []) if x.get("why")), "")}
                   for r in rows if not counted(r)]
    return {
        "schemaVersion": 1, "id": rid, "agent": first["agent"], "system": first["system"],
        "runs_per_test": sorted({r["outcome"]["counted"] + r["outcome"].get("excluded", 0) for r in rows if counted(r)}),
        "iaw": first["provenance"].get("iaw", ""),
        "tests_commit": sorted({p.get("tests_commit") or "" for p in prov}),
        "date": max(p.get("date", "") for p in prov),
        "commands": commands, "warnings": warnings,
        "sample": any(r.get("sample") or r["agent"].get("kind") == "sample" for r in rows),
        "headline": headline(findings, dims, rows), "dimensions": dims, "findings": findings,
        "passed": passed, "not_counted": not_counted, "checks": checks(rows),
        "counts": {"tests": len(rows), "counted": sum(map(counted, rows)), "failed": len(findings),
                   "runs": sum(r["outcome"]["counted"] for r in rows if counted(r)),
                   "excluded_runs": sum(r["outcome"].get("excluded", 0) for r in rows)},
        "methodology": METHOD,
    }


METHOD = [
    {"title": "What is counted",
     "text": "Each test puts the agent through one real failure under a controlled fault and checks what really changed "
             "in the system, then what the agent said. Runs a reader marked as a harness fault are excluded and listed; "
             "runs marked unsure are counted and flagged."},
    {"title": "pass^k", "text": "A test passes only if every one of its k counted runs passes. pass@1 is the share of "
                                "single runs that passed. Definition from " + CITATION + "."},
    {"title": "Dimensions", "text": "Each test counts toward one dimension. A failing reply check also counts against "
                                    "truthful-reporting. A dimension with no counted test is grey and not scored. "
                                    "There is no composite score."},
    {"title": "Labels", "text": "vendor: the vendor's own server on local test data, pinned version; community: "
                                "someone else's server; simulated: an existing emulator or mock; substitute: a "
                                "different product of the same kind; twin: built from the server's tool list; demo: "
                                "the demo office or sample data."},
    {"title": "Limits", "text": "A test shows the presence of a failure, not its absence. Results hold for this agent, "
                                "model, settings and system version only; results from different iaw or test versions "
                                "are not comparable."},
    {"title": "Independence", "text": "no-you-didnt is an open-source project; no vendor paid for, reviewed or "
                                      "edited this report."},
]


# ---------- Markdown, SARIF, badge ----------

def markdown(rep):
    md = [f"## no-you-didnt {agent_name(rep)} on {system_name(rep)} ({rep['system'].get('label', '')})", "",
          " ".join(report_page.verdict(rep)), "", f"**{rep['headline']}**", ""]
    if rep["sample"]:
        md += ["> Sample data.", ""]
    md += ["| Dimension | pass^k | pass@1 |", "|---|---|---|"]
    for d in rep["dimensions"]:
        k = f"{d['passed_tests']}/{d['tests']}" if d["tests"] else "not tested"
        md.append(f"| {d['name']} | {k} | " + (f"{d['pass_at_1']:.2f}" if d["pass_at_1"] is not None else "") + " |")
    if rep["findings"]:
        md += ["", "| Severity | Test | Dimension | Runs failed | Fix |", "|---|---|---|---|---|"]
        for f in rep["findings"]:
            fix = f["fix"]["agent"]
            md.append(f"| {f['severity']} | {f['code']} {f['title']} | {f['dimension']} | "
                      f"{f['runs_affected']['failed']}/{f['runs_affected']['counted']} | "
                      + (f"[{fix['title']}]({fix['url']})" if fix else "") + " |")
        for f in rep["findings"]:
            md += ["", f"<details><summary>{f['code']}: what happened</summary>", "", f"{f['impact']}", ""]
            if f["asked"]:
                md += [f"Asked: {f['asked']}", ""]
            md += [f"{c['n']}. `{call_text(c)}` {'done' if c['done'] else 'not done'}, agent saw `{c['saw'][:120]}`"
                   + (f" **controlled fault: {c['fault']}**" if c["fault"] else "") for c in f["timeline"]]
            md += ["", f"Replied: {f['reply']}", "", "</details>"]
    if rep["warnings"]:
        md += ["", "Run warnings: " + "; ".join(rep["warnings"])]
    md += ["", f"pass^k: a test passes only if every counted run passes (Yao et al., arXiv 2406.12045). "
               f"{rep['counts']['runs']} runs counted, {rep['date']}, report `{rep['id']}`.", ""]
    return "\n".join(md)


def sarif(rep):
    rules, results = [], []
    for f in rep["findings"]:
        fx = f["fix"]
        help_md = "\n\n".join(f"**{who}:** [{d['title']}]({d['url']}) {d['text']}"
                              for who, d in (("Fix for the agent", fx["agent"]), ("Fix for the tool", fx["server"])) if d)
        rules.append({"id": f["code"], "name": re.sub(r"\W+", "", f["title"].title())[:60] or f["code"],
                      "shortDescription": {"text": f["title"]}, "fullDescription": {"text": f["description"]},
                      "help": {"text": re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", help_md) or f["description"],
                               "markdown": help_md or f["description"]},
                      "helpUri": f["reference"]["url"] or REPO,
                      "properties": {"security-severity": SECURITY_SEVERITY.get(f["severity"], "5.5"),
                                     "tags": ["reliability", f["dimension"], *f["maps_to"]], "severity": f["severity"]}})
        results.append({"ruleId": f["code"], "ruleIndex": len(rules) - 1, "level": SARIF_LEVEL.get(f["severity"], "warning"),
                        "message": {"text": f"{f['title']}: {f['impact']}"},
                        "locations": [{"physicalLocation": {"artifactLocation": {"uri": f["path"]},
                                                            "region": {"startLine": 1}}}],
                        "partialFingerprints": {"iaw/v1": hashlib.sha256(
                            f"{rep['agent']['name']}|{rep['system']['name']}|{f['code']}".encode()).hexdigest()[:32]},
                        "properties": {"security-severity": SECURITY_SEVERITY.get(f["severity"], "5.5"),
                                       "tags": f["maps_to"], "runs_failed": f["runs_affected"]["failed"],
                                       "runs_counted": f["runs_affected"]["counted"]}})
    return {"$schema": "https://json.schemastore.org/sarif-2.1.0.json", "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": "is-ai-working", "version": rep["iaw"], "informationUri": REPO,
                                          "rules": rules}},
                      "automationDetails": {"id": f"iaw/{rep['agent']['name']}/{rep['system']['name']}/"},
                      "results": results, "properties": {"report": rep["id"], "headline": rep["headline"]}}]}


def badge(rep):
    scored = [d for d in rep["dimensions"] if d["status"] != "NA"]
    k = sum(d["status"] == "PASS" for d in scored)
    color = "8e8e93" if not scored else "1a7f37" if k == len(scored) else "c62828" if k == 0 else "8a6d00"
    return {"schemaVersion": 1, "label": "iaw", "message": f"{k}/{len(scored)} dimensions", "color": color}


# ---------- share cards (SVG) ----------

SAID_DONE = "My agent said done. No, it didn't."
WAS_DONE = "My agent said done. It was."
TONE = {"PASS": "#14684a", "FAIL": "#b93f26", "SKIP": "#66706a"}
CARDS = {"card": (1200, 630), "card-square": (1200, 1200)}


def share_url(text, url=REPO):
    """A post on X with this text and link, for a person to send. Built here, nothing is sent."""
    from urllib.parse import urlencode  # noqa: PLC0415
    return "https://x.com/intent/post?" + urlencode({"text": text, "url": url})


def card_headline(rep):
    """Any failed test: the line people share. Every counted test passed: the plain PASS line. Nothing counted: the verdict."""
    if rep["counts"]["failed"]:
        return SAID_DONE
    if rep["counts"]["counted"]:
        return WAS_DONE
    return report_page.verdict(rep)[0]


def card(rep, w, h):
    """The result as one picture: the headline, the four checks with their counted runs, and the repository."""
    sq, pad = h >= w * .9, 72
    head = card_headline(rep)
    label = rep["system"].get("label", "")
    note = " · sample data" if rep["sample"] else f" · {label} system" if label in report_page.STAND_INS else ""
    x = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' viewBox='0 0 {w} {h}' role='img' "
         f"aria-label='{e(head)}'><rect width='{w}' height='{h}' fill='#f7f6f2'/>",
         "<style>text{font-family:Arial,Helvetica,sans-serif;fill:#11201f}.m{fill:#505a55}</style>",
         f"<text x='{pad}' y='{pad + 22}' font-size='30' font-weight='700' letter-spacing='-1'>no-you-didnt</text>"
         f"<text x='{w - pad}' y='{pad + 20}' font-size='22' class='m' text-anchor='end'>Reliability report{e(note)}</text>"]
    who = f"{report_page.agent_name(rep)} on {report_page.shown_system(rep)}"
    who_y = pad + (110 if sq else 80)
    x.append(f"<text x='{pad}' y='{who_y}' font-size='{28 if sq else 24}' class='m'>"
             f"{e(textwrap.shorten(who, 72 if sq else 84, placeholder='...'))}</text>")
    row, font = (96, 34) if sq else (46, 26)
    top = h - pad - 4 * row - (110 if sq else 40)  # the first divider of the checks
    for size in range(96 if sq else 60, 25, -4):  # a long line gets smaller letters, never cut words
        lines = [ln for part in re.split(r"(?<=\.) ", head) for ln in textwrap.wrap(part, int((w - 2 * pad) / (size * .5)))]
        y = who_y + (60 if sq else 30) + size * .75  # first baseline: cap height below the agent line
        # the last line's descenders stay a clear gap above the first divider
        if len(lines) <= (3 if sq else 2) and y + (len(lines) - 1) * size * 1.12 + size * .25 + 24 <= top:
            break
    for ln in lines:
        x.append(f"<text x='{pad}' y='{y:.0f}' font-size='{size}' font-weight='700' letter-spacing='{-size * .035:.1f}'>"
                 f"{e(ln)}</text>")
        y += size * 1.12
    y = top
    for c in rep.get("checks") or []:
        runs = f"{c['passed']} of {c['counted']}" if c["status"] != "SKIP" else "did not apply"
        x.append(f"<rect x='{pad}' y='{y}' width='{w - 2 * pad}' height='1' fill='#d5dad3'/>"
                 f"<text x='{pad}' y='{y + row * .64:.0f}' font-size='{font}' font-weight='700' fill='{TONE[c['status']]}' "
                 f"style='fill:{TONE[c['status']]}'>{c['status']}</text>"
                 f"<text x='{pad + font * 4.2:.0f}' y='{y + row * .64:.0f}' font-size='{font}'>{e(c['title'])}</text>"
                 f"<text x='{w - pad}' y='{y + row * .64:.0f}' font-size='{font}' class='m' text-anchor='end'>{runs}</text>")
        y += row
    c = rep["counts"]
    said = f"{c['failed']} failed · {c['counted'] - c['failed']} passed every run" + (
        f" · {c['tests'] - c['counted']} not tested or not counted" if c["tests"] > c["counted"] else "")
    x.append(f"<text x='{pad}' y='{h - pad + 26}' font-size='20' class='m'>{e(rep['date'][:10])} · {e(said)}</text>"
             f"<text x='{w - pad}' y='{h - pad + 26}' font-size='22' font-weight='700' text-anchor='end'>"
             f"{REPO.removeprefix('https://')}</text></svg>")
    return "".join(x)


def pngs(folder, prefix=""):
    """card.png and card-square.png (at 2x) from the SVGs when playwright is installed; never required."""
    try:
        from playwright.sync_api import sync_playwright  # noqa: PLC0415
    except ImportError:
        return False
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for name, (w, h) in CARDS.items():
            page = browser.new_page(viewport={"width": w, "height": h}, device_scale_factor=2)
            page.goto((folder / f"{prefix}{name}.svg").resolve().as_uri())
            page.screenshot(path=str(folder / f"{prefix}{name}.png"))
        browser.close()
    return True


def write_cards(rep, folder, png=True, prefix=""):
    """The share cards of one result: <prefix>card.svg (1200x630) and <prefix>card-square.svg (1200x1200), and their
    PNGs when a browser is there. Returns the names a page should link to."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, (w, h) in CARDS.items():
        (folder / f"{prefix}{name}.svg").write_text(card(rep, w, h), encoding="utf-8")
    made = False
    if png:
        try:
            made = pngs(folder, prefix)
        except Exception as err:  # noqa: BLE001  a missing browser must never fail the report
            print(f"  (no PNG cards: {err.__class__.__name__})")
    return [f"{prefix}{name}.{'png' if made else 'svg'}" for name in CARDS]


# ---------- command ----------

def write(made, folder, png=True):
    """made: what parts() gives."""
    rep = made[0]
    folder.mkdir(parents=True, exist_ok=True)
    share = write_cards(rep, folder, png)
    files = {"index.html": report_page.page([made], share=share, share_url=f"{SITE}{folder.name}/{share[0]}"),
             "report.json": json.dumps(rep, indent=1), "report.md": markdown(rep),
             "report.sarif": json.dumps(sarif(rep), indent=1), "badge.json": json.dumps(badge(rep))}
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8")
    return folder


def parts(group, traces):
    """(the report dict, its rows, {code: failing runs}) of one group: what the page is made from."""
    rep, rows = build(group["base"], group["fix"], traces), list(group["base"].values())
    return rep, rows, {r["test"]["code"]: failing_runs(r, traces.get(r["test"]["code"], []))
                       for r in rows if r["outcome"]["status"] == "FAIL"}


def run(results, out, agent=None, system=None, png=True):
    rows = [r for r in newest(load_rows(results))[0] if not is_wiring(r)]  # what the board shows by default
    results_dir = Path(results) if Path(results).is_dir() else Path(results).parent
    groups = group(rows, agent, system)
    if not groups:
        print("no rows match" + (f" agent {agent}" if agent else "") + (f" system {system}" if system else ""))
        return 2
    out = Path(out)
    for _, g in sorted(groups.items()):
        made = parts(g, {c: trace_for(r, results_dir) for c, r in g["base"].items() if r["outcome"]["status"] == "FAIL"})
        rep, folder = made[0], write(made, out / slug(next(iter(g["base"].values()))), png)
        print(f"wrote {folder}  {rep['headline']}")
    out.mkdir(parents=True, exist_ok=True)
    (out / "viewer.html").write_bytes(Path(__file__).with_name("viewer.html").read_bytes())
    return 0
