"""The fill: each face warped into its slot by the perspective the slot's corners define."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, ImageOps, UnidentifiedImageError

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
        raw = np.asarray(image, dtype=np.float64)
        grey = raw / 257 if image.mode.startswith("I;16") or raw.max() > 255 else raw
        grey = Image.fromarray(np.clip(np.rint(grey), 0, 255).astype(np.uint8))
        transparent = image.info.get("transparency")
        if isinstance(transparent, (int, float)):  # PNG's tRNS: one sample value is see-through
            alpha = Image.fromarray(np.where(raw == transparent, 0, 255).astype(np.uint8))
            image = Image.merge("LA", [grey, alpha])
        else:
            image = grey
    if image.mode == "La":  # premultiplied alpha: undo it before flattening
        grey, alpha = (np.asarray(band, dtype=np.float64) for band in image.split())
        straight = np.where(alpha > 0, grey * 255 / np.maximum(alpha, 1), 0)
        image = Image.merge(
            "LA",
            [
                Image.fromarray(np.clip(np.rint(straight), 0, 255).astype(np.uint8)),
                image.split()[1],
            ],
        )
    rgba = image.convert("RGBA")
    black = Image.new("RGBA", rgba.size, (0, 0, 0, 255))
    return Image.alpha_composite(black, rgba).convert("RGB")


def load_face(path: Path, device: Device) -> Face:
    path = Path(path)
    if not path.exists():
        raise GhgError(f"face {path} does not exist")
    try:
        with Image.open(path) as opened:
            opened.load()
            image = ImageOps.exif_transpose(opened)
            square = device.source_square(image.size)
            return Face(_flatten(image), square)
    except GhgError as error:
        raise GhgError(f"face {path}: {error}") from None
    except (UnidentifiedImageError, OSError):
        raise GhgError(f"face {path} is not an image this tool can read") from None


def _coverage(size: tuple[int, int], square, inset: float) -> np.ndarray:
    """The share of each pixel inside the display's disc, less ``inset``: 4x4 samples per pixel
    at their centres, in continuous coordinates."""
    (x0, y0), (x1, _), _, _ = square
    cx, cy = (x0 + x1) / 2, y0 + (x1 - x0) / 2
    r = (x1 - x0) / 2 - inset
    w, h = size
    xs = (np.arange(4 * w) + 0.5) / 4 - cx
    ys = (np.arange(4 * h) + 0.5) / 4 - cy
    inside = (xs[None, :] ** 2 + ys[:, None] ** 2) < r * r
    return inside.reshape(h, 4, w, 4).mean(axis=(1, 3))


def _mask(size: tuple[int, int], square) -> Image.Image:
    """Where the face shows: the display's disc inset by ``INSET``, softened."""
    share = _coverage(size, square, INSET)
    mask = Image.fromarray(np.rint(share * 255).astype(np.uint8))
    return mask.filter(ImageFilter.GaussianBlur(1))


def _display_only(image: Image.Image, square) -> Image.Image:
    """The face with everything outside the display transparent, premultiplied ("RGBa"), so
    resampling never pulls the watch's hardware into the screen's edge."""
    alpha = Image.fromarray(np.rint(_coverage(image.size, square, 0) * 255).astype(np.uint8))
    rgba = image.convert("RGBA")
    rgba.putalpha(alpha)
    return rgba.convert("RGBa")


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
        image, square = _display_only(face.image, face.square), face.square
        mask = _mask(image.size, square)
        side = square[1][0] - square[0][0]
        longest = _longest_side(slot.corners)
        if longest < side / 2:  # scale face and mask down together, so the warp does not alias
            scale = 2 * longest / side
            new = (max(1, round(image.width * scale)), max(1, round(image.height * scale)))
            sx, sy = new[0] / image.width, new[1] / image.height
            image = image.resize(new, Image.Resampling.LANCZOS)
            mask = mask.resize(new, Image.Resampling.LANCZOS)
            square = [(x * sx, y * sy) for x, y in square]
        coeffs = pillow_coeffs(homography(square, slot.corners))
        warp = Image.Transform.PERSPECTIVE
        warped = image.transform(base.size, warp, coeffs, Image.Resampling.BICUBIC)
        warped = warped.convert("RGBA").convert("RGB")  # unpremultiplied: the display's colours
        warped_mask = mask.transform(base.size, warp, coeffs, Image.Resampling.BILINEAR)
        base = Image.composite(warped, base, warped_mask)
    if base.size != tuple(size):
        base = base.resize(tuple(size), Image.Resampling.LANCZOS)
    return base


MAX_WIDTH = 8192


def parse_size(text: str) -> tuple[int, int]:
    match = re.fullmatch(r"([0-9]+)x([0-9]+)", text)
    if not match or int(match[1]) <= 0 or int(match[2]) <= 0:
        raise GhgError(f"size {text!r} is not WIDTHxHEIGHT in whole pixels, such as 1440x720")
    w, h = int(match[1]), int(match[2])
    if w != 2 * h:
        raise GhgError(f"size {text!r} is not 2:1")
    if w > MAX_WIDTH:
        raise GhgError(f"size {text!r} is wider than {MAX_WIDTH}")
    return w, h
