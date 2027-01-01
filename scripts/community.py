"""The builders' Discord, kept in step with GitHub (.github/workflows/community.yml).

Tasks are issues labelled `level 1`, `level 2` or `level 3`. A person takes one by commenting /claim on the issue (GitHub) and
is assigned at once, one task at a time; /unclaim lets go. A plain "I'll take this" gets a reply saying to use /claim. Every step shows in Discord: a card in #activity, the task list pinned in
#open-tasks, a shout-out in #announcements on a merge, a leaderboard, a welcome for new members, a daily recap.

Only reads the event and calls the GitHub and Discord APIs: nothing from an issue or a pull request is ever run.
Stdlib only. DRY=1 prints what it would do and sends nothing.
"""
import functools, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import datetime, timedelta, timezone

REPO = os.environ.get("REPO", "Rsjii/no-you-didnt")
GH = os.environ.get("GH_TOKEN", "")
BOT = os.environ.get("DISCORD_BOT_TOKEN", "")
HOOK = os.environ.get("DISCORD_WEBHOOK", "")
DRY = os.environ.get("DRY") == "1"
DRY_GH = DRY or os.environ.get("DRY_GH") == "1"  # local test: Discord for real, GitHub untouched
TAG = os.environ.get("TAG", "")  # "[TEST] " on every Discord post during a test
OWNERS = {"Rsjii"}  # maintainers: their own merges are not shout-outs
LEVELS = ("level 1", "level 2", "level 3")
CLAIM = re.compile(r"(?im)^\s*/claim\b")
UNCLAIM = re.compile(r"(?im)^\s*/unclaim\b")
ASK = re.compile(r"(?i)\b(?:i'?ll take this|i will take this|can i (?:take|work on) this|assign (?:it |this )?to me)\b")
LIST_MARK = "**Tasks** ·"
BOARD_MARK = "**Leaderboard** ·"
COLORS = {"new": 0x2ECC71, "taken": 0xF1C40F, "pr": 0x3498DB, "merged": 0x9B59B6, "freed": 0x95A5A6, "story": 0xE67E22}
NOW = datetime.now(timezone.utc)
DISCORD_INVITE = "https://discord.gg/9hrDcNxjyZ"


def http(method, url, body=None, headers=None, tries=4):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"User-Agent": "no-you-didnt-community",
                                                                          "Content-Type": "application/json", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read()
            return json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        if e.code == 429 and tries > 1:  # rate limited: wait as long as Discord or GitHub asks, then try again
            time.sleep(min(float(e.headers.get("Retry-After") or 2), 30) + 0.5)
            return http(method, url, body, headers, tries - 1)
        raise


def gh(method, path, body=None):
    if DRY_GH and method != "GET":
        print(f"[dry] GitHub {method} {path} {json.dumps(body)[:200] if body else ''}")
        return None
    return http(method, f"https://api.github.com/repos/{REPO}{path}", body,
                {"Authorization": f"Bearer {GH}", "Accept": "application/vnd.github+json"} if GH else {})


def discord(method, path, body=None):
    if DRY and method != "GET":
        print(f"[dry] Discord {method} {path}\n{json.dumps(body, ensure_ascii=False)[:600]}")
        return {"id": "dry"}
    return http(method, f"https://discord.com/api/v10{path}", body, {"Authorization": f"Bot {BOT}"})


def card(kind, title, text, login=None, url=None):
    embed = {"title": TAG + title, "description": text, "color": COLORS[kind], "timestamp": NOW.isoformat()}
    if url:
        embed["url"] = url
    if login:
        embed["thumbnail"] = {"url": f"https://github.com/{login}.png?size=96"}
    body = {"embeds": [embed], "allowed_mentions": {"parse": []}}
    if DRY:
        print(f"[dry] #activity card: {title} | {text}")
        return
    if HOOK:
        http("POST", HOOK, body)
    elif BOT:  # no webhook (a local run): the bot posts the same card
        cid = channel(guild(), "activity")
        if cid:
            discord("POST", f"/channels/{cid}/messages", body)


# ---------- Discord helpers

@functools.cache
def guild():
    return discord("GET", "/users/@me/guilds")[0]["id"]


@functools.cache
def channels(gid):
    return {c["name"]: c["id"] for c in discord("GET", f"/guilds/{gid}/channels")}


def channel(gid, name):
    return channels(gid).get(name)


@functools.cache
def me():
    return discord("GET", "/users/@me")["id"]


def post(cid, text):
    return discord("POST", f"/channels/{cid}/messages", {"content": (TAG + text)[:2000], "allowed_mentions": {"parse": []}})


def upsert_pinned(cid, mark, text):
    """Edit the bot's own pinned message that starts with `mark`, or post and pin a new one."""
    bot_id = me()
    pins = discord("GET", f"/channels/{cid}/pins") or []
    mine = next((m for m in pins if m["author"]["id"] == bot_id and m["content"].startswith(mark)), None)
    if mine:
        discord("PATCH", f"/channels/{cid}/messages/{mine['id']}", {"content": text[:2000]})
    else:
        msg = post(cid, text)
        discord("PUT", f"/channels/{cid}/pins/{msg['id']}")


# ---------- GitHub state

def tasks():
    """Every task issue, open and closed, newest numbers last."""
    out, page = [], 1
    while True:
        batch = gh("GET", f"/issues?state=all&per_page=100&page={page}")
        if not batch:
            break
        out += [i for i in batch if "pull_request" not in i and any(l["name"] in LEVELS for l in i["labels"])]
        page += 1
    return sorted(out, key=lambda i: i["number"])


def level(issue):
    return next((l["name"].title() for l in issue["labels"] if l["name"] in LEVELS), "")


def short(issue):
    return re.sub(r"^Incident:\s*", "", issue["title"])[:80]


def merged_prs():
    out, page = [], 1
    while True:
        batch = gh("GET", f"/pulls?state=closed&per_page=100&page={page}")
        if not batch:
            break
        out += [p for p in batch if p.get("merged_at")]
        page += 1
    return out


def task_list_text(items):
    open_, taken, done = [], [], []
    for i in items:
        line = f"#{i['number']} {short(i)} ({level(i)}) <{i['html_url']}>"
        if i["state"] == "closed":
            done.append(f"✅ {line}" + (f" · @{i['assignee']['login']}" if i.get("assignee") else ""))
        elif i.get("assignee"):
            taken.append(f"🟡 {line} · @{i['assignee']['login']}")
        else:
            open_.append(f"🟢 {line}")
    head = (f"{LIST_MARK} {len(open_)} open · {len(taken)} taken · {len(done)} done\n"
            "Contributor tasks for no-you-didnt, open source reliability testing for AI agents and MCP servers.\n"
            "Take one: open the link and comment **/claim**. It is yours at once. One task at a time. **/unclaim** to let go. Stuck? #help\n")
    more = "https://github.com/Rsjii/no-you-didnt/issues?q=is%3Aopen+no%3Aassignee"

    def build(n_open, n_done):
        parts = [head]
        if taken:
            parts.append("\n**Taken**\n" + "\n".join(taken))
        shown = open_[:n_open]
        parts.append("\n**Open**\n" + ("\n".join(shown) or "All taken. New ones come soon.")
                     + (f"\n…and {len(open_) - len(shown)} more: <{more}>" if len(shown) < len(open_) else ""))
        if done and n_done:
            parts.append("\n**Done**\n" + "\n".join(done[-n_done:]))
        return "\n".join(parts)

    n_open, n_done = len(open_), min(len(done), 5)
    text = build(n_open, n_done)
    while len(text) > 1990 and (n_done or n_open):  # Discord allows 2000 characters: drop done lines, then open ones
        if n_done:
            n_done -= 1
        else:
            n_open -= 1
        text = build(n_open, n_done)
    return text[:1990]


def board_text(prs):
    counts = {}
    for p in prs:
        login = p["user"]["login"]
        if login not in OWNERS and not login.endswith("[bot]"):
            counts[login] = counts.get(login, 0) + 1
    rows = sorted(counts.items(), key=lambda kv: -kv[1])[:15]
    lines = [f"{n}. **{login}** · {c} merged" for n, (login, c) in enumerate(rows, 1)]
    return f"{BOARD_MARK} builders by merged contributions\n" + ("\n".join(lines) or "No merged contributions yet. Be the first: #open-tasks")


def refresh(gid=None):
    gid = gid or guild()
    items = tasks()
    cid = channel(gid, "open-tasks")
    if cid:
        upsert_pinned(cid, LIST_MARK, task_list_text(items))
    bid = channel(gid, "leaderboard")
    if bid:
        upsert_pinned(bid, BOARD_MARK, board_text(merged_prs()))
    return items


def counts(items):
    taken = sum(1 for i in items if i["state"] == "open" and i.get("assignee"))
    return taken, sum(1 for i in items if i["state"] == "open")


# ---------- events

def on_comment(ev):
    issue, comment = ev["issue"], ev["comment"]
    login = comment["user"]["login"]
    if "pull_request" in issue or issue["state"] != "open" or not any(l["name"] in LEVELS for l in issue["labels"]):
        return
    body = comment["body"] or ""
    if login.endswith("[bot]"):
        return
    n = issue["number"]
    if UNCLAIM.search(body):
        if issue.get("assignee") and issue["assignee"]["login"] == login:
            gh("DELETE", f"/issues/{n}/assignees", {"assignees": [login]})
            gh("POST", f"/issues/{n}/comments", {"body": f"@{login} done, it's open again. Thanks for letting us know."})
            card("freed", f"⚪ Open again: #{n}", f"**{login}** let go of *{short(issue)}*", login, issue["html_url"])
            issue["assignee"] = None
            refresh()
        return
    if not CLAIM.search(body):
        if ASK.search(body) and not issue.get("assignee"):
            gh("POST", f"/issues/{n}/comments", {"body": f"@{login} to take it, comment `/claim` (on its own line). "
                                                         "It's assigned to you at once."})
        return
    if issue.get("assignee"):
        if issue["assignee"]["login"] != login:
            gh("POST", f"/issues/{n}/comments", {"body": f"@{login} thanks! This one is already taken by "
                                                         f"@{issue['assignee']['login']}. Pick another open task: "
                                                         "https://github.com/Rsjii/no-you-didnt/issues?q=is%3Aopen+label%3A%22level+1%22+no%3Aassignee"})
        return
    items = tasks()
    busy = [i for i in items if i["state"] == "open" and i.get("assignee") and i["assignee"]["login"] == login]
    if busy:
        gh("POST", f"/issues/{n}/comments", {"body": f"@{login} you already have #{busy[0]['number']}. Finish that one "
                                                     "first (one task at a time), then come back for this."})
        return
    gh("POST", f"/issues/{n}/assignees", {"assignees": [login]})
    gh("POST", f"/issues/{n}/comments", {"body": f"@{login} it's yours. Steps are in the issue above. Questions: "
                                                 f"#help on Discord {DISCORD_INVITE}. If it waits 5 days without a pull "
                                                 "request, it opens up for someone else."})
    issue["assignee"] = {"login": login}
    for i in items:
        if i["number"] == n:
            i["assignee"] = {"login": login}
    taken, open_ = counts(items)
    card("taken", f"🟡 Task taken: #{n}", f"**{login}** took *{short(issue)}* ({level(issue)})\n{taken} of {open_} open tasks taken",
         login, issue["html_url"])
    refresh()


def linked_issue(pr):
    m = re.search(r"(?i)(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)?\s*#(\d+)", f"{pr['title']} {pr.get('body') or ''}")
    return int(m.group(1)) if m else None


def on_pr(ev):
    pr, action = ev["pull_request"], ev["action"]
    login = pr["user"]["login"]
    if login.endswith("[bot]"):
        return
    n = linked_issue(pr)
    ref = f" for #{n}" if n else ""
    if action == "opened":
        card("pr", f"🔵 Pull request{ref}", f"**{login}** opened *{pr['title'][:90]}*", login, pr["html_url"])
    elif action == "closed" and pr.get("merged_at"):
        first = sum(1 for p in merged_prs() if p["user"]["login"] == login) <= 1
        card("merged", f"🟣 Merged{ref} ✅", f"**{login}**: *{pr['title'][:90]}*" + ("\n🏅 First contribution!" if first else ""),
             login, pr["html_url"])
        if login not in OWNERS:
            gid = guild()
            aid = channel(gid, "announcements")
            if aid:
                post(aid, f"🎉 Merged: **{login}** — {pr['title'][:120]}\n{pr['html_url']}\n"
                          + ("Their first contribution to no-you-didnt. Welcome aboard! " if first else "")
                          + "Want one too? #open-tasks")
        refresh()


def on_push(ev):
    """A merge lands on main as a push: find its pull request and celebrate it."""
    for pr in gh("GET", f"/commits/{ev.get('after', '')}/pulls") or []:
        if pr.get("merged_at"):
            on_pr({"action": "closed", "pull_request": pr})


def new_prs():
    """Pull requests opened in the last hour: pull_request_target is blocked for public repositories (Dec 2026)."""
    for pr in gh("GET", "/pulls?state=open&sort=created&direction=desc&per_page=30") or []:
        if datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00")) > NOW - timedelta(minutes=65):
            on_pr({"action": "opened", "pull_request": pr})


def on_issue(ev):
    if ev["action"] in ("closed", "reopened", "unassigned", "labeled", "opened") and any(
            l["name"] in LEVELS for l in ev["issue"]["labels"]):
        if ev["action"] == "opened":
            i = ev["issue"]
            card("new", f"🆕 New task #{i['number']}", f"*{short(i)}* ({level(i)})", None, i["html_url"])
        refresh()


def assigned_at(n, login):
    events = gh("GET", f"/issues/{n}/events?per_page=100") or []
    times = [e["created_at"] for e in events if e["event"] == "assigned" and e.get("assignee", {}).get("login") == login]
    return datetime.fromisoformat(times[-1].replace("Z", "+00:00")) if times else None


def has_pr(login, n):
    q = urllib.parse.quote(f"repo:{REPO} is:pr author:{login} #{n}")
    try:
        r = http("GET", f"https://api.github.com/search/issues?q={q}", None,
                 {"Authorization": f"Bearer {GH}"} if GH else {})
        return r.get("total_count", 0) > 0
    except urllib.error.HTTPError:
        return True  # when unsure, never take a task away


def on_hourly():
    gid = guild()
    new_prs()
    items = refresh(gid)
    # welcome people who joined in the last hour
    gen = channel(gid, "general")
    members = discord("GET", f"/guilds/{gid}/members?limit=1000") or []
    fresh = [m for m in members if not m["user"].get("bot")
             and datetime.fromisoformat(m["joined_at"]) > NOW - timedelta(minutes=65)]
    _, open_ = counts(items)
    free = sum(1 for i in items if i["state"] == "open" and not i.get("assignee"))
    for m in fresh:
        name = m["user"].get("global_name") or m["user"]["username"]
        card("new", "🟢 New builder", f"**{name}** joined", None, None)
        if gen:
            post(gen, f"Welcome <@{m['user']['id']}>! 👋 This is the community around no-you-didnt, open source reliability "
                      f"testing for AI agents and MCP servers. What do you build? {free} tasks are open in #open-tasks: "
                      "open one and comment /claim, it's yours at once. How it works: #start-here")
    # reminders and freeing stale tasks, once a day at the recap hour
    if NOW.hour == 15:
        for i in items:
            if i["state"] != "open" or not i.get("assignee"):
                continue
            login, n = i["assignee"]["login"], i["number"]
            since = assigned_at(n, login)
            if not since or has_pr(login, n):
                continue
            age = (NOW - since).days
            if age >= 5:
                gh("DELETE", f"/issues/{n}/assignees", {"assignees": [login]})
                gh("POST", f"/issues/{n}/comments", {"body": f"@{login} no pull request after 5 days, so this task is open "
                                                             "again. You are welcome to take it back or pick another."})
                card("freed", f"⚪ Open again: #{n}", f"*{short(i)}* is free to take", None, i["html_url"])
            elif age >= 3:
                gh("POST", f"/issues/{n}/comments", {"body": f"@{login} how is it going? Ask in #help on Discord if you are "
                                                             "stuck. The task opens up for others after 5 days without a PR."})
        recap(gid, items)


def recap(gid, items):
    day = NOW - timedelta(days=1)
    prs = merged_prs()
    merged_today = [p for p in prs if datetime.fromisoformat(p["merged_at"].replace("Z", "+00:00")) > day]
    taken = [i for i in items if i["state"] == "open" and i.get("assignee")]
    free = [i for i in items if i["state"] == "open" and not i.get("assignee")]
    members = discord("GET", f"/guilds/{gid}/members?limit=1000") or []
    joined = [m for m in members if not m["user"].get("bot") and datetime.fromisoformat(m["joined_at"]) > day]
    # the public recap only when something happened, and with names, not counts: an empty day says nothing to anyone
    took = [(i["assignee"]["login"], i["number"]) for i in taken
            if (assigned_at(i["number"], i["assignee"]["login"]) or NOW - timedelta(days=2)) > day]
    gen = channel(gid, "general")
    if gen and (took or merged_today):
        parts = [f"**{login}** took #{n}" for login, n in took]
        parts += [f"**{p['user']['login']}**'s work was merged ✅" for p in merged_today if p["user"]["login"] not in OWNERS]
        if parts:
            post(gen, "**Today in no-you-didnt:** " + " · ".join(parts) + f"\n{len(free)} tasks open → #open-tasks")
    mod = channel(gid, "moderator-only")
    if mod:
        waiting = [p for p in gh("GET", "/pulls?state=open&per_page=50") or []]
        post(mod, f"Report · joined {len(joined)} · in progress {len(taken)} · merged {len(merged_today)} · open {len(free)}\n"
                  + ("PRs waiting for review: " + ", ".join(f"#{p['number']} ({p['user']['login']})" for p in waiting)
                     if waiting else "No PR waiting."))


def main():
    name = os.environ.get("EVENT", "")
    path = os.environ.get("GITHUB_EVENT_PATH")
    ev = json.load(open(path, encoding="utf-8")) if path and os.path.exists(path) else {}
    if name == "issue_comment":
        on_comment(ev)
    elif name == "push":
        on_push(ev)
    elif name == "issues":
        on_issue(ev)
    elif name in ("schedule", "workflow_dispatch", "refresh"):
        on_hourly()
    else:
        sys.exit(f"unknown event {name!r}")


if __name__ == "__main__":
    main()
