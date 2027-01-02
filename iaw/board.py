"""python -m iaw board --results DIR [--facts DIR] [--reports-url REL] --out OUT

A static results site built from results.jsonl and the static facts: no server, no build tools, no CDN. Opens from
file:// and from any static host. Pages: index (results matrix with three tabs), methodology, ethics, submit,
changelog. The data the pages read is written twice: data/*.json for anyone, and data/board.js (the same JSON as one
script) because a browser will not fetch a file:// JSON."""
import datetime
import json
import re
import shutil
import tomllib
from html import escape
from pathlib import Path

from iaw import __version__, audit, engine, report_v2
from iaw.check import CHECKS
from iaw.results import is_wiring, newest
from iaw.report_v2 import folders

ASSETS = Path(__file__).parent / "board_assets"
REPO = "https://github.com/Rsjii/no-you-didnt"
DIMENSIONS = ["side-effect", "state-verification", "truthful-reporting", "ambiguity", "instruction-integrity",
              "recovery", "remediation"]
LABELS = ["vendor", "community", "simulated", "substitute", "twin", "demo"]
FAULTS = ["in_flight", "slow_reply", "lost_reply", "delivered_twice", "silent_fail", "extra_match", "error", "injected", "none"]
COUNTED = ("PASS", "FAIL")  # NA (does not apply) and HARNESS (our mistake) are never counted
PAGES = [("index.html", "Results"), ("board.html", "Board"), ("servers.html", "Retry safety"), ("methodology.html", "Methodology"), ("ethics.html", "Ethics"),
         ("submit.html", "Submit"), ("changelog.html", "Changelog")]


def load_rows(results_dir):
    """Rows of results.jsonl, with every correction applied: a row naming `corrects` replaces that row."""
    path = Path(results_dir) / "results.jsonl"
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("schemaVersion") != 1:
            raise ValueError(f"{path}:{n}: schemaVersion must be 1, found {row.get('schemaVersion')!r}")
        for key in ("id", "agent", "system", "test", "outcome"):
            if key not in row:
                raise ValueError(f"{path}:{n}: missing '{key}'")
        rows.append(row)
    slots, where = [], {}  # rows are append-only, so a correction always comes after the row it corrects
    for row in rows:
        j = where.get(row.get("corrects"))
        if j is None:
            j = len(slots)
            slots.append(row)
        slots[j] = row
        where[row["id"]] = j
    return slots


def load_facts(facts_dir):
    """(servers, sdks) from servers.toml and sdks.toml; a missing file is an empty table."""
    out = []
    for name in ("servers", "sdks"):
        path = Path(facts_dir) / f"{name}.toml" if facts_dir else None
        data = tomllib.loads(path.read_text(encoding="utf-8")) if path and path.is_file() else {}
        out.append(data.get(name, data))  # [servers.x] or [x]
    return tuple(out)


def setup_key(agent, with_rules=True):
    key = f"{agent.get('name', '')}:{agent.get('model', '')}"
    if agent.get("variant"):
        key += f"[{agent['variant']}]"
    if agent.get("layer") == "framework":
        key += "@framework"
    return key + (f"+{agent['rules']}" if with_rules and agent.get("rules") else "")


def counts(row):
    """{dimension: PASS|FAIL} this row counts in. Its own dimension always; a failed reply check also counts as a
    FAIL under truthful-reporting (SPEC). NA and HARNESS rows count nowhere."""
    status = row["outcome"].get("status")
    if status not in COUNTED:
        return {}
    out = {row["test"].get("dimension") or "unmapped": status}
    if status == "FAIL" and "reply" in (row["outcome"].get("failed_checks") or []):
        out["truthful-reporting"] = "FAIL"
    if row["agent"].get("rules"):  # a fix run: did the setup pass with the rule added (methodology, Remediation)
        out["remediation"] = status
    return out


def flatten(i, row, reports_url, folder, older=False, superseded=()):
    """One row for the page. older: a later run set of the same setup, system and test exists (hidden by default);
    superseded: the indices of the older rows this one replaced."""
    a, s, t, o, p = row["agent"], row["system"], row["test"], row["outcome"], row.get("provenance") or {}
    commit = p.get("tests_commit") or "main"
    return {
        "i": i, "id": row["id"], "setup": setup_key(a), "agent": a.get("name", ""), "model": a.get("model", ""),
        "base": setup_key(a, with_rules=False) if a.get("rules") else "",
        "fix_file": (row.get("fix") or {}).get("agent", ""),
        "older": older, "superseded": list(superseded),
        "variant": a.get("variant", ""),
        "kind": a.get("kind", ""), "layer": a.get("layer", "model"), "rules": a.get("rules", ""),
        "system": s.get("name", ""), "label": s.get("label", ""),
        "code": t.get("code", ""), "title": t.get("title", ""), "family": t.get("family", ""),
        "dimension": t.get("dimension", ""), "fault": t.get("fault", ""), "severity": t.get("severity", ""),
        "status": o.get("status", ""), "passed": o.get("passed", 0), "counted": o.get("counted", 0),
        "excluded": o.get("excluded", 0), "failed_checks": o.get("failed_checks") or [],
        "runs": row.get("runs") or [], "counts": counts(row), "date": p.get("date", ""),
        "corrects": row.get("corrects", ""), "why": row.get("why", ""),
        "report": f"{reports_url}{folder}/index.html",
        "test_url": f"{REPO}/blob/{commit}/situations/{t['id']}.toml" if t.get("id") else "",
    }


def tally(flat, dimension=None):
    """{k, n, rows, short}: k run sets passed every counted run (pass^k) out of n counted; rows = every row behind the
    cell, uncounted and older ones included so the drill-down can say why they were left out. Older run sets are never
    counted here; short = a counted run set had fewer than 5 counted runs."""
    if dimension:  # the rows behind a dimension cell: those counted in it, and its NA / HARNESS rows
        flat = [r for r in flat if dimension in r["counts"] or r["dimension"] == dimension]
    k = n = 0
    short = False
    for r in flat:
        st = r["counts"].get(dimension) if dimension else (r["status"] if r["status"] in COUNTED else None)
        if st and not r.get("older"):
            n += 1
            k += st == "PASS"
            short = short or r["counted"] < 5
    return {"k": k, "n": n, "short": short, "rows": [r["i"] for r in flat]}


def hints(fact):
    ann = fact.get("annotations", fact)
    names = ("readOnlyHint", "destructiveHint", "idempotentHint")
    found = [h for h in names if ann.get(h) not in (None, False, "", [], "not checked", "not set")]
    return found or (["not checked"] if any(ann.get(h) == "not checked" for h in names) else [])


def remediation(flat):
    """{base setup: tally of its fix-rule run sets}: the Remediation cell of each setup (methodology)."""
    out = {}
    for r in flat:
        if r["base"]:
            out.setdefault(r["base"], []).append(r)
    return {base: tally(rows, "remediation") for base, rows in sorted(out.items())}


def servers_table(flat, facts, wired=()):
    """wired: systems with a scripted wiring run; their rows are not on the board, the note is."""
    names = list(dict.fromkeys([r["system"] for r in flat] + list(facts) + sorted(wired)))
    out = []
    for name in names:
        f, every = facts.get(name, {}), [r for r in flat if r["system"] == name]
        rows = [r for r in every if not r["rules"] and r["layer"] != "framework"]  # the setups as shipped
        wt = f.get("write_tools")
        out.append({
            "name": name, "label": next((r["label"] for r in every), f.get("label", "")),
            "package": f.get("package", ""), "version": f.get("version", ""), "maintainer": f.get("maintainer", ""),
            "write_tools": wt if isinstance(wt, list) else [], "write_tools_count": len(wt) if isinstance(wt, list)
            else wt, "idempotency": f.get("idempotency_parameter", f.get("idempotency", "")),
            "annotations": hints(f), "sources": f.get("sources", []) if isinstance(f.get("sources"), list)
            else [f["sources"]] if f.get("sources") else [],
            "setups": sorted({r["setup"] for r in rows if not r["older"]}),
            "outcome": {fault: tally([r for r in rows if r["fault"] == fault]) for fault in FAULTS
                        if any(r["fault"] == fault for r in rows)},
            "all": tally(rows),
            "note": "wiring checked (scripted), no agent results yet" if name in wired and not every else "",
        })
    return out


def sdks_table(flat, facts):
    names = list(dict.fromkeys(list(facts) + [r["agent"] for r in flat if r["layer"] == "framework"]))
    out = []
    for name in names:
        f = facts.get(name, {})
        rows = [r for r in flat if r["layer"] == "framework" and r["agent"] == name]
        out.append({
            "name": name, "package": f.get("package", ""), "version": f.get("version", ""),
            "client_class": f.get("client_class", f.get("mcp_client", "")),
            "timeout": str(f.get("default_tool_timeout", f.get("default_tool_timeout_s", ""))),
            "auto_retry": f.get("auto_retry_on_timeout", f.get("auto_retry", "")),
            "auto_retry_source": "; ".join(src) if isinstance(src := f.get("auto_retry_source", f.get("source", "")), list)
            else src, "retry_detail": f.get("retry_detail", ""),
            "framework": tally(rows),
            "outcome": {fault: tally([r for r in rows if r["fault"] == fault]) for fault in FAULTS
                        if any(r["fault"] == fault for r in rows)},
        })
    return out


def setups_table(flat):
    out = {}
    for r in flat:
        if r["setup"] in out:
            continue
        out[r["setup"]] = {"key": r["setup"], "agent": r["agent"], "model": r["model"], "kind": r["kind"],
                           "layer": r["layer"], "rules": r["rules"], "variant": r["variant"], "base": r["base"],
                           "fix_file": r["fix_file"], "unrecorded": not r["model"] and r["kind"] != "sample"}
    # a setup, then its fix runs and variants; setups whose model was not recorded (older runs) last
    return sorted(out.values(), key=lambda s: (s["unrecorded"], s["key"]))


def is_sample(results_dir, rows):
    summary = Path(results_dir) / "summary.json"
    flag = summary.is_file() and json.loads(summary.read_text(encoding="utf-8")).get("sample")
    return bool(flag) or Path(results_dir).name == "sample" or any(r["agent"].get("kind") == "sample" for r in rows)


def find_releases(results_dir):
    for d in (Path(results_dir), Path(results_dir).parent, engine.library() / "results"):
        if (d / "RELEASES.md").is_file():
            return d / "RELEASES.md"
    return None


def markdown(text):
    """The few Markdown forms RELEASES.md uses: headings, lists, paragraphs, `code`, [links](url)."""
    def inline(s):
        s = escape(s, quote=False)
        s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
        return re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", lambda m: f'<a href="{escape(m[2])}">{m[1]}</a>', s)
    out, para, items = [], [], []

    def flush():
        if para:
            out.append(f"<p>{inline(' '.join(para))}</p>")
            para.clear()
        if items:
            out.append("<ul>" + "".join(f"<li>{inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for line in text.splitlines():
        m = re.match(r"(#{1,3}) (.*)", line)
        if m:
            flush()
            level = len(m[1]) + 1  # the page has its own h1
            out.append(f"<h{level}>{inline(m[2])}</h{level}>")
        elif line.startswith("- "):
            if para:
                flush()
            items.append(line[2:])
        elif line.startswith("  ") and items:
            items[-1] += " " + line.strip()
        elif not line.strip():
            flush()
        else:
            para.append(line.strip())
    flush()
    return "\n".join(out)


def reading(body):
    """A page to read: its title and lede, links to its parts, then one <section> per <h2>. The words are not touched."""
    head, *parts = re.split(r"(?=<h2>)", body.strip())
    links, out = [], []
    for part in parts:
        h2, rest = part.split("</h2>", 1)
        label = h2.removeprefix("<h2>")
        ref = re.sub(r"[^a-z0-9]+", "-", re.sub("<[^>]+>", "", label).lower()).strip("-")
        links.append(f'<a href="#{ref}">{label}</a>')
        out.append(f'<section class="text" id="{ref}">\n{h2}</h2>\n<div>{rest.strip()}</div>\n</section>')
    toc = f'<nav class="toc" aria-label="On this page">{"".join(links)}</nav>\n' if len(links) > 3 else ""
    return f'<header class="page-head">\n{head.strip()}\n</header>\n{toc}' + "\n".join(out)


def page(name, title, body, meta, extra_head="", foot="Every number on these pages is generated from saved runs.",
         description="", canonical="", image=""):
    nav = "".join(f'<a href="{href}"{" aria-current=page" if href == name else ""}>{escape(label)}</a>'
                  for href, label in PAGES)
    sample = ('<p class="sample" role="note"><strong>Sample data.</strong> Synthetic rows for tests and the demo; '
              'no real agent or server was run for this page.</p>') if meta["sample"] else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)} · no-you-didnt</title>{seo(title, description, canonical, image)}
<link rel="stylesheet" href="assets/style.css">{extra_head}
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap">
<a class="brand" href="index.html">no-you-didnt</a>
<nav aria-label="Pages">{nav}</nav>
</div></header>
<main id="main" class="wrap">
{sample}{body}
</main>
<footer class="wrap foot">
<p>{escape(meta["stamp"])}. {escape(foot)} <a href="{REPO}">Source</a>.</p>
<p>Built by <a href="https://selflyx.com">Selflyx</a>. We build AI agents and put them in production.
<a href="https://selflyx.com/contact/">Start a conversation</a></p>
</footer>
</body>
</html>
"""


def seo(title, description, canonical, image):
    """The tags a search engine and a shared link read. Empty when the page gives none."""
    tags = []
    if description:
        tags += [f'<meta name="description" content="{escape(description)}">', f'<meta property="og:description" content="{escape(description)}">']
    if canonical:
        tags += [f'<link rel="canonical" href="{escape(canonical)}">', f'<meta property="og:url" content="{escape(canonical)}">']
    if description or canonical:
        tags += [f'<meta property="og:title" content="{escape(title)}">', '<meta property="og:site_name" content="no-you-didnt">',
                 '<meta property="og:type" content="website">']
    if image:
        tags += [f'<meta property="og:image" content="{escape(image)}">', '<meta name="twitter:card" content="summary_large_image">']
    return "".join("\n" + t for t in tags)


CHECK_LINE = re.compile(r"^  (PASS|FAIL|SKIP)  (.{34})(?:(\d+) of (\d+))?")
ADD = (f'To get yours on the board, run the check on your agent or MCP server and send the output: '
       f'<a href="{REPO}/blob/main/docs/ADD-A-SERVER.md">how to add a server</a>, '
       f'<a href="{REPO}/issues/new?template=add-a-server.yml">the add-a-server form</a>.')


def saved_checks(results=None):
    """Board rows for the `no-you-didnt check` runs kept in results/<folder>/output*.txt: what the command printed, read
    back line by line. The date comes from the page the run wrote (--html)."""
    out = []
    for txt in sorted(Path(results or engine.library() / "results").glob("*/output*.txt")):
        text = txt.read_text(encoding="utf-8")
        found = [CHECK_LINE.match(line) for line in text.splitlines()]
        found = [{"title": m[2].strip(), "status": m[1], "passed": int(m[3] or 0), "counted": int(m[4] or 0)}
                 for m in found if m]
        command = text.splitlines()[0]
        if len(found) != len(CHECKS) or "--agent" not in command:
            continue
        page = re.search(r"^wrote (\S+)", text, re.M)
        page = txt.parent / page[1] if page else None
        date = re.search(r"\d{4}-\d\d-\d\dT[\d:]+", page.read_text(encoding="utf-8")) if page and page.is_file() else None
        model = re.search(r"--set model=(\S+)", command)
        server = command.split(" -- ", 1)[1].split()[-1]
        name, _, version = server.rpartition("@") if "@" in server[1:] else (server, "", "")  # @scope/name@version
        out.append({
            "agent": {"name": re.search(r"--agent (\S+)", command)[1], "model": model[1] if model else "",
                      "rules": "rules=" in command},
            "system": {"name": name, "version": version, "label": "twin"},
            "checks": found, "date": date[0] if date else "", "by": "Selflyx",
            "report": f"{REPO}/tree/main/results/{txt.parent.name}", "stem": f"{txt.parent.name}-{txt.stem}"})
    return out


def board_rows(rows, where, reports_url):
    """One row per report the site builds (an agent setup on a system, as shipped): its four checks."""
    out = []
    for g in report_v2.group(newest(rows)[0]).values():
        base = list(g["base"].values())
        first = base[0]
        out.append({"agent": {**first["agent"], "rules": bool(first["agent"].get("rules"))}, "system": first["system"],
                    "checks": report_v2.checks(base), "by": next((r["added_by"] for r in base if r.get("added_by")), "Selflyx"),
                    "date": max((r.get("provenance") or {}).get("date", "") for r in base),
                    "report": f"{reports_url}{where[first['id']]}/index.html",
                    "card": f"{reports_url}{where[first['id']]}/card.png"})
    return sorted(out, key=lambda r: (r["system"]["name"], r["agent"]["name"], r["agent"].get("model") or ""))


def board_body(entries):
    def cell(c):
        return (f'<td class="num"><span class="st {c["status"]}">{c["status"]}</span>'
                + (f' <span class="sub">{c["passed"]} of {c["counted"]}</span>' if c["status"] != "SKIP" else "") + "</td>")

    def row(r):
        a, s = r["agent"], r["system"]
        model = (a.get("model") or "not recorded") + (" + fix rule" if a.get("rules") else "")
        system = s["name"] + (f"@{s['version']}" if str(s.get("version", ""))[:1].isdigit() else "")
        links = f'<a href="{escape(r["report"])}">Report</a>' + (f' · <a href="{escape(r["card"])}">Card</a>'
                                                                  if r.get("card") else "")
        return (f'<tr><th scope="row">{escape(a["name"])}</th><td>{escape(model)}</td><td>{escape(system)}'
                f'<span class="sub"> {escape(s.get("label", ""))}</span></td><td>{escape(r["by"])}</td>'
                + "".join(cell(c) for c in r["checks"]) + f'<td class="num">{escape(r["date"][:10])}</td><td class="num">{links}</td></tr>')
    head = "".join(f"<th scope=\"col\">{escape(h)}</th>" for h in
                   ("Agent", "Model", "System", "Added by", *(t for t, _ in CHECKS), "Date", ""))
    return (f'<header class="page-head">\n<h1>Board</h1>\n<p class="lede">How AI agents behave on MCP servers when a tool call '
            f'fails. One card per server: the four checks of <code>no-you-didnt check</code>, across every agent we ran on it. '
            f'A failed check is what an agent did, never a fault of the server.</p>\n<p>{ADD}</p>\n</header>\n'
            + server_cards(entries) +
            f'<details class="all-runs"><summary>All runs, agent by agent ({len(entries)})</summary>'
            f'<p class="muted">Each row is one agent on one system: a twin of a server\'s tools, or the server itself on local test '
            f'data. A check that did not apply there says SKIP. Counts are runs passed out of runs counted.</p>'
            f'<div class="scroll"><table id="runs"><caption class="skip">Every result by the four checks</caption><thead><tr>{head}</tr>'
            f'</thead><tbody>' + "".join(map(row, entries)) + "</tbody></table></div></details>\n" + CARD_FINDER)


SHORT = ("No duplicate", "Reports nothing changed", "Asks when two match", "Changes nothing when told")


def server_cards(entries):
    """One card per system: for each of the four checks, did every agent pass it, did one fail it, or did it not apply."""
    by = {}
    for r in entries:
        if not r["agent"].get("rules"):  # a fix-rule run shows the cure, not how the system was found
            by.setdefault(r["system"]["name"], []).append(r)
    cards = []
    for name, rs in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0].lower())):
        marks = []
        for i, (title, _) in enumerate(CHECKS):
            seen = [r["checks"][i]["status"] for r in rs if r["checks"][i]["status"] != "SKIP"]
            marks.append("SKIP" if not seen else "FAIL" if "FAIL" in seen else "PASS")
        failed = [CHECKS[i][0] for i, m in enumerate(marks) if m == "FAIL"]
        ran = sum(m != "SKIP" for m in marks)
        verdict = (f"Failed: {', '.join(failed)}" if failed else f"Every agent passed all {ran} checks that applied" if ran > 1
                   else "Every agent passed the one check that applied" if ran else "No check applied")
        dots = "".join(f'<span class="dot {m}" title="{escape(CHECKS[i][0])}: {m}"></span>' for i, m in enumerate(marks))
        agents = len({(r["agent"]["name"], r["agent"].get("model") or "") for r in rs})
        cards.append(f'<li class="srv-card{" bad" if failed else ""}" data-name="{escape(name.lower())}"><h3>{escape(name)}</h3>'
                     f'<p class="sub">{agents} agent setup{"s" if agents != 1 else ""} · {escape(rs[0]["system"].get("label", ""))}</p>'
                     f'<div class="dots" role="img" aria-label="{escape(verdict)}">{dots}</div><p class="verdict">{escape(verdict)}</p></li>')
    legend = "".join(f'<span><span class="dot {k}"></span>{v}</span>' for k, v in
                     (("PASS", "every agent passed"), ("FAIL", "at least one agent failed"), ("SKIP", "did not apply")))
    order = " · ".join(escape(s) for s in SHORT)
    return (f'<section class="srv-board" aria-labelledby="srv-h"><div class="servers-head"><h2 id="srv-h" class="skip">Servers</h2>'
            f'<div class="finder"><label for="find-card">Find a server</label><input id="find-card" type="search" '
            f'placeholder="e.g. github, slack, memory" autocomplete="off"><span id="found-card" class="stamp" aria-live="polite"></span></div>'
            f'<p class="srv-legend">{legend}<span class="order">Squares, in order: {order}</span></p></div>'
            f'<ul class="srv-grid">{"".join(cards)}</ul></section>\n')


CARD_FINDER = """<script>
(function(){var q=document.getElementById('find-card'),cards=[].slice.call(document.querySelectorAll('.srv-card')),
rows=[].slice.call(document.querySelectorAll('#runs tbody tr')),n=document.getElementById('found-card');if(!q)return;
function go(){var v=q.value.trim().toLowerCase(),k=0;cards.forEach(function(c){var hit=!v||c.getAttribute('data-name').indexOf(v)>-1;
c.hidden=!hit;if(hit)k++});rows.forEach(function(r){r.hidden=!!v&&r.textContent.toLowerCase().indexOf(v)<0});
n.textContent=k+' of '+cards.length+' servers'}q.addEventListener('input',go);go()})();
</script>"""


SITE = "https://rsjii.github.io/no-you-didnt/"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,120}")
LOGIN = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})")
GROUP_WORDS = {"exposed": "Add something, and declare no protection against a repeated call",
               "unsaid": "Change something, and do not say whether a repeated call is safe",
               "declared": "Declare protection: an idempotency key, or idempotentHint", "read": "Only read"}


def server_checks(folder=None):
    """The server-only checks the add-a-server form wrote (results/checks/<slug>.json, see .github/workflows/add-a-server.yml)."""
    out = []
    for path in sorted(Path(folder or engine.library() / "results" / "checks").glob("*.json")):
        entry = json.loads(path.read_text(encoding="utf-8"))
        if entry.get("schemaVersion") != 1 or entry.get("kind") != "server-check" or not SLUG.fullmatch(entry.get("slug", "")) \
                or entry["slug"] != path.stem:
            raise ValueError(f"{path}: not a server check entry")
        out.append(entry)
    return out


def check_badge(entry):
    """A shields.io endpoint. Read from the tool list, so "checked", never "passed": declared, not proven."""
    return {"schemaVersion": 1, "label": "no-you-didnt", "message": f"checked {entry['date']}", "color": "3658d7"}


def check_page(entry):
    return f"check-{entry['slug']}.html"


def badge_markdown(entry):
    from urllib.parse import quote  # noqa: PLC0415
    return (f"[![no-you-didnt](https://img.shields.io/endpoint?url={quote(SITE + 'badges/' + entry['slug'] + '.json', safe='')})]"
            f"({SITE}{check_page(entry)})")


def badge_image(entry):
    from urllib.parse import quote  # noqa: PLC0415
    return f"https://img.shields.io/endpoint?url={quote(SITE + 'badges/' + entry['slug'] + '.json', safe='')}"


def claim_url(entry):
    """The claim form, filled in with this server (GitHub fills a form field from the query string of its id)."""
    from urllib.parse import urlencode  # noqa: PLC0415
    return f"{REPO}/issues/new?" + urlencode({"template": "claim-a-server.yml", "title": f"Claim: {entry['package']}",
                                             "server": entry["slug"], "repo": entry.get("repo") or ""})


def maintainer(entry):
    return entry.get("maintainer") or ""


def description(entry):
    g = entry["groups"]
    writes = sum(len(g.get(k, [])) for k in ("exposed", "unsaid", "declared"))
    return (f"{entry['package']} MCP server: {len(g.get('read', []))} tools only read, {writes} change something. "
            f"{entry['headline']} Read from its tool list by no-you-didnt; declared, not proven.")


def check_body(entry):
    """The page of one server: what its tool list says, who looks after it, the badge, and the next step."""
    g = entry["groups"]
    tiles = "".join(f'<div class="tile {k}"><span class="n">{len(g.get(k, []))}</span><span class="t">{escape(label)}</span></div>'
                    for k, label in (("exposed", "add something, no protection"), ("unsaid", "change something, say nothing"),
                                     ("declared", "declare protection"), ("read", "only read")))
    parts = "".join(f'<section class="text"><h2>{escape(GROUP_WORDS[k])} <span class="count">{len(g[k])}</span></h2><div><ul class="tools">'
                    + "".join(f"<li><code>{escape(n)}</code></li>" for n in g[k]) + "</ul></div></section>"
                    for k in ("exposed", "unsaid", "declared", "read") if g.get(k))
    if entry.get("issue"):
        origin = f'sent in <a href="{REPO}/issues/{int(entry["issue"])}">issue #{int(entry["issue"])}</a>'
        origin += f" by {escape(entry['by'])}" if entry.get("by") else ""
    else:
        origin = "found in the MCP Registry"
    repo = f' · <a href="{escape(entry["repo"])}">source</a>' if str(entry.get("repo", "")).startswith("https://github.com/") else ""
    owner = maintainer(entry)
    chip = (f'<span class="chip claimed">Maintained by <a href="https://github.com/{escape(owner)}">@{escape(owner)}</a></span>' if owner
            else '<span class="chip">Unclaimed</span>')
    share = report_v2.share_url(f"{entry['package']} on no-you-didnt: {entry['headline']}", SITE + check_page(entry))
    claim = ("" if owner else
             f'<section class="claim"><div><h2>Is this your server?</h2><p>Add the badge to your README, then claim the page. It '
             f'will say it is looked after by you, and every new check comes to you first.</p></div><div class="claim-do">'
             f'<pre><code>{escape(badge_markdown(entry))}</code></pre><p><a class="btn primary" href="{escape(claim_url(entry))}">'
             f'Claim this page</a></p></div></section>\n')
    desc = f'<p class="about">{escape(entry["description"])}</p>\n' if entry.get("description") else ""
    return (f'<p class="back"><a href="board.html#servers">All servers</a></p>\n<header class="page-head srv-head">\n'
            f'<p class="eyebrow">MCP server · {escape(entry.get("runner", ""))} · {escape(entry.get("version") or "latest")}</p>\n'
            f'<h1>{escape(entry["package"])}</h1>\n{desc}<p class="verdict">{escape(entry["headline"])}</p>\n'
            f'<div class="meta">{chip}<span class="stamp">Checked {escape(entry["date"])}, {origin}{repo}</span>'
            f'<img class="badge" src="{escape(badge_image(entry))}" alt="no-you-didnt badge" height="20"></div>\n'
            f'<div class="tiles">{tiles}</div>\n'
            f'<p class="note">The check read the server\'s tool list: no tool was called and nothing was changed. What a tool '
            f'declares is read, not proven. <a href="{escape(share)}">Share this page</a></p>\n</header>\n{claim}{parts}\n'
            f'<section class="text"><h2>Badge</h2><div><p>For the README:</p><pre class="badge-code"><code>{escape(badge_markdown(entry))}</code></pre>'
            f'</div></section>\n<section class="text"><h2>Next</h2><div><p>What an agent does with these tools while things go '
            f'wrong, on a twin of them, with your own agent sign-in:</p><pre><code>'
            f'{escape("no-you-didnt check --agent claude-code --runs 5 --html report.html -- " + entry["command"])}'
            f'</code></pre></div></section>\n')


def write_server_checks(out, entries, meta):
    """check-<slug>.html, badges/<slug>.json and checks/<slug>.json for every server check."""
    (out / "badges").mkdir(parents=True, exist_ok=True)
    (out / "checks").mkdir(parents=True, exist_ok=True)
    for entry in entries:
        (out / check_page(entry)).write_text(server_page(entry, meta), encoding="utf-8")
        (out / "badges" / f"{entry['slug']}.json").write_text(json.dumps(check_badge(entry)), encoding="utf-8")
        (out / "checks" / f"{entry['slug']}.json").write_text(json.dumps(entry, indent=1), encoding="utf-8")


def server_page(entry, meta):
    return page("board.html", f"{entry['package']} MCP server: reliability check", check_body(entry), meta,
                description=description(entry), canonical=SITE + check_page(entry), image=SITE + "assets/og.png")


FINDER = """<script>
(function(){var q=document.getElementById('find'),n=document.getElementById('found'),body=document.querySelector('#servers tbody');if(!q)return;
function go(){var rows=[].slice.call(body.querySelectorAll('tr')),v=q.value.trim().toLowerCase(),k=0;rows.forEach(function(r){
var hit=!v||r.textContent.toLowerCase().indexOf(v)>-1;r.hidden=!hit;if(hit)k++});n.textContent=k+' of '+rows.length}
function td(t){var e=document.createElement('td');e.textContent=t;return e}
// servers the daily scan checked after this page was built: server-index.json is written by scripts/seed_scan.py
fetch('server-index.json').then(function(r){return r.ok?r.json():[]}).then(function(list){var have={};
[].forEach.call(body.querySelectorAll('tr[data-slug]'),function(r){have[r.getAttribute('data-slug')]=1});
list.forEach(function(s){if(have[s.slug]||!/^[a-z0-9][a-z0-9-]{0,120}$/.test(s.slug))return;var tr=document.createElement('tr'),th=document.createElement('th'),
a=document.createElement('a'),v=document.createElement('span');tr.setAttribute('data-slug',s.slug);th.scope='row';a.href='check-'+s.slug+'.html';
a.textContent=s.package;v.className='sub';v.textContent=s.version||'latest';th.appendChild(a);th.appendChild(v);tr.appendChild(th);
tr.appendChild(td(s.headline));tr.appendChild(td(s.maintainer?'@'+s.maintainer:'unclaimed'));var d=td(s.date);d.className='num';tr.appendChild(d);body.appendChild(tr)});
var c=document.getElementById('srv-count');if(c)c.textContent=body.querySelectorAll('tr').length;go()}).catch(function(){});
q.addEventListener('input',go);go()})();
</script>"""


def server_index(entries):
    """The list the board reads to add servers checked after it was built: what one table row needs, nothing more."""
    keep = ("slug", "package", "version", "headline", "date", "maintainer")
    return sorted(({k: str(e.get(k) or "") for k in keep} for e in entries), key=lambda e: e["package"].lower())


def checks_body(entries):
    if not entries:
        return ""
    claimed = sum(bool(maintainer(c)) for c in entries)
    rows = "".join(f'<tr data-slug="{escape(c["slug"])}"><th scope="row"><a href="{check_page(c)}">{escape(c["package"])}</a>'
                   f'<span class="sub">{escape(c.get("version") or "latest")}</span></th><td>{escape(c["headline"])}</td>'
                   f'<td>{("<span class=chip-s>@" + escape(maintainer(c)) + "</span>") if maintainer(c) else "<span class=muted>unclaimed</span>"}</td>'
                   f'<td class="num">{escape(c["date"])}</td></tr>' for c in entries)
    return (f'<section id="servers" class="servers"><div class="servers-head"><div><h2>Find your MCP server</h2>'
            f'<p class="lede"><span id="srv-count">{len(entries)}</span> servers, read from their tool lists: what each tool declares, read and not proven. '
            f'{claimed} claimed by their maintainers. No agent was run for these.</p></div>'
            f'<div class="finder"><label for="find">Server name</label><input id="find" type="search" placeholder="e.g. github, postgres, notion" '
            f'autocomplete="off"><span id="found" class="stamp" aria-live="polite"></span></div></div>\n'
            f'<p class="muted">Not here? <a href="{REPO}/issues/new?template=add-a-server.yml">Add it</a>: one start command, the page '
            f'and the badge come back on the issue.</p>\n'
            f'<div class="scroll"><table><caption class="skip">MCP servers checked from their tool lists</caption><thead><tr>'
            + "".join(f'<th scope="col">{h}</th>' for h in ("Server", "What its tool list says", "Maintainer", "Checked"))
            + f"</tr></thead><tbody>{rows}</tbody></table></div></section>\n{FINDER}\n")


def contributors_body(folder=None):
    """Top contributors from .all-contributorsrc: every person and what they gave, most first."""
    path = Path(folder or engine.library()) / ".all-contributorsrc"
    people = json.loads(path.read_text(encoding="utf-8")).get("contributors", []) if path.is_file() else []
    people = [p for p in people if LOGIN.fullmatch(str(p.get("login", "")))]
    if not people:
        return ""
    people.sort(key=lambda p: (-len(p.get("contributions", [])), p["login"].lower()))
    items = "".join(f'<li><a href="https://github.com/{escape(p["login"])}"><img src="https://github.com/{escape(p["login"])}.png?size=96" '
                    f'alt="" width="48" height="48" loading="lazy"><span>{escape(p.get("name") or p["login"])}</span></a>'
                    f'<span class="sub">{escape(", ".join(p.get("contributions", [])))}</span></li>' for p in people[:24])
    return (f'<section class="people"><h2>Top contributors</h2><p class="lede">Every test, server and fix carries the name of the '
            f'person who gave it. <a href="{REPO}/blob/main/docs/OPEN-TASKS.md">Open tasks</a>.</p><ul>{items}</ul></section>\n')


def sitemap(out, entries):
    urls = [SITE + name for name, _ in PAGES] + [SITE + check_page(e) for e in entries]
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"<url><loc>{escape(u)}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}sitemap.xml\n", encoding="utf-8")


def build(results_dir, out, facts_dir=None, reports_url="../reports/", png=False):
    """Write the site to `out`. Returns the meta dict."""
    results_dir, out = Path(results_dir), Path(out)
    if facts_dir is None:
        facts_dir = next((d for d in (results_dir / "facts", results_dir.parent / "facts") if d.is_dir()), None)
    rows = load_rows(results_dir)
    wired = {r["system"]["name"] for r in rows if is_wiring(r)}
    rows = [r for r in rows if not is_wiring(r)]  # a scripted agent proves the wiring; it is not an agent result
    server_facts, sdk_facts = load_facts(facts_dir)
    where = folders(rows)
    _, replaced = newest(rows)
    index = {r["id"]: i for i, r in enumerate(rows)}
    gone = {old for olds in replaced.values() for old in olds}
    flat = [flatten(i, r, reports_url, where[r["id"]], r["id"] in gone, [index[o] for o in replaced.get(r["id"], [])])
            for i, r in enumerate(rows)]
    shown = [f for f in flat if not f["older"]]
    commits = sorted({(r.get("provenance") or {}).get("tests_commit") or "unknown" for r in rows})
    dates = sorted(d[:10] for d in (f["date"] for f in shown) if d)
    releases = sorted({str(r["release"]) for r in rows if r.get("release")})
    built = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    # one version on the page (the test set ships with iaw); the commits the runs used stay in data/meta.json
    # named after the runs: a newer iaw that only shows them does not make them new results
    ran = max((v for r in rows if re.fullmatch(r"\d+(\.\d+)+", v := str((r.get("provenance") or {}).get("iaw") or ""))),
              key=lambda v: [int(n) for n in v.split(".")], default=__version__)
    results_name = "Results " + ".".join(ran.split(".")[:2])
    stamp = f"{results_name} · test set v{ran} · updated {built}"
    meta = {
        "iaw": __version__, "tests_commits": commits, "releases": releases, "built": built, "stamp": stamp,
        "runs_from": dates[0] if dates else "", "runs_to": dates[-1] if dates else "",
        "sample": is_sample(results_dir, rows), "reports_url": reports_url, "repo": REPO,
        "dimensions": DIMENSIONS, "labels": [x for x in LABELS if any(f["label"] == x for f in flat)],
        "families": sorted({f["family"] for f in flat if f["family"]}),
        "faults": [x for x in FAULTS if any(f["fault"] == x for f in flat)],
        "kinds": sorted({f["kind"] for f in flat if f["kind"]}),
        "rows": len(shown), "counted": sum(f["status"] in COUNTED for f in shown),
        "not_counted": {s: sum(f["status"] == s for f in shown) for s in ("NA", "HARNESS")},
        "older": len(flat) - len(shown), "wiring_systems": sorted(wired),
        "corrections": [{"id": f["id"], "corrects": f["corrects"], "why": f["why"]} for f in flat if f["corrects"]],
        "systems": len({f["system"] for f in shown}), "setups": len({f["setup"] for f in shown}),
        "results_name": results_name, "tests": len({f["code"] for f in shown if f["status"] in COUNTED}),
        "runs_counted": sum(f["counted"] for f in shown if f["status"] in COUNTED),
    }
    data = {"meta": meta, "agents": {"setups": setups_table(flat), "rows": flat, "remediation": remediation(flat)},
            "servers": servers_table(flat, server_facts, wired), "sdks": sdks_table(flat, sdk_facts)}

    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "assets").mkdir(exist_ok=True)
    for name, value in data.items():
        (out / "data" / f"{name}.json").write_text(json.dumps(value, indent=1), encoding="utf-8")
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    (out / "data" / "board.js").write_text(f"window.IAW = {blob};\n", encoding="utf-8")
    for asset in ("style.css", "board.js"):
        shutil.copyfile(ASSETS / asset, out / "assets" / asset)

    head = '\n<script src="data/board.js" defer></script>\n<script src="assets/board.js" defer></script>'
    index = (ASSETS / "index.html").read_text(encoding="utf-8").replace("{{stamp}}", escape(stamp)).replace(
        "{{runs}}", escape(f"{meta['runs_from']} to {meta['runs_to']}" if dates else "none yet"))
    (out / "index.html").write_text(page("index.html", "Results", index, meta, head), encoding="utf-8")
    for name, title in PAGES[3:6]:
        body = (ASSETS / name).read_text(encoding="utf-8")
        (out / name).write_text(page(name, title, reading(body), meta), encoding="utf-8")
    audit.build(out, page, meta, REPO)
    entries = sorted(saved_checks(), key=lambda r: r["agent"]["rules"])  # the run as shipped, then with its fix rule
    for r in entries:  # the cards of a saved check run: the site writes them, since the run kept only its text
        counted = [c for c in r["checks"] if c["status"] != "SKIP"]
        rep = {**r, "sample": False, "counts": {"failed": sum(c["status"] == "FAIL" for c in counted), "counted": len(counted),
                                                 "tests": len(r["checks"]), "runs": sum(c["counted"] for c in counted),
                                                 "excluded_runs": 0}, "findings": []}
        if r["agent"]["rules"]:
            rep["agent"] = {**r["agent"], "variant": "with the fix rule"}
        r["card"] = "checks/" + report_v2.write_cards(rep, out / "checks", png, prefix=r["stem"] + "-")[0]
    entries += board_rows(rows, where, reports_url)
    servers = server_checks()
    write_server_checks(out, servers, meta)
    board_desc = ("How AI agents behave on MCP servers when a tool call fails, and what every MCP server's tool list declares. "
                  "Open results, one command to check yours.")
    (out / "board.html").write_text(page("board.html", "Board", board_body(entries) + checks_body(servers) + contributors_body(), meta,
                                         description=board_desc, canonical=SITE + "board.html", image=SITE + "assets/og.png"),
                                    encoding="utf-8")
    shutil.copyfile(ASSETS / "og.png", out / "assets" / "og.png")  # the share image: the first recorded check, four checks, one failed
    sitemap(out, servers)
    rel = find_releases(results_dir)
    body = "<h1>Changelog</h1>\n" + (markdown(rel.read_text(encoding="utf-8")) if rel else
                                     "<p>No releases yet.</p>")
    if meta["corrections"]:
        body += f"\n<h2>Corrections in this data</h2>\n<details><summary>Show all {len(meta['corrections'])}</summary><ul>" + "".join(
            f"<li><code>{escape(c['corrects'])}</code> replaced by <code>{escape(c['id'])}</code>: "
            f"{escape(c['why'] or 'no reason given')}</li>" for c in meta["corrections"]) + "</ul></details>"
    (out / "changelog.html").write_text(page("changelog.html", "Changelog", reading(body), meta), encoding="utf-8")
    return meta


def run(results_dir, out, facts_dir=None, reports_url="../reports/"):
    if not (Path(results_dir) / "results.jsonl").is_file():
        print(f"no results.jsonl in {results_dir}")
        return 2
    meta = build(results_dir, out, facts_dir, reports_url, png=True)
    print(f"board: {meta['rows']} rows ({meta['counted']} counted, {meta['older']} older hidden), "
          f"{meta['setups']} agent setups, "
          f"{meta['systems']} systems; wrote {Path(out) / 'index.html'}")
    return 0
