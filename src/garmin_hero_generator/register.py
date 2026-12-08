"""``ghg register``: find each watch of a model's image and the map from the device's display to
its screen. The method and its values are the design's *Registration* section.

All geometry is in continuous coordinates ((0, 0) the top-left corner of the top-left pixel);
OpenCV's whole-number pixel positions are converted at the boundary. Angles are in degrees in the
image (y down): a positive roll turns 12 o'clock clockwise.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import cached_property

import numpy as np
from PIL import Image

from .errors import GhgError

try:
    import cv2
except ImportError:  # the optional extra
    raise GhgError(
        "register needs OpenCV, an optional extra: "
        "pipx install 'garmin-hero-generator[register]' (or pip install it into the environment)"
    ) from None

from .conic import from_ellipse, residuals

THRESHOLD = 25  # grey level under which a pixel is dark
MIN_AREA = 0.002  # of the image, for a screen blob
ASPECT = (0.5, 2.0)  # a screen blob's box, width over height
MIN_FILL = 0.5  # of its box
WINDOW = 0.35  # the window round a blob: its box widened by this share of its larger side
BLUR = 1.0  # before correlating, both images
HIGH_PASS = (6.0, 4.0)  # the guard's subtracted blur: render, layout
ROLL_MARGIN = 10.0  # degrees searched beyond the prompt's roll limit
TICK_BLUR = 0.8
TICK_RAYS = 720
TICK_STEPS = np.arange(-5.0, 5.0, 0.25)  # r_t - 5 to r_t + 4.75
TICK_PEAK = 15.0  # grey levels over the ray's median
TICK_MIN_RAYS = 360
CROSS_LIMIT = 4.0  # px between the two anchors' display edges


def rot(deg: float) -> np.ndarray:
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    return np.array([[c, -s], [s, c]])


@dataclass(frozen=True)
class Affine:
    """p_layout = A · p_ref + t, in continuous coordinates."""

    A: np.ndarray
    t: np.ndarray

    def apply(self, points) -> np.ndarray:
        return np.asarray(points, float) @ self.A.T + self.t

    def cv2_matrix(self, origin=(0.0, 0.0)) -> np.ndarray:
        """The 2x3 matrix ``cv2.warpAffine`` takes, from the reference's pixel indices to those of
        a window whose top-left pixel corner is at ``origin`` in the layout."""
        half = np.array([0.5, 0.5])
        return np.c_[self.A, self.t + self.A @ half - half - np.asarray(origin, float)]


def twelve(A: np.ndarray) -> float:
    """The direction of A · (0, -1), in degrees from straight up, clockwise positive."""
    u = A @ np.array([0.0, -1.0])
    return float(np.degrees(np.arctan2(u[0], -u[1])))


def to_grey(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(np.ascontiguousarray(rgb[..., :3]), cv2.COLOR_RGB2GRAY)


def reference(device, background) -> np.ndarray:
    """The device's blank render flattened onto the background, grey."""
    with Image.open(device.blank_path) as image:
        rgba = np.asarray(image.convert("RGBA")).astype(np.float32)
    alpha = rgba[..., 3:] / 255
    flat = rgba[..., :3] * alpha + np.asarray(background, np.float32) * (1 - alpha)
    return to_grey(np.clip(flat + 0.5, 0, 255).astype(np.uint8))


def _blur(image: np.ndarray, sigma: float) -> np.ndarray:
    return cv2.GaussianBlur(image.astype(np.float32), (0, 0), sigma)


class Images:
    """The layout and the reference, grey, with the filtered versions registration uses."""

    def __init__(self, layout: np.ndarray, ref: np.ndarray):
        self.layout, self.ref = layout, ref

    @cached_property
    def layout_smooth(self):
        return _blur(self.layout, BLUR)

    @cached_property
    def ref_smooth(self):
        return _blur(self.ref, BLUR)

    @cached_property
    def layout_high(self):
        return self.layout_smooth - _blur(self.layout, HIGH_PASS[1])

    @cached_property
    def ref_high(self):
        return self.ref_smooth - _blur(self.ref, HIGH_PASS[0])

    @cached_property
    def layout_tick(self):
        return _blur(self.layout, TICK_BLUR)


@dataclass
class Blob:
    label: int
    box: tuple[int, int, int, int]  # x, y, w, h in pixels
    contour: np.ndarray  # n x 2, continuous


def find_screens(grey: np.ndarray) -> list[Blob]:
    """The dark blobs that can be screens, left to right by their box's centre."""
    height, width = grey.shape
    count, labels, stats, _ = cv2.connectedComponentsWithStats((grey < THRESHOLD).astype(np.uint8))
    blobs = []
    for label in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[label])
        if area < MIN_AREA * grey.size or x == 0 or y == 0:
            continue
        if x + w >= width or y + h >= height:
            continue
        if not (ASPECT[0] < w / h < ASPECT[1] and area > MIN_FILL * w * h):
            continue
        mask = (labels[y : y + h, x : x + w] == label).astype(np.uint8)
        contours = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]
        contour = max(contours, key=len)[:, 0, :].astype(float) + (x + 0.5, y + 0.5)
        blobs.append(Blob(label, (x, y, w, h), contour))
    return sorted(blobs, key=lambda b: b.box[0] + b.box[2] / 2)


@dataclass
class Disc:
    """An ellipse in the layout: centre, semi-axes, the angle of axis a (degrees)."""

    centre: np.ndarray
    a: float
    b: float
    theta: float
    points: int = 0
    kept: int = 0
    residual: float = 0.0  # the median, px


def dark_disc(blob: Blob, device) -> Disc:
    """Step 1: the ellipse fitted to the screen blob's outer contour."""
    (cx, cy), (d1, d2), angle = cv2.fitEllipse((blob.contour - 0.5).astype(np.float32))
    centre, a, b = np.array([cx + 0.5, cy + 0.5]), d1 / 2, d2 / 2
    res = residuals(from_ellipse(centre, a, b, np.radians(angle)), blob.contour)
    n = len(blob.contour)
    return Disc(centre, a, b, angle, n, n, float(np.median(res)))


def affine_for_roll(disc: Disc, r_ref: float, c_ref, rho: float) -> Affine:
    """The circle (radius r_ref, centre c_ref in the reference) to the disc's ellipse, turned by
    rho: A(rho) = R(theta) · diag(a / r, b / r) · R(rho - theta)."""
    a = rot(disc.theta) @ np.diag([disc.a / r_ref, disc.b / r_ref]) @ rot(rho - disc.theta)
    return Affine(a, disc.centre - a @ np.asarray(c_ref, float))


@dataclass
class RollResult:
    rho: float
    ncc: float
    high: float  # the high-pass score at rho
    high_flipped: float  # at plain correlation's best upside-down roll
    flagged: bool = field(init=False)

    def __post_init__(self):
        self.flagged = self.high_flipped > self.high


def _window(blob: Blob, shape) -> tuple[int, int, int, int]:
    x, y, w, h = blob.box
    m = int(WINDOW * max(w, h))
    return max(0, x - m), max(0, y - m), min(shape[1], x + w + m), min(shape[0], y + h + m)


def _ncc(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    sel = mask > 127
    if sel.sum() < 100:
        return -1.0
    a, b = a[sel] - a[sel].mean(), b[sel] - b[sel].mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))


def _ring_mask(device, shape) -> np.ndarray:
    ys, xs = np.mgrid[0 : shape[0], 0 : shape[1]] + 0.5
    r = np.hypot(xs - device.display_centre[0], ys - device.display_centre[1])
    inner, outer = device.bezel_ring
    return ((r > inner) & (r < outer)).astype(np.uint8) * 255


def roll_search(images: Images, blob: Blob, disc: Disc, device, roll_limit: float) -> RollResult:
    """Step 2: the roll by plain correlation over the bezel ring, only where 12 o'clock lies within
    the window; the half turn guarded by a high-pass correlation."""
    x0, y0, x1, y1 = _window(blob, images.layout.shape)
    size = (x1 - x0, y1 - y0)
    ring = _ring_mask(device, images.ref.shape)
    r_ref, c_ref = device.dark_disc_radius, device.dark_disc_centre
    limit = roll_limit + ROLL_MARGIN

    def score(rho: float, high: bool = False) -> float:
        m = affine_for_roll(disc, r_ref, c_ref, rho).cv2_matrix((x0, y0))
        src, win = (
            (images.ref_high, images.layout_high)
            if high
            else (
                images.ref_smooth,
                images.layout_smooth,
            )
        )
        warped = cv2.warpAffine(src, m, size, flags=cv2.INTER_LINEAR)
        mask = cv2.warpAffine(ring, m, size, flags=cv2.INTER_NEAREST)
        return _ncc(warped, win[y0:y1, x0:x1], mask)

    def upright(rho: float) -> bool:
        return abs(twelve(affine_for_roll(disc, r_ref, c_ref, rho).A)) <= limit

    coarse = [float(r) for r in np.arange(-180.0, 180.0, 1.0) if upright(r)]
    if not coarse:
        raise GhgError("no roll keeps 12 o'clock within the window")
    plain = {rho: score(rho) for rho in coarse}
    best = max(plain, key=plain.get)
    fine = [float(r) for r in best + np.arange(-2.0, 2.0001, 0.1) if upright(r)]
    fine_scores = {rho: score(rho) for rho in fine}
    rho = max(fine_scores, key=fine_scores.get)
    flipped = max((r + 180.0 for r in coarse), key=score)
    return RollResult(rho, fine_scores[rho], score(rho, True), score(flipped, True))
