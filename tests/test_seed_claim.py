"""scripts/seed_scan.py and scripts/claim.py: servers from strangers and claims by strangers. Only an allowed command is
ever run, and a page changes hands only when the README carries its badge and the person owns the repository."""
import base64
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import claim  # noqa: E402
import seed_scan  # noqa: E402

from iaw import board  # noqa: E402


def registry_page(servers, cursor=None):
    return {"servers": servers, "metadata": {"nextCursor": cursor} if cursor else {}}


def server(name, kind="npm", ident="pkg", env=(), latest=True, transport="stdio", repo="https://github.com/o/r", args=()):
    return {"server": {"name": name, "description": "  Does\nthings  " * 3, "repository": {"url": repo},
                       "packages": [{"registryType": kind, "identifier": ident, "transport": {"type": transport},
                                     "environmentVariables": [{"name": e, "isRequired": True} for e in env],
                                     "packageArguments": [{"name": a, "isRequired": True} for a in args]}]},
            "_meta": {"io.modelcontextprotocol.registry/official": {"isLatest": latest, "status": "active"}}}


class SeedTest(unittest.TestCase):
    def test_only_servers_that_start_without_a_secret(self):
        pages = [registry_page([server("a", ident="@scope/a"), server("b", env=["API_KEY"]), server("c", latest=False),
                                server("d", transport="streamable-http"), server("e", kind="oci"),
                                server("f", args=["token"])], cursor="x"),
                 registry_page([server("g", kind="pypi", ident="mcp-server-g", repo="https://github.com/o/g.git")])]
        got = list(seed_scan.from_registry(get=lambda url: pages.pop(0)))
        self.assertEqual([c for c, *_ in got], ["npx -y @scope/a", "uvx mcp-server-g"])
        self.assertEqual(got[1][1], "https://github.com/o/g")
        self.assertNotIn("\n", got[0][2])

    def test_strangers_commands_pass_the_form_allowlist_or_are_dropped(self):
        sources = [("npx -y good-server", "", "", ""), ("npx -y foo; rm -rf /", "", "", ""), ("uvx $(curl x)", "", "", ""),
                   ("npx -y good-server", "", "", ""), ("uvx other==1.0", "javascript:alert(1)", "x" * 900, "")]
        got = seed_scan.candidates(sources, recent={}, cap=10)
        self.assertEqual([c["command"] for c in got], ["npx -y good-server", "uvx other==1.0"])
        self.assertEqual(got[1]["repo"], "")  # only a github.com link is kept

    def test_a_repeated_cursor_stops_the_reading(self):
        calls = []
        page = registry_page([server("a", ident="a")], cursor="same")
        got = list(seed_scan.from_registry(get=lambda url: calls.append(url) or page))
        self.assertEqual((len(got), len(calls)), (2, 2))

    def test_recently_checked_servers_and_the_cap(self):
        self.assertEqual(seed_scan.candidates([("npx -y a", "", "", "")], recent={"npm-a": {}}, cap=5), [])
        many = [(f"npx -y s{i}", "", "", "") for i in range(20)]
        self.assertEqual(len(seed_scan.candidates(many, {}, cap=3)), 3)

    def test_the_trusted_job_rechecks_the_candidates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "c.json"
            path.write_text(json.dumps([{"slug": "npm-a", "command": "npx -y a"}, {"slug": "npm-x", "command": "npx -y a; id"},
                                        {"slug": "wrong", "command": "npx -y b"}, "junk"]), encoding="utf-8")
            self.assertEqual([c["slug"] for c in seed_scan.load_candidates(path)], ["npm-a"])

    def test_publish_writes_the_index_of_every_server_the_site_has(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "c.json").write_text(json.dumps([{"slug": "npm-a", "command": "npx -y a"}]), encoding="utf-8")
            tools = folder / "tools"
            tools.mkdir()
            (tools / "npm-a.json").write_text(json.dumps({"tools": [{"name": "create_issue"}]}), encoding="utf-8")
            old = {"kind": "server-check", "slug": "npm-old", "package": "old", "version": "1.0", "headline": "h", "date": "2027-01-01",
                   "maintainer": "m", "groups": {"read": ["x"]}}
            known = {"npm-old": old, "index": [1, 2], "Bad Slug": {"kind": "server-check"}}
            out = folder / "out"
            seed_scan.publish(seed_scan.load_candidates(folder / "c.json"), tools, out, known)
            index = json.loads((out / "server-index.json").read_text(encoding="utf-8"))
            self.assertEqual([s["slug"] for s in index], ["npm-a", "npm-old"])
            self.assertEqual(set(index[1]), {"slug", "package", "version", "headline", "date", "maintainer"})  # no tool lists
            self.assertEqual(index[1]["maintainer"], "m")

    def test_publish_writes_unclaimed_pages_and_keeps_a_claim(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / "c.json").write_text(json.dumps([
                {"slug": "npm-a", "command": "npx -y a", "repo": "https://github.com/o/a", "description": "<script>x</script>"},
                {"slug": "npm-b", "command": "npx -y b"}, {"slug": "npm-c", "command": "npx -y c"}]), encoding="utf-8")
            tools = folder / "tools"
            tools.mkdir()
            for s in ("npm-a", "npm-b"):
                (tools / f"{s}.json").write_text(json.dumps({"tools": [{"name": "create_issue"}, {"name": "get_issue"}]}), encoding="utf-8")
            known = {"npm-b": {"maintainer": "someone", "claimed": "2026-12-30"}}
            out = folder / "out"
            written = seed_scan.publish(seed_scan.load_candidates(folder / "c.json"), tools, out, known)
            self.assertEqual([e["slug"] for e in written], ["npm-a", "npm-b"])  # npm-c gave no tool list
            page = (out / "check-npm-a.html").read_text(encoding="utf-8")
            self.assertIn("Unclaimed", page)
            self.assertIn("Claim this page", page)
            self.assertNotIn("<script>x</script>", page)
            self.assertIn('<meta name="description"', page)
            self.assertIn('<link rel="canonical" href="https://rsjii.github.io/no-you-didnt/check-npm-a.html">', page)
            self.assertIn("@someone", (out / "check-npm-b.html").read_text(encoding="utf-8"))
            self.assertNotIn("Claim this page", (out / "check-npm-b.html").read_text(encoding="utf-8"))
            self.assertEqual(json.loads((out / "entries" / "npm-b.json").read_text(encoding="utf-8"))["maintainer"], "someone")
            self.assertTrue((out / "badges" / "npm-a.json").is_file() and (out / "checks" / "npm-a.json").is_file())


ENTRY = {"schemaVersion": 1, "kind": "server-check", "slug": "npm-acme-mcp", "package": "acme-mcp", "runner": "npx", "version": "",
         "command": "npx -y acme-mcp", "date": "2026-12-30", "issue": 0, "by": "", "headline": "x", "repo": "https://github.com/acme/mcp",
         "groups": {"exposed": [], "unsaid": [], "declared": [], "read": ["get"]}}
BADGE = "[![no-you-didnt](https://img.shields.io/endpoint?url=https%3A%2F%2Frsjii.github.io%2Fno-you-didnt%2Fbadges%2Fnpm-acme-mcp.json)](x)"


def form(server="npm-acme-mcp", repo="https://github.com/acme/mcp"):
    return f"### Server page\n\n{server}\n\n### Repository\n\n{repo}\n"


def github(readme_text=BADGE, owner_type="User", members=()):
    def get(path):
        if path.endswith("/readme"):
            return 200, {"encoding": "base64", "content": base64.b64encode(readme_text.encode()).decode()}
        if path.startswith("/users/"):
            return 200, {"type": owner_type}
        if "/public_members/" in path:
            return (204 if path.rsplit("/", 1)[1] in members else 404), None
        return 404, None
    return get


class ClaimTest(unittest.TestCase):
    def claim(self, body, login, entry=ENTRY, **gh):
        return claim.check(body, login, {entry["slug"]: entry}, get=github(**gh))

    def test_the_owner_with_the_badge_claims(self):
        entry, why = self.claim(form(), "acme")
        self.assertIsNone(why)
        self.assertEqual(entry["maintainer"], "acme")

    def test_a_public_member_of_the_owning_org_claims(self):
        entry, why = self.claim(form(), "dev1", owner_type="Organization", members=("dev1",))
        self.assertEqual((entry or {}).get("maintainer"), "dev1", why)

    def test_spoofs_are_refused(self):
        cases = {
            "someone else's repository": (form(), "mallory", {}),
            "org, not a public member": (form(), "mallory", {"owner_type": "Organization", "members": ("dev1",)}),
            "badge missing": (form(), "acme", {"readme_text": "# my server"}),
            "badge of another page": (form(), "acme", {"readme_text": BADGE.replace("npm-acme-mcp", "npm-other")}),
            "repository of another server": (form(repo="https://github.com/mallory/mcp"), "mallory", {}),
            "no such page": (form(server="npm-nothing"), "acme", {}),
            "slug with a path": (form(server="../x"), "acme", {}),
            "repo not on github": (form(repo="https://evil.example/acme/mcp"), "acme", {}),
            "repo with a shell": (form(repo="https://github.com/acme/mcp;id"), "acme", {}),
            "bad login": (form(), "<img>", {}),
        }
        for name, (body, login, gh) in cases.items():
            with self.subTest(name):
                entry, why = self.claim(body, login, **gh)
                self.assertIsNone(entry)
                self.assertTrue(why)

    def test_a_claimed_page_is_not_taken_again(self):
        entry, why = self.claim(form(), "acme", entry={**ENTRY, "maintainer": "first"})
        self.assertIsNone(entry)
        self.assertIn("@first", why)

    def test_main_writes_the_page_and_a_comment(self):
        with tempfile.TemporaryDirectory() as folder:
            seen = Path(folder) / "seen"
            seen.mkdir()
            (seen / "npm-acme-mcp.json").write_text(json.dumps(ENTRY), encoding="utf-8")
            out = Path(folder) / "out"
            with mock.patch.dict(os.environ, {"BODY": form(), "LOGIN": "acme"}), mock.patch.object(claim, "api", github()):
                self.assertEqual(claim.main([str(out), "--seen", str(seen)]), 0)
            self.assertIn("Maintained by", (out / "check-npm-acme-mcp.html").read_text(encoding="utf-8"))
            self.assertIn("Claimed.", (out / "comment.md").read_text(encoding="utf-8"))
            with mock.patch.dict(os.environ, {"BODY": form(), "LOGIN": "mallory"}), mock.patch.object(claim, "api", github()):
                self.assertEqual(claim.main([str(Path(folder) / "out2"), "--seen", str(seen)]), 1)


class PageTest(unittest.TestCase):
    def test_finder_sitemap_and_contributors(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder)
            board.sitemap(out, [ENTRY])
            self.assertIn("check-npm-acme-mcp.html", (out / "sitemap.xml").read_text(encoding="utf-8"))
            self.assertIn("Sitemap:", (out / "robots.txt").read_text(encoding="utf-8"))
            body = board.checks_body([ENTRY, {**ENTRY, "slug": "npm-b", "package": "b", "maintainer": "x"}])
            self.assertIn('id="find"', body)
            self.assertIn("1 claimed", body)
            (out / ".all-contributorsrc").write_text(json.dumps({"contributors": [
                {"login": "ann", "name": "Ann", "contributions": ["test", "code"]}, {"login": "<bad>", "contributions": []}]}), encoding="utf-8")
            people = board.contributors_body(out)
            self.assertIn("Ann", people)
            self.assertNotIn("<bad>", people)
            self.assertEqual(board.contributors_body(Path(folder) / "none"), "")


if __name__ == "__main__":
    unittest.main()


class ContributorsTest(unittest.TestCase):
    def test_only_people_who_ticked_the_box_are_listed(self):
        import contributors  # noqa: PLC0415
        prs = [{"author": {"login": "ann", "name": "Ann"}, "body": "- [x] List me as a contributor",
                "files": [{"path": "situations/a.toml"}, {"path": "fixes/b.md"}]},
               {"author": {"login": "bob"}, "body": "- [ ] List me as a contributor", "files": [{"path": "iaw/x.py"}]},
               {"author": {"login": "dependabot[bot]"}, "body": "- [x] List me as a contributor", "files": []},
               {"author": {"login": "<img>"}, "body": "- [x] List me as a contributor", "files": []},
               {"author": {"login": "ann"}, "body": "- [X] List me as a contributor", "files": [{"path": "servers/s/x"}]}]
        people = contributors.credit(prs, [{"login": "Rsjii", "name": "R", "profile": "p", "contributions": ["code"]}])
        self.assertEqual([p["login"] for p in people], ["ann", "Rsjii"])
        self.assertEqual(people[0]["contributions"], ["test", "fix", "server"])
