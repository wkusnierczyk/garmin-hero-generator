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
from PIL import Image, ImageOps

from .errors import GhgError

try:
    import cv2
except ImportError:  # the optional extra
    raise GhgError(
        "register needs OpenCV, an optional extra: "
        "uv tool install 'garmin-hero-generator[register]', "
        "pipx install --force 'garmin-hero-generator[register]', "
        "or pip install it into the environment"
    ) from None

from .conic import ellipse, from_ellipse, residuals, robust_fit
from .geometry import apply, homography

THRESHOLD = 25  # grey level under which a pixel is dark
MIN_AREA = 0.002  # of the image, for a screen blob
ASPECT = (0.5, 2.0)  # a screen blob's box, width over height
MIN_FILL = 0.5  # of its box
WINDOW = 0.35  # the window round a blob: its box widened by this share of its larger side
BLUR = 1.0  # before correlating, both images
HIGH_PASS = (6.0, 4.0)  # the guard's subtracted blur: render, layout
ROLL_MARGIN = 10.0  # degrees searched beyond the prompt's roll limit
ROLL_EDGE = 2.0  # degrees: a best roll this near the end of step 2's window is at its edge
ROLL_AGREE = 2.0  # degrees: two final 12 o'clock directions further apart disagree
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
    return to_grey(device.blank_on(background))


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


def find_screens(grey: np.ndarray, content=None) -> list[Blob]:
    """The dark blobs that can be screens, left to right by their box's centre. A blob touching
    the edge of ``content`` (x0, y0, x1, y1: the image as the model drew it, before any padding;
    the whole image by default) is background, or a screen the edge cuts, and is dropped."""
    height, width = grey.shape
    cx0, cy0, cx1, cy1 = content or (0, 0, width, height)
    count, labels, stats, _ = cv2.connectedComponentsWithStats((grey < THRESHOLD).astype(np.uint8))
    blobs = []
    for label in range(1, count):
        x, y, w, h, area = (int(v) for v in stats[label])
        if area < MIN_AREA * grey.size or x <= cx0 or y <= cy0:
            continue
        if x + w >= cx1 or y + h >= cy1:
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


def roll_for(disc: Disc, r_ref: float, degrees: float) -> float:
    """The roll rho whose map puts the watch's 12 o'clock ``degrees`` from straight up."""
    s = rot(disc.theta) @ np.diag([disc.a / r_ref, disc.b / r_ref])
    v = np.linalg.solve(s, [np.sin(np.radians(degrees)), -np.cos(np.radians(degrees))])
    return _wrap(disc.theta + float(np.degrees(np.arctan2(v[0], -v[1]))))


def _wrap(degrees: float) -> float:
    return (degrees + 180.0) % 360.0 - 180.0


def near_edge(disc: Disc, r_ref: float, c_ref, rho: float, limit: float) -> bool:
    """Whether the map at roll ``rho`` puts the watch's 12 o'clock within ``ROLL_EDGE`` of the
    window's bounds, ±``limit`` (inclusive). The window bounds that direction, not rho, and on a
    tilted watch the two move at different rates. A window of a whole turn has no edge."""
    if limit >= 180.0:
        return False
    return abs(twelve(affine_for_roll(disc, r_ref, c_ref, rho).A)) >= limit - ROLL_EDGE


@dataclass
class RollResult:
    rho: float
    ncc: float
    high: float  # the high-pass score at rho
    high_flipped: float  # at plain correlation's best upside-down roll
    flagged: bool = field(init=False)
    edge: bool = False  # the best roll lies at the window's edge
    inside: RollResult | None = None  # then: the best peak inside the window, or upright
    seed: float | None = None  # the 12 o'clock it was given (a twin's), not searched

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


def roll_search(
    images: Images, blob: Blob, disc: Disc, device, roll_limit: float, seed: float | None = None
) -> RollResult:
    """Step 2: the roll by plain correlation over the bezel ring, only where 12 o'clock lies within
    the window; the half turn guarded by a high-pass correlation. A best roll at the window's edge
    comes with the best peak inside it (or upright, where there is none), for steps 3-4 to try
    too. With ``seed`` (a twin's 12 o'clock), the roll that puts 12 o'clock there, unsearched."""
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

    def refine(rho: float) -> tuple[float, float]:
        fine = [float(r) for r in rho + np.arange(-2.0, 2.0001, 0.1) if upright(r)]
        fine_scores = {r: score(r) for r in fine}
        best = max(fine_scores, key=fine_scores.get)
        return best, fine_scores[best]

    coarse = [float(r) for r in np.arange(-180.0, 180.0, 1.0) if upright(r)]
    if not coarse:
        raise GhgError("no roll keeps 12 o'clock within the window")
    # upside down: the same coarse and fine search, on the window turned by 180 degrees
    flipped = max(coarse, key=lambda r: score(r + 180.0))
    near = [float(r) for r in flipped + np.arange(-2.0, 2.0001, 0.1) if upright(r)]
    flipped = max(near, key=lambda r: score(r + 180.0)) + 180.0
    high_flipped = score(flipped, True)
    if seed is not None:
        rho = roll_for(disc, r_ref, seed)
        return RollResult(rho, score(rho), score(rho, True), high_flipped, seed=seed)
    plain = {rho: score(rho) for rho in coarse}
    best = max(plain, key=plain.get)
    rho, ncc = refine(best)

    def at_edge(rho: float) -> bool:
        return near_edge(disc, r_ref, c_ref, rho, limit)

    if not at_edge(best):
        return RollResult(rho, ncc, score(rho, True), high_flipped)
    # a best match at the window's edge: plain correlation still rising there follows the
    # lighting, not the watch; a match is a peak, with lower scores on both sides
    peaks = [
        r
        for r in coarse
        if not at_edge(r)
        and plain[r] > plain.get(_wrap(r - 1), -np.inf)
        and plain[r] >= plain.get(_wrap(r + 1), -np.inf)
    ]
    if peaks:
        other, other_ncc = refine(max(peaks, key=plain.get))
    else:
        other = roll_for(disc, r_ref, 0.0)
        other_ncc = score(other)
    inside = RollResult(other, other_ncc, score(other, True), high_flipped)
    return RollResult(rho, ncc, score(rho, True), high_flipped, edge=True, inside=inside)


@dataclass
class TickResult:
    affine: Affine | None  # None: the slot keeps steps 1-2's map
    rays: int  # the rays that found the ring
    kept: int = 0
    residual: float = 0.0  # the kept points' median, px
    reason: str = ""


def _sample(image: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Bilinear samples at continuous coordinates."""
    m = (points - 0.5).astype(np.float32)
    return cv2.remap(image, m[..., 0], m[..., 1], cv2.INTER_LINEAR)


def tick_anchor(images: Images, first: Affine, device) -> TickResult:
    """Step 3: the drawn tick ring found along rays mapped through steps 1-2's map, fitted with an
    ellipse, and the circle-to-ellipse affine on it turned to ``first``'s 12 o'clock."""
    height, width = images.layout.shape
    angles = np.linspace(0, 2 * np.pi, TICK_RAYS, endpoint=False)
    radii = device.tick_ring_radius + TICK_STEPS
    cx, cy = device.display_centre
    ref = np.stack(
        [cx + np.outer(np.cos(angles), radii), cy + np.outer(np.sin(angles), radii)], axis=-1
    )
    rays = first.apply(ref.reshape(-1, 2)).reshape(ref.shape)
    inside = (
        (rays[..., 0].min(axis=1) >= 1)
        & (rays[..., 1].min(axis=1) >= 1)
        & (rays[..., 0].max(axis=1) <= width - 1)
        & (rays[..., 1].max(axis=1) <= height - 1)
    )
    values = _sample(images.layout_tick, rays)
    peak = values.argmax(axis=1)
    contrast = values.max(axis=1) - np.median(values, axis=1)
    found = inside & (contrast >= TICK_PEAK)
    points = rays[np.flatnonzero(found), peak[found]]
    count = int(found.sum())
    if count < TICK_MIN_RAYS:
        return TickResult(
            None,
            count,
            reason=f"the tick ring was found on only {count} of "
            f"{TICK_RAYS} rays (at least {TICK_MIN_RAYS} needed)",
        )
    conic, keep = robust_fit(points)
    fitted = ellipse(conic)
    if fitted is None:
        return TickResult(None, count, reason="the tick ring's points do not fit an ellipse")
    centre, a, b, theta = fitted
    r_t = device.tick_ring_radius
    s = rot(np.degrees(theta)) @ np.diag([a / r_t, b / r_t])
    v = np.linalg.solve(s, first.A @ np.array([0.0, -1.0]))
    A = s @ rot(np.degrees(np.arctan2(v[0], -v[1])))
    affine = Affine(A, centre - A @ np.asarray(device.tick_ring_centre, float))
    res = residuals(conic, points[keep])
    return TickResult(affine, count, int(keep.sum()), float(np.median(res)))


FACE_BAND = (
    205.0,
    285.0,
)  # reference px from the display's centre: ticks and lettering, inside the lugs
TURN_STEP = 0.25  # degrees
TURN_LIMIT = 20.0  # degrees either way; the hour marks repeat every 30
TURN_APART = 3.0  # degrees: a rival peak is at least this far from the best
TURN_MIN_GAP = 0.01  # the best score over the best rival's
TURN_MIN_NCC = 0.1  # the best score itself; 4b-white's slots reach 0.14 to 0.23


@dataclass
class TurnResult:
    degrees: float  # clockwise, about the tick ring's centre in the reference
    ncc: float
    gap: float  # how far the best score stands above the best rival's

    @property
    def doubtful(self) -> bool:
        return (
            self.gap < TURN_MIN_GAP
            or self.ncc < TURN_MIN_NCC
            or abs(self.degrees) >= TURN_LIMIT - TURN_STEP
        )


def _unroll(image: np.ndarray, affine: Affine | None, centre) -> np.ndarray:
    """The band FACE_BAND around ``centre`` (reference coordinates), one column per TURN_STEP
    clockwise from 12 o'clock, sampled from ``image`` through ``affine`` (none: the reference)."""
    angles = np.radians(np.arange(0.0, 360.0, TURN_STEP))
    radii = np.arange(*FACE_BAND, 0.5)
    cx, cy = centre
    points = np.stack(
        [cx + np.outer(radii, np.sin(angles)), cy - np.outer(radii, np.cos(angles))], axis=-1
    )
    if affine is not None:
        points = affine.apply(points.reshape(-1, 2)).reshape(points.shape)
    return _sample(image, points)


def turn_search(images: Images, affine: Affine, device) -> TurnResult:
    """Step 4: the turn about the tick ring's centre that best matches the bezel face's marks under
    ``affine`` to the reference's, by high-pass correlation of the two unrolled bands. Each radius
    is taken about its own mean, so what looks the same at every angle (the display's edge, the
    ring's circle) does not count."""
    centre = device.tick_ring_centre
    ref = _unroll(images.ref_high, None, centre)
    layout = _unroll(images.layout_high, affine, centre)
    ref = ref - ref.mean(axis=1, keepdims=True)
    layout = layout - layout.mean(axis=1, keepdims=True)
    norm = np.sqrt((ref * ref).sum() * (layout * layout).sum()) + 1e-9
    steps = round(TURN_LIMIT / TURN_STEP)
    shifts = np.arange(-steps, steps + 1)
    scores = np.array([float((ref * np.roll(layout, -k, axis=1)).sum() / norm) for k in shifts])
    i = int(scores.argmax())
    rivals = np.abs(shifts - shifts[i]) * TURN_STEP > TURN_APART
    gap = float(scores[i] - scores[rivals].max())
    offset = 0.0
    if 0 < i < len(scores) - 1:  # the parabola through the peak and its neighbours
        left, mid, right = scores[i - 1 : i + 2]
        curve = left - 2 * mid + right
        if curve < 0:
            offset = 0.5 * (left - right) / curve
    return TurnResult(float((shifts[i] + offset) * TURN_STEP), float(scores[i]), gap)


def turned(affine: Affine, degrees: float, centre) -> Affine:
    """``affine`` after turning the reference by ``degrees`` clockwise about ``centre``."""
    A = affine.A @ rot(degrees)
    c = np.asarray(centre, float)
    return Affine(A, affine.A @ c + affine.t - A @ c)


def _edge(device, n: int = 720) -> np.ndarray:
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False)
    (cx, cy), r = device.display_centre, device.display_radius
    return np.c_[cx + r * np.cos(angles), cy + r * np.sin(angles)]


def cross_check(a: Affine, b: Affine, device) -> float:
    """The largest distance between the same point of the display's edge under the two maps."""
    edge = _edge(device)
    return float(np.linalg.norm(a.apply(edge) - b.apply(edge), axis=1).max())


def corners(affine: Affine, device) -> list[list[float]]:
    """The display's bounding square in the layout, clockwise from the top left."""
    (cx, cy), r = device.display_centre, device.display_radius
    square = [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
    return [[round(float(x), 2), round(float(y), 2)] for x, y in affine.apply(square)]


@dataclass
class SlotResult:
    disc: Disc
    roll: RollResult  # the roll steps 3-4 started from
    first: Affine  # steps 1-2
    tick: TickResult
    turn: TurnResult  # step 4
    final: Affine
    cross_check: float | None
    corners: list[list[float]]
    flags: list[str]
    edge: RollResult | None = None  # step 2's best, at its window's edge, when passed over


@dataclass
class _Anchored:
    """Steps 3-4 from one roll."""

    roll: RollResult
    first: Affine
    tick: TickResult
    turn: TurnResult
    final: Affine


def _anchor(images: Images, disc: Disc, device, roll: RollResult) -> _Anchored:
    first = affine_for_roll(disc, device.dark_disc_radius, device.dark_disc_centre, roll.rho)
    tick = tick_anchor(images, first, device)
    anchored = first if tick.affine is None else tick.affine
    turn = turn_search(images, anchored, device)
    final = turned(anchored, turn.degrees, device.tick_ring_centre)
    return _Anchored(roll, first, tick, turn, final)


def register_slot(
    images: Images, blob: Blob, device, roll_limit: float, seed: float | None = None
) -> SlotResult:
    disc = dark_disc(blob, device)
    found = roll_search(images, blob, disc, device, roll_limit, seed)
    run = _anchor(images, disc, device, found)
    flags, edge = [], None
    if found.inside is not None:
        # step 2's best lies at its window's edge: steps 3-4 from inside it too, and the bezel's
        # marks choose
        outer, inner = run, _anchor(images, disc, device, found.inside)
        apart = abs(_wrap(twelve(outer.final.A) - twelve(inner.final.A)))
        better, worse = (inner, outer) if inner.turn.ncc > outer.turn.ncc else (outer, inner)
        if better is inner:
            run, edge = inner, found
        if apart > ROLL_AGREE:
            where = "inside it" if better is inner else "at the edge"
            flags.append(
                f"the roll search's best match lay at its window's edge (12 o'clock at"
                f" {twelve(outer.first.A):+.1f}°); from there and from inside it"
                f" ({twelve(inner.first.A):+.1f}°) the bezel's marks put 12 o'clock {apart:.1f}°"
                f" apart, and match better {where} ({better.turn.ncc:.3f} against"
                f" {worse.turn.ncc:.3f}): check that the arrow points to its 12 o'clock"
            )
    roll, first, tick, turn, final = run.roll, run.first, run.tick, run.turn, run.final
    if roll.flagged:
        flags.append(
            f"the high-pass correlation prefers it upside down ({roll.high_flipped:.3f} against"
            f" {roll.high:.3f}): check that its 12 o'clock is up"
        )
    if tick.affine is None:
        check = None
        flags.append(f"{tick.reason}; kept the dark disc's map")
    else:
        check = cross_check(first, tick.affine, device)
        if check > CROSS_LIMIT:
            flags.append(
                f"the two anchors differ by {check:.2f} px (over {CROSS_LIMIT:g}): the ring or"
                " the disc may have been found on something else"
            )
    if turn.doubtful:
        flags.append(
            f"the bezel's marks fix the roll poorly (turned {turn.degrees:+.2f}°, best by"
            f" {turn.gap:.3f}): check that the arrow points to its 12 o'clock"
        )
    if abs(twelve(final.A)) > roll_limit + ROLL_MARGIN:
        flags.append(
            f"its 12 o'clock is at {twelve(final.A):+.1f}°, beyond the roll limit"
            f" {roll_limit:g} and {ROLL_MARGIN:g} more: check that the arrow points to it"
        )
    if seed is not None and abs(_wrap(twelve(final.A) - seed)) > ROLL_AGREE:
        flags.append(
            f"its 12 o'clock is at {twelve(final.A):+.1f}°, its twin's at {seed:+.1f}°: check"
            " that the arrow points to its 12 o'clock"
        )
    return SlotResult(
        disc, roll, first, tick, turn, final, check, corners(final, device), flags, edge
    )


def register_image(
    image: Image.Image,
    device,
    watches: int,
    roll_limit: float,
    background,
    content=None,
    by_hand: int = 0,
    seeds=None,
):
    """Every slot of a layout image already brought to 2:1, left to right by its display's
    centre. The number of screens found must be ``watches``, or ``watches - by_hand`` when that
    many slots are given by hand. ``content`` is as for ``find_screens``. ``seeds``, from a twin
    (``Twin.seeds``), are (display centre, 12 o'clock) pairs: each screen takes its roll from the
    nearest."""
    grey = to_grey(np.asarray(image.convert("RGB")))
    blobs = find_screens(grey, content)
    if len(blobs) != watches and not (by_hand and len(blobs) == watches - by_hand):
        hand = f", or {watches - by_hand} with the {by_hand} given by --slot" if by_hand else ""
        raise GhgError(
            f"found {len(blobs)} screens where --watches says {watches}{hand}: each screen must"
            " be a separate dark blob, whole and uncovered"
        )
    images = Images(grey, reference(device, background))

    def seed(blob: Blob) -> float | None:
        if not seeds:
            return None
        x, y, w, h = blob.box
        centre = np.array([x + w / 2, y + h / 2])
        return min(seeds, key=lambda s: float(np.linalg.norm(s[0] - centre)))[1]

    slots = [register_slot(images, blob, device, roll_limit, seed(blob)) for blob in blobs]
    centre = np.asarray(device.display_centre, float)
    return sorted(slots, key=lambda slot: float(slot.final.apply([centre])[0, 0]))


WIDTH = 2000  # px: the narrowest a model's image may be at 2:1, and every layout's stored width
PLAIN_TOLERANCE = 12  # grey levels, on every channel
PLAIN_SHARE = 0.75  # of the border's pixels: a watch may touch an edge


def _rgb(image: Image.Image) -> np.ndarray:
    image = ImageOps.exif_transpose(image)
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        flat = Image.new("RGB", rgba.size, (255, 255, 255))
        flat.paste(rgba, mask=rgba.getchannel("A"))
        return np.asarray(flat)
    return np.asarray(image.convert("RGB"))


def _margins(near: np.ndarray) -> tuple[int, int, int, int]:
    """How many whole rows or columns of background there are at the top, bottom, left, right."""
    rows, cols = near.all(axis=1), near.all(axis=0)

    def run(flags) -> int:
        return int(np.argmin(flags)) if not flags.all() else len(flags)

    return run(rows), run(rows[::-1]), run(cols), run(cols[::-1])


def _background(rgb: np.ndarray) -> tuple[int, int, int]:
    border = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]]).astype(int)
    background = tuple(int(v) for v in np.median(border, axis=0))
    if (np.abs(border - background) <= PLAIN_TOLERANCE).all(axis=1).mean() < PLAIN_SHARE:
        raise GhgError(
            "the image's background is not plain: its edges must be one flat colour, as the"
            " prompt asks"
        )
    return background


def _framed(rgb: np.ndarray, background, frame) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    """``rgb`` cut or padded with the background to ``frame``: x0, y0 (its top-left corner in the
    image, either may be negative) and its width, at 2:1."""
    x0, y0, width = frame
    height = width // 2
    out = np.empty((height, width, 3), np.uint8)
    out[:] = background
    h, w = rgb.shape[:2]
    sx0, sy0, sx1, sy1 = max(0, x0), max(0, y0), min(w, x0 + width), min(h, y0 + height)
    if sx1 <= sx0 or sy1 <= sy0:
        raise GhgError("the twin's frame misses the image")
    out[sy0 - y0 : sy1 - y0, sx0 - x0 : sx1 - x0] = rgb[sy0:sy1, sx0:sx1]
    return out, (sx0 - x0, sy0 - y0, sx1 - x0, sy1 - y0)


def normalise(image: Image.Image, frame=None):
    """The image brought to 2:1, evenly on both sides: trimmed where the background's margins
    allow, padded with the background otherwise; or, given a ``frame`` (``Twin.frame``), cut or
    padded to that. Returns it (RGB), the background colour, and the box (x0, y0, x1, y1) the
    model's image covers in it, padding excluded."""
    rgb = _rgb(image)
    background = _background(rgb)
    if frame is not None:
        rgb, content = _framed(rgb, background, frame)
    else:
        rgb, content = _to_two_by_one(rgb, background)
    out = Image.fromarray(np.ascontiguousarray(rgb))
    if out.width < WIDTH:
        raise GhgError(
            f"the image is {out.width}x{out.height} at 2:1; a layout must be at least"
            f" {WIDTH} px wide"
        )
    return out, background, content


def _to_two_by_one(rgb: np.ndarray, background) -> tuple[np.ndarray, tuple[int, int, int, int]]:
    near = (np.abs(rgb.astype(int) - background) <= PLAIN_TOLERANCE).all(axis=2)
    top, bottom, left, right = _margins(near)
    height, width = near.shape
    pad = [0, 0, 0, 0]  # top, bottom, left, right
    if width < 2 * height:
        new_height = -(-width // 2)
        cut = height - new_height
        if top >= cut // 2 and bottom >= cut - cut // 2:
            rgb = rgb[cut // 2 : cut // 2 + new_height]
            pad[3] = 2 * new_height - width
        else:
            extra = 2 * height - width
            pad[2:] = [extra // 2, extra - extra // 2]
    elif width > 2 * height:
        new_width = 2 * height
        cut = width - new_width
        if left >= cut // 2 and right >= cut - cut // 2:
            rgb = rgb[:, cut // 2 : cut // 2 + new_width]
        else:
            new_height = -(-width // 2)
            extra = new_height - height
            pad[:2] = [extra // 2, extra - extra // 2]
            pad[3] = 2 * new_height - width
    if any(pad):
        rgb = np.pad(rgb, ((pad[0], pad[1]), (pad[2], pad[3]), (0, 0)))
        h, w = rgb.shape[:2]
        rgb[: pad[0]] = background
        rgb[h - pad[1] :] = background
        rgb[:, : pad[2]] = background
        rgb[:, w - pad[3] :] = background
    h, w = rgb.shape[:2]
    return rgb, (pad[2], pad[0], w - pad[3], h - pad[1])


TWIN_SHIFT = 10.0  # px of the source's stored image: the most a twin's screen may have moved


class NotTwins(GhgError):
    """An image whose screens do not line up with those of the layout it was edited from."""


@dataclass
class Twin:
    """An image edited from a layout (``--made-from``), lined up with that layout's stored image
    by their screens: a point p of the image, as given, is at ``scale`` · p + ``offset`` there."""

    scale: float
    offset: np.ndarray
    shift: float  # the largest distance between paired screens, in the source's pixels
    size: tuple[int, int]  # the source's stored image
    twelves: list[tuple[np.ndarray, float]]  # each source slot's display centre and 12 o'clock

    @property
    def frame(self) -> tuple[int, int, int]:
        """The source's framing in the image: its top-left corner and its width, at 2:1."""
        x0, y0 = np.round(-self.offset / self.scale).astype(int)
        return int(x0), int(y0), 2 * round(self.size[0] / self.scale / 2)

    def in_frame(self, points) -> np.ndarray:
        """Points of the source's stored image, carried into the image cut to ``frame``."""
        x0, y0, _ = self.frame
        return (np.asarray(points, float) - self.offset) / self.scale - np.array([x0, y0], float)

    def seeds(self) -> list[tuple[np.ndarray, float]]:
        """The source's (display centre, 12 o'clock) pairs, the centres in the image cut to
        ``frame``."""
        return [(self.in_frame(c), t) for c, t in self.twelves]


def _screens(grey: np.ndarray, device) -> tuple[np.ndarray, list[tuple[int, int, int, int]]]:
    """The screens' dark-disc centres and their boxes (x, y, w, h)."""
    blobs = find_screens(grey)
    centres = np.array([dark_disc(blob, device).centre for blob in blobs]).reshape(-1, 2)
    return centres, [blob.box for blob in blobs]


def slot_twelve(corners) -> tuple[np.ndarray, float]:
    """A slot's display centre and the direction of its 12 o'clock, from its corners."""
    h = homography([(0, 0), (1, 0), (1, 1), (0, 1)], corners)
    centre, top = apply(h, [(0.5, 0.5), (0.5, 0.0)])
    d = top - centre
    return centre, float(np.degrees(np.arctan2(d[0], -d[1])))


def match_twin(image: Image.Image, source: Image.Image, corners, device) -> Twin:
    """``image`` lined up with ``source``, the stored image of the layout it was edited from, whose
    slots' corners are ``corners``: the scale and shift that best carry the image's screens onto
    the source's, paired left to right. Raises ``NotTwins`` when the screens cannot be paired, when
    one has moved more than ``TWIN_SHIFT``, or when the source's frame here would be unusable
    (under ``WIDTH`` wide, off the image, or cutting a screen, which would then not be found)."""
    rgb = _rgb(image)
    p, boxes = _screens(to_grey(rgb), device)
    q, _ = _screens(to_grey(np.asarray(source.convert("RGB"))), device)
    if min(len(p), len(q)) < 2:
        raise NotTwins(f"fewer than two screens to line up by ({len(q)} in it, {len(p)} here)")
    if len(p) != len(q):
        raise NotTwins(f"its {len(q)} screens and this image's {len(p)} do not pair up")
    pm, qm = p.mean(axis=0), q.mean(axis=0)
    scale = float(((p - pm) * (q - qm)).sum() / ((p - pm) ** 2).sum())
    offset = qm - scale * pm
    shift = float(np.linalg.norm(scale * p + offset - q, axis=1).max())
    if not scale > 0 or shift > TWIN_SHIFT:
        raise NotTwins(
            f"its screens and this image's lie up to {shift:.1f} px apart (over {TWIN_SHIFT:g})"
        )
    twin = Twin(scale, offset, shift, source.size, [slot_twelve(c) for c in corners])
    x0, y0, width = twin.frame
    height, (h, w) = width // 2, rgb.shape[:2]
    if width < WIDTH:
        raise NotTwins(f"its frame here would be {width}x{height}, under {WIDTH} px wide")
    if x0 >= w or y0 >= h or x0 + width <= 0 or y0 + height <= 0:
        raise NotTwins("its frame here misses the image")
    # as find_screens drops a screen touching the frame's edge, each must lie strictly inside it
    for k, (x, y, bw, bh) in enumerate(boxes, 1):
        if not (x > x0 and y > y0 and x + bw < x0 + width and y + bh < y0 + height):
            raise NotTwins(f"its frame here would cut screen {k} from the left")
    return twin


TWIN_SHAPE = 10.0  # px of the stored image: the farthest a corner may lie from its twin's


@dataclass
class TwinShape:
    """A slot's corners against its twin's slot's, in the same (the stored image's) pixels."""

    twin: int  # the twin's slot, numbered from 0
    distance: float  # the largest distance between a corner and its twin's
    flagged: bool = False  # over ``TWIN_SHAPE``
    suggestion: np.ndarray | None = None  # flagged: the twin's corners, shifted by ``shift``
    shift: np.ndarray | None = None  # the other slots' mean offset; None when none was within


class NotPaired(GhgError):
    """Slots that cannot be paired one to one with their twin's."""


def pair_twins(corners, twins, skip=()) -> dict[int, int]:
    """Each slot not numbered (from 0) in ``skip`` (one given by hand), paired with the twin's slot
    whose display centre lies nearest its own, as its roll was (``Twin.seeds``): by position, not
    by number, since two watches at nearly the same x may sort either way. Raises ``NotPaired``
    when the counts differ or two slots lie nearest the same twin's slot."""
    if len(corners) != len(twins):
        raise NotPaired(f"it has {len(twins)} slots, this layout {len(corners)}")
    theirs = np.array([slot_twelve(t)[0] for t in twins])
    pairs = {}
    for k, c in enumerate(corners):
        if k not in skip:
            pairs[k] = int(np.argmin(np.linalg.norm(theirs - slot_twelve(c)[0], axis=1)))
    for k, j in pairs.items():
        same = [i for i, other in pairs.items() if other == j]
        if len(same) > 1:
            raise NotPaired(
                f"slots {' and '.join(str(i + 1) for i in same)} both lie nearest its slot {j + 1}"
            )
    return pairs


def compare_twins(corners, twins, skip=()) -> list[TwinShape | None]:
    """Each slot's corners against its twin's slot's (``twins``, carried into the same pixels),
    paired by ``pair_twins``; None for a slot numbered (from 0) in ``skip``, one given by hand. A
    slot whose corners lie more than ``TWIN_SHAPE`` from its twin's is flagged, and offered its
    twin's corners shifted by the mean offset, corner for corner, of the other slots within
    ``TWIN_SHAPE`` of their twins' (those slots' edit moved them that much), or as they are when
    no other slot is."""
    corners = [np.asarray(c, float) for c in corners]
    twins = [np.asarray(c, float) for c in twins]
    pairs = pair_twins(corners, twins, skip)
    shapes: list[TwinShape | None] = [
        TwinShape(pairs[k], float(np.linalg.norm(c - twins[pairs[k]], axis=1).max()))
        if k in pairs
        else None
        for k, c in enumerate(corners)
    ]
    for k, shape in enumerate(shapes):
        if shape is None or shape.distance <= TWIN_SHAPE:
            continue
        others = [
            (corners[j] - twins[other.twin]).mean(axis=0)
            for j, other in enumerate(shapes)
            if j != k and other is not None and other.distance <= TWIN_SHAPE
        ]
        shape.flagged = True
        shape.shift = np.mean(others, axis=0) if others else None
        shape.suggestion = twins[shape.twin] + (shape.shift if others else 0.0)
    return shapes


def stored(image: Image.Image) -> tuple[Image.Image, float]:
    """The 2:1 image ``normalise`` returns, scaled down (Lanczos) to the size every layout is
    stored at, ``WIDTH`` x ``WIDTH / 2``, and the scale. Registration runs on the full-size image,
    whose edges are the model's own; its corners are then scaled by the same factor, since a
    point at x in the full image is at x times the scale in the stored one."""
    if image.width == WIDTH:
        return image, 1.0
    return image.resize((WIDTH, WIDTH // 2), Image.Resampling.LANCZOS), WIDTH / image.width
