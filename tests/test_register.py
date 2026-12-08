import numpy as np
import pytest

pytest.importorskip("cv2")

from synth import make_affine, paint_ring, synth_layout, true_corners

from garmin_hero_generator import register as reg
from garmin_hero_generator.devices import get_device

DEVICE = get_device("epix2pro47mm")


def grey(image):
    return reg.to_grey(np.asarray(image))


def two_touching(rolls=(-22, 22), squash=(0.85, 0.9)):
    return [
        make_affine(DEVICE, (700, 500), 0.75, rolls[0], squash[0], 30),
        make_affine(DEVICE, (1150, 480), 0.8, rolls[1], squash[1], -50),
    ]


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


def turned(truth, target_twelve, centre):
    """``truth`` turned about ``centre`` (reference coordinates) until its 12 o'clock is
    ``target_twelve``: the same image of a circle about ``centre``, another roll."""
    delta = 0.0
    for _ in range(50):
        a = truth.A @ reg.rot(delta)
        error = (target_twelve - reg.twelve(a) + 180) % 360 - 180
        if abs(error) < 1e-10:
            break
        delta += error
    c = np.asarray(centre, float)
    return reg.Affine(a, truth.A @ c + truth.t - a @ c)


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
    expected = turned(truth, reg.twelve(slot.first.A), DEVICE.tick_ring_centre)
    final = np.array(slot.corners)
    assert np.abs(final - true_corners(DEVICE, expected)).max() < 0.5
    assert np.abs(final - reg.corners(slot.first, DEVICE)).max() > 1


def test_fallback():
    truths = two_touching(rolls=(-5, 8))
    c, r = DEVICE.tick_ring_centre, DEVICE.tick_ring_radius

    def paint(rgba, k):
        return paint_ring(rgba, c, r - 6, r + 6, 0, 200) if k == 0 else rgba

    image = synth_layout(DEVICE, truths, paint=paint)
    slots = reg.register_image(image, DEVICE, 2, 15, (255, 255, 255))
    assert slots[0].tick.affine is None
    assert slots[0].corners == reg.corners(slots[0].first, DEVICE)
    assert any("tick ring" in flag for flag in slots[0].flags)
    assert slots[1].flags == []


def test_rays_leaving_image():
    truth = make_affine(DEVICE, (1000, 500), 0.8, 0, 0.9, 30)
    images = reg.Images(grey(synth_layout(DEVICE, [truth])), reg.reference(DEVICE, (255,) * 3))
    off = reg.Affine(truth.A, truth.t + (990, 0))  # the display's centre at x = 1990
    result = reg.tick_anchor(images, off, DEVICE)
    assert result.affine is None and result.rays < reg.TICK_MIN_RAYS


def test_degenerate_conic_falls_back(monkeypatch):
    monkeypatch.setattr(reg, "ellipse", lambda conic: None)
    truths = two_touching(rolls=(-5, 8))
    slots = reg.register_image(synth_layout(DEVICE, truths), DEVICE, 2, 15, (255, 255, 255))
    for slot in slots:
        assert slot.tick.affine is None
        assert slot.corners == reg.corners(slot.first, DEVICE)
        assert any("ellipse" in flag for flag in slot.flags)


def test_cross_check():
    a = reg.Affine(np.eye(2) * 0.8, np.array([100.0, 50.0]))
    b = reg.Affine(a.A, a.t + (3, 4))
    assert abs(reg.cross_check(a, b, DEVICE) - 5.0) < 1e-9
