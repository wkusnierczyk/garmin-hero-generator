"""``ghg prompt``: a layout's prompt for an image model, from ``data/template.txt``.

No language model is involved: the description goes into the arrangement section as written,
and everything that must be exact comes from the options."""

from __future__ import annotations

import math
import textwrap
from dataclasses import dataclass
from pathlib import Path

from .errors import GhgError

WIDTH = 84
WORDS = [
    "one",
    "two",
    "three",
    "four",
    "five",
    "six",
    "seven",
    "eight",
    "nine",
    "ten",
    "eleven",
    "twelve",
]
# The canvases a model may be asked for, with the smallest size to ask for at each.
CANVASES = {"2:1": (2, 1, 1440), "16:9": (16, 9, 1620), "3:2": (3, 2, 1920)}
MAX_ROLL = 170.0  # as ghg register's --roll
MAX_TILT = 89.0  # pitch and yaw: at 90 the screen is seen edge-on
DEPTH_TILT = 20.0  # a pitch or yaw limit from which the prompt asks to see the case's side


@dataclass(frozen=True)
class Options:
    watches: int
    roll: float = 15
    pitch: float = 30
    yaw: float = 35
    size_ratio: float = 2
    overlap: float = 25
    margin: float = 3
    canvas: str = "2:1"

    def check(self) -> None:
        if self.watches < 1:
            raise GhgError("--watches must be at least 1")
        _within("--roll", self.roll, 0, MAX_ROLL)
        _within("--pitch", self.pitch, 0, MAX_TILT)
        _within("--yaw", self.yaw, 0, MAX_TILT)
        _within("--overlap", self.overlap, 0, 99)
        _within("--margin", self.margin, 0, 20)
        if not (math.isfinite(self.size_ratio) and 1 <= self.size_ratio <= 10):
            raise GhgError("--size-ratio must be from 1 to 10")
        if self.canvas not in CANVASES:
            raise GhgError(f"--canvas must be one of {', '.join(CANVASES)}")


def _within(name: str, value: float, low: float, high: float) -> None:
    if not (math.isfinite(value) and low <= value <= high):
        raise GhgError(f"{name} must be from {low:g} to {high:g}")


def template_path() -> Path:
    return Path(__file__).parent / "data" / "template.txt"


def _word(n: int, words: bool = True) -> str:
    return WORDS[n - 1] if words and n <= len(WORDS) else str(n)


def _wrap(text: str, first: str = "- ", rest: str = "  ") -> str:
    return textwrap.fill(text, WIDTH, initial_indent=first, subsequent_indent=rest)


def background_words(name: str, colour: tuple[int, int, int]) -> str:
    """How the prompt names the background: pure white, pure black, or the colour's digits."""
    if name in ("white", "black"):
        return f"pure {name}"
    r, g, b = colour
    return f"#{name} (red {r}, green {g}, blue {b})"


def canvas_text(canvas: str, margin: float = 3) -> str:
    w, h, least = CANVASES[canvas]
    if canvas == "2:1":
        trim = (
            "; keep the margin below clear at its edges, so that it can be trimmed to an exact 2:1"
            " without touching a watch"
            if margin
            else ""
        )
        return _para(
            "A single image, exactly twice as wide as it is tall, at the largest resolution you"
            f" can produce and no smaller than {2 * least}x{least}. The picture area is the whole"
            f" image{trim}."
        )
    share = round(100 * (w / 2) / h)
    return _para(
        f"A single image, {w}:{h}, at the largest resolution you can produce and no smaller than"
        f" {least * w // h}x{least}. The picture area is the band across its full width that is"
        f" twice as wide as it is tall, centred: the middle {share}% of the height. The strips"
        " above and below it will be cropped away: no part of a case or a screen may lie in"
        " them."
    )


def _rotation(o: Options) -> tuple[str, str]:
    """The rotation rule and its check, in the singular for one watch."""
    one = o.watches == 1
    if o.roll == o.pitch == o.yaw == 0:
        who = "the watch faces" if one else "every watch faces"
        return (
            _wrap(
                f"ROTATION — {who} the camera squarely: no roll, no pitch, no yaw, 12 o'clock"
                " straight up. Each screen is a circle."
            ),
            ("The watch" if one else "Every watch") + " square to the camera, 12 o'clock up.",
        )

    def limit(axis: str, what: str, value: float) -> str:
        return f"  - {axis} ({what}): " + (f"up to ±{value:g}°" if value else "none")

    tilts = [axis for axis, value in (("pitch", o.pitch), ("yaw", o.yaw)) if value >= DEPTH_TILT]
    depth = bool(tilts)
    if depth:
        intro = (
            "this is a real three-dimensional watch photographed at an angle, not a flat picture."
            if one
            else "these are real three-dimensional watches photographed from different angles,"
            " not flat pictures."
        )
        turned = (
            " The watch is turned within these limits:"
            if one
            else " Each watch is turned independently, within these limits:"
        )
    else:
        intro = ""
        turned = (
            "the watch is turned within these limits:"
            if one
            else "each watch is turned independently, within these limits:"
        )
    lines = [
        _wrap(f"ROTATION — {intro}{turned}"),
        limit("roll", "spin in the picture plane, 12 o'clock leaving vertical", o.roll),
        limit("pitch", "top tipping away from or toward the viewer", o.pitch),
        limit("yaw", "left or right edge turning away", o.yaw),
    ]
    more = []
    if depth:
        near = " and ".join(tilts) + (" limits" if len(tilts) > 1 else " limit")
        if one:
            shown = "The watch shows"
        else:
            words = o.watches <= len(WORDS)
            verb = "shows" if o.watches == 2 else "show"
            shown = (
                f"At least {_word(o.watches - 1, words)} of the {_word(o.watches, words)}"
                f" watches {verb}"
            )
        more.append(
            f"Near the {near} you see down a watch's side wall, and the case depth, lugs and"
            f" crown come into view. {shown} visible case depth: the side wall of the case, the"
            " lugs and the thickness of the strap."
        )
    elif o.pitch or o.yaw:
        more.append(
            ("The watch stays" if one else "The watches stay")
            + " nearly face-on: a slight tilt, little or no case side in view."
        )
    if not one:
        more.append(
            "Give each watch a different attitude; do not turn them all alike"
            + (
                ", and do not leave any of them square to the camera unless the arrangement"
                " asks for one."
                if depth
                else "."
            )
        )
    if o.pitch or o.yaw:
        more.append(
            "Each screen is foreshortened with its watch, as a flat black disc seen at an"
            " angle: an ellipse, never bulging; a circle only on a watch that faces the camera squarely."
        )
    if more:
        lines.append(_wrap(" ".join(more), first="  ", rest="  "))
    check = "Rotations within the stated limits."
    if depth:
        check += (
            " The watch shows real depth; it is not a flat front-on picture."
            if one
            else " The watches show real depth, as stated; none is a flat front-on picture"
            " unless the arrangement asks for one."
        )
    return "\n".join(lines), check


def build(description: str, options: Options, device_name: str, background: str) -> str:
    """The prompt: the template filled from the options, the description as written."""
    options.check()
    description = description.strip("\n").rstrip()
    if not description.strip():
        raise GhgError("the description is empty")
    o = options
    limits, checks, order = [], [], []
    if o.watches > 1:
        if o.overlap:
            limits.append(
                _wrap(
                    f"OVERLAP — at most {o.overlap:g}% of any watch may be hidden by another,"
                    " and only its strap or the outer side of its case. Watches may touch and"
                    " slightly tuck behind one another."
                )
            )
            checks.append(f"No watch hidden by more than {o.overlap:g}%.")
        else:
            limits.append(_wrap("OVERLAP — no watch hides any part of another."))
            checks.append("No watch hides any part of another.")
        order.append("overlap limit")
    rotation, rotation_check = _rotation(o)
    limits.append(rotation)
    checks.append(rotation_check)
    order.append("rotation limits")
    if o.watches > 1:
        if o.size_ratio == 1:
            limits.append(_wrap("SIZE — every watch is the same size, as if at the same distance."))
            checks.append("All watches the same size.")
        else:
            limits.append(
                _wrap(
                    f"SIZE — the largest watch is at most {o.size_ratio:g}x the linear size of"
                    " the smallest. They read as the same object at different distances, not as"
                    " different products."
                )
            )
            checks.append(f"Largest/smallest ratio within {o.size_ratio:g}x.")
        order.append("size limits")
    one = o.watches == 1
    count = f"{_word(o.watches)} watch" + ("" if one else "es")
    if o.margin:
        margin = (
            "Every watch lies fully inside the picture area with at least"
            f" {o.margin:g}% of the picture area's height clear of each edge."
        )
    else:
        margin = "Every watch lies fully inside the picture area; it may touch an edge."
    margin += " Straps may run off the edge; cases and screens may not."
    if o.margin:
        checks.append("Every watch inside the picture area with the stated margin.")
    else:
        checks.append("Every watch inside the picture area.")
    order = ["black screens", "the count", "no covered screen or bezel", "margins", *order]
    try:
        text = template_path().read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise GhgError(f"cannot read the template {template_path()} ({error})") from None
    fields = {
        "input": _para(
            f"One image: a front-on render of a watch, the {device_name}, its display switched"
            f" off, on a {background} background. Every watch in the photograph is a physical"
            " copy of this watch, identical in every detail."
        ),
        "background": _para(
            f"A flat {background} background, no gradient, no vignette, no visible surface."
            " No border, no frame, no caption."
        ),
        "canvas": canvas_text(o.canvas, o.margin),
        "margin": _wrap(margin, first="5. ", rest="   "),
        "photograph": "it a photograph" if one else "them one photograph",
        "count": count,
        "number": _word(o.watches),
        "description": description,
        "limits": "\n".join(limits),
        "checks": "\n".join(_wrap(c) for c in checks),
        "conflicts": _para(
            f"IF RULES CONFLICT, in this order: {' > '.join(order)} > the arrangement asked"
            " for. Never resolve a conflict by dropping or duplicating a watch."
        ),
    }
    try:
        return text.format(**fields)
    except (KeyError, IndexError, ValueError, AttributeError, TypeError) as error:
        raise GhgError(f"the template {template_path()} is broken ({error!r})") from None


def _para(text: str) -> str:
    return textwrap.fill(text, WIDTH)
