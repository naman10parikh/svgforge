"""The lint gates: the legibility floor, enforced mechanically on every figure.

Each problem is a string "<figure>: [<rule>] <what is wrong>". The rules:
  xml        not well-formed XML
  font-floor a font-size below T.MIN_FONT
  no-text    no <text> nodes at all
  tofu       a text node holds a glyph that renders as a box in strict renderers
  alt        an empty aria-label or <desc>, or neither one present
  collapsed  a canvas shorter than 120px
  outside    a text node placed outside the canvas
A font size counts in any unit, also when it comes from a group around the text; one set in a <style> block does not.
The text rules read svgforge's own output (x and y come first on every <text>); the others work on any SVG.
"""

from __future__ import annotations

import math
import re
import xml.etree.ElementTree as ET

from .tokens import RISKY_GLYPHS, T

RULES = ("xml", "font-floor", "no-text", "tofu", "alt", "collapsed", "outside")


def _px(value: str) -> float:
    """A length in pixels; NaN, which fails every comparison below, for another unit or for no number at all."""
    try:
        return float(value.strip().removesuffix("px"))
    except ValueError:
        return math.nan


# pixels in one unit, and in the two size names that fall below the floor
UNITS = {"": 1, "px": 1, "pt": 4 / 3, "pc": 16, "in": 96, "cm": 96 / 2.54, "mm": 96 / 25.4}
NAMES = {"xx-small": 9.0, "x-small": 10.0, "small": 13.0, "medium": 16.0, "large": 18.0}


def _own_size(el: ET.Element) -> str:
    """The font size this element sets itself, as written, or "". A style wins over an attribute."""
    size = el.get("font-size", "")
    for short, value in re.findall(r"(?:^|;)\s*font(-size)?\s*:\s*([^;]*)", el.get("style", "")):
        if not short:  # font: bold 8px/1.4 Arial
            value = m.group() if (m := re.search(r"[\d.]+(?:px|pt|pc|in|cm|mm|r?em|%)", value)) else ""
        size = value.replace("!important", "") or size
    return size.strip().lower()


def _font_sizes(root: ET.Element) -> list[tuple[float, str]]:
    """The size in pixels of every text element, and the words that set it."""
    out, todo, rem = [], [(root, 16.0, "")], 16.0
    while todo:
        el, px, words = todo.pop()
        own = _own_size(el)
        m = re.fullmatch(r"\+?(\d+\.?\d*|\.\d+)\s*(px|pt|pc|in|cm|mm|r?em|%|)", own)
        if m:
            unit, words = m.group(2), own
            px = float(m.group(1)) * (UNITS.get(unit) or {"em": px, "%": px / 100, "rem": rem}[unit])
        elif own in NAMES:
            px, words = NAMES[own], own
        if el is root:
            rem = px
        if el.tag.rpartition("}")[2] in ("text", "tspan", "textPath"):
            out.append((px, words))
        todo += [(child, px, words) for child in reversed(el)]
    return out


def lint(fid: str, svg: str) -> list[str]:
    """Every problem in one SVG string; an empty list means it passes."""
    problems: list[str] = []
    try:
        root = ET.fromstring(svg)
    except (ET.ParseError, UnicodeEncodeError) as exc:  # the second: half an emoji, which no file can hold
        return [f"{fid}: [xml] not well-formed XML: {exc}"]

    # Read the parsed picture, not the source: single quotes, a comment or the words of a label change nothing in it.
    nodes = [(el.tag.rpartition("}")[2], el) for el in root.iter()]
    texts = [el for tag, el in nodes if tag == "text"]
    for px, size in _font_sizes(root):
        if px < T.MIN_FONT - 1e-6:
            problems.append(f"{fid}: [font-floor] font-size {size} below the {T.MIN_FONT:g}px floor")
            break
    if not texts:
        problems.append(f"{fid}: [no-text] no text nodes")
    for el in texts:
        body = "".join(el.itertext())
        bad = sorted(set(body) & RISKY_GLYPHS)
        if bad:
            problems.append(f"{fid}: [tofu] text node holds {''.join(bad)!r} in {body[:48]!r}: "
                            "draw the arrow with Canvas.arrow() or use Canvas.seq()")
            break
    alts = [el.get("aria-label", "") for _, el in nodes if "aria-label" in el.attrib]
    alts += ["".join(el.itertext()) for tag, el in nodes if tag == "desc"]
    if not alts or not all(alt.strip() for alt in alts):
        problems.append(f"{fid}: [alt] missing or empty aria-label or desc")
    # the root's own viewBox: a <marker> or <symbol> inside may carry one too, and it is not the canvas
    box = root.get("viewBox", "").replace(",", " ").split()
    if len(box) == 4 and all(_px(origin) == 0 for origin in box[:2]):
        w, h = _px(box[2]), _px(box[3])
        if h < 120:
            problems.append(f"{fid}: [collapsed] canvas height {box[3]} looks collapsed")
        for el in texts:
            x, y = el.get("x", ""), el.get("y", "")
            off = _px(x) < -2 or _px(x) > w + 2 or _px(y) < -2 or _px(y) > h + 2
            if off and list(el.attrib)[:2] == ["x", "y"]:
                problems.append(f"{fid}: [outside] text at ({x},{y}) outside the {w:g}x{h:g} canvas")
                break
    return problems


def rules_hit(problems: list[str]) -> list[str]:
    """The rule names in a list of problems, in order."""
    return [m.group(1) for p in problems if (m := re.search(r"\[([a-z-]+)\]", p))]
