import numpy as np
import pytest

pytest.importorskip("cv2")

from synth import make_affine, synth_layout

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
