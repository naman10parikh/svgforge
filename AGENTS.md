# AGENTS.md: how to use svgforge

svgforge draws diagrams as code. A figure is a Python spec; svgforge renders it to a self-contained SVG, the same
bytes on every run, and lint gates keep it legible. This file is the one set of instructions for every coding
agent; Claude Code and Gemini CLI read it through `CLAUDE.md` and `GEMINI.md`.

## What it does

- **Renders** a folder of figure specs into SVGs, plus an `INDEX.json` (each figure's id, title and full prose
  description) and a README gallery.
- **Lints** any SVG: text under 11px or off the canvas (can be missed in other tools' SVGs), glyphs that render as boxes, empty alt text, a
  collapsed canvas, broken XML.
- **Finds and reads** existing figures by their description, so "is there a picture of X?" needs no image.
- **Checks freshness:** `--check` fails when a committed SVG no longer matches its spec.

It calls no model and needs no key. The source is standard-library Python 3.10 or newer.

## The command line (`svgforge`)

Without a clone: `uvx --from git+https://github.com/naman10parikh/svgforge svgforge <command>`. In a clone:
`pip install -e .`, or `PYTHONPATH=src python3 -m svgforge <command>`.

| Command | What it does |
| --- | --- |
| `svgforge build [figures] [--out diagrams] [--only ID ...] [--check] [--json]` | Render every spec, lint each figure, write `INDEX.json` and `README.md`. `--check` writes nothing except a line in the run log, and exits 1 if anything is stale. `--only` leaves `INDEX.json` and the gallery as they were, and names an ID that does not exist. The SVG of a deleted spec is never removed or named; delete it yourself. |
| `svgforge lint FILE.svg ... [--json]` | Run the lint gates on any SVG files. |
| `svgforge demo [--out svgforge-demo]` | Render the three bundled example figures. |
| `svgforge find TERMS ... [--index FILE]` | Search a figure store by title and description; every term must appear. |
| `svgforge show ID [--index FILE]` | Print one figure's record, with its full description and its SVG path. |
| `svgforge route "TASK" [--json]` | Name the skill and the command for a task in plain words. |
| `svgforge runs [--last N]` | Show the run log. |
| `svgforge --help`, `svgforge --version` | Print help or the version, and nothing else. |

Exit codes: 0 success; 1 a lint problem, a stale file or an ID unknown to `show`; 2 a missing folder, index or
file, a duplicate figure id (capitals do not tell two apart), an id that leads out of the output folder, an unknown
`--only` ID, a `README.md` or `INDEX.json` in the output folder that svgforge did not write, or bad arguments. A spec that crashes can also exit 1,
with a traceback. The index
defaults to `$SVGFORGE_INDEX`, else `diagrams/INDEX.json` in the current folder.

## The MCP server (`svgforge-mcp`, stdio)

Start it with `uvx --from git+https://github.com/naman10parikh/svgforge svgforge-mcp`; the root `.mcp.json` does
exactly that. Tools:

- `svgforge_list({index?, doc?})`: one line per figure: id, title, document.
- `svgforge_get({id, index?})`: the figure's record, with the full alt text and the SVG path.
- `svgforge_search({query, index?})`: id and title of each figure whose title or alt text holds every term.
- `svgforge_lint({path} or {svg})`: "OK" or the problems; `isError` is true when a gate fails.
- `svgforge_build({figures, out?, check?})`: one line per figure; it writes figures, the index and the gallery
  only into `out`, and none of them with `check`. Both modes run the spec files as Python code, so never point it at
  a folder you do not trust.

## Skills (`skills/`)

- `draw-a-figure`: a new diagram, from search to spec to a lint-clean SVG that has been looked at.
- `ascii-to-figure`: an ASCII diagram in a document becomes a figure, with every fact kept.
- `figure-review`: lint, freshness, a look at the PNG and an alt-text check, ending in a verdict table.

## Sub-agents (`.claude/agents/`)

- `figure-author`: writes or updates a spec and renders it.
- `figure-critic`: reviews rendered figures and changes nothing.

## How to draw a figure

1. Search the store first (`svgforge find TERMS --index <path to INDEX.json>`); the figure may exist. "no index at"
   means there is no file at that path: check the path, and go on if the project has no store yet. In this
   repository the index is `examples/INDEX.json`.
2. Write the spec in `figures/<id>.py` of the project that needs the figure (the API and the house rules are in
   `AUTHORING.md`). This repository has no `figures/` or `diagrams/`: its only specs are the three examples in
   `src/svgforge/examples/`, built into `examples/`. The tests and evals expect exactly those three.
3. `svgforge build figures --out diagrams` until it prints 0 problems.
4. Render a PNG and read it: `cairosvg diagrams/<id>.svg -o /tmp/<id>.png --output-width 1600`, or any SVG-to-PNG
   tool. svgforge does not install one. If none is available, say the figure was not looked at and do not commit it.
5. When you are asked to commit, put the spec, the SVG, `INDEX.json` and the gallery in one commit.

## House rules (a figure that breaks one is not done)

One accent per figure; no typed arrows or box-drawing characters in text; no text under 11px; card bodies of three
lines or fewer; an alt text of 80 to 200 words naming every element and relation; nothing dropped when a figure
replaces an old diagram. Details: `AUTHORING.md`.

"0 problems" does not prove these rules. The lint does not check the number of accents, the card length, the alt
text length, overlaps or dropped facts. Its `outside` rule tests only the point where each text is placed, so a long
label can still run off the edge. Check these yourself in the PNG and the alt text.

## Verify a change

```bash
python3 -m unittest && python3 evals/run.py
```

Run everything from the repository root. For a bug, first add a test in `tests/` that fails without your fix. The
`examples-current` eval fails on a stale file. If it does, check that you meant to change those drawings, rebuild with
`PYTHONPATH=src python3 -m svgforge build src/svgforge/examples --out examples`, then render and read the PNGs.

To add a lint rule, a command, an MCP tool or a skill, follow "Extending it" in `docs/README.md`. Two counts are easy
to miss: a new MCP tool also changes the tool count in `tests/test_surfaces.py`, and a new fixture changes the
`19 passed` line in `README.md`.

## What not to do

- Do not delete a folder you did not make. Put scratch files in a new folder from `mktemp -d`, because other sessions share `$TMPDIR`.
- Do not write or edit SVG XML by hand. Change the spec and rebuild. The one exception is the lint fixtures in
  `evals/fixtures/`, which have no spec.
- Do not edit `assets/*.svg`, `docs/index.html` or the text between `fleet:` markers in `README.md`. The SVGs and the
  page are generated by `tools/fleet/kit.py`, which is not in this repository. Say what needs to change instead.
- Do not type arrows into labels; draw them with `Canvas.arrow()` or `Canvas.seq()`.
- Do not drop a fact when converting a diagram. Put it in the figure or in the alt text.
- Do not commit a figure you have not looked at as a picture.
- Do not add external fonts, images or scripts to an SVG.
- Do not add a model call or a key. svgforge is deterministic.
- Do not push a `v*` tag unless you are asked to. `release.yml` publishes a GitHub release at once. It runs no tests
  and does not check the tag against `__version__` in `src/svgforge/__init__.py`.

## The harness

- `.claude/settings.json` wires the Claude Code hooks: `hooks/svg_lint_hook.py` lints an `.svg` after a Write or Edit,
  and two guards in `.claude/hooks/` run before a tool call. `block-dangerous-commands.cjs` refuses `--force` pushes,
  `git reset --hard` and similar commands; `protect-secrets.cjs` refuses the file tools and common shell commands on
  `.env` and key files. Both need `node`, and both only match text patterns: `git push --force-with-lease`,
  `git push origin +branch` and a script that opens `.env` still get through. Do not do those either, unless you are
  asked to.
- If you change a guard, run `node --test .claude/hooks/check-guards.mjs`.
- `hooks/hooks.json` is the hook the plugin ships. It holds the lint hook only, not the guards.

Memory: `memory/MEMORY.md` (start here) and `memory/LEARNINGS.md` (rules from past mistakes); search them with
`python3 scripts/memory_search.py "<query>"`.
