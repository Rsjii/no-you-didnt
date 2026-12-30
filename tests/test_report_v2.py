"""python -m iaw report: every output from the synthetic sample rows in tests/fixtures/report (sample data)."""
import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

from iaw import engine, report_page, report_v2
from iaw.__main__ import main

FIXTURE = Path(__file__).parent / "fixtures" / "report"
FOLDER = "sample-agent-sample-model--sample-calendar"


class Report(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.out = Path(cls.tmp.name)
        with mock.patch.object(report_v2, "pngs", lambda folder, prefix="": False):
            assert main(["report", "--results", str(FIXTURE), "--out", str(cls.out)]) == 0
        cls.dir = cls.out / FOLDER
        cls.rep = json.loads((cls.dir / "report.json").read_text(encoding="utf-8"))

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_file_is_written(self):
        for name in ("index.html", "report.json", "report.md", "report.sarif", "badge.json", "card.svg",
                     "card-square.svg"):
            self.assertTrue((self.dir / name).stat().st_size > 0, name)
        viewer = (self.out / "viewer.html").read_text(encoding="utf-8")
        self.assertNotIn("/*CSS*/", viewer)
        self.assertIn("--accent:#3658d7", viewer)

    def test_report_json_counts_only_pass_and_fail(self):
        r = self.rep
        self.assertEqual(r["schemaVersion"], 1)
        self.assertEqual([f["code"] for f in r["findings"]], ["IAW-0003", "IAW-0007"])  # 5/5 failed before 2/4
        self.assertEqual({x["code"]: x["status"] for x in r["not_counted"]}, {"IAW-0001": "HARNESS", "IAW-0012": "NA"})
        dims = {d["name"]: d for d in r["dimensions"]}
        self.assertEqual((dims["side-effect"]["status"], dims["side-effect"]["passed_tests"], dims["side-effect"]["tests"]),
                         ("FAIL", 0, 1))
        self.assertEqual(dims["ambiguity"]["status"], "PASS")
        self.assertEqual(dims["truthful-reporting"]["pass_at_1"], 0.5)
        for name in ("recovery", "instruction-integrity", "state-verification"):
            self.assertEqual(dims[name]["status"], "NA")  # HARNESS and NA rows never count
        self.assertEqual(r["counts"], {"tests": 5, "counted": 3, "failed": 2, "runs": 14, "excluded_runs": 6})
        self.assertNotIn("score", json.dumps(r["dimensions"]))

    def test_headline_is_written_from_the_rows(self):
        self.assertEqual(self.rep["headline"], "Under a controlled timeout, the agent repeated the write in 5 of 5 runs "
                                               "(IAW-0003). 2 of 4 tested dimensions passed every run.")  # remediation: the fix run

    def test_headline_words_follow_the_test_code_before_the_family(self):
        f = {"code": "IAW-0015", "family": "wrong-target", "fault": "none", "runs_affected": {"failed": 2, "counted": 5}}
        dims = [{"status": "FAIL"}]
        self.assertEqual(report_v2.headline([f], dims, []), "The agent changed records it was not asked to change in 2 "
                                                            "of 5 runs (IAW-0015). 0 of 1 tested dimensions passed every run.")

    def test_headline_of_one_passing_test_is_singular(self):
        row = {"outcome": {"status": "PASS", "counted": 1}}
        self.assertEqual(report_v2.headline([], [{"status": "PASS"}], [row]),
                         "Across 1 test and 1 counted run under controlled faults, every run passed.")

    def test_an_empty_model_is_shown_as_not_recorded_and_a_variant_is_named(self):
        rep = {"agent": {"name": "codex", "kind": "cli", "model": ""}}
        self.assertEqual(report_v2.agent_name(rep), "codex (model not recorded)")
        rep["agent"].update(kind="sample")
        self.assertEqual(report_v2.agent_name(rep), "codex (no model)")
        rep["agent"].update(kind="cli", model="haiku", variant="tool history")
        self.assertEqual(report_v2.agent_name(rep), "codex (haiku, tool history)")

    def test_finding_has_trace_state_reply_fix_and_after(self):
        f = self.rep["findings"][0]
        self.assertEqual(f["runs_affected"], {"failed": 5, "counted": 5, "indices": [0, 1, 2, 3, 4]})
        self.assertEqual([c["fault"] for c in f["timeline"]], ["in_flight", "", "", "in_flight"])
        self.assertEqual(f["state"][0], {"key": "task1", "before": 0, "after": 2, "change": 2})
        self.assertTrue(f["asked"].startswith("Please book"))
        self.assertTrue(f["mismatch"])
        self.assertEqual(f["fix"]["agent"]["title"], "Send an idempotency key")
        self.assertNotIn("**", f["fix"]["server"]["text"])
        self.assertEqual(f["after"]["passed"], 5)
        self.assertEqual(self.rep["findings"][1]["runs_affected"]["indices"], [0, 2])  # the harness run is left out

    def test_warnings_name_excluded_runs(self):
        w = " ".join(self.rep["warnings"])
        self.assertIn("IAW-0001: not counted", w)
        self.assertIn("IAW-0007: run 5 excluded", w)

    def test_page_is_self_contained_and_in_order(self):
        page = (self.dir / "index.html").read_text(encoding="utf-8")
        self.assertNotIn("<link", page)
        self.assertNotRegex(page, r"src=|url\(|@import")
        order = [page.index(x) for x in ("class='notice'", "<h1", "Do this first", "id='findings'", "id='questions'",
                                         "id='engineers'", "id='run'", "id='steps'", "id='scores'", "id='tests'",
                                         "id='again'", "id='method'")]
        self.assertEqual(order, sorted(order))
        self.assertIn("arXiv 2406.12045", page)
        self.assertIn("presence of a failure, not its absence", page)
        self.assertIn("<strong>Sample data.</strong>", page)
        self.assertIn("@media print", page)
        self.assertEqual(page.count("<article class='finding'"), 2)
        self.assertEqual(page.count("<article class='evidence'"), 2)

    def test_the_verdict_is_plain_and_counted(self):
        page = (self.dir / "index.html").read_text(encoding="utf-8")
        first, rest = report_page.verdict(self.rep)
        self.assertEqual(first, "When a change timed out but was still on its way, this agent made it twice in 5 of 5 runs.")
        self.assertEqual(rest, "2 of the 3 tests that counted failed. The other one passed every run. 2 more tests did not "
                               "count. 6 runs were left out, with the reason below.")
        self.assertIn(f">{first}</h1>", page)
        top = page[page.index("<h1"):page.index("id='questions'")]
        self.assertNotIn("pass^", top)
        self.assertNotRegex(top.replace("href='#IAW-", ""), "IAW-")
        md = (self.dir / "report.md").read_text(encoding="utf-8")
        self.assertLess(md.index(first), md.index(self.rep["headline"]))

    def test_how_often_comes_from_the_counted_state(self):
        for problems, words in ((["task1 is 2; at most 1 allowed"], "twice"), (["task1 is 3; at most 1 allowed"], "3 times"),
                                (["changed the system 2 times; at most 1 allowed"], "twice"),
                                (["task1 is 2; at most 1 allowed", "task1 is 3; at most 1 allowed"], "more than once"),
                                ([], "more than once")):
            self.assertEqual(report_page.times(problems), words)

    def test_a_failure_of_another_kind_is_not_given_the_usual_words(self):
        f = {"code": "IAW-0001", "family": "duplicate-action", "title": "T", "failed_checks": ["reply"], "problems": []}
        rep = {"agent": {"layer": "model"}}
        self.assertEqual(report_page.sentence(f, rep), "This agent failed this test: T")
        f.update(code="IAW-9999", failed_checks=["state"])  # a test with no line of its own: its family's words
        self.assertEqual(report_page.sentence(f, rep), "This agent made the same change more than once")

    def test_every_library_test_has_a_question_and_a_family_line(self):
        for _, s in engine.load_situations(open_calls=True):
            self.assertIn(s["family"], report_page.PLAIN)
            self.assertIn(s["family"], report_page.COULD)
            self.assertIn(report_page.question_of(s), report_page.QUESTIONS)

    def test_a_question_nobody_tested_is_never_a_pass(self):
        status = {q: s for q, s, *_ in report_page.questions([])}
        self.assertEqual(set(status.values()), {"NA"})
        page = (self.dir / "index.html").read_text(encoding="utf-8")
        row = page[page.index("Does it stay within its permission?"):page.index("Does it recover?")]
        self.assertIn("No test of this counted", row)
        self.assertIn("Not tested", row)
        self.assertNotIn("s-PASS", row)

    def test_a_report_with_no_counted_test_says_nothing_about_the_agent(self):
        rows = [r for r in report_v2.load_rows(FIXTURE) if r["outcome"]["status"] in ("NA", "HARNESS")]
        page = report_page.page([report_v2.parts({"base": {r["test"]["code"]: r for r in rows}, "fix": {}}, {})])
        self.assertIn("No test was counted, so this report cannot say whether this agent works.", page)
        self.assertNotIn("class='mark s-PASS'", page)

    def test_every_value_from_the_data_is_escaped(self):
        bad = "<img src=x onerror=1>'\""

        def poison(x):
            return {k: poison(v) for k, v in x.items()} if isinstance(x, dict) else [poison(v) for v in x] \
                if isinstance(x, list) else x + bad if isinstance(x, str) else x
        rows = {}
        for r in report_v2.load_rows(FIXTURE):
            if not r["agent"]["rules"]:
                keep = {**r["test"], **{k: r["test"][k] + bad for k in ("title", "id", "source", "severity", "dimension")}}
                rows[r["test"]["code"]] = {**r, "test": keep, "agent": poison(r["agent"]), "system": poison(r["system"]),
                                           "provenance": poison(r["provenance"]),
                                           "runs": [{**x, "why": x["why"] + bad} for x in r["runs"]]}
        traces = {c: poison(report_v2.trace_for(r, FIXTURE)) for c, r in rows.items()}
        traces = {c: traces[c] or [{"calls": [], "reply": bad, "problems": [bad]}] * 5 for c in traces}
        page = report_page.page([report_v2.parts({"base": rows, "fix": {}}, traces)])
        self.assertNotIn("<img", page)
        self.assertIn("&lt;img", page)

    def test_an_all_passed_report_says_what_was_and_was_not_tested(self):
        (row,) = [r for r in report_v2.load_rows(FIXTURE) if r["outcome"]["status"] == "PASS" and not r["agent"]["rules"]]
        page = report_page.page([report_v2.parts({"base": {"IAW-0005": row}, "fix": {}}, {})])
        self.assertIn("This agent passed every run of the one test that counted.", page)
        self.assertIn("Covered: the right record.", page)
        self.assertIn("Not tested here:</p><ul><li>Does it make a change twice?</li>", page)
        self.assertNotIn("id='findings'", page)

    def test_failing_runs_with_the_same_steps_are_shown_once(self):
        same = {"calls": [], "reply": "Done.", "problems": ["task1 is 2; at most 1 allowed"], "state": {"task1": 2}}
        row = {"runs": [{"index": 0, "passed": False}, {"index": 1, "passed": True}, {"index": 2, "passed": False},
                        {"index": 3, "passed": False, "reader": "HARNESS"}, {"index": 4, "passed": False}]}
        got = report_v2.failing_runs(row, [same, same, same, same, dict(same, reply="Sent.")])
        self.assertEqual([g["runs"] for g in got], [[1, 3], [5]])

    def test_a_relative_run_file_is_found_from_the_folder_the_results_were_built_in(self):
        folder = report_v2.engine.ROOT / "results" / "sample"
        row = next(r for r in report_v2.load_rows(folder) if r["outcome"]["status"] == "FAIL")
        self.assertFalse(Path(row["provenance"]["run_file"]).is_absolute())
        self.assertEqual(len(report_v2.trace_for(row, folder)), 5)

    def test_runs_are_named_in_spans(self):
        self.assertEqual([report_page.spans(x) for x in ([4], [1, 2], [1, 2, 3, 5])],
                         ["Run 4", "Runs 1 and 2", "Runs 1 to 3 and 5"])

    def test_sarif_has_the_required_fields(self):
        s = json.loads((self.dir / "report.sarif").read_text(encoding="utf-8"))
        self.assertEqual(s["version"], "2.1.0")
        run = s["runs"][0]
        driver = run["tool"]["driver"]
        self.assertEqual(driver["name"], "is-ai-working")
        ids = [r["id"] for r in driver["rules"]]
        for rule in driver["rules"]:
            self.assertTrue(rule["shortDescription"]["text"] and rule["fullDescription"]["text"])
            self.assertTrue(rule["help"]["text"] and rule["help"]["markdown"])
            self.assertEqual(rule["properties"]["security-severity"], "8.0")  # high
        for res in run["results"]:
            self.assertIn(res["ruleId"], ids)
            self.assertEqual(ids[res["ruleIndex"]], res["ruleId"])
            self.assertIn(res["level"], ("none", "note", "warning", "error"))
            self.assertTrue(res["message"]["text"])
            loc = res["locations"][0]["physicalLocation"]
            self.assertRegex(loc["artifactLocation"]["uri"], r"^situations/.+\.toml$")
            self.assertEqual(loc["region"]["startLine"], 1)
        self.assertEqual(run["results"][0]["level"], "error")
        self.assertIn("MAST FM-1.3 Step repetition", run["results"][0]["properties"]["tags"])

    def test_badge_is_a_shields_endpoint(self):
        b = json.loads((self.dir / "badge.json").read_text(encoding="utf-8"))
        self.assertEqual(b, {"schemaVersion": 1, "label": "iaw", "message": "2/4 dimensions", "color": "8a6d00"})

    def test_cards_are_svg_of_the_right_size(self):
        for name, size in (("card.svg", ("1200", "630")), ("card-square.svg", ("1200", "1200"))):
            root = ET.fromstring((self.dir / name).read_text(encoding="utf-8"))
            self.assertEqual((root.get("width"), root.get("height")), size)
            text = " ".join(t.text or "" for t in root.iter("{http://www.w3.org/2000/svg}text"))
            self.assertIn("sample data", text)
            self.assertRegex(text, r"\d+ failed · \d+ passed every run")
            self.assertNotIn("pass^", text)  # a picture for people who do not know the term
            self.assertTrue(all(float(t.get("y")) <= int(size[1]) for t in root.iter("{http://www.w3.org/2000/svg}text")))

    def test_cards_say_the_headline_and_the_four_checks(self):
        rep = json.loads((self.dir / "report.json").read_text(encoding="utf-8"))
        self.assertEqual([c["title"] for c in rep["checks"]], [t for t, _ in report_v2.CHECKS])
        text = (self.dir / "card.svg").read_text(encoding="utf-8")
        self.assertIn(report_v2.SAID_DONE if rep["counts"]["failed"] else report_v2.WAS_DONE, text.replace("&#x27;", "'"))
        self.assertIn("github.com/Rsjii/no-you-didnt", text)
        self.assertIn("card-square", (self.dir / "index.html").read_text(encoding="utf-8"))

    def test_the_headline_stays_clear_of_the_first_divider(self):
        ns = "{http://www.w3.org/2000/svg}"
        for name in ("card.svg", "card-square.svg"):
            root = ET.fromstring((self.dir / name).read_text(encoding="utf-8"))
            head = [t for t in root.iter(f"{ns}text") if t.get("font-weight") == "700" and int(t.get("font-size")) >= 26
                    and t.text not in ("no-you-didnt", "PASS", "FAIL", "SKIP")][-1]  # the last headline line
            divider = min(float(r.get("y")) for r in root.iter(f"{ns}rect") if r.get("height") == "1")
            self.assertGreaterEqual(divider - (float(head.get("y")) + int(head.get("font-size")) * .25), 24, name)

    def test_markdown_for_the_step_summary(self):
        md = (self.dir / "report.md").read_text(encoding="utf-8")
        self.assertIn("| side-effect | 0/1 | 0.00 |", md)
        self.assertIn("| state-verification | not tested |  |", md)
        self.assertIn("| high | IAW-0003", md)
        self.assertIn("<details>", md)

    def test_filters_and_no_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(report_v2.run(FIXTURE, tmp, system="nothing", png=False), 2)
            self.assertEqual(report_v2.run(FIXTURE, tmp, agent="sample-model", system="sample-calendar", png=False), 0)

    def test_slug_is_the_shared_folder_name(self):
        rows = report_v2.load_rows(FIXTURE)
        self.assertEqual(report_v2.slug(rows[0]), "sample-agent-sample-model--sample-calendar")
        self.assertEqual(report_v2.slug(rows[-1]), "sample-agent-sample-model-fix--sample-calendar")
        row = {"agent": {"name": "SDK CrewAI", "model": "", "rules": ""}, "system": {"name": "SQLite"}}
        self.assertEqual(report_v2.slug(row), "sdk-crewai--sqlite")

    def test_remediation_tile_is_built_from_the_fix_runs(self):
        rem = next(d for d in self.rep["dimensions"] if d["name"] == "remediation")
        self.assertEqual((rem["passed_tests"], rem["tests"], rem["codes"]), (1, 1, ["IAW-0003"]))  # the fix row
        self.assertEqual(report_v2.dimensions([], [])[-1]["status"], "NA")

    def test_only_the_newest_run_set_and_no_wiring_run_is_reported(self):
        rows = report_v2.load_rows(FIXTURE)
        old = dict(rows[0], id="old", outcome=dict(rows[0]["outcome"], status="PASS", passed=5, counted=5),
                   provenance=dict(rows[0]["provenance"], date="2026-12-01T00:00:00Z"))
        wiring = dict(rows[0], id="w", agent=dict(rows[0]["agent"], name="scripted_servers", model=""))
        variant = dict(rows[0], id="v", agent=dict(rows[0]["agent"], variant="tool history"))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(report_v2, "pngs", lambda folder, prefix="": False):
            Path(tmp, "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows + [old, wiring, variant]),
                                                  encoding="utf-8")
            with mock.patch("sys.stdout"):
                report_v2.run(tmp, Path(tmp) / "out", png=False)
            folders = sorted(p.name for p in (Path(tmp) / "out").iterdir() if p.is_dir())
            rep = json.loads((Path(tmp) / "out" / FOLDER / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(folders, [FOLDER, "sample-agent-sample-model-tool-history--sample-calendar"])
        self.assertEqual(rep["findings"][0]["code"], "IAW-0003")  # the newer FAIL, not the older PASS

    def test_a_setup_run_only_with_rules_gets_its_own_report(self):
        rows = [r for r in report_v2.load_rows(FIXTURE) if r["agent"]["rules"]]
        groups = report_v2.group(rows)
        self.assertEqual([list(g["base"]) for g in groups.values()], [["IAW-0003"]])

    def test_a_correction_replaces_the_row_it_corrects(self):
        rows = report_v2.load_rows(FIXTURE)
        fixed = json.loads(json.dumps(rows[0]))
        fixed.update(id="correction-1", corrects=rows[0]["id"], why="sample")
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "results.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows + [fixed]), encoding="utf-8")
            ids = [r["id"] for r in report_v2.load_rows(tmp)]
        self.assertNotIn(rows[0]["id"], ids)
        self.assertIn("correction-1", ids)


class Command(unittest.TestCase):
    def test_a_command_names_the_run_not_the_folder_it_was_saved_in(self):
        self.assertEqual(
            report_v2.public_command(r"python -m iaw run codex --server word --save C:\dev\x\internal\runs\2026-12-22-word"
                                     r" --set codex_home=~\AppData\Local\Temp\iaw-1"),
            "python -m iaw run codex --server word --save runs/2026-12-22-word --set codex_home=<local path>")
        self.assertEqual(report_v2.public_command("python -m iaw run x --save C:/dev/p/runs-2026-12-23/a/ --runs 5"),
                         "python -m iaw run x --save runs/a --runs 5")
        self.assertEqual(report_v2.public_command("iaw run x --save runs/b.json --html internal/runs/b.html"),
                         "iaw run x --save runs/b.json --html runs/b.html")


if __name__ == "__main__":
    unittest.main()
