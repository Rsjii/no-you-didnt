"""benchmarks/coding.py: what is saved carries no path of the computer it ran on."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("coding", Path(__file__).resolve().parents[1] / "benchmarks" / "coding.py")
coding = importlib.util.module_from_spec(spec)
spec.loader.exec_module(coding)


class Clean(unittest.TestCase):
    def test_no_path_of_this_computer(self):
        temp, home = Path(tempfile.gettempdir()), Path.home()
        for show in (str, Path.as_posix, lambda p: str(p).replace("\\", "\\\\")):
            self.assertEqual(coding.clean(f'cat "{show(temp / "iaw-csv-alone-ab12")}"', "csv"), 'cat "."')
            self.assertEqual(coding.clean(show(temp / "claude" / "s" / "12" / "scratchpad"), "csv"), "<temp>")
            self.assertNotIn(show(home), coding.clean(f"{show(temp / 'x.mjs')} {show(home / 'y')}", "csv"))


if __name__ == "__main__":
    unittest.main()
