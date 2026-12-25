import tempfile
import unittest
from pathlib import Path

from svgforge.build import build, load_figures

SPEC = """def draw():
    from _late import LABEL
    return '', LABEL


FIGURES = [{'id': 'one', 'title': 't', 'build': draw}]
"""


class LateHelperTest(unittest.TestCase):
    def test_a_build_function_may_import_a_helper_as_it_draws(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "one.py").write_text(SPEC)
            for label in ("first", "the second one"):  # the second load must read the edited helper
                (Path(tmp) / "_late.py").write_text(f"LABEL = {label!r}\n")
                with self.subTest(label=label):
                    res = build(load_figures(tmp), Path(tmp) / "out")
                    self.assertEqual([f["alt"] for f in res.index], [label])


if __name__ == "__main__":
    unittest.main()
