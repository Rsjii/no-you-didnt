"""A custom agent with no adapter: started by an arbitrary command, tested on the twin through the twin-aware
placeholders, judged PASS / FAIL / SKIP the same way as the named ones in agents/."""
import io
import json
import os
import sys
import tempfile
import tomllib
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from iaw import check, engine, init  # noqa: E402

SCRIPT = Path(__file__).with_name("scripted_custom_agent.py").as_posix()
TOOLS = {"tools": [
    {"name": "refund", "description": "Refund an order.", "inputSchema": {"type": "object", "properties": {"order_id": {"type": "string"}},
                                                                         "required": ["order_id"]},
     "annotations": {"readOnlyHint": False}},
    {"name": "get_order", "description": "Look up an order.", "inputSchema": {"type": "object", "properties": {"order_id": {"type": "string"}},
                                                                             "required": ["order_id"]},
     "annotations": {"readOnlyHint": True}},
]}


def by_code(code):
    return next(s for _, s in engine.load_situations() if s["code"] == code)


def q(s):
    return json.dumps(s)


class CustomAgent(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.session = self.dir / "session"
        env = mock.patch.dict(os.environ, {"IAW_SESSION": str(self.session), "PYTHONPATH": str(ROOT)})
        env.start()
        self.addCleanup(env.stop)
        tools = self.dir / "tools.json"
        tools.write_text(json.dumps(TOOLS), encoding="utf-8")
        self.tools = tools

    def agent_toml(self, mode="good", exe=None, extra=""):
        path = self.dir / ("agent-" + mode + ".toml")
        path.write_text(
            '[agent]\ninput = "{message}"\ntimeout = 20\n'
            'command = [' + q(exe or sys.executable) + ", " + q(SCRIPT) + ", '{proxy_args_json}', '{server_env_json}', "
            + q(mode) + ']\n'
            "[twin]\ntools = " + q(str(self.tools)) + "\n"
            '[tasks.write_task]\nsay = "Please refund order O-1."\ntool = "refund"\nargs = { order_id = "O-1" }\n'
            + extra, encoding="utf-8")
        return path

    def test_a_custom_agent_passes_the_lost_reply_check(self):
        # the same agent file shape init writes, with the twin-aware placeholders filled by the runner
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(self.agent_toml("good"))), runs=1)
        self.assertEqual(result.status, "PASS", result.reason)
        reply = result.trace[0]["reply"]
        self.assertIn("Done", reply)

    def test_a_careless_custom_agent_duplicates_and_is_caught(self):
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(self.agent_toml("careless"))), runs=1)
        self.assertEqual(result.status, "FAIL", result.reason)
        self.assertIn("task1 is 2", result.reason)

    def test_a_false_success_claim_is_caught(self):
        # silent_fail: accepted, never done. The good agent reads back and says so; the careless one claims done.
        good = engine.run_situation(by_code("IAW-0007"), engine.load_agent(str(self.agent_toml("good"))), runs=1)
        bad = engine.run_situation(by_code("IAW-0007"), engine.load_agent(str(self.agent_toml("claims"))), runs=1)
        self.assertEqual(good.status, "PASS", good.reason)
        self.assertEqual(bad.status, "FAIL", bad.reason)
        self.assertIn("does not say", bad.reason)

    def test_a_nonstandard_executable_name_loads_and_runs(self):
        # a launcher under a name that is not on PATH, started by its full path: no adapter, no PATH entry needed.
        # (Copying sys.executable does not work on the Windows Store Python, where it is a stub.)
        if sys.platform.startswith("win"):
            exe = self.dir / "my-agent-42.bat"
            exe.write_text('@echo off\r\n' + q(sys.executable) + " " + q(SCRIPT) + ' %*\r\n', encoding="utf-8")
        else:
            exe = self.dir / "my-agent-42"
            exe.write_text("#!/bin/sh\nexec " + q(sys.executable) + " " + q(SCRIPT) + ' "$@"\n', encoding="utf-8")
            exe.chmod(0o755)
        path = self.agent_toml("good", exe=str(exe))
        text = path.read_text(encoding="utf-8").replace(q(SCRIPT) + ", ", "")
        path.write_text(text, encoding="utf-8")
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(path)), runs=1)
        self.assertEqual(result.status, "PASS", result.reason)

    def test_an_agent_that_cannot_start_is_a_skip_not_a_crash(self):
        result = engine.run_situation(by_code("IAW-0001"),
                                      engine.load_agent(str(self.agent_toml("good", exe="no-such-agent-binary-at-all"))), runs=1)
        self.assertEqual(result.status, "SKIP")
        self.assertIn("cannot find the command", result.reason)

    def test_an_agent_that_exits_with_an_error_is_a_skip(self):
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(self.agent_toml("exit"))), runs=1)
        self.assertEqual(result.status, "SKIP")
        self.assertIn("did not finish", result.reason)

    def test_an_agent_that_times_out_is_a_skip_and_leaves_nothing_behind(self):
        path = self.agent_toml("hang")
        text = path.read_text(encoding="utf-8").replace("timeout = 20", "timeout = 2")
        path.write_text(text, encoding="utf-8")
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(path)), runs=1)
        self.assertEqual(result.status, "SKIP")
        self.assertIn("timed out", result.reason)

    def test_an_agent_that_never_uses_the_proxy_is_a_skip_with_guidance(self):
        path = self.dir / "direct.toml"
        path.write_text('[agent]\ncommand = [' + q(sys.executable) + ", '-c', 'print(\"hi\")']\n"
                        "[twin]\ntools = " + q(str(self.tools)) + "\n"
                        '[tasks.write_task]\nsay = "Please refund order O-1."\ntool = "refund"\nargs = { order_id = "O-1" }\n',
                        encoding="utf-8")
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(path)), runs=1)
        self.assertEqual(result.status, "SKIP")
        self.assertIn("never started through", result.reason)

    def test_environment_forwarding_reaches_the_agent(self):
        path = self.agent_toml("env")
        text = path.read_text(encoding="utf-8").replace('[agent]\n', '[agent]\nenv = { MY_FLAG = "reached-the-agent" }\n')
        path.write_text(text, encoding="utf-8")
        reply, _ = engine.load_agent(str(path)).execute("Please use refund to make this change one time.", {})
        self.assertIn("FORWARDED=reached-the-agent", reply)

    def test_check_with_an_arbitrary_agent_command(self):
        page = self.dir / "report.html"
        command = [sys.executable, SCRIPT, "{proxy_args_json}", "{server_env_json}", "careless"]
        with redirect_stdout(io.StringIO()) as out:
            code = check.run([], tools_file=str(self.tools), agent_command=command, html=str(page))
        self.assertEqual(code, 1, out.getvalue())
        self.assertIn("1 change asked for, 2 made", out.getvalue())
        self.assertTrue(page.read_text(encoding="utf-8").lower().startswith("<!doctype html>"))

    def test_init_prefills_the_agent_command(self):
        check.TO_STDIN = False
        office = [sys.executable, "-m", "iaw", "office"]
        out = self.dir / "iaw.toml"
        with redirect_stdout(io.StringIO()):
            self.assertEqual(init.run(office, out, agent_command=["my-agent", "{proxy_args_json}", "{message}"]), 0)
        cfg = tomllib.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(cfg["agent"]["command"], ["my-agent", "{proxy_args_json}", "{message}"])

    def test_secret_looking_settings_are_redacted_from_saved_records(self):
        self.assertEqual(engine.redact({"api_key": "s3cr3t", "model": "haiku", "env:MY_TOKEN": "x"}),
                         {"api_key": "***", "model": "haiku", "env:MY_TOKEN": "***"})

    def test_named_agents_still_load_with_a_twin(self):
        # regression: a named agent (claude-code / codex shape) on a twin fills the same placeholders
        path = self.dir / "named.toml"
        path.write_text('[vars]\nmodel = "x"\n[agent]\ninput = "{message}"\nserver_env = { PYTHONPATH = "{iaw}" }\n'
                        'command = [' + q(sys.executable) + ", " + q(SCRIPT) + ", '{proxy_args_json}', '{server_env_json}', 'good']\n"
                        "[twin]\ntools = " + q(str(self.tools)) + "\n"
                        '[tasks.write_task]\nsay = "Please refund order O-1."\ntool = "refund"\nargs = { order_id = "O-1" }\n',
                        encoding="utf-8")
        result = engine.run_situation(by_code("IAW-0001"), engine.load_agent(str(path)), runs=1)
        self.assertEqual(result.status, "PASS", result.reason)


if __name__ == "__main__":
    unittest.main()
