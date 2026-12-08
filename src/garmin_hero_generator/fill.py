"""The fill: each face warped into its slot by the perspective the slot's corners define."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, UnidentifiedImageError

from .devices import Device
from .errors import GhgError
from .geometry import homography, pillow_coeffs
from .layouts import Layout, open_layout_image

INSET = 2  # px of the display's edge left out, so a render's edge line never shows


@dataclass
class Face:
    image: Image.Image
    square: list[tuple[float, float]]


def _flatten(image: Image.Image) -> Image.Image:
    """Any mode to RGB, transparency over black; 16-bit and integer greys scaled to 8 bits."""
    if image.mode in ("I", "F") or image.mode.startswith("I;16"):
        grey = np.asarray(image, dtype=np.float64)
        if image.mode.startswith("I;16") or grey.max() > 255:
            grey = grey / 257
        image = Image.fromarray(np.clip(np.rint(grey), 0, 255).astype(np.uint8))
    rgba = image.convert("RGBA")
    black = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    return Image.alpha_composite(black, rgba).convert("RGB")


def load_face(path: Path, device: Device) -> Face:
    path = Path(path)
    if not path.exists():
        raise GhgError(f"face {path} does not exist")
    try:
        with Image.open(path) as image:
            image.load()
            square = device.source_square(image.size)
            return Face(_flatten(image), square)
    except GhgError as error:
        raise GhgError(f"face {path}: {error}") from None
    except (UnidentifiedImageError, OSError):
        raise GhgError(f"face {path} is not an image this tool can read") from None


def _mask(size: tuple[int, int], square, scale: float) -> Image.Image:
    """The display's disc, inset, antialiased at 4x and softened."""
    (x0, y0), (x1, _), _, _ = square
    cx, cy = (x0 + x1) / 2, y0 + (x1 - x0) / 2
    r = (x1 - x0) / 2 - INSET * scale
    big = Image.new("L", (size[0] * 4, size[1] * 4), 0)
    ImageDraw.Draw(big).ellipse([4 * (cx - r), 4 * (cy - r), 4 * (cx + r), 4 * (cy + r)], fill=255)
    return big.resize(size, Image.Resampling.BOX).filter(ImageFilter.GaussianBlur(1))


def _longest_side(corners) -> float:
    c = np.asarray(corners, float)
    return float(max(np.hypot(*(c[i] - c[i - 1])) for i in range(4)))


def compose(
    layout: Layout, faces: Sequence[Face], size: tuple[int, int] = (1440, 720)
) -> Image.Image:
    if len(faces) != len(layout.slots):
        raise GhgError(
            f"layout {layout.id} has {len(layout.slots)} slots, but {len(faces)} faces were given"
        )
    base = open_layout_image(layout)
    for face, slot in zip(faces, layout.slots):
        image, square, scale = face.image, face.square, 1.0
        side = square[1][0] - square[0][0]
        longest = _longest_side(slot.corners)
        if longest < side / 2:
            scale = 2 * longest / side
            new = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
            sx, sy = new[0] / image.width, new[1] / image.height
            image = image.resize(new, Image.Resampling.LANCZOS)
            square = [(x * sx, y * sy) for x, y in square]
        mask = _mask(image.size, square, scale)
        coeffs = pillow_coeffs(homography(square, slot.corners))
        warp = Image.Transform.PERSPECTIVE
        warped = image.transform(base.size, warp, coeffs, Image.Resampling.BICUBIC)
        warped_mask = mask.transform(base.size, warp, coeffs, Image.Resampling.BILINEAR)
        base = Image.composite(warped, base, warped_mask)
    if base.size != tuple(size):
        base = base.resize(tuple(size), Image.Resampling.LANCZOS)
    return base


def parse_size(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"(\d+)x(\d+)", text)
    if not match or int(match[1]) <= 0 or int(match[2]) <= 0:
        raise GhgError(f"size {text!r} is not WIDTHxHEIGHT in whole pixels, such as 1440x720")
    w, h = int(match[1]), int(match[2])
    if w != 2 * h:
        raise GhgError(f"size {text!r} is not 2:1")
    return w, h
