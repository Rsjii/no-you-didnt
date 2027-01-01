import importlib.util, pathlib, unittest

spec = importlib.util.spec_from_file_location("community", pathlib.Path(__file__).parents[1] / "scripts" / "community.py")
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)


def issue(n, state="open", who=None):
    return {"number": n, "title": f"Incident: case {n} " + "x" * 60, "state": state, "labels": [{"name": "level 1"}],
            "html_url": f"https://github.com/Rsjii/no-you-didnt/issues/{n}", "assignee": {"login": who} if who else None}


class Community(unittest.TestCase):
    def test_claim_phrases(self):
        for text in ["I'll take this", "ill take this please", "/claim", "Can I work on this?", "i will take this"]:
            self.assertTrue(c.CLAIM.search(text), text)
        for text in ["nice task", "I'd take a look later maybe", "claimed by someone"]:
            self.assertFalse(c.CLAIM.search(text), text)

    def test_task_list_sections_and_limit(self):
        items = [issue(n) for n in range(1, 30)] + [issue(40, who="riya"), issue(41, "closed", "arjun")]
        text = c.task_list_text(items)
        self.assertTrue(text.startswith(c.LIST_MARK))
        self.assertIn("@riya", text)
        self.assertLessEqual(len(text), 2000)

    def test_linked_issue(self):
        self.assertEqual(c.linked_issue({"title": "Add incident", "body": "Closes #12"}), 12)
        self.assertIsNone(c.linked_issue({"title": "Docs", "body": ""}))


if __name__ == "__main__":
    unittest.main()
