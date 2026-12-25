import re
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from iaw import audit, board


class Audit(unittest.TestCase):
    def test_counts_match_the_tools(self):
        servers, tools = audit.load()
        for s in servers:
            self.assertEqual(s["twice"], dict(Counter(t["sent_twice"] for t in tools if t["server"] == s["name"])), s["name"])
        self.assertTrue(all(t["proof"].startswith("https://github.com/") for t in tools))

    def test_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            board.build(audit.ROOT / "results" / "sample", tmp)
            servers, _ = audit.load()
            for s in servers:
                self.assertIn(f"{s['title']} MCP server", (Path(tmp) / f"server-{s['name']}.html").read_text(encoding="utf-8"))
            page = (Path(tmp) / "servers.html").read_text(encoding="utf-8")
            self.assertIn("aria-current=page>Retry safety", page)
            self.assertNotIn("generated from saved runs", page)

    def test_a_server_page_reads_verdict_facts_watch_fix_tools(self):
        servers, tools = audit.load()
        with tempfile.TemporaryDirectory() as tmp:
            board.build(audit.ROOT / "results" / "sample", tmp)
            for s in servers:
                page = (Path(tmp) / f"server-{s['name']}.html").read_text(encoding="utf-8")
                order = [page.index(x) for x in ('class="verdict"', 'class="facts"', 'id="fix"', 'class="part closing"')]
                self.assertEqual(order, sorted(order), s["name"])
                self.assertEqual(page.count('<li class="tool '), s["tools"], s["name"])
                self.assertEqual("Tested live" in page, s["ran"], s["name"])
                self.assertEqual("Read in source" in page, not s["ran"], s["name"])
                self.assertEqual({k: int(n) for k, n in re.findall(r'<i class="k-(\w+)" style="--n:(\d+)">', page)}, s["twice"])
                for t in (t for t in tools if t["server"] == s["name"]):
                    self.assertIn(audit.rich(t["why"]), page)
                    self.assertIn(audit.escape(t["proof"]), page)
                for text in (s["resends"]["detail"], s["timeout"]["detail"], *s["fix"], *s["doubts"]):
                    self.assertIn(audit.rich(text), page, s["name"])
                self.assertIn("aria-current=true>Retry safety", page)
                two = s["twice"].get("two", 0)
                self.assertEqual(page.count('<li class="watch-card k-two"'), two, s["name"])

    def test_the_picture_of_a_live_server_shows_the_tool_that_was_run(self):
        servers, tools = audit.load()
        self.assertEqual({s["name"] for s in servers if s["ran"]}, set(audit.RAN))
        for s in (s for s in servers if s["ran"]):
            t = next(t for t in tools if t["server"] == s["name"] and t["tool"] == audit.RAN[s["name"]])
            self.assertIn(audit.tool_name(t), audit.scene(s, [t for t in tools if t["server"] == s["name"]]))

    def test_verdict(self):
        words = lambda n, **twice: re.sub("<[^>]+>", "", audit.verdict({"tools": n, "twice": twice}))
        self.assertEqual(words(46, two=10, depends=7), "10 of 46 tools repeat the action on a retry")
        self.assertEqual(words(5, two=1), "1 of 5 tools repeats the action on a retry")
        self.assertEqual(words(1, depends=1), "1 of 1 tool: a retry depends on the input")
        self.assertEqual(words(3, one=3), "0 of 3 tools repeat the action on a retry")
        self.assertEqual(words(0), "Every tool only reads, so a retry is safe")

    def test_every_logo_and_style_is_copied_and_other_pages_do_not_load_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            board.build(audit.ROOT / "results" / "sample", tmp)
            for path in Path(tmp).glob("*.html"):
                page = path.read_text(encoding="utf-8")
                self.assertEqual("retry.css" in page, path.name.startswith("server"), path.name)
                for asset in re.findall(r'(?:src|href)="(assets/[^"]+)"', page):
                    self.assertTrue((Path(tmp) / asset).is_file(), asset)


if __name__ == "__main__":
    unittest.main()
