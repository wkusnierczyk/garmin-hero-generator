"""Synthetic layouts for register's tests: the device's render warped by known affines."""

from __future__ import annotations

import cv2
import numpy as np
from PIL import Image, ImageColor

from garmin_hero_generator.register import Affine, twelve


def rot(deg: float) -> np.ndarray:
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return np.array([[c, -s], [s, c]])


def make_affine(device, centre, scale, roll, squash=1.0, squash_angle=0.0) -> Affine:
    """Reference -> layout: the display's centre lands on ``centre``; the watch is scaled,
    squashed along ``squash_angle`` (a tilt seen from afar) and turned so that its 12 o'clock
    points ``roll`` degrees from straight up, clockwise."""
    turn = roll
    for _ in range(50):
        a = rot(squash_angle) @ np.diag([scale, scale * squash]) @ rot(turn - squash_angle)
        error = (roll - twelve(a) + 180) % 360 - 180
        if abs(error) < 1e-10:
            break
        turn += error
    return Affine(a, np.asarray(centre, float) - a @ np.asarray(device.display_centre))


def render(device) -> np.ndarray:
    with Image.open(device.blank_path) as image:
        return np.asarray(image.convert("RGBA")).copy()


def synth_layout(device, watches, size=(2000, 1000), background="#ffffff", paint=None):
    """The render (painted by ``paint(rgba, k)`` first, if given) warped by each affine in turn
    onto a canvas of the background colour."""
    width, height = size
    canvas = np.empty((height, width, 3), np.float32)
    canvas[:] = ImageColor.getrgb(background)
    for k, affine in enumerate(watches):
        rgba = render(device)
        if paint is not None:
            rgba = paint(rgba, k)
        rgba = rgba.astype(np.float32)
        premultiplied = np.dstack([rgba[..., :3] * rgba[..., 3:] / 255, rgba[..., 3]])
        m = affine.cv2_matrix()
        warped = cv2.warpAffine(
            premultiplied, m, (width, height), flags=cv2.INTER_LINEAR, borderValue=0
        )
        alpha = warped[..., 3:] / 255
        canvas = canvas * (1 - alpha) + warped[..., :3]
    return Image.fromarray(np.clip(canvas + 0.5, 0, 255).astype(np.uint8))


def true_corners(device, affine) -> np.ndarray:
    (cx, cy), r = device.display_centre, device.display_radius
    square = [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    return affine.apply(square)


def paint_ring(rgba, centre, r_in, r_out, start, stop, colour=(0, 0, 0)):
    """Paint the annulus r_in..r_out between angles start..stop (degrees, clockwise from 12
    o'clock) around ``centre`` (continuous coordinates), opaque."""
    h, w = rgba.shape[:2]
    ys, xs = np.mgrid[0:h, 0:w] + 0.5
    dx, dy = xs - centre[0], ys - centre[1]
    r = np.hypot(dx, dy)
    angle = np.degrees(np.arctan2(dx, -dy)) % 360
    span = (angle - start) % 360 <= (stop - start) % 360
    sel = (r >= r_in) & (r <= r_out) & span
    rgba = rgba.copy()
    rgba[sel] = (*colour, 255)
    return rgba


def two_touching(device, rolls=(-22, 22), squash=(0.85, 0.9)) -> list[Affine]:
    """Two watches at scales 0.75 and 0.8 whose cases overlap and whose screens do not."""
    return [
        make_affine(device, (700, 500), 0.75, rolls[0], squash[0], 30),
        make_affine(device, (1150, 480), 0.8, rolls[1], squash[1], -50),
    ]
