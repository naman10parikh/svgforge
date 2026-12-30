import tempfile
import unittest
from pathlib import Path

from svgforge.build import load_figures

SPEC = """import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "shared"))
from brand import LABEL

FIGURES = [{'id': 'one', 'title': LABEL, 'build': lambda: ('', '')}]
"""


class SharedHelperTest(unittest.TestCase):
    """One process, such as the MCP server, builds again after a helper changed: it must draw from the new helper."""

    def test_a_helper_in_another_folder_is_read_again(self):
        with tempfile.TemporaryDirectory() as tmp:
            figures, shared = Path(tmp) / "figures", Path(tmp) / "shared"
            figures.mkdir()
            shared.mkdir()
            (figures / "one.py").write_text(SPEC)
            for label in ("first", "the second one"):
                (shared / "brand.py").write_text(f"LABEL = {label!r}\n")
                with self.subTest(label=label):
                    self.assertEqual([f["title"] for f in load_figures(figures)], [label])

    def test_two_edits_of_one_size_in_one_second_are_both_read(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "one.py").write_text(
                "from _common import LABEL\nFIGURES = [{'id': 'one', 'title': LABEL, 'build': lambda: ('', '')}]\n")
            for label in ("first", "other", "third"):
                (Path(tmp) / "_common.py").write_text(f"LABEL = {label!r}\n")
                with self.subTest(label=label):
                    self.assertEqual([f["title"] for f in load_figures(tmp)], [label])


if __name__ == "__main__":
    unittest.main()
