"""The command line, the MCP server, the hook and the router, each run as a stranger would run it."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from svgforge import __version__, runlog
from svgforge.route import route
from svgforge.store import search

from . import ROOT

FIX = ROOT / "evals" / "fixtures"


def run(args, stdin="", env_extra=None):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "SVGFORGE_RUNLOG": "off", **(env_extra or {})}
    return subprocess.run([sys.executable, *args], input=stdin, capture_output=True, text=True, env=env, cwd=ROOT,
                          timeout=120)


class CliTest(unittest.TestCase):
    def test_help_and_version_do_nothing_else(self):
        out = run(["-m", "svgforge", "--help"])
        self.assertEqual(out.returncode, 0)
        self.assertIn("usage: svgforge", out.stdout)
        self.assertEqual(run(["-m", "svgforge", "--version"]).stdout.strip(), f"svgforge {__version__}")
        self.assertIn("usage: svgforge-mcp", run(["-m", "svgforge.mcp_server", "--help"]).stdout)

    def test_demo_writes_three_figures_and_logs_the_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / "runs.jsonl"
            out = run(["-m", "svgforge", "demo", "--out", f"{tmp}/demo"], env_extra={"SVGFORGE_RUNLOG": str(log)})
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(sorted(p.name for p in Path(tmp, "demo").glob("*.svg")),
                             ["loop.svg", "pipeline.svg", "stack.svg"])
            row = json.loads(log.read_text().splitlines()[-1])
            self.assertEqual((row["cmd"], row["outcome"], row["figures"]), ("demo", "ok", 3))

    def test_lint_exit_codes(self):
        self.assertEqual(run(["-m", "svgforge", "lint", str(FIX / "good" / "minimal.svg")]).returncode, 0)
        bad = run(["-m", "svgforge", "lint", str(FIX / "bad" / "tofu.svg")])
        self.assertEqual(bad.returncode, 1)
        self.assertIn("[tofu]", bad.stdout)

    def test_find_and_show_read_the_index(self):
        index = str(ROOT / "examples" / "INDEX.json")
        self.assertEqual(run(["-m", "svgforge", "find", "clockwise", "--index", index]).stdout.split("\t")[0], "loop")
        shown = json.loads(run(["-m", "svgforge", "show", "stack", "--index", index]).stdout)
        self.assertEqual(shown["id"], "stack")
        self.assertEqual(run(["-m", "svgforge", "show", "nope", "--index", index]).returncode, 1)

    def test_a_spec_that_exits_is_an_error_and_leaves_the_server_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "one.py").write_text("import sys\nsys.exit(0)\n")
            out = run(["-m", "svgforge", "build", tmp, "--out", f"{tmp}/out", "--check"])
            self.assertEqual(out.returncode, 2)
            self.assertIn("a spec called exit(0)", out.stderr)
            msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "svgforge_build", "arguments": {"figures": tmp, "out": f"{tmp}/out"}}},
                    {"jsonrpc": "2.0", "id": 2, "method": "ping"}]
            out = run(["-m", "svgforge.mcp_server"], stdin="\n".join(json.dumps(m) for m in msgs))
            replies = [json.loads(x) for x in out.stdout.splitlines()]
            self.assertEqual([r["id"] for r in replies], [1, 2])
            self.assertTrue(replies[0]["result"]["isError"])

    def test_a_missing_index_is_a_clear_error(self):
        out = run(["-m", "svgforge", "find", "x", "--index", "no/such/INDEX.json"])
        self.assertEqual(out.returncode, 2)
        self.assertIn("no index at", out.stderr)

    def test_the_run_log_reads_back_a_row_with_a_line_separator_or_half_an_emoji_in_it(self):
        separators = f"a{chr(0x2028)}b{chr(0x2029)}c{chr(0x85)}d"
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"SVGFORGE_RUNLOG": f"{tmp}/log"}):
            for cmd in (separators, chr(0xD83D), "lint"):
                runlog.append(cmd, 0.0, "ok")
            self.assertEqual([row["cmd"] for row in runlog.tail()], [separators, "?", "lint"])


    def test_the_last_0_runs_are_none(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"SVGFORGE_RUNLOG": f"{tmp}/log"}):
            for cmd in "abc":
                runlog.append(cmd, 0.0, "ok")
            self.assertEqual([[row["cmd"] for row in runlog.tail(n)] for n in (0, 2, 9)], [[], ["b", "c"], ["a", "b", "c"]])

    def test_find_reads_capitals_as_a_person_does(self):
        figures = [{"id": "road", "title": "Die Straße", "alt": ""}]
        self.assertEqual([search(figures, q) for q in ("STRASSE", "strasse", "straße")], [figures] * 3)


class McpTest(unittest.TestCase):
    def ask(self, *msgs):
        out = run(["-m", "svgforge.mcp_server"], stdin="\n".join(json.dumps(m) for m in msgs))
        return {r.get("id"): r for r in (json.loads(x) for x in out.stdout.splitlines() if x.strip())}

    def test_handshake_tools_and_calls(self):
        index = str(ROOT / "examples" / "INDEX.json")
        r = self.ask(
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
             "params": {"name": "svgforge_get", "arguments": {"id": "pipeline", "index": index}}},
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
             "params": {"name": "svgforge_search", "arguments": {"query": "gate", "index": index}}},
            {"jsonrpc": "2.0", "id": 5, "method": "ping"},
            {"jsonrpc": "2.0", "id": 6, "method": "no/such"},
        )
        self.assertEqual(r[1]["result"]["protocolVersion"], "2025-11-25")
        self.assertEqual(len(r[2]["result"]["tools"]), 5)
        record = json.loads(r[3]["result"]["content"][0]["text"])
        self.assertTrue(record["alt"].startswith("A left-to-right pipeline"))
        self.assertIn("pipeline", r[4]["result"]["content"][0]["text"])
        self.assertEqual(r[5]["result"], {})
        self.assertEqual(r[6]["error"]["code"], -32601)

    def test_a_line_that_is_no_request_gets_an_error_and_the_server_goes_on(self):
        words = f"a{chr(0x2028)}b{chr(0x2029)}c"  # sent as they are, not escaped: only a newline ends a line
        lines = ["null", "12", "[]", '{"jsonrpc": "2.0", "id": 1, "method": "tools/call"}',
                 '{"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "toString"}}',
                 '{"jsonrpc": "2.0", "id": 3, "method": "toString"}',
                 '{"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "%s"}}' % words,
                 '{"jsonrpc": "2.0", "method": "notifications/cancelled", "params": {"requestId": 4}}',
                 '{"jsonrpc": "2.0", "id": 5, "method": "tools/list"}']
        out = run(["-m", "svgforge.mcp_server"], stdin="\n".join(lines))
        replies = [json.loads(x) for x in out.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [None, None, None, 1, 2, 3, 4, 5], out.stderr)
        self.assertEqual([r["error"]["code"] for r in replies if "error" in r], [-32600, -32600, -32600, -32601])
        self.assertTrue(all(replies[i]["result"]["isError"] for i in (3, 4, 6)))
        self.assertIn(repr(words), replies[6]["result"]["content"][0]["text"])
        self.assertEqual(len(replies[7]["result"]["tools"]), 5)

    def test_a_line_that_cannot_be_read_does_not_stop_the_server(self):
        half = json.dumps({"id": 2, "method": "tools/call", "params": {"name": chr(0xD83D)}})  # half an emoji
        lines = [b'{"id": 1, "method": "initialize", "params": "x"}', b"\xff", b"9" * 5000, b"[" * 100_000,
                 half.encode(), b'{"id": 3, "method": "ping"}']
        with tempfile.TemporaryDirectory() as tmp:
            env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "SVGFORGE_RUNLOG": f"{tmp}/runs.jsonl"}
            out = subprocess.run([sys.executable, "-m", "svgforge.mcp_server"], input=b"\n".join(lines),
                                 capture_output=True, env=env, timeout=120)
        replies = [json.loads(x) for x in out.stdout.splitlines()]
        self.assertEqual([r["id"] for r in replies], [1, None, None, None, 2, 3], out.stderr)
        self.assertEqual([r["error"]["code"] for r in replies if "error" in r], [-32602, -32700, -32700, -32700])
        self.assertTrue(replies[4]["result"]["isError"])

    def test_several_requests_in_one_line_get_their_answers_in_one_line(self):
        ping, note = {"jsonrpc": "2.0", "id": 1, "method": "ping"}, {"jsonrpc": "2.0", "method": "notifications/initialized"}
        out = run(["-m", "svgforge.mcp_server"], stdin="\n".join(json.dumps(m) for m in (
            [ping, note, {**ping, "id": 2}], [note], [12], {**ping, "id": 3})))
        first, bad, last = [json.loads(x) for x in out.stdout.splitlines()]
        self.assertEqual([(r["id"], r["result"]) for r in first], [(1, {}), (2, {})])
        self.assertEqual([(r["id"], r["error"]["code"]) for r in bad], [(None, -32600)])
        self.assertEqual(last["id"], 3)

    def test_build_tool_check_mode_writes_nothing(self):
        r = self.ask({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
            "name": "svgforge_build", "arguments": {"figures": "src/svgforge/examples", "out": "examples", "check": True}}})
        self.assertFalse(r[1]["result"]["isError"], r[1]["result"]["content"][0]["text"])


class McpStdoutTest(unittest.TestCase):
    def test_a_spec_that_prints_does_not_break_the_stream(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "one.py").write_text("print('a debug line')\nFIGURES = []\n")
            msg = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {
                "name": "svgforge_build", "arguments": {"figures": tmp, "out": f"{tmp}/out"}}}
            out = run(["-m", "svgforge.mcp_server"], stdin=json.dumps(msg))
            self.assertNotIn("a debug line", out.stdout)
            self.assertIn("a debug line", out.stderr)
            self.assertEqual(json.loads(out.stdout)["id"], 1)


class HookTest(unittest.TestCase):
    def fire(self, path):
        payload = {"tool_name": "Write", "tool_input": {"file_path": str(path)}}
        return run([str(ROOT / "hooks" / "svg_lint_hook.py")], stdin=json.dumps(payload))

    def test_a_bad_svg_is_reported_to_the_agent(self):
        out = self.fire(FIX / "bad" / "font-floor.svg")
        self.assertEqual(out.returncode, 2)
        self.assertIn("[font-floor]", out.stderr)

    def test_good_svgs_and_other_files_pass(self):
        self.assertEqual(self.fire(FIX / "good" / "minimal.svg").returncode, 0)
        self.assertEqual(self.fire(ROOT / "README.md").returncode, 0)
        self.assertEqual(run([str(ROOT / "hooks" / "svg_lint_hook.py")], stdin="not json").returncode, 0)


class RouteTest(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(route("turn this ASCII diagram into a figure")["skill"], "ascii-to-figure")
        self.assertEqual(route("review this figure, the labels overlap")["skill"], "figure-review")
        self.assertEqual(route("is there an existing figure of the release flow")["route"], "find")
        self.assertEqual(route("draw a picture of our deploy pipeline")["route"], "draw")
        self.assertEqual(route("something unrelated")["route"], "draw")


if __name__ == "__main__":
    unittest.main()
