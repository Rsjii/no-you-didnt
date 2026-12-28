"""A contributor's card: one picture and one caption, made when their pull request is merged.

    python scripts/card.py LOGIN --merged 3 --rank 2 --of 9 --out card.svg      write the card, print the comment

.github/workflows/card.yml calls it. Standard library only.
"""
import argparse
from html import escape
from pathlib import Path

REPO = "https://github.com/Rsjii/is-ai-working"


def card(login, merged, rank, of):
    size = min(84, int(1000 / max(len(login), 1) / 0.56))  # a long name must stay on the card
    work = f"{merged} merged pull request{'s' * (merged != 1)}"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="675" viewBox="0 0 1200 675" font-family="Inter, 'Segoe UI', 'DejaVu Sans', sans-serif">
<rect width="1200" height="675" fill="#ffffff"/><rect x="24" y="24" width="1152" height="627" rx="28" fill="none" stroke="#e4e4e7" stroke-width="2"/>
<text x="88" y="130" font-size="30" fill="#71717a">Is AI Working?</text>
<text x="88" y="300" font-size="{size}" font-weight="700" fill="#18181b">{escape(login)}</text>
<text x="88" y="372" font-size="38" fill="#18181b">{work}</text>
<text x="88" y="424" font-size="30" fill="#71717a">contributor {rank} of {of}</text>
<text x="88" y="560" font-size="34" font-weight="600" fill="#15803d">✓ checked, then done</text>
<text x="1112" y="560" font-size="26" fill="#71717a" text-anchor="end">{REPO.removeprefix("https://")}</text>
</svg>
'''


def comment(login, merged, rank, of, image=""):
    work = f"{merged} merged pull request{'s' * (merged != 1)}"
    badge = f"[![Is AI Working? contributor](https://img.shields.io/badge/Is%20AI%20Working%3F-contributor-15803d)]({REPO}/commits?author={login})"
    lines = [f"Merged. Thank you, @{login}: {work}, contributor {rank} of {of}.", ""]
    if image:
        lines += [f"![{login}'s card]({image})", ""]
    lines += ["A caption, if you want to share it:", "", "```text",
              f"I contributed to Is AI Working?, an open source plugin that stops a coding agent from saying \"done\" before it has checked: {work}.",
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
