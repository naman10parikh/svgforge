"""Rules that hold for every input, each tried on a thousand or more from a fixed seed. A failure prints the input."""

import io
import itertools
import json
import os
import random
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from xml.sax.saxutils import escape

from svgforge import mcp_server, runlog
from svgforge.build import build, load_figures, shown
from svgforge.lint import lint, rules_hit

ARROW, HALF = chr(0x2192), chr(0xD83D)  # a glyph that renders as a box; half an emoji, which no file can hold
TICKS = itertools.count(1)
CUTS = f"a{chr(0x2028)}b{chr(0x2029)}c{chr(0x85)}d"  # characters at which some readers wrongly end a line
WORDS = ["", " ", "a", "two words", "x" * 3000, "0", "-1", "NaN", "toString", "it's", 'say "so"', "Straße", "план", "図",
         "مخطط", chr(0x1F600) * 3, "a\tb\nc", CUTS, "$(id); # * &", "a`b", "~", "a & b < c > d",
         'font-size="8"', 'aria-label=""', "<desc", "&#8594;"]


def a_line(rnd, n):
    """One line for the MCP server and the answer it must get: an id with False (fine), True (tool failed) or a code."""
    word, method, call = rnd.choice(WORDS), rnd.choice(["ping", "tools/list", "initialize"]), {"method": "tools/call"}
    odd, none = rnd.choice([12, True, "x", [1]]), rnd.choice([None, True, [], {}])
    rid = {"id": rnd.choice([n, -n, 0, n / 8, 10**40 + n, word, HALF])}
    msg, outcome = rnd.choice([
        ({**rid, "method": method}, False), ({**rid, "method": word}, -32601), ({**rid, **call}, True),
        ({**rid, **call, "params": {"name": rnd.choice([word, CUTS, HALF, none])}}, True),
        ({**rid, **call, "params": {"name": "svgforge_lint", "arguments": rnd.choice([odd, {"svg": word}])}}, True),
        ({**rid, "method": rnd.choice([method, "tools/call"]), "params": odd}, -32602),
        ({"method": rnd.choice([word, method, "tools/call", "notifications/cancelled"])}, None),  # a notification
        ({**rid, "method": rnd.choice([12, none])}, -32600), (rnd.choice([12, -0.5, word, none]), -32600),
        ({"id": rnd.choice([none, float("inf"), float("nan")]), "method": method}, -32600)])
    text = json.dumps(msg, ensure_ascii=False, separators=rnd.choice([(", ", ": "), (",\r", ":")]))
    line = (json.dumps(msg) if HALF in text else text).replace("Infinity", "1e999").encode()
    if rnd.random() < 0.05:
        line, outcome = rnd.choice([b"[" + line[:-1], line + b"\xff", b"9" * 5000, b"[" * 100_000]), -32700
    want = [] if outcome is None else [(None if outcome in (-32600, -32700) else msg["id"], outcome)]
    if outcome != -32700 and rnd.random() < 0.1:  # several messages in one line: one line of answers, or none
        line, want = b"[" + b",".join([line] * 3) + b"]", [want * 3] if want else []
    return line, want


def answers(line):
    """What the server says to one line and then to a ping, so that a server that stopped is seen."""
    stdin, out = io.TextIOWrapper(io.BytesIO(line + b'\n{"id": "after", "method": "ping"}\n')), io.StringIO()
    with mock.patch.object(sys, "stdin", stdin), mock.patch.object(sys, "stdout", out):
        mcp_server.main([])
    replies = [json.loads(row) for row in out.getvalue().split("\n")[:-1]]

    def told(r):
        return (r["id"], r["error"]["code"] if "error" in r else r["result"].get("isError", False))
    return [[told(x) for x in r] if isinstance(r, list) else told(r) for r in replies]


def a_picture(rnd):
    """One SVG in a spelling that XML allows, and the rules its picture breaks."""
    q, ns, sep, alt = rnd.choice("'\""), rnd.choice(["", "s:"]), rnd.choice([" ", ",", " , "]), rnd.choice(WORDS)
    size, small = rnd.choice([("8", 1), ("8px", 1), (" 10.9 ", 1), ("11", 0), ("12.5px", 0), ("2em", 0), ("1.2.3", 0),
                              ("8pt", 1), ("9pt", 0), (".5em", 1), ("60%", 1), ("1.1rem", 0), ("0.1in", 1), ("x-small", 1)])
    tall, short = rnd.choice([("50", 1), ("119.5", 1), ("120", 0), ("900", 0), ("1.2.3", 0)])
    words, drawn, told = rnd.choice(WORDS) + rnd.choice(["", ARROW]), rnd.randrange(9), rnd.choice(["", "desc", "root"])

    def tag(name, kv, body):
        attrs = "".join(f" {k}{rnd.choice(['=', ' = '])}{q}{escape(v, {q: f'&#{ord(q)};'})}{q}" for k, v in kv.items())
        return f"<{ns}{name}{attrs}>{body}</{ns}{name} >" if body else f"<{ns}{name}{attrs}/>"
    look = {"style": f"fill:red; font-size: {size}"} if size != "8" and rnd.random() < 0.5 else {"font-size": size}
    group = rnd.random() < 0.3  # the size stands on a group, and the text inherits it
    spelled = rnd.choice([escape(words), f"<![CDATA[{words}]]>", "".join(f"&#{ord(c)};" for c in words)])
    text = tag("text", {"x": "40", "y": "30", "data-font-size": "8", "data-note": f"{ARROW} > b", **({} if group else look)}, spelled)
    text = tag("g", look, text) if group else text
    note = rnd.choice(["", f'<!-- <text x="9" y="999" font-size="8">{ARROW}</text><desc></desc> aria-label="" -->'])
    body = [note, text if drawn else "", tag("desc", {"id": "d"}, escape(alt)) if told == "desc" else ""]
    root = {f"xmlns{':s' if ns else ''}": "http://www.w3.org/2000/svg", "viewBox": sep.join(["0", "0", "400", tall])}
    svg = tag("svg", {**root, "aria-label": alt} if told == "root" else root, "".join(rnd.sample(body, 3)) + "\n")
    if rnd.random() < 0.1:
        return svg[: rnd.randrange(len(svg))] + rnd.choice(["", HALF]), ["xml"]
    broken = {"font-floor": drawn and small, "no-text": not drawn, "tofu": drawn and ARROW in words,
              "alt": not told or not alt.strip(), "collapsed": short}
    return svg, [rule for rule, hit in broken.items() if hit]


def reached(given):
    """The folder a shell finds through this path as a generated file prints it, and if that names the home folder."""
    text = shown(given)
    (path,) = shlex.split(text)
    return Path(os.path.expanduser(path) if text[0] == "~" else path).resolve(), "ann-lee" in text


def files(folder):
    return {str(f.relative_to(folder)): f.read_bytes() for f in Path(folder).rglob("*") if f.is_file()}


def a_figure(rnd, fid, half=0.0):
    words = [w for w in WORDS if len(w) < 99]
    return {"id": fid, "doc": rnd.choice(["", "docs/a.md"]), "anchor": rnd.choice(words), "title": rnd.choice(words),
            "svg": f"<svg>{fid} {rnd.choice(words)}</svg>",
            "alt": f"{rnd.choice(words)}. {rnd.choice(words)}" + HALF * (rnd.random() < half)}


def loaded(folder, figures):
    """The figures as a spec file gives them."""
    folder.mkdir(exist_ok=True)
    rows = "".join(f"dict({f!r}, build=lambda: ({f['svg']!r}, {f['alt']!r})),\n" for f in figures)
    (folder / "spec.py").write_text(f"FIGURES = [{rows}]\n", encoding="utf-8")
    os.utime(folder / "spec.py", ns=(0, next(TICKS) * 10**9))  # Python reads a file again only when its time changed
    return load_figures(folder)


class RulesTest(unittest.TestCase):
    def holds(self, rule, given, want):
        try:
            self.assertEqual(rule(given), want)
        except Exception as exc:
            self.fail(f"{exc!r:.600}\nbroken by the input {given!r:.900}")

    def test_every_request_gets_one_answer_under_its_own_id_and_the_server_goes_on(self):
        rnd, calls = random.Random(1), 0
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"SVGFORGE_RUNLOG": f"{tmp}/log"}):
            for n in range(1000):
                line, want = a_line(rnd, n)
                self.holds(answers, line, [*want, ("after", False)])
                calls += sum(outcome is True for x in want for _, outcome in (x if isinstance(x, list) else [x]))
            self.assertEqual(len(runlog.tail(9999)), calls)  # the log holds one row a call, whatever the call says

    def test_a_picture_gets_the_same_verdict_however_its_xml_is_written_and_whatever_its_words_say(self):
        rnd = random.Random(2)
        for _ in range(1200):
            self.holds(lambda svg: rules_hit(lint("x", svg)), *a_picture(rnd))

    def test_a_printed_path_leads_a_shell_to_the_same_folder_and_never_names_the_home_folder(self):
        rnd, names = random.Random(3), [w for w in WORDS if w.strip() and len(w) < 99]
        self.addCleanup(os.chdir, os.getcwd())
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"HOME": f"{tmp}/ann-lee"}):
            home = Path(tmp, "ann-lee").resolve()
            (home / "proj").mkdir(parents=True)
            (home / "link").symlink_to(home.parent)  # it leads out of the home folder
            for _ in range(1000):
                os.chdir(rnd.choice([home, home / "proj", home.parent]))
                base = rnd.choice([home, home / "proj", home / "link", home.parent, Path.cwd()])
                goal = base.joinpath(*rnd.choices(names, k=rnd.randrange(3)))
                given = rnd.choice([str(goal), os.path.relpath(goal), f"{goal}/../{goal.name}"])
                self.holds(reached, given, (Path(given).resolve(), False))

    def test_a_build_changes_only_files_that_svgforge_made_and_a_refused_one_changes_nothing(self):
        rnd, built = random.Random(4), 0
        ids = ["a", "Loop", "loop", "sp ace", "x/in", "README", "план", "../up", "x/../../up", "../out2/a", "a/../a"]
        for _ in range(1000):
            with tempfile.TemporaryDirectory() as tmp:
                out, specs = Path(tmp, "work", "out"), Path(tmp, "specs")
                out.mkdir(parents=True)
                hand = {"up.svg": "mine", "README.md": "mine", "out/notes.md": "mine"}
                hand.update({f"out/{name}": "# mine\n" for name in ("README.md", "INDEX.json") if rnd.random() < 0.2})
                for name, text in hand.items():
                    Path(tmp, "work", name).write_text(text)
                if len(hand) == 3 and rnd.random() < 0.5:  # a second build over the files of a first one
                    build(loaded(specs, [a_figure(rnd, "a")]), out)
                some = rnd.sample(ids[:7] if rnd.random() < 0.6 else ids, rnd.randrange(1, 4))
                figures, check = [a_figure(rnd, fid, 0.05) for fid in some], rnd.random() < 0.2
                before = files(Path(tmp, "work"))
                try:
                    res = build(loaded(specs, figures), out, check=check)
                except ValueError:
                    res = None
                after = files(Path(tmp, "work"))
                for name, text in hand.items():
                    self.assertEqual(after[name], text.encode(), (name, figures))
                if res is None or check:
                    self.assertEqual(after, before, figures)
                    continue
                built += 1
                self.assertTrue(all(name in before or name.startswith("out/") for name in after), figures)
                for fig in figures:
                    want = fig["svg"].encode()
                    self.assertEqual((out / f"{fig['id']}.svg").read_bytes(), want, figures)
        self.assertGreater(built, 300)

    def test_a_check_says_current_only_when_every_file_is_what_a_build_would_write(self):
        rnd, seen, ids = random.Random(6), {True: 0, False: 0}, ["one", "two", "three"]
        for _ in range(1000):
            with tempfile.TemporaryDirectory() as tmp:
                out, fresh, specs = Path(tmp, "out"), Path(tmp, "fresh"), Path(tmp, "specs")
                figures = [a_figure(rnd, fid) for fid in ids]
                build(loaded(specs, figures), out, "again")
                name = rnd.choice(["one.svg", "two.svg", "three.svg", "INDEX.json", "README.md"])
                change, data = rnd.choice(["none", "file", "gone", "spec", "typo"]), (out / name).read_bytes()
                if change == "file":
                    at = rnd.randrange(len(data))
                    (out / name).write_bytes(data[:at] + rnd.choice([b"", b"\xff", b"x", b"\n"]) + data[at + 1:])
                elif change == "gone":
                    (out / name).unlink()
                elif change == "spec":
                    rnd.choice(figures)[rnd.choice(["title", "doc", "anchor", "svg", "alt"])] += rnd.choice(["", " more"])
                made = loaded(specs, figures)
                build(made, fresh, "again")
                same = files(out) == files(fresh) and change != "typo"
                asked = [*rnd.sample(ids, 2), "thre"] if change == "typo" else None
                try:
                    current = not build(made, out, "again", check=True, only=asked).stale
                except ValueError:
                    current = False
                self.assertEqual(current, same, (change, name, figures))
                seen[current] += 1
        self.assertGreater(min(seen.values()), 100)
