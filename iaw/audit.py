"""The retry-safety pages of the results site, from results/mcp-retry-safety/. Facts read from source, never runs."""
import csv
import datetime
import json
import re
import shutil
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDER = ROOT / "results" / "mcp-retry-safety"
ASSETS = Path(__file__).parent / "board_assets"
TWICE = {"two": "Done twice", "depends": "Depends on input", "unknown": "Unknown", "error": "Refused", "one": "Stays one"}
HINTS = {"ok": "correct", "wrong": "contradicts the code", "conservative": "safer than needed", "not_set": "not set"}
RAN = {"redis": "xadd", "mongodb": "insert-many"}  # the tool of each live run, results/redis-duplicate-writes
CARDS = 6  # tools shown under "Watch these" before the rest folds away
HEAD = '\n<link rel="stylesheet" href="assets/retry.css">\n<script src="assets/retry.js" defer></script>'


def load(folder=FOLDER):
    with (folder / "tools.csv").open(encoding="utf-8", newline="") as f:
        return json.loads((folder / "servers.json").read_text(encoding="utf-8")), list(csv.DictReader(f))


def rich(text):
    """Escaped text, with `code` in backticks shown as code."""
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", escape(text))


def tool_name(t):
    return escape(t["tool"]).replace("_", "_<wbr>")  # a long name breaks between its words


def day(iso):
    d = datetime.date.fromisoformat(iso)
    return f"{d.day} {d:%B %Y}"


def logo(s):
    """One file per product: aws-eks uses aws.webp."""
    return f'<img class="logo" src="assets/products/{s["name"].split("-")[0]}.webp" alt="" width="128" height="128">'


def kind(s):
    return '<span class="kind ran">Tested live</span>' if s["ran"] else '<span class="kind">Read in source</span>'


def bar(s):
    """One tick per tool. The same counts stand beside it as text, so it is hidden from screen readers."""
    parts = "".join(f'<i class="k-{k}" style="--n:{s["twice"][k]}"></i>' for k in TWICE if s["twice"].get(k))
    return f'<div class="bar{" dense" if s["tools"] > 100 else ""}" aria-hidden="true">{parts}</div>'


def legend(s):
    return '<ul class="legend-counts">' + "".join(
        f'<li class="k-{k}"><strong>{s["twice"][k]}</strong> {label}</li>' for k, label in TWICE.items() if s["twice"].get(k)) + "</ul>"


def verdict(s):
    n, two, depends = s["tools"], s["twice"].get("two", 0), s["twice"].get("depends", 0)
    tools = "tool" if n == 1 else "tools"
    if not n:
        return "Every tool only reads, so a retry is safe"
    if depends and not two:
        return f'<strong class="k-depends">{depends}</strong> of {n} {tools}: a retry depends on the input'
    return f'<strong class="k-{"two" if two else "one"}">{two}</strong> of {n} {tools} repeat{"s" if two == 1 else ""} the action on a retry'


def scene(s, tools):
    """The situation as a picture, with the tool that was run live, else the first one a retry can repeat. Hidden from screen readers:
    the verdict, the counts and the tool's own row say the same."""
    t = next((t for t in tools if t["tool"] == RAN.get(s["name"])), tools[0] if tools else None)
    name = f'<code>{tool_name(t)}</code>' if t else "Every tool only reads"
    end = (f'k-{t["sent_twice"]}', TWICE[t["sent_twice"]]) if t else ("k-one", "Safe")
    steps = "".join(f'<span class="step {tone}"><span>{label}</span><b>{value}</b></span>' for label, value, tone in (
        ("First call", "Succeeded", "k-one"), ("Its reply", "Lost", "k-unknown"), ("Same call again", end[1], end[0])))
    return f'<div class="scene" aria-hidden="true"><div class="plate back-plate"></div><div class="plate">{logo(s)}<p>{name}</p>{steps}</div></div>'


def fact(question, value, detail):
    """The first words of the value large, the rest of it under them, the long text on click. No word is added."""
    first, sep, rest = re.match(r"([^,;]+)([,;] )?(.*)", value, re.S).groups()
    rest = f'<span class="rest">{rich(rest)}</span>' if sep else ""
    more = f"<details><summary>In detail</summary><p>{rich(detail)}</p></details>" if detail.rstrip(".") != value else ""
    return f'<div class="fact"><h3>{question}</h3><p class="value">{rich(first[0].upper() + first[1:])}{rest}</p>{more}</div>'


def check_first(t):
    return f'<code>{escape(t["check_with"])}</code>' if t["check_with"] else "none found"


def card(t):
    return (f'<li class="watch-card k-{t["sent_twice"]}"><h3><a href="{escape(t["proof"])}">{tool_name(t)}</a></h3>'
            f'<p>{rich(t["why"])}</p><p class="first">Check first with: {check_first(t)}</p></li>')


def watch(tools):
    """The tools that are done twice; on a server with none, the ones where the input decides."""
    pick = [t for t in tools if t["sent_twice"] == "two"] or [t for t in tools if t["sent_twice"] == "depends"]
    if not pick:
        return ""
    lede = ("The change is made a second time." if pick[0]["sent_twice"] == "two" else
            "No tool is always done twice. Here the input decides.")
    grid = lambda items: f'<ul class="watch-cards n{min(len(items), 3)}">' + "".join(map(card, items)) + "</ul>"
    shown, rest = (pick[:CARDS], pick[CARDS:]) if len(pick) > CARDS + 2 else (pick, [])
    more = f'<details class="more"><summary>Show {len(rest)} more</summary>{grid(rest)}</details>' if rest else ""
    return (f'<section class="part" aria-labelledby="watch"><div class="part-head"><h2 id="watch">Watch these</h2><p>{lede}</p></div>'
            f"{grid(shown)}{more}</section>")


def tool_row(t):
    k = t["sent_twice"]
    return (f'<li class="tool k-{k}"><details><summary><code>{tool_name(t)}</code><span class="result">{TWICE[k]}</span></summary>'
            f'<div class="inside"><p>{rich(t["why"])}</p><dl><div><dt>Safety hint</dt><dd>{HINTS[t["hints_match"]]}</dd></div>'
            f'<div><dt>Check first with</dt><dd>{check_first(t)}</dd></div>'
            f'<div><dt>Proof</dt><dd><a href="{escape(t["proof"])}">See the code</a></dd></div></dl></div></details></li>')


def all_tools(s, tools):
    """The filter is radio buttons and CSS, so it works without JavaScript; retry.js adds the search and the short list."""
    if not tools:
        return ""
    chips = "".join(f'<input type="radio" name="result" id="r-{k}" value="{k}"{" checked" if k == "all" else ""}>'
                    f'<label for="r-{k}" class="k-{k}">{label} <span>{n}</span></label>'
                    for k, label, n in [("all", "All", len(tools)), *((k, v, s["twice"].get(k)) for k, v in TWICE.items())] if n)
    controls = f"""<div class="controls"><label class="search" hidden><span class="skip">Search tools by name or reason</span>
<input type="search" id="tool-search" placeholder="Search tools" autocomplete="off"></label>
<fieldset><legend class="skip">Filter by result</legend>{chips}</fieldset></div>
<p class="shown" id="tool-count" role="status"></p>""" if len(tools) > 1 else ""
    return f"""<section class="part all-tools" aria-labelledby="tools"><div class="part-head"><h2 id="tools">All tools</h2>
<p>Every tool that changes something. The first call succeeded, its reply was lost, and the same call is sent again.</p></div>
{controls}<ul class="tools" id="tool-list">{"".join(map(tool_row, tools))}</ul>
<button class="btn" type="button" id="tool-more" hidden></button></section>"""


def closing(repo):
    return f"""<section class="part closing"><div><h2>Want us to check your agent?</h2>
<p>Tell us what it does and which systems it writes to.</p></div>
<p class="actions"><a class="btn primary" href="https://selflyx.com/contact/">Start a conversation</a>
<a class="btn" href="https://selflyx.com/labs/">Selflyx Labs</a></p>
<p class="wrong">Something wrong here? <a href="{repo}/issues/new/choose">Tell us</a>, and we will correct it in public.</p></section>"""


def index(servers, tools, repo):
    rows = []
    for s in sorted(servers, key=lambda s: -s["tools"]):
        result = bar(s) + legend(s) if s["tools"] else '<p class="reads">Every tool only reads</p>'
        rows.append(f'<tr role="row"><th role="rowheader" scope="row">{logo(s)}<span><a href="server-{s["name"]}.html">{escape(s["title"])}</a>'
                    f'{kind(s)}</span></th><td role="cell" class="num" data-label="Tools">{s["tools"]}</td><td role="cell" class="split">{result}</td>'
                    f'<td role="cell" data-label="Resends by itself">{rich(s["resends"]["value"])}</td>'
                    f'<td role="cell" class="num" data-label="Wrong hints">{s["wrong_hints"]}</td></tr>')
    products = {s["name"].split("-")[0]: s for s in servers}  # one logo per product, not per server
    wall = "".join(map(logo, products.values()))
    total, keyed = len(tools), sum(s["accepts_key"] for s in servers)
    unsure = sum(s["says_unknown"] for s in servers)
    twice = sum(s["twice"].get("two", 0) for s in servers)
    head = "".join(f'<th role="columnheader" scope="col">{h}</th>' for h in
                   ("Server", "Tools", "On a second call", "Resends by itself", "Wrong hints"))
    stats = "".join(f'<div class="stat {tone}"><p class="figure"><strong>{n}</strong> of {total}</p><p>{text}</p></div>' for n, tone, text in (
        (twice, "bad", "tools make the change a second time."),
        (unsure, "", "tools tell the agent that the outcome is not known."),
        (keyed, "", "tools lets the agent mark a second request as a retry.")))
    return f"""<header class="server-hero index-hero"><div><h1 class="verdict">Can an agent retry safely?</h1>
<p class="situation">The change went through, the reply was lost, and the agent asks again. What do official MCP servers do?</p>
<p class="meta"><span>15 products</span><span>{total} tools that change something</span><span>Code read on 24 and 25 December 2026</span></p></div>
<div class="wall" aria-hidden="true">{wall}</div></header>
<section class="stats" aria-label="What we found">{stats}</section>
<section class="part" aria-labelledby="servers"><div class="part-head"><h2 id="servers">Servers</h2>
<p><strong>Read from source, not from runs.</strong> Only Redis and MongoDB were also run. This is an audit, not a ranking: a server
with more tools has more of everything. <a href="{repo}/tree/main/results/mcp-retry-safety">Data and method</a>.</p></div>
<table class="servers" role="table"><thead role="rowgroup"><tr role="row">{head}</tr></thead><tbody role="rowgroup">{"".join(rows)}</tbody></table></section>
{closing(repo)}"""


def server(s, tools, repo):
    mine = sorted((t for t in tools if t["server"] == s["name"]), key=lambda t: list(TWICE).index(t["sent_twice"]))
    ran = (f' We also ran it: <a href="{repo}/tree/main/results/redis-duplicate-writes">see the result</a>.'
           if s["ran"] else " We did not run it.")
    changes = "tool that changes" if s["tools"] == 1 else "tools that change"
    split = f'{bar(s)}{legend(s)}' if s["tools"] else ""
    key = ("No write tools" if not s["tools"] else "The agent can pass one" if s["accepts_key"] else "No tool accepts one")
    listed = lambda items: "".join(f"<li>{rich(x)}</li>" for x in items)
    known = "".join(f'<li><a href="{escape(k["url"])}">{rich(k["title"])}</a> <span class="state">{escape(k["state"])}</span></li>' for k in s["known"])
    notes = (f'<section aria-labelledby="known"><h2 id="known">Reported by others</h2><ul class="lines">{known}</ul></section>' if known else "") + (
        f'<section aria-labelledby="doubts"><h2 id="doubts">What we are not certain of</h2><ul class="lines">{listed(s["doubts"])}</ul></section>'
        if s["doubts"] else "")
    return f"""<p class="back"><a href="servers.html">All servers</a></p>
<header class="server-hero"><div class="who">{logo(s)}<div><h1>{escape(s["title"])} MCP server</h1>
<p class="meta">{kind(s)}<span>Code of {day(s["code_date"])}</span><a href="https://github.com/{escape(s["repo"])}/tree/{escape(s["commit"])}">{escape(s["repo"])}@{escape(s["commit"][:10])}</a></p></div></div>
<div class="lead"><p class="verdict">{verdict(s)}</p>{scene(s, mine)}</div>
{split}
<p class="situation">{s["tools"] or "No"} {changes} something. Read from the server's source.{ran}</p></header>
<section class="facts" aria-label="The server itself">
{fact("Does it resend by itself?", s["resends"]["value"], s["resends"]["detail"])}
{fact("Time limit", s["timeout"]["value"], s["timeout"]["detail"])}
{fact("Retry key", key, s["key"])}</section>
{watch(mine)}
<section class="fix" aria-labelledby="fix"><h2 id="fix">The fix</h2><ul>{listed(s["fix"])}</ul></section>
{all_tools(s, mine)}
<div class="part notes">{notes}</div>
{closing(repo)}"""


def build(out, page, meta, repo, folder=FOLDER):
    """Write servers.html and one page per server. `page` is board.page. Returns the number of pages."""
    servers, tools = load(folder)
    meta = {**meta, "sample": False}  # these facts are never the sample rows
    foot = "Read from the source of each server, with a link to every line."
    assets = Path(out) / "assets"
    for name in ("retry.css", "retry.js"):
        shutil.copyfile(ASSETS / name, assets / name)
    shutil.copytree(ASSETS / "products", assets / "products", dirs_exist_ok=True)
    here = ('<a href="servers.html">Retry safety', '<a href="servers.html" aria-current=true>Retry safety')  # the section of a server page
    write = lambda name, title, body: (Path(out) / name).write_text(
        page(name, title, body, meta, HEAD, foot).replace(*here), encoding="utf-8")
    write("servers.html", "Can an agent retry safely?", index(servers, tools, repo))
    for s in servers:
        write(f"server-{s['name']}.html", f"{s['title']} MCP server: is a retry safe?", server(s, tools, repo))
    return len(servers) + 1
