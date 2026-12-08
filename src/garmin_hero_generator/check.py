"""``ghg check``: a layout's metadata, image, slots and preview agree with each other."""

from __future__ import annotations

from itertools import pairwise

import numpy as np
from PIL import Image, ImageDraw

from .devices import get_device
from .errors import GhgError
from .fill import Face, compose
from .geometry import apply, homography
from .layouts import Layout, is_lfs_pointer, open_lfs_checked
from .testcard import test_card

PREVIEW_SIZE = (1440, 720)
MEAN_LIMIT, P999_LIMIT = 1.0, 16  # preview tolerance, grey levels
OVERLAP_SHARE = 1e-4  # of the smaller disc's pixels


def render_preview(layout: Layout) -> Image.Image:
    device = get_device(layout.device)
    square = device.source_square(device.display_size)
    faces = [Face(test_card(device, k), square) for k in range(1, len(layout.slots) + 1)]
    return compose(layout, faces, PREVIEW_SIZE)


def write_preview(layout: Layout) -> None:
    render_preview(layout).save(layout.preview_path)


def _discs(layout: Layout) -> tuple[list[np.ndarray], list[float]]:
    """Each slot's display disc as 64 points in the layout, and the x of its centre."""
    device = get_device(layout.device)
    w, h = device.display_size
    square = device.source_square(device.display_size)
    angles = np.linspace(0, 2 * np.pi, 64, endpoint=False)
    circle = np.c_[w / 2 + w / 2 * np.cos(angles), h / 2 + h / 2 * np.sin(angles)]
    maps = [homography(square, slot.corners) for slot in layout.slots]
    return [apply(m, circle) for m in maps], [float(apply(m, [(w / 2, h / 2)])[0, 0]) for m in maps]


def _raster(points: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    mask = Image.new("L", size, 0)
    ImageDraw.Draw(mask).polygon([tuple(p) for p in points], fill=255)
    return np.asarray(mask) > 0


def check_layout(layout: Layout) -> list[str]:
    problems = []
    width, height = layout.size
    image_ok = False
    if is_lfs_pointer(layout.image_path):
        problems.append("layout.png is a Git LFS pointer, not an image")
    elif not layout.image_path.exists():
        problems.append("layout.png is missing")
    else:
        try:
            with open_lfs_checked(layout.image_path) as image:
                size = image.size
        except GhgError as error:
            problems.append(str(error))
        else:
            if size != layout.size:
                problems.append(
                    f"layout.png is {size[0]}x{size[1]}, but its size is {width}x{height}"
                )
            else:
                image_ok = True

    discs, centres = _discs(layout)
    for k, disc in enumerate(discs, 1):
        if (
            disc[:, 0].min() < 0
            or disc[:, 1].min() < 0
            or disc[:, 0].max() > width
            or disc[:, 1].max() > height
        ):
            problems.append(f"slot {k}'s screen reaches outside the image")
    if any(b <= a for a, b in pairwise(centres)):
        problems.append("slots are not in left-to-right order by their screens' centres")
    rasters = [_raster(disc, layout.size) for disc in discs]
    for i in range(len(rasters)):
        for j in range(i + 1, len(rasters)):
            shared = np.logical_and(rasters[i], rasters[j]).sum()
            smaller = min(rasters[i].sum(), rasters[j].sum())
            if shared > OVERLAP_SHARE * smaller:
                problems.append(f"slots {i + 1} and {j + 1} overlap")

    if is_lfs_pointer(layout.preview_path):
        problems.append("preview.png is a Git LFS pointer, not an image")
    elif not layout.preview_path.exists():
        problems.append("preview.png is missing; write it with `ghg check --write-previews`")
    elif image_ok:
        try:
            with open_lfs_checked(layout.preview_path) as stored:
                stored_rgb = np.asarray(stored.convert("RGB")).astype(int)
        except GhgError as error:
            problems.append(str(error))
            return problems
        fresh = np.asarray(render_preview(layout)).astype(int)
        if stored_rgb.shape != fresh.shape:
            problems.append("preview.png is not 1440x720")
        else:
            diff = np.abs(stored_rgb - fresh)
            if diff.mean() > MEAN_LIMIT or np.percentile(diff, 99.9) > P999_LIMIT:
                problems.append(
                    f"preview.png does not match the layout (mean difference {diff.mean():.2f})"
                )
    return problems


def check_and_report(layout: Layout, write: bool) -> list[str]:
    """Write the preview first if asked; the problems, as for ``check_layout``."""
    if write:
        try:
            write_preview(layout)
        except GhgError as error:
            return [f"cannot write the preview: {error}"]
    return check_layout(layout)
