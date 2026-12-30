"""Render figure specs to SVG, lint every one, and write INDEX.json and a README gallery beside them.

A figure spec is a Python file that exports FIGURES, a list of dicts with:
  id      kebab-case file stem, also the INDEX.json key
  title   the figure's title
  build   a callable returning (svg_string, alt_text)
  doc     optional: the document the figure belongs to
  anchor  optional: the heading it sits under in that document
Files whose names start with "_" are helpers and are not loaded as specs. Output is deterministic: the same specs
give byte-identical files, so `check` can tell a stale figure from a current one.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib.util
import json
import os
import shlex
import sys
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from .lint import lint

EXAMPLES = Path(__file__).resolve().parent / "examples"
MARK = "Rendered by svgforge from Python specs."  # in every gallery, so a README written by hand is known by its absence
CANVAS = b'preserveAspectRatio="xMidYMid meet" role="img" aria-label="'  # in the first line of every SVG that a Canvas draws
_helpers: set[str] = set()  # modules the last load imported from its specs folder


@dataclass
class BuildResult:
    index: list[dict] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    written: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems and not self.stale


def _is_helper(mod) -> bool:
    """Is this module the project's own, wherever it lies? Python's, svgforge's and installed ones do not change."""
    paths = [Path(p).resolve() for p in (getattr(mod, "__file__", None), *getattr(mod, "__path__", [])) if p]
    fixed = (Path(__file__).resolve().parent, Path(os.__file__).resolve().parent)
    return bool(paths) and not any(f in p.parents or {"site-packages", "dist-packages"} & set(p.parts)
                                   for p in paths for f in fixed)


@contextlib.contextmanager
def _beside(folder: Path):
    """Let a spec import a helper beside it, and remember what that loaded so the next load reads it afresh."""
    before, written = set(sys.modules), sys.dont_write_bytecode
    sys.path.insert(0, str(folder))
    sys.dont_write_bytecode = True  # a cached copy is dated in whole seconds, so it hides a second edit in one second
    try:
        yield
    finally:
        sys.dont_write_bytecode = written
        sys.path.remove(str(folder))
        _helpers.update(name for name in set(sys.modules) - before if _is_helper(sys.modules[name]))


def _draw(folder: Path, make):
    """Call a figure's build function, which may import a helper only as it draws."""
    with _beside(folder):
        return make()


def load_figures(figures_dir: str | Path) -> list[dict]:
    """Import every spec file in a folder, in name order, and return its figures."""
    folder = Path(figures_dir)
    if not folder.is_dir():
        raise FileNotFoundError(f"no figures folder at {folder}")
    out: list[dict] = []
    for name in _helpers:  # a long-running server must read an edited helper, or another folder's, afresh
        sys.modules.pop(name, None)
    _helpers.clear()
    home = folder.resolve()
    with _beside(home):
        for f in sorted(folder.glob("*.py")):
            if f.name.startswith("_"):
                continue
            name = "svgforge_spec_" + hashlib.sha1(str(f.resolve()).encode()).hexdigest()[:12]
            spec = importlib.util.spec_from_file_location(name, f)
            if spec is None or spec.loader is None:
                raise ImportError(f"cannot load {f}")
            mod = importlib.util.module_from_spec(spec)
            sys.modules[name] = mod
            spec.loader.exec_module(mod)
            for fig in getattr(mod, "FIGURES", []):
                missing = [k for k in ("id", "title", "build") if k not in fig]
                if missing:
                    raise ValueError(f"{f.name}: a figure has no {', '.join(missing)}")
                out.append({**fig, "build": partial(_draw, home, fig["build"]), "_spec": f.name})
    seen: dict[str, str] = {}
    for fig in out:
        path = os.path.normpath(f"{fig['id']}.svg")
        if os.path.isabs(path) or Path(path).parts[0] == "..":
            raise ValueError(f"{fig['_spec']}: the figure id {fig['id']!r} leads outside the output folder")
        path = path.casefold()  # Loop.svg and loop.svg are one file on a Mac and on Windows
        if path in seen:
            raise ValueError(f"duplicate figure id {fig['id']!r} in {fig['_spec']} and {seen[path]}")
        seen[path] = fig["_spec"]
    return out


def shown(path: str | Path) -> str:
    """A path as a command should print it, quoted for a shell: relative to the current folder when it sits inside it,
    else as given. Where it steps down into the home folder, ~ stands for everything up to there, so a generated file
    never names the person who built it."""
    rel = os.path.relpath(Path(path).resolve())
    text = str(path) if rel.startswith("..") else rel
    home, parts = os.path.realpath(os.path.expanduser("~")), Path(text).parts
    for i in range(len(parts), 0, -1):  # from the end, so nothing after ~ steps out and back in by name
        if parts[i - 1] != ".." and os.path.realpath(os.path.join(*parts[:i])) == home:
            return "~/" + shlex.quote("/".join(parts[i:])) if parts[i:] else "~"
    return shlex.quote(text)


def build(figures: list[dict], out_dir: str | Path, regenerate: str = "", check: bool = False,
          only: list[str] | None = None) -> BuildResult:
    """Render, lint and write. With `check`, write nothing and list every file that would change."""
    out = Path(out_dir)
    picked = [f for f in figures if not only or f["id"] in only]
    unknown = [i for i in only or [] if i not in {f["id"] for f in figures}]
    if unknown:
        raise ValueError(f"no figure matched {', '.join(unknown)}")
    r = BuildResult()
    files: dict[str, str] = {}
    for fig in picked:
        svg, alt = fig["build"]()
        r.problems += lint(fig["id"], svg)
        files[f"{fig['id']}.svg"] = svg
        r.index.append({"id": fig["id"], "title": fig["title"], "doc": fig.get("doc", ""),
                        "anchor": fig.get("anchor", ""), "file": f"{fig['id']}.svg", "alt": alt,
                        "bytes": len(svg.encode())})
    if not only:  # the index and the gallery describe the whole set, so a partial build leaves them alone
        for name, text, mark in (("INDEX.json", index_json(r.index, regenerate), '"generator": "svgforge"'),
                                 ("README.md", gallery(r.index, regenerate), f"# Figures\n\n{MARK}")):
            old = _lines((out / name).read_bytes()) if (out / name).exists() else b""
            if old.strip() and mark.encode() not in old:
                raise ValueError(f"{out / name} was not written by svgforge, so it is left alone: "
                                 "choose another output folder, or move that file")
            files[name] = text
    listed = (out / "INDEX.json").read_bytes() if (out / "INDEX.json").exists() else b""
    for name in [n for n in files if n.endswith(".svg") and (out / n).exists()]:
        old = (out / name).read_bytes()  # a drawing that no canvas made and the index does not name is a person's own
        if CANVAS not in old and f'"file": {json.dumps(name, ensure_ascii=False)}'.encode() not in listed \
                and _lines(old) != _lines(files[name].encode()):
            raise ValueError(f"{out / name} was not written by svgforge, so it is left alone: "
                             "give the figure another id, or move that file")
    ready = [(out / name, text.encode()) for name, text in files.items()]  # all of it, before the first file changes
    for path, data in ready:
        _emit(path, data, check, r)
    return r


def _lines(data: bytes) -> bytes:
    return data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")


def _emit(path: Path, data: bytes, check: bool, r: BuildResult) -> None:
    if path.exists() and _lines(path.read_bytes()) == _lines(data):  # git may have changed the line ends
        return
    if check:
        r.stale.append(path.name)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    r.written.append(path.name)


def index_json(index: list[dict], regenerate: str) -> str:
    return json.dumps({"generator": "svgforge", "regenerate": regenerate, "count": len(index), "figures": index},
                      indent=2, ensure_ascii=False) + "\n"


def gallery(index: list[dict], regenerate: str) -> str:
    lines = ["# Figures", "",
             f"{MARK} Each SVG is self-contained. Its full description is the `alt` "
             "in `INDEX.json`, and the same text is in the SVG's `<desc>` and `aria-label`, so an agent can read the "
             "figure without looking at it.", ""]
    if regenerate:
        lines += ["```bash", regenerate, "```", ""]
    lines += [f"**{len(index)} figures.**", ""]
    for f in index:
        first = f["alt"].split(". ")[0].rstrip(".")
        where = f" · in {f['doc']}" + (f" under _{f['anchor']}_" if f["anchor"] else "") if f["doc"] else ""
        lines += [f"## {f['title']}", "", f"`{f['id']}`{where}", "", f"![{first}]({f['file']})", "", f"{first}.", ""]
    return "\n".join(lines)
