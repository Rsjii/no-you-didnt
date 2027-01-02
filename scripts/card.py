"""A contributor's card: one picture and one caption, made when their pull request is merged.

    python scripts/card.py LOGIN --merged 3 --rank 2 --of 9 --out card.svg      write the card, print the comment

Not wired to a workflow since pull_request_target is blocked for public repositories (2 Dec 2026). Standard library only.
"""
import argparse
from html import escape
from pathlib import Path

REPO = "https://github.com/Rsjii/no-you-didnt"
# drawn by docs/media/src/cat.js
CAT = '''<g transform="translate(800 188) scale(1.32)"><g><path d="M42 150L-8 144M218 150L268 144" stroke="#111" stroke-width="4" stroke-linecap="round"/><path d="M42 166L-8 174M218 166L268 174" stroke="#111" stroke-width="4" stroke-linecap="round"/> <path d="M22 215C8 150 14 82 28 22Q34 4 50 16L98 56Q130 48 162 56L210 16Q226 4 232 22C246 82 252 150 238 215Z" fill="#111"/> <path d="M42 44L48 34L76 62Q58 68 47 82Z" fill="#e58a8a"/><path d="M218 44L212 34L184 62Q202 68 213 82Z" fill="#e58a8a"/> <clipPath id="e82"><ellipse cx="82" cy="116" rx="35" ry="32"/></clipPath><g clip-path="url(#e82)"><rect x="42" y="80" width="80" height="80" fill="#fff6cf"/> <ellipse cx="69.25" cy="119" rx="13" ry="19" fill="#111"/><circle cx="74.25" cy="112" r="4.5" fill="#fff"/> <rect x="32" y="51" width="100" height="64" fill="#111" transform="rotate(9 82 116)"/></g><ellipse cx="82" cy="116" rx="36" ry="33" fill="none" stroke="#111" stroke-width="4"/><clipPath id="e178"><ellipse cx="178" cy="116" rx="35" ry="32"/></clipPath><g clip-path="url(#e178)"><rect x="138" y="80" width="80" height="80" fill="#fff6cf"/> <ellipse cx="165.25" cy="119" rx="13" ry="19" fill="#111"/><circle cx="170.25" cy="112" r="4.5" fill="#fff"/> <rect x="128" y="51" width="100" height="64" fill="#111" transform="rotate(-9 178 116)"/></g><ellipse cx="178" cy="116" rx="36" ry="33" fill="none" stroke="#111" stroke-width="4"/><path d="M121 154h18l-9 11z" fill="#e58a8a"/><path d="M130 165v7M130 172q-9 9 -17 1M130 172q9 9 17 1" stroke="#777" stroke-width="3" fill="none" stroke-linecap="round"/></g></g>'''


def card(login, merged, rank, of):
    size = min(84, int(700 / max(len(login), 1) / 0.56))  # a long name must stay on the card
    work = f"{merged} merged pull request{'s' * (merged != 1)}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675" font-family="Inter, 'Segoe UI', 'DejaVu Sans', sans-serif">
<rect width="1200" height="675" fill="#ffc62e"/>{CAT}<rect y="470" width="1200" height="205" fill="#ffffff"/>
<text x="88" y="130" font-size="30" fill="#5c4300">no-you-didnt</text>
<text x="88" y="300" font-size="{size}" font-weight="700" fill="#18181b">{escape(login)}</text>
<text x="88" y="372" font-size="38" fill="#18181b">{work}</text>
<text x="88" y="424" font-size="30" fill="#5c4300">contributor {rank} of {of}</text>
<text x="88" y="585" font-size="34" font-weight="600" fill="#15803d">✓ checked, then done</text>
<text x="1112" y="585" font-size="26" fill="#71717a" text-anchor="end">{REPO.removeprefix("https://")}</text>
</svg>
'''


def comment(login, merged, rank, of, image=""):
    work = f"{merged} merged pull request{'s' * (merged != 1)}"
    badge = f"[![no-you-didnt contributor](https://img.shields.io/badge/no--you--didnt-contributor-15803d)]({REPO}/commits?author={login})"
    lines = [f"Merged. Thank you, @{login}: {work}, contributor {rank} of {of}.", ""]
    if image:
        lines += [f"![{login}'s card]({image})", ""]
    lines += ["A caption, if you want to share it:", "", "```text",
              f"I contributed to no-you-didnt, open source reliability testing for AI agents and MCP servers: {work}.",
              "", REPO, "```", "", "A badge for your profile README:", "", "```md", badge, "```", "",
              f"Want another one? [Small tasks]({REPO}/labels/good%20first%20issue)"]
    return "\n".join(lines)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("login")
    for name in ("--merged", "--rank", "--of"):
        p.add_argument(name, type=int, required=True)
    p.add_argument("--image", default="", help="address of the picture, for the comment")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    Path(a.out).write_text(card(a.login, a.merged, a.rank, a.of), encoding="utf-8")
    print(comment(a.login, a.merged, a.rank, a.of, a.image))
