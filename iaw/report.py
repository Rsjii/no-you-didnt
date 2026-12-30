"""iaw run --html FILE: the results of a run as one self-contained page, the same page `iaw report` writes from saved runs
(iaw/report_page.py). Several models start with one table and then have one part each."""
from pathlib import Path

from iaw import report_page, report_v2, results

OWN = {"label": "the agent's own tools", "package": "", "version": "", "transport": "", "maintainer": ""}


def rows_of(found, record, key, facts, dims, twin):
    """[Result] of one model as rows shaped like results.jsonl, so the page is built the same way."""
    stem = Path(record["agent"])
    agent = results.agent_of(record, key or "default") or {
        "name": stem.stem if stem.stem != "iaw" or not stem.parent.name else stem.parent.name, "kind": "other",
        "model": key, "layer": "model", "rules": record["settings"].get("rules", ""), "variant": ""}
    system = results.system_of(record, facts)
    if not system or twin and system["label"] != "twin":
        system = {**OWN, "name": "a twin of its tools", "label": "twin"} if twin else {**OWN, "name": "its own tools"}
    prov = record["provenance"]
    rows = []
    for r in found:
        s = r.situation
        rows.append({
            "id": f"{agent['name']}:{key}|{s.get('code')}|{record['date']}", "agent": agent, "system": system,
            "test": {"code": s.get("code", s["id"]), "id": s["id"], "title": s["title"], "family": s["family"],
                     "dimension": dims.get(s.get("code"), ""), "severity": s["severity"],
                     "fault": (s.get("fault") or {}).get("kind", "none"), "source": s["source"],
                     "maps_to": s.get("maps_to", [])},
            "outcome": {"status": "NA" if r.status == "SKIP" else r.status, "passed": r.passed, "counted": r.runs,
                        "excluded": 0, "reason": r.reason,
                        "failed_checks": results.checks_failed([p for t in r.trace for p in t["problems"]])},
            "runs": [{"index": i, "passed": t["passed"], "reader": None, "why": ""} for i, t in enumerate(r.trace)],
            "fix": {"agent": s.get("fix", ""), "server": s.get("fix_server", "")},
            "provenance": {"iaw": prov["iaw"], "tests_commit": prov["tests_commit"] or "", "date": record["date"],
                           "command": results.clean(record["command"])}})
    return rows


def html(by_model, record, twin=False, cards=None):
    """{model: [Result]} as one page. record: the head of a saved run (agent, server, settings, date, command,
    provenance, remember_calls), as --save writes it. cards: the page's path; its share images are written beside it
    as <name>-card.png and <name>-card-square.png (one model only)."""
    facts, dims = results.load_facts()
    reports = []
    for key, found in by_model.items():
        rows = rows_of(found, record, key, facts, dims, twin)
        traces = {r.situation.get("code", r.situation["id"]): [dict(t, message=r.failed_run[0]) for t in r.trace]
                  for r in found if r.status == "FAIL"}
        reports.append(report_v2.parts({"base": {r["test"]["code"]: r for r in rows}, "fix": {}}, traces))
    share = report_v2.write_cards(reports[0][0], Path(cards).parent, prefix=Path(cards).stem + "-") \
        if cards and len(reports) == 1 else ()
    return report_page.page(reports, share=share)
