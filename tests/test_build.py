import json
import tempfile
import unittest
from pathlib import Path

from svgforge import Canvas
from svgforge.build import EXAMPLES, build, load_figures
from svgforge.lint import lint, rules_hit

from . import ROOT

FIX = ROOT / "evals" / "fixtures"


class LintTest(unittest.TestCase):
    def test_each_bad_fixture_hits_its_rule(self):
        golden = json.loads((ROOT / "evals" / "golden.json").read_text())
        for name, want in golden["bad"].items():
            with self.subTest(name=name):
                self.assertEqual(rules_hit(lint(name, (FIX / "bad" / name).read_text())), want)

    def test_a_small_font_size_in_px_is_flagged(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" aria-label="One label.">'
               '<text x="40" y="80" font-size="%s">tiny</text></svg>')
        self.assertEqual(rules_hit(lint("px", svg % "8px")), ["font-floor"])
        self.assertEqual(lint("px", svg % "12px"), [])

    def test_a_small_font_size_in_a_style_is_flagged(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" aria-label="One label.">'
               '<text x="40" y="80" style="%s">tiny</text></svg>')
        for style in ("font-size:8px", "font-family:Arial; font-size: 8px; fill:red"):
            with self.subTest(style=style):
                self.assertEqual(rules_hit(lint("style", svg % style)), ["font-floor"])
        self.assertEqual(lint("style", svg % "font-family:Arial; font-size: 12px"), [])

    def test_a_small_font_size_in_another_unit_or_on_a_group_is_flagged(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" aria-label="One label.">'
               '<g %s><text x="40" y="80" %s>label</text></g></svg>')
        for group, text in (("", 'font-size="8pt"'), ("", 'font-size="0.5em"'), ("", 'font-size="50%"'),
                            ('font-size="8"', ""), ('style="font-size: 8px"', ""), ('font-size="12"', 'font-size=".8em"'),
                            ("", 'style="font: bold 8px/1.4 Arial"'), ("", 'font-size="x-small"')):
            with self.subTest(group=group, text=text):
                self.assertEqual(rules_hit(lint("unit", svg % (group, text))), ["font-floor"])
        for group, text in (("", 'font-size="9pt"'), ("", 'font-size="1em"'), ('font-size="8"', 'font-size="14"'),
                            ("", 'font-size="8" style="font-size: 12px"'), ("", 'style="font: 700 12px/9px Arial"')):
            with self.subTest(group=group, text=text):
                self.assertEqual(lint("unit", svg % (group, text)), [])

    def test_single_quotes_do_not_hide_a_problem(self):
        svg = ("<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 400 100' aria-label=''>"
               "<text x='40' y='80' font-size='8'>tiny</text></svg>")
        self.assertEqual(rules_hit(lint("single", svg)), ["font-floor", "alt", "collapsed"])

    def test_the_words_of_a_figure_are_not_read_as_its_attributes(self):
        c = Canvas(600, 'Why font-size="8" fails')
        svg = c.render(c.finish(c.header()), 'A figure on font-size="8" and aria-label="", two things the lint fails.')
        self.assertEqual(lint("words", svg), [])

    def test_a_number_that_cannot_be_read_does_not_stop_the_lint(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1.2.3 200" aria-label="One label.">'
               '<text x="1.2.3" y="80" font-size="1.2.3">odd</text></svg>')
        self.assertEqual(lint("odd", svg), [])

    def test_missing_alt_text_is_flagged(self):
        alt = "A test figure with one label."
        svg = (FIX / "good" / "minimal.svg").read_text()
        bare = svg.replace(f' aria-label="{alt}"', "").replace(f"<desc>{alt}</desc>", "")
        self.assertNotIn(alt, bare)
        self.assertEqual(rules_hit(lint("bare", bare)), ["alt"])

    def test_every_arrow_and_box_drawing_character_is_flagged(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" aria-label="One label.">'
               '<text x="40" y="80" font-size="12">a %s b</text></svg>')
        for glyph in "\u256d\u256f\u2501\u2503\u2197":  # rounded corners, heavy lines, a diagonal arrow
            with self.subTest(glyph=glyph):
                self.assertEqual(rules_hit(lint("box", svg % glyph)), ["tofu"])
        self.assertEqual(lint("box", svg % "\u00b7 \u2014"), [])

    def test_an_arrow_written_as_a_reference_is_flagged(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 200" aria-label="One label.">'
               '<text x="40" y="80" font-size="12">a %s b</text></svg>')
        for ref in ("&#8594;", "&#x2192;"):
            with self.subTest(ref=ref):
                self.assertEqual(rules_hit(lint("ref", svg % ref)), ["tofu"])
        self.assertEqual(lint("ref", svg % "&amp;"), [])

    def test_equivalent_zero_origins_do_not_hide_canvas_problems(self):
        for rule in ("collapsed", "outside"):
            svg = (FIX / "bad" / f"{rule}.svg").read_text()
            for origin in ("0.0 0", "0 -0", "0e0,+0.0"):
                with self.subTest(rule=rule, origin=origin):
                    variant = svg.replace('viewBox="0 0 ', f'viewBox="{origin} ')
                    self.assertEqual(rules_hit(lint(rule, variant)), [rule])

    def test_a_marker_viewbox_is_not_the_canvas(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-8 -8 416 316" aria-label="One label.">'
               '<defs><marker id="a" viewBox="0 0 10 10"><path d="M 0 0 L 10 5 L 0 10 z"/></marker></defs>'
               '<text x="40" y="80" font-size="12">fine</text></svg>')
        self.assertEqual(lint("marker", svg), [])

    def test_good_fixture_and_examples_pass(self):
        for path in [FIX / "good" / "minimal.svg", *sorted((ROOT / "examples").glob("*.svg"))]:
            with self.subTest(path=path.name):
                self.assertEqual(lint(path.name, path.read_text()), [])


class BuildTest(unittest.TestCase):
    def test_examples_load_in_name_order(self):
        self.assertEqual([f["id"] for f in load_figures(EXAMPLES)], ["loop", "pipeline", "stack"])

    def test_build_is_deterministic_and_idempotent(self):
        figures = load_figures(EXAMPLES)
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            first = build(figures, a, "regen")
            self.assertTrue(first.ok)
            self.assertEqual(sorted(first.written), ["INDEX.json", "README.md", "loop.svg", "pipeline.svg", "stack.svg"])
            build(figures, b, "regen")
            for p in Path(a).iterdir():
                self.assertEqual(p.read_bytes(), (Path(b) / p.name).read_bytes())
            self.assertEqual(build(figures, a, "regen").written, [])

    def test_check_reports_stale_and_writes_nothing(self):
        figures = load_figures(EXAMPLES)
        with tempfile.TemporaryDirectory() as tmp:
            build(figures, tmp, "regen")
            (Path(tmp) / "loop.svg").write_text("<svg/>")
            res = build(figures, tmp, "regen", check=True)
            self.assertEqual(res.stale, ["loop.svg"])
            self.assertFalse(res.ok)
            self.assertEqual((Path(tmp) / "loop.svg").read_text(), "<svg/>")

    def test_a_carriage_return_does_not_leave_a_fresh_build_stale(self):
        figures = [{"id": "one", "title": "t", "build": lambda: ("a\r\nb\rc", "first line\r\nsecond line")}]
        with tempfile.TemporaryDirectory() as tmp:
            build(figures, tmp, "regen")
            self.assertEqual(build(figures, tmp, "regen", check=True).stale, [])

    def test_only_renders_a_subset_and_leaves_the_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = build(load_figures(EXAMPLES), tmp, "regen", only=["loop"])
            self.assertEqual(res.written, ["loop.svg"])
            self.assertFalse((Path(tmp) / "INDEX.json").exists())
            with self.assertRaises(ValueError):
                build(load_figures(EXAMPLES), tmp, "regen", only=["nope"])

    def test_index_records_alt_and_regenerate(self):
        with tempfile.TemporaryDirectory() as tmp:
            build(load_figures(EXAMPLES), tmp, "svgforge demo --out x")
            index = json.loads((Path(tmp) / "INDEX.json").read_text())
            self.assertEqual(index["count"], 3)
            self.assertEqual(index["regenerate"], "svgforge demo --out x")
            self.assertTrue(all(len(f["alt"].split()) >= 80 for f in index["figures"]))

    def test_only_names_an_id_that_does_not_exist(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, "no figure matched lop$"):
            build(load_figures(EXAMPLES), tmp, "regen", only=["loop", "lop"], check=True)

    def test_an_id_that_leads_out_of_the_output_folder_is_refused(self):
        for fid in ("../up", "x/../../up", "/up"):
            with self.subTest(id=fid), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / "a.py").write_text(f"FIGURES = [{{'id': {fid!r}, 'title': 't', 'build': lambda: ('', '')}}]\n")
                with self.assertRaisesRegex(ValueError, "outside the output folder"):
                    load_figures(tmp)

    def test_two_ids_that_differ_in_capitals_only_are_one_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, fid in (("a.py", "Loop"), ("b.py", "loop")):
                (Path(tmp) / name).write_text(f"FIGURES = [{{'id': {fid!r}, 'title': 't', 'build': lambda: ('', '')}}]\n")
            with self.assertRaisesRegex(ValueError, "duplicate figure id"):
                load_figures(tmp)

    def test_a_readme_or_an_index_written_by_hand_is_never_replaced(self):
        for name, text in (("README.md", "# My project\n"), ("INDEX.json", '{"pages": []}\n')):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / name).write_text(text)
                with self.assertRaisesRegex(ValueError, "was not written by svgforge"):
                    build(load_figures(EXAMPLES), tmp, "regen")
                self.assertEqual([(f.name, f.read_text()) for f in Path(tmp).iterdir()], [(name, text)])

    def test_a_readme_that_only_mentions_svgforge_is_never_replaced(self):
        text = "# My project\n\nThe pictures: Rendered by svgforge from Python specs.\n"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "README.md").write_text(text)
            with self.assertRaisesRegex(ValueError, "was not written by svgforge"):
                build(load_figures(EXAMPLES), tmp, "regen")
            self.assertEqual([(f.name, f.read_text()) for f in Path(tmp).iterdir()], [("README.md", text)])

    def test_a_drawing_made_by_hand_is_never_replaced(self):
        figures = load_figures(EXAMPLES)
        name, text = f"{figures[0]['id']}.svg", '<svg xmlns="http://www.w3.org/2000/svg"><title>my own</title></svg>'
        for only in (None, [figures[0]["id"]]):
            with self.subTest(only=only), tempfile.TemporaryDirectory() as tmp:
                (Path(tmp) / name).write_text(text)
                with self.assertRaisesRegex(ValueError, "was not written by svgforge"):
                    build(figures, tmp, "regen", only=only)
                self.assertEqual([(f.name, f.read_text()) for f in Path(tmp).iterdir()], [(name, text)])

    def test_its_own_drawings_are_replaced(self):
        figures = load_figures(EXAMPLES)[:1]
        name = f"{figures[0]['id']}.svg"
        svg, alt = figures[0]["build"]()
        with tempfile.TemporaryDirectory() as tmp:  # a canvas drew it: known without an index, as after a partial build
            (Path(tmp) / name).write_text(svg.replace("</svg>", "<!-- an older version --></svg>"))
            self.assertIn(name, build(figures, tmp, "regen", only=[figures[0]["id"]]).written)
            self.assertEqual((Path(tmp) / name).read_text(), svg)
        texts = ["<svg>one</svg>", "<svg>two</svg>"]  # no canvas drew these: the index names them
        plain = [{"id": "plain", "title": "Plain", "build": lambda: (texts[0], "Plain.")}]
        with tempfile.TemporaryDirectory() as tmp:
            build(plain, tmp, "regen")
            texts.pop(0)
            self.assertIn("plain.svg", build(plain, tmp, "regen").written)
            self.assertEqual((Path(tmp) / "plain.svg").read_text(), "<svg>two</svg>")

    def test_a_build_that_cannot_finish_leaves_every_file_as_it_was(self):
        alts = ["fine"]
        figures = [{"id": "one", "title": "t", "build": lambda: ("<svg/>", alts[-1])}]
        with tempfile.TemporaryDirectory() as tmp:
            build(figures, tmp, "regen")
            before = {f.name: f.read_bytes() for f in Path(tmp).iterdir()}
            alts.append(chr(0xD83D))  # half an emoji, which no file can hold
            with self.assertRaises(ValueError):
                build(figures, tmp, "regen")
            self.assertEqual({f.name: f.read_bytes() for f in Path(tmp).iterdir()}, before)

    def test_duplicate_ids_and_missing_folders_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            spec = "from svgforge import Canvas\nFIGURES = [{'id': 'same', 'title': 't', 'build': lambda: ('', '')}]\n"
            (Path(tmp) / "a.py").write_text(spec)
            (Path(tmp) / "b.py").write_text(spec)
            with self.assertRaises(ValueError):
                load_figures(tmp)
        with self.assertRaises(FileNotFoundError):
            load_figures(ROOT / "no-such-folder")

    def test_a_helper_is_read_again_on_every_load(self):
        spec = "from _common import LABEL\nFIGURES = [{'id': 'one', 'title': LABEL, 'build': lambda: ('', '')}]\n"
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            for folder, label in ((a, "first"), (a, "the second one"), (b, "another folder's")):
                (Path(folder) / "_common.py").write_text(f"LABEL = {label!r}\n")
                (Path(folder) / "one.py").write_text(spec)
                with self.subTest(label=label):
                    self.assertEqual([f["title"] for f in load_figures(folder)], [label])

    def test_helper_files_are_not_specs(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "_common.py").write_text("LABEL = 'shared'\n")
            (Path(tmp) / "one.py").write_text(
                "from _common import LABEL\nFIGURES = [{'id': 'one', 'title': LABEL, 'build': lambda: ('', '')}]\n")
            self.assertEqual([f["title"] for f in load_figures(tmp)], ["shared"])


if __name__ == "__main__":
    unittest.main()
