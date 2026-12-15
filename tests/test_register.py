import numpy as np
import pytest
from PIL import Image

pytest.importorskip("cv2")

from synth import make_affine, paint_ring, synth_layout, true_corners
from synth import two_touching as synth_two_touching

from garmin_hero_generator import register as reg
from garmin_hero_generator.devices import get_device
from garmin_hero_generator.errors import GhgError

DEVICE = get_device("epix2pro47mm")


def grey(image):
    return reg.to_grey(np.asarray(image))


def two_touching(rolls=(-22, 22), squash=(0.85, 0.9)):
    return synth_two_touching(DEVICE, rolls, squash)


@pytest.mark.parametrize("background", [(255, 255, 255), (0, 0, 0), (26, 43, 60)])
def test_reference_is_the_attached_image_in_grey(background):
    assert np.array_equal(
        reg.reference(DEVICE, background), reg.to_grey(DEVICE.blank_on(background))
    )


def test_find_screens_touching():
    image = synth_layout(DEVICE, two_touching())
    blobs = reg.find_screens(grey(image))
    assert len(blobs) == 2
    centres = [b.box[0] + b.box[2] / 2 for b in blobs]
    assert abs(centres[0] - 700) < 20 and abs(centres[1] - 1150) < 20


def test_find_screens_drops_edge_blobs():
    image = synth_layout(DEVICE, two_touching(), background="#000000")
    assert len(reg.find_screens(grey(image))) == 2


def test_twelve():
    assert abs(reg.twelve(np.eye(2))) < 1e-9
    c, s = np.cos(np.radians(10)), np.sin(np.radians(10))
    assert abs(reg.twelve(np.array([[c, -s], [s, c]])) - 10) < 1e-9


@pytest.mark.parametrize("roll", [-22, 22])
def test_roll_within_window(roll):
    truth = make_affine(DEVICE, (1000, 500), 0.8, roll, 0.85, 20)
    image = synth_layout(DEVICE, [truth])
    g = grey(image)
    blob = reg.find_screens(g)[0]
    disc = reg.dark_disc(blob, DEVICE)
    result = reg.roll_search(
        reg.Images(g, reg.reference(DEVICE, (255, 255, 255))), blob, disc, DEVICE, 15
    )
    found = reg.affine_for_roll(disc, DEVICE.dark_disc_radius, DEVICE.dark_disc_centre, result.rho)
    assert abs(reg.twelve(truth.A) - roll) < 1e-6
    assert abs(reg.twelve(found.A) - roll) < 0.3
    assert not result.flagged


def test_guard_flags_half_turn():
    truth = make_affine(DEVICE, (1000, 500), 0.8, 180, 0.9, 20)
    image = synth_layout(DEVICE, [truth])
    g = grey(image)
    blob = reg.find_screens(g)[0]
    disc = reg.dark_disc(blob, DEVICE)
    result = reg.roll_search(
        reg.Images(g, reg.reference(DEVICE, (255, 255, 255))), blob, disc, DEVICE, 15
    )
    assert result.flagged


def test_known_affines():
    truths = two_touching()
    image = synth_layout(DEVICE, truths)
    slots = reg.register_image(image, DEVICE, 2, 15, (255, 255, 255))
    for slot, truth in zip(slots, truths):
        assert np.abs(np.array(slot.corners) - true_corners(DEVICE, truth)).max() < 0.5
        assert slot.flags == []


def test_ring_decides():
    truth = make_affine(DEVICE, (1000, 500), 0.8, 10, 0.9, 30)
    r0, d = DEVICE.dark_disc_radius, DEVICE.dark_disc_centre
    image = synth_layout(
        DEVICE, [truth], paint=lambda rgba, k: paint_ring(rgba, d, r0 - 1, r0 + 4, 45, 135)
    )
    (slot,) = reg.register_image(image, DEVICE, 1, 15, (255, 255, 255))
    final = np.array(slot.corners)
    assert np.abs(final - true_corners(DEVICE, truth)).max() < 0.5
    assert np.abs(final - reg.corners(slot.first, DEVICE)).max() > 1


@pytest.mark.parametrize("error", [-10, 12])
def test_turn_corrects_step_two(monkeypatch, error):
    """Step 2 off by ``error`` degrees (as on a tilted, model-drawn watch): step 4 turns the map
    back to the bezel's own marks."""
    truth = make_affine(DEVICE, (1000, 500), 0.8, 8, 0.85, 20)
    image = synth_layout(DEVICE, [truth])
    search = reg.roll_search

    def off(*args):
        found = search(*args)
        return reg.RollResult(found.rho + error, found.ncc, found.high, found.high_flipped)

    monkeypatch.setattr(reg, "roll_search", off)
    (slot,) = reg.register_image(image, DEVICE, 1, 15, (255, 255, 255))
    assert abs(reg.twelve(slot.first.A) - 8) > 8  # step 2 was off
    assert abs(reg.twelve(slot.final.A) - 8) < 0.2
    assert np.abs(np.array(slot.corners) - true_corners(DEVICE, truth)).max() < 1
    assert slot.flags == []


@pytest.mark.parametrize(
    "painted, doubtful",
    [
        ((248, 292, (90, 90, 90)), False),  # the lettering gone: the ticks still fix it
        ((200, 292, (10, 10, 10)), True),  # the whole face gone: nothing fixes it
        # only circles left (a plain ring where the tick ring was, the ticks and lettering
        # gone): they say nothing of the angle, though they correlate well at every turn
        (
            (
                (200, 248, (10, 10, 10)),
                (227, 231, (200, 200, 200)),
                (248, 292, (90, 90, 90)),
            ),
            True,
        ),
        # circles and one 5 degree break in the ring (Codex, PR #17): a peak that stands apart
        # but matches almost nothing
        (
            (
                (200, 248, (10, 10, 10)),
                (227, 230, (200, 200, 200), 5),
                (248, 292, (90, 90, 90)),
            ),
            True,
        ),
    ],
)
def test_turn_search_needs_the_marks(painted, doubtful):
    truth = make_affine(DEVICE, (1000, 500), 0.7, -20, 0.8, 40)
    bands = painted if isinstance(painted[0], tuple) else (painted,)
    c = DEVICE.tick_ring_centre

    def paint(rgba, k):
        for r_in, r_out, colour, *start in bands:
            rgba = paint_ring(rgba, c, r_in, r_out, start[0] if start else 0, 359.99, colour)
        return rgba

    image = synth_layout(DEVICE, [truth], paint=paint)
    images = reg.Images(grey(image), reg.reference(DEVICE, (255, 255, 255)))
    turn = reg.turn_search(images, truth, DEVICE)
    assert turn.doubtful == doubtful
    if not doubtful:
        assert abs(turn.degrees) < 0.2


@pytest.mark.parametrize(
    "turn, message",
    [
        ((0.5, 0.2, 0.005), "bezel's marks"),  # a rival as good
        ((reg.TURN_LIMIT, 0.2, 0.05), "bezel's marks"),  # at the limit
        ((-19.0, 0.2, 0.05), "beyond the roll limit"),  # 12 o'clock past 15 + 10
        ((0.5, 0.2, 0.05), None),
    ],
)
def test_turn_flags(monkeypatch, turn, message):
    monkeypatch.setattr(reg, "turn_search", lambda *args: reg.TurnResult(*turn))
    truth = make_affine(DEVICE, (1000, 500), 0.8, -10, 0.9, 20)
    (slot,) = reg.register_image(synth_layout(DEVICE, [truth]), DEVICE, 1, 15, (255, 255, 255))
    if message is None:
        assert slot.flags == []
    else:
        assert any(message in flag for flag in slot.flags)


def test_fallback():
    truths = two_touching(rolls=(-5, 8))
    c, r = DEVICE.tick_ring_centre, DEVICE.tick_ring_radius

    def paint(rgba, k):
        return paint_ring(rgba, c, r - 6, r + 6, 0, 200) if k == 0 else rgba

    image = synth_layout(DEVICE, truths, paint=paint)
    slots = reg.register_image(image, DEVICE, 2, 15, (255, 255, 255))
    assert slots[0].tick.affine is None
    assert abs(slots[0].turn.degrees) < 0.2
    kept = reg.turned(slots[0].first, slots[0].turn.degrees, DEVICE.tick_ring_centre)
    assert slots[0].corners == reg.corners(kept, DEVICE)
    assert any("tick ring" in flag for flag in slots[0].flags)
    assert slots[1].flags == []


def test_rays_leaving_image():
    """Rays that leave the image find nothing, though the border beyond a white image would
    read as a dark band and its edge as a peak (45 of these rays would count without it)."""
    white = np.full((1000, 2000), 255, np.uint8)
    images = reg.Images(white, white)
    c = np.asarray(DEVICE.display_centre)
    at_edge = reg.Affine(np.eye(2), np.array([1775.0, 500.0]) - c)
    result = reg.tick_anchor(images, at_edge, DEVICE)
    assert result.rays == 0 and result.affine is None


def test_watch_near_edge():
    truth = make_affine(DEVICE, (1780, 500), 0.8, 5, 0.9, 30)  # the case runs off the right
    (slot,) = reg.register_image(synth_layout(DEVICE, [truth]), DEVICE, 1, 15, (255,) * 3)
    assert np.abs(np.array(slot.corners) - true_corners(DEVICE, truth)).max() < 0.5
    assert slot.flags == []


def test_cut_screen_not_counted():
    """A screen the image's left edge cuts is not a screen, also once padding has moved it off
    the edge: the edge that counts is the model's image's, not the padded canvas's."""
    big = make_affine(DEVICE, (1200, 675), 1.6, 0)  # touches top and bottom: the sides are padded
    cut = make_affine(DEVICE, (120, 675), 0.8, 0)  # its screen runs off the left edge
    image = synth_layout(DEVICE, [big, cut], size=(2400, 1350))
    assert len(reg.find_screens(grey(image))) == 1
    padded, background, box = reg.normalise(image)
    assert padded.size == (2700, 1350) and box == (150, 0, 2550, 1350)
    with pytest.raises(GhgError, match="found 1 screens"):
        reg.register_image(padded, DEVICE, 2, 15, background, box)


def test_degenerate_conic_falls_back(monkeypatch):
    monkeypatch.setattr(reg, "ellipse", lambda conic: None)
    truths = two_touching(rolls=(-5, 8))
    slots = reg.register_image(synth_layout(DEVICE, truths), DEVICE, 2, 15, (255, 255, 255))
    for slot in slots:
        assert slot.tick.affine is None
        assert abs(slot.turn.degrees) < 0.2
        kept = reg.turned(slot.first, slot.turn.degrees, DEVICE.tick_ring_centre)
        assert slot.corners == reg.corners(kept, DEVICE)
        assert any("ellipse" in flag for flag in slot.flags)


def test_cross_check():
    a = reg.Affine(np.eye(2) * 0.8, np.array([100.0, 50.0]))
    b = reg.Affine(a.A, a.t + (3, 4))
    assert abs(reg.cross_check(a, b, DEVICE) - 5.0) < 1e-9


def content(size, box, background=(255, 255, 255)):
    """An image of the background with a black box (x0, y0, x1, y1) as its content."""
    image = Image.new("RGB", size, background)
    image.paste((0, 0, 0), box)
    return image


def test_normalise_trims_height():
    out, background, box = reg.normalise(content((2400, 1350), (1000, 175, 1400, 1175)))
    assert box == (0, 0, 2400, 1200)
    assert out.size == (2400, 1200) and background == (255, 255, 255)
    assert np.asarray(out)[100:1100, 1000:1400].max() == 0  # the content, intact
    assert (np.asarray(out) == 0).all(axis=2).sum() == 400 * 1000


def test_normalise_pads_sides():
    out, _, box = reg.normalise(content((2400, 1350), (1000, 0, 1400, 1350)))
    assert box == (150, 0, 2550, 1350)
    assert out.size == (2700, 1350)
    assert (np.asarray(out) == 0).all(axis=2).sum() == 400 * 1350
    assert np.asarray(out)[:, :150].min() == 255 and np.asarray(out)[:, -150:].min() == 255


def test_normalise_trims_width():
    out, *_ = reg.normalise(content((2600, 1100), (500, 100, 2100, 1000)))
    assert out.size == (2200, 1100)
    assert (np.asarray(out) == 0).all(axis=2).sum() == 1600 * 900


def test_normalise_pads_height():
    out, _, box = reg.normalise(content((2600, 1100), (0, 100, 2600, 1000)))
    assert box == (0, 100, 2600, 1200)
    assert out.size == (2600, 1300)
    assert (np.asarray(out) == 0).all(axis=2).sum() == 2600 * 900


def test_normalise_odd_width():
    out, *_ = reg.normalise(content((2401, 1350), (1000, 175, 1400, 1175)))
    assert out.size[0] == 2 * out.size[1] and out.size[0] >= 2401


def test_normalise_too_small():
    with pytest.raises(GhgError, match="2000"):
        reg.normalise(content((1800, 900), (800, 300, 1000, 600)))


def test_normalise_not_plain():
    ramp = np.tile(np.linspace(0, 255, 2400).astype(np.uint8)[None, :, None], (1200, 1, 3))
    with pytest.raises(GhgError, match="plain"):
        reg.normalise(Image.fromarray(ramp))


def test_normalise_modes():
    base = content((2400, 1350), (1000, 175, 1400, 1175), (250, 250, 250))
    expected = np.asarray(reg.normalise(base)[0])
    for image in (
        base.convert("RGBA"),
        base.convert("P", palette=Image.Palette.ADAPTIVE, colors=8),
        base.convert("L").convert("RGB"),
    ):
        assert np.array_equal(np.asarray(reg.normalise(image)[0]), expected)
    assert np.array_equal(np.asarray(reg.normalise(base.convert("L"))[0]), expected)


def test_blob_count_mismatch():
    image = synth_layout(DEVICE, two_touching())
    with pytest.raises(GhgError, match=r"found 2 screens .* says 3"):
        reg.register_image(image, DEVICE, 3, 15, (255, 255, 255))


def test_stored_is_2000x1000():
    image = content((4000, 2000), (1000, 500, 3000, 1500))
    out, scale = reg.stored(image)
    assert out.size == (2000, 1000) and scale == 0.5
    ys, xs = np.nonzero((np.asarray(out) < 128).all(axis=2))
    assert (xs.min(), xs.max(), ys.min(), ys.max()) == (500, 1499, 250, 749)


def test_stored_keeps_a_2000_image():
    image = content((2000, 1000), (800, 300, 1200, 700))
    out, scale = reg.stored(image)
    assert out is image and scale == 1.0


def _search(truth, limit, image=None):
    g = grey(image or synth_layout(DEVICE, [truth]))
    blob = reg.find_screens(g)[0]
    disc = reg.dark_disc(blob, DEVICE)
    images = reg.Images(g, reg.reference(DEVICE, (255, 255, 255)))
    return reg.roll_search(images, blob, disc, DEVICE, limit), disc


def test_roll_for():
    disc = reg.Disc(np.array([500.0, 400.0]), 180.0, 140.0, 35.0)
    r0, d = DEVICE.dark_disc_radius, DEVICE.dark_disc_centre
    for degrees in (-25.0, 0.0, 7.5, 170.0):
        rho = reg.roll_for(disc, r0, degrees)
        assert abs(reg.twelve(reg.affine_for_roll(disc, r0, d, rho).A) - degrees) < 1e-6


def test_roll_inside_window_is_not_at_its_edge():
    result, _ = _search(make_affine(DEVICE, (1000, 500), 0.8, 10, 0.85, 20), 15)
    assert not result.edge and result.inside is None


@pytest.mark.parametrize(
    "roll, limit, upright",
    [
        (30, 10, False),  # inside: the hour marks' alias, a peak 30 degrees off
        (40, 5, True),  # no peak inside: upright
    ],
)
def test_roll_at_window_edge(roll, limit, upright):
    """The watch turned past the window (#30): the best roll in it lies at its edge, and comes
    with a start inside it."""
    result, disc = _search(make_affine(DEVICE, (1000, 500), 0.8, roll, 0.85, 20), limit)
    r0, d = DEVICE.dark_disc_radius, DEVICE.dark_disc_centre
    window = limit + reg.ROLL_MARGIN
    edge = reg.twelve(reg.affine_for_roll(disc, r0, d, result.rho).A)
    inside = reg.twelve(reg.affine_for_roll(disc, r0, d, result.inside.rho).A)
    assert result.edge and abs(edge - window) < reg.ROLL_EDGE + 0.5
    assert abs(inside) < window - reg.ROLL_EDGE
    assert (abs(inside) < 1e-6) == upright
    assert result.inside.high_flipped == result.high_flipped


def _edge_result(truth_roll, edge_off, inside_off):
    """A roll search that settled ``edge_off`` degrees from the truth at its window's edge, with
    a start ``inside_off`` from it inside."""

    def search(images, blob, disc, device, roll_limit, seed=None):
        r0 = device.dark_disc_radius

        def at(off):
            return reg.RollResult(reg.roll_for(disc, r0, truth_roll + off), 0.5, 0.2, 0.1)

        inside = at(inside_off)
        found = at(edge_off)
        return reg.RollResult(found.rho, 0.5, 0.2, 0.1, edge=True, inside=inside)

    return search


@pytest.mark.parametrize(
    "edge_off, inside_off, taken, flagged",
    [
        (26, 3, "inside", "match better inside it"),  # step 4 cannot reach it from the edge (#30)
        (2, -27, "edge", "match better at the edge"),  # nor from inside
        (-12, 5, None, None),  # both reach it: no doubt
    ],
)
def test_edge_and_inside_choose_by_the_marks(monkeypatch, edge_off, inside_off, taken, flagged):
    from garmin_hero_generator.cli import _report

    truth = make_affine(DEVICE, (1000, 500), 0.8, -4, 0.85, 20)
    monkeypatch.setattr(reg, "roll_search", _edge_result(-4, edge_off, inside_off))
    (slot,) = reg.register_image(synth_layout(DEVICE, [truth]), DEVICE, 1, 15, (255, 255, 255))
    assert abs(reg.twelve(slot.final.A) + 4) < 0.3
    assert np.abs(np.array(slot.corners) - true_corners(DEVICE, truth)).max() < 1
    report = _report(1, slot, False)
    if taken == "inside":
        assert slot.edge is not None and slot.roll is not slot.edge and not slot.roll.edge
        assert f"inside the window, not {slot.edge.rho:+.1f} at its edge" in report
    elif taken == "edge":
        assert slot.edge is None and slot.roll.edge
        assert "at the window's edge (correlation" in report
    if flagged:
        (flag,) = [f for f in slot.flags if "window's edge" in f]
        assert flagged in flag and "12 o'clock at" in flag
    else:
        assert slot.flags == []


@pytest.mark.parametrize("seed_off, flagged", [(0.0, False), (8.0, True)])
def test_seeded_roll(seed_off, flagged):
    """A twin's 12 o'clock is taken unsearched; step 4 still has the last word, and a final roll
    far from the twin's is flagged."""
    truth = make_affine(DEVICE, (1000, 500), 0.8, 6, 0.85, 20)
    centre = truth.apply([DEVICE.display_centre])[0]
    seeds = [(centre + 5, 6 + seed_off), (centre + 800, -40.0)]
    image = synth_layout(DEVICE, [truth])
    (slot,) = reg.register_image(image, DEVICE, 1, 15, (255, 255, 255), seeds=seeds)
    assert slot.roll.seed == 6 + seed_off and not slot.roll.edge
    assert abs(reg.twelve(slot.first.A) - (6 + seed_off)) < 1e-6
    assert abs(reg.twelve(slot.final.A) - 6) < 0.3
    assert any("its twin's" in flag for flag in slot.flags) == flagged
    from garmin_hero_generator.cli import _report

    assert f"from its twin's 12 o'clock, {6 + seed_off:+.1f}°" in _report(1, slot, False)


@pytest.mark.parametrize("theta", [0.0, 90.0])
def test_near_edge_is_on_twelve_o_clock(theta):
    """The window bounds the 12 o'clock direction, not rho; on a tilted watch the two differ
    (Codex, PR #39: axes 180 and 95, theta 90, rho 39 puts 12 o'clock at 23.14 under ±25)."""
    disc = reg.Disc(np.array([500.0, 400.0]), 180.0, 95.0, theta)
    r0, d = DEVICE.dark_disc_radius, DEVICE.dark_disc_centre
    cases = [(23.001, True), (-23.001, True), (24.999, True), (22.999, False), (0.0, False)]
    for twelve, edge in cases:
        rho = reg.roll_for(disc, r0, twelve)
        assert reg.near_edge(disc, r0, d, rho, 25.0) == edge
    if theta == 90.0:
        assert reg.near_edge(disc, r0, d, 39.0, 25.0)
    assert not reg.near_edge(disc, r0, d, reg.roll_for(disc, r0, 179.0), 180.0)


def _twins(shift=(0, 0), scale=1.5, at=(30, 100), size=(3100, 1700)):
    """A source layout (2000x1000) and its twin, the same two watches on black, ``scale`` times
    the size, with the source's frame at ``at`` in an image of ``size``; ``shift`` moves the
    twin's second watch."""
    truths = two_touching(rolls=(-12, 9))
    source = synth_layout(DEVICE, truths)
    corners = [true_corners(DEVICE, t) for t in truths]
    moved = []
    for k, t in enumerate(truths):
        offset = np.array(at, float) + (shift if k else (0, 0))
        moved.append(reg.Affine(scale * t.A, scale * t.t + offset))
    twin = synth_layout(DEVICE, moved, size=size, background="#000000")
    return source, corners, twin, moved


def test_match_twin_frames_as_the_source():
    source, corners, image, moved = _twins()
    twin = reg.match_twin(image, source, corners, DEVICE)
    assert abs(twin.scale - 1 / 1.5) < 1e-3 and twin.shift < 1
    assert twin.frame == (30, 100, 3000)
    framed, background, content = reg.normalise(image, twin.frame)
    assert framed.size == (3000, 1500) and background == (0, 0, 0)
    assert content == (0, 0, 3000, 1500)
    for (centre, twelve), truth, c in zip(twin.seeds(), moved, corners, strict=True):
        expected = truth.apply([DEVICE.display_centre])[0] - (30, 100)
        assert np.abs(centre - expected).max() < 1
        assert abs(twelve - reg.slot_twelve(c)[1]) < 1e-6
    for truth, c in zip(moved, corners, strict=True):
        expected = true_corners(DEVICE, truth) - (30, 100)
        assert np.abs(twin.in_frame(c) - expected).max() < 1
    slots = reg.register_image(framed, DEVICE, 2, 15, (0, 0, 0), content, seeds=twin.seeds())
    for slot, c in zip(slots, corners, strict=True):
        assert np.abs(np.array(slot.corners) / 1.5 - c).max() < 1


SQUARE = np.array([[0, 0], [100, 0], [100, 100], [0, 100]], float)


def _slots(offsets, skewed=None, skew=(0, 0)):
    """Three twin slots 300 px apart and the image's, each moved by its offset; ``skewed``'s
    third corner moved by ``skew`` more."""
    twins = [SQUARE + (300 * k, 0) for k in range(3)]
    corners = [t + o for t, o in zip(twins, offsets, strict=True)]
    if skewed is not None:
        corners[skewed] = corners[skewed].copy()
        corners[skewed][2] += skew
    return corners, twins


def test_twin_shapes_within():
    """Slots within ``TWIN_SHAPE`` of their twins' (an edit that moved them a little) pass, each
    with its largest corner distance (#43)."""
    corners, twins = _slots([(3, 4), (-6, 0), (0, 0)], skewed=2, skew=(10, 0))
    shapes = reg.compare_twins(corners, twins)
    assert [round(s.distance, 6) for s in shapes] == [5, 6, 10]
    assert [s.twin for s in shapes] == [0, 1, 2]
    assert not any(s.flagged or s.suggestion is not None for s in shapes)


def test_twin_shape_beyond():
    """A slot whose corner strays more than ``TWIN_SHAPE`` from its twin's is flagged, and offered
    its twin's corners shifted by the mean offset of the other slots (#43)."""
    corners, twins = _slots([(1, 2), (3, 0), (2, 1)], skewed=1, skew=(30, -40))
    first, second, third = reg.compare_twins(corners, twins)
    assert not first.flagged and not third.flagged
    assert second.flagged and abs(second.distance - np.hypot(33, -40)) < 1e-9
    assert np.allclose(second.shift, (1.5, 1.5))
    assert np.allclose(second.suggestion, twins[1] + (1.5, 1.5))


def test_twin_shape_shift_skips_strays_and_hand_slots():
    """The shift is taken only from slots within ``TWIN_SHAPE`` and not given by hand; with none,
    the twin's corners are offered as they are (#43)."""
    corners, twins = _slots([(2, 0), (0, 0), (20, 0)])
    first, second, third = reg.compare_twins(corners, twins, skip={0})
    assert first is None and not second.flagged
    assert third.flagged and np.allclose(third.shift, (0, 0))
    assert np.allclose(third.suggestion, twins[2])
    corners, twins = _slots([(20, 0), (0, 0), (0, 30)])
    first, second, third = reg.compare_twins(corners, twins, skip={1})
    assert first.flagged and third.flagged and first.shift is None and third.shift is None
    assert np.allclose(first.suggestion, twins[0]) and np.allclose(third.suggestion, twins[2])


def test_twins_paired_by_position():
    """Two watches one above the other, at nearly the same x, may sort either way in the two
    layouts: each slot is paired with the twin's slot nearest it, not the one with its number, and
    its suggestion is numbered by its own place (Codex and Claude, PR #48)."""
    upper, lower = SQUARE + (950, 100), SQUARE + (951, 400)
    corners = [upper + (1, 1), lower + (40, 0)]
    first, second = reg.compare_twins(corners, [lower, upper])
    assert first.twin == 1 and not first.flagged and abs(first.distance - np.sqrt(2)) < 1e-9
    assert second.twin == 0 and second.flagged and np.allclose(second.suggestion, lower + (1, 1))


def test_twins_not_paired():
    """Slots that do not pair one to one with the twin's are not compared, and say why."""
    corners, twins = _slots([(0, 0), (0, 0), (0, 0)])
    with pytest.raises(reg.NotPaired, match="it has 2 slots, this layout 3"):
        reg.compare_twins(corners, twins[:2])
    crowded = [corners[0], corners[0] + (20, 0), corners[2]]
    with pytest.raises(reg.NotPaired, match="slots 1 and 2 both lie nearest its slot 1"):
        reg.compare_twins(crowded, twins)
    # a slot given by hand is not paired, so it crowds no other
    shapes = reg.compare_twins(crowded, twins, skip={1})
    assert shapes[1] is None and [shapes[0].twin, shapes[2].twin] == [0, 2]


def test_normalise_frame_pads():
    """A frame reaching past the image is padded with the background, as the source was."""
    image = content((2400, 1350), (1000, 175, 1400, 1175))
    out, _, box = reg.normalise(image, (-100, -200, 2600))
    assert out.size == (2600, 1300) and box == (100, 200, 2500, 1300)
    assert (np.asarray(out)[:200] == 255).all()


@pytest.mark.parametrize(
    "shift, watches, message",
    # two screens: a move along the line between them reads as a change of scale, so across it
    [
        ((0, 60), 2, "apart"),
        ((0, 0), 1, "fewer than two screens to line up by"),
        ((0, 0), 3, "its 3 screens and this image's 2 do not pair up"),
    ],
)
def test_not_twins(shift, watches, message):
    source, corners, image, _ = _twins(shift)
    if watches == 1:
        source = synth_layout(DEVICE, two_touching()[:1])
        corners = corners[:1]
    elif watches == 3:
        third = make_affine(DEVICE, (1650, 500), 0.7, 3)
        source = synth_layout(DEVICE, [*two_touching(), third])
        corners = [*corners, true_corners(DEVICE, third)]
    with pytest.raises(reg.NotTwins, match=message):
        reg.match_twin(image, source, corners, DEVICE)


@pytest.mark.parametrize("scale, ok", [(1.0, True), (0.998, False)])
def test_twin_frame_at_the_minimum_width(scale, ok):
    """A twin the size of its 2000 px source frames it at 2000; one a hair smaller (a watch moved
    a pixel or two) would frame it at 1996, too narrow to register (Codex, PR #39): not twins."""
    source, corners, image, _ = _twins(scale=scale, at=(0, 0), size=(2000, 1000))
    if ok:
        twin = reg.match_twin(image, source, corners, DEVICE)
        assert twin.frame == (0, 0, 2000)
        assert reg.normalise(image, twin.frame)[0].size == (2000, 1000)
    else:
        with pytest.raises(reg.NotTwins, match="1996x998, under 2000 px wide"):
            reg.match_twin(image, source, corners, DEVICE)


def test_twin_frame_cutting_a_screen():
    """Screens about 5 px from the source's top, moved -9 and +9 px in the twin about a common
    shift: they match (9 px apart), but the source's frame would cut the first, which framing on
    its own keeps whole (Codex, PR #39): not twins."""
    truths = [make_affine(DEVICE, (600, 200), 0.78, -6), make_affine(DEVICE, (1400, 200), 0.78, 5)]
    source = synth_layout(DEVICE, truths)
    top = min(b.box[1] for b in reg.find_screens(grey(source)))
    assert 2 <= top <= 8
    corners = [true_corners(DEVICE, t) for t in truths]
    moved = [reg.Affine(t.A, t.t + (0, 50 + dy)) for t, dy in zip(truths, (-9, 9))]
    image = synth_layout(DEVICE, moved, size=(2000, 1100), background="#000000")
    with pytest.raises(reg.NotTwins, match="cut screen 1"):
        reg.match_twin(image, source, corners, DEVICE)
    framed, _, box = reg.normalise(image)
    assert len(reg.find_screens(grey(framed), box)) == 2
