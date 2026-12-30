"""scripts/self_serve.py: the add-a-server form. A stranger's text must never become anything but an allowed command."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import self_serve  # noqa: E402

from iaw import board  # noqa: E402

GOOD = {"npx -y @modelcontextprotocol/server-memory": ("npx", "@modelcontextprotocol/server-memory", ""),
        "npx -y @modelcontextprotocol/server-slack@2025.4.25": ("npx", "@modelcontextprotocol/server-slack", "2025.4.25"),
        "npx -y some-server@latest --read-only": ("npx", "some-server", "latest"),
        "uvx mcp-server-fetch": ("uvx", "mcp-server-fetch", ""),
        "uvx mcp-server-git==0.6.2 -v": ("uvx", "mcp-server-git", "0.6.2")}
BAD = ["npx -y foo; rm -rf /", "npx -y $(curl x)", "npx -y `curl x`", "npx -y foo && curl x", "npx -y foo | sh",
       "npx -y foo > /etc/passwd", "npx foo", "npx -y", "node server.js", "bash -c x", "npx -y ../evil", "npx -y /tmp/x",
       "npx -y git+https://evil/x", "npx -y foo --config=/etc/x", "npx -y foo extra-arg", "uvx --from git+https://x y",
       "uvx foo==1.0 ; id", "npx  -y foo", "npx -y foo\nrm -rf /", "npx -y foo\trm", "npx -y FOO", "npx -y foo@$(id)",
       "uvx foo --with=x", "npx -y foo%0a", "npx -y 'foo'", 'npx -y "foo"', "", "x" * 400]


def body(command):
    return f"### Start command\n\n{command}\n\n### The server\n\nsomething\n\n### Its license\n\nMIT\n"


class Command(unittest.TestCase):
    def test_allowed_commands(self):
        for text, (runner, package, version) in GOOD.items():
            argv, info = self_serve.parse(text)
            self.assertEqual(argv, text.split(" "))
            self.assertEqual((info["runner"], info["package"], info["version"]), (runner, package, version), text)

    def test_everything_else_is_refused(self):
        for text in BAD:
            with self.assertRaises(ValueError, msg=repr(text)):
                self_serve.parse(text)

    def test_the_field_is_read_from_the_form_and_an_empty_answer_is_empty(self):
        self.assertEqual(self_serve.field(body("uvx mcp-server-fetch")), "uvx mcp-server-fetch")
        self.assertEqual(self_serve.field(body("_No response_")), "")
        self.assertEqual(self_serve.field("no form here"), "")

    def test_the_script_refuses_and_says_why(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"BODY": body("npx -y foo; rm -rf /")}):
            self.assertEqual(self_serve.main(["publish", str(Path(folder) / "none.json"), folder]), 1)
            self.assertIn("The check did not run", (Path(folder) / "comment.md").read_text(encoding="utf-8"))


class ToolList(unittest.TestCase):
    def write(self, folder, data):
        path = Path(folder) / "tools.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_a_tool_list_is_data_and_is_checked(self):
        with tempfile.TemporaryDirectory() as folder:
            for data in ({}, {"tools": []}, {"tools": "x"}, {"tools": [{"name": "<script>"}]}, {"tools": [{"name": "a b"}]},
                         {"tools": [{"name": "x"}] * 1001}, [{"name": "x"}]):
                with self.assertRaises(ValueError, msg=str(data)[:60]):
                    self_serve.read_tools(self.write(folder, data))
            with self.assertRaises(ValueError):
                self_serve.read_tools(Path(folder) / "missing.json")
            tools = self_serve.read_tools(self.write(folder, {"tools": [{"name": "create_issue", "description": "<b>x</b>",
                "inputSchema": {"properties": {"idempotency_key": {}, "title": []}}, "annotations": {"readOnlyHint": False, "x": "y"}}]}))
            self.assertEqual(tools, [{"name": "create_issue", "inputSchema": {"properties": {"idempotency_key": {}, "title": {}}},
                                      "annotations": {"readOnlyHint": False}}])

    def test_publish_writes_the_entry_page_badge_and_comment(self):
        with tempfile.TemporaryDirectory() as folder:
            tools = self.write(folder, {"tools": [{"name": "create_issue"}, {"name": "get_issue"}]})
            out = Path(folder) / "out"
            env = {"BODY": body("npx -y @acme/mcp-server@1.2.0"), "ISSUE": "7", "LOGIN": "someone"}
            with mock.patch.dict(os.environ, env):
                self.assertEqual(self_serve.main(["publish", str(tools), str(out)]), 0)
            entry = json.loads((out / "entry.json").read_text(encoding="utf-8"))
            self.assertEqual((entry["slug"], entry["package"], entry["version"], entry["issue"], entry["by"]),
                             ("npm-acme-mcp-server", "@acme/mcp-server", "1.2.0", 7, "someone"))
            self.assertEqual(entry["groups"]["exposed"], ["create_issue"])
            badge = json.loads((out / "badge.json").read_text(encoding="utf-8"))
            self.assertEqual(badge["label"], "no-you-didnt")
            self.assertTrue(badge["message"].startswith("checked "))
            self.assertNotIn("pass", badge["message"])  # read from the tool list: declared, not proven
            comment = (out / "comment.md").read_text(encoding="utf-8")
            self.assertIn("https://rsjii.github.io/no-you-didnt/check-npm-acme-mcp-server.html", comment)
            self.assertIn("img.shields.io/endpoint?url=https%3A%2F%2Frsjii.github.io%2Fno-you-didnt%2Fbadges%2Fnpm-acme-mcp-server.json", comment)
            self.assertIn("https://x.com/intent/post?", comment)
            page = (out / "page.html").read_text(encoding="utf-8")
            self.assertIn("create_issue", page)
            self.assertIn("read, not proven", page)
            # the site build makes the same page and badge from the committed entry
            checks = Path(folder) / "checks"
            checks.mkdir()
            (checks / "npm-acme-mcp-server.json").write_text(json.dumps(entry), encoding="utf-8")
            site = Path(folder) / "site"
            board.write_server_checks(site, board.server_checks(checks), {"sample": False, "stamp": "x"})
            self.assertEqual(json.loads((site / "badges" / "npm-acme-mcp-server.json").read_text(encoding="utf-8")), badge)
            self.assertTrue((site / "check-npm-acme-mcp-server.html").is_file())
            self.assertIn("@acme/mcp-server", board.checks_body(board.server_checks(checks)))

    def test_a_committed_entry_with_a_wrong_name_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "x.json").write_text(json.dumps({"schemaVersion": 1, "kind": "server-check", "slug": "../x"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                board.server_checks(folder)

    def test_a_bad_login_is_dropped(self):
        with tempfile.TemporaryDirectory() as folder:
            tools = self.write(folder, {"tools": [{"name": "get_issue"}]})
            with mock.patch.dict(os.environ, {"BODY": body("uvx mcp-server-fetch"), "ISSUE": "1", "LOGIN": "<img src=x>"}):
                self.assertEqual(self_serve.main(["publish", str(tools), str(Path(folder) / "out")]), 0)
            self.assertEqual(json.loads((Path(folder) / "out" / "entry.json").read_text(encoding="utf-8"))["by"], "")


if __name__ == "__main__":
    unittest.main()
