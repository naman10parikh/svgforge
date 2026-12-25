@AGENTS.md

# svgforge: notes for Claude Code

- **The hook.** `.claude/settings.json` runs `hooks/svg_lint_hook.py` after every Write or Edit. When you write an
  `.svg` that fails a lint gate it exits 2 and shows you the problems. A file in `evals/fixtures/bad/` is meant to
  fail: leave it broken if the hook names only the rule mapped to it in `evals/golden.json`. The hook does not run on
  files that `svgforge build` writes; the build lints those.
- **The MCP server.** `.mcp.json` runs the server from GitHub through `uvx`. To try your local changes, start
  Claude Code with `claude --mcp-config .mcp.dev.json`, which adds a server named `svgforge-dev` that runs from `src/` against
  `examples/INDEX.json`. Start it in the repository root, because those paths are relative. Test your change with its
  tools; the `svgforge` server runs the published code.
- **Sub-agents.** Hand a new figure to `figure-author` and a review to `figure-critic`; the critic changes nothing.
- **Push** only when you are asked to, and run the checks under "Verify a change" first.
- **Code style.** Standard library only in `src/` (the `e2b` package is optional and used only by `sandbox/`), named
  functions over clever ones, files under 400 lines (`src/svgforge/canvas.py` is just over; do not split it only for this).
- **No model ID anywhere.**
