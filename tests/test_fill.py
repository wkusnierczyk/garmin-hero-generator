import numpy as np
import pytest
from PIL import Image, ImageDraw

from garmin_hero_generator.cli import main
from garmin_hero_generator.devices import get_device
from garmin_hero_generator.errors import GhgError
from garmin_hero_generator.fill import compose, load_face, parse_size
from garmin_hero_generator.layouts import get_layout, load_layout
from garmin_hero_generator.testcard import test_card

DEVICE = get_device("epix2pro47mm")
FULL = [[0, 0], [416, 0], [416, 416], [0, 416]]
SQUARE = [[100, 50], [300, 50], [300, 250], [100, 250]]


def _save(image, path):
    image.save(path)
    return path


def _noise(seed=1):
    rng = np.random.default_rng(seed)
    return Image.fromarray(rng.integers(0, 256, (416, 416, 3), dtype=np.uint8))


def _disc(size, centre, radius):
    yy, xx = np.mgrid[0 : size[1], 0 : size[0]]
    return np.hypot(xx + 0.5 - centre[0], yy + 0.5 - centre[1]) < radius


def test_identity_slot(make_layout, tmp_path):
    layout = load_layout(make_layout("id", [FULL], size=(832, 416), background="#000000"))
    face = load_face(_save(_noise(), tmp_path / "noise.png"), DEVICE)
    out = np.asarray(compose(layout, [face], size=(832, 416))).astype(int)
    expected = np.asarray(face.image).astype(int)
    inside = _disc((416, 416), (208, 208), 200)
    assert np.abs(out[:, :416][inside] - expected[inside]).max() <= 2


def test_known_slot(make_layout, tmp_path):
    layout = load_layout(make_layout("k", [SQUARE]))
    face = load_face(_save(Image.new("RGB", (416, 416), "red"), tmp_path / "red.png"), DEVICE)
    out = compose(layout, [face], size=(800, 400))
    assert np.abs(np.subtract(out.getpixel((200, 150)), (255, 0, 0))).max() <= 2
    assert out.getpixel((20, 20)) == (255, 255, 255)
    assert out.getpixel((105, 55)) == (255, 255, 255)


def test_repeatable(make_layout, tmp_path):
    layout = load_layout(make_layout("r", [SQUARE]))
    face = load_face(_save(_noise(), tmp_path / "noise.png"), DEVICE)
    first = np.asarray(compose(layout, [face], size=(800, 400)))
    assert np.array_equal(first, np.asarray(compose(layout, [face], size=(800, 400))))


def test_render_face(make_layout, tmp_path):
    layout = load_layout(make_layout("v", [SQUARE]))
    render = Image.new("RGBA", DEVICE.render_size, (255, 255, 255, 0))
    (cx, cy), r = DEVICE.display_centre, DEVICE.display_radius
    ImageDraw.Draw(render).ellipse([cx - r, cy - r, cx + r, cy + r], fill=(0, 0, 255, 255))
    capture = Image.new("RGB", DEVICE.display_size, (0, 0, 255))
    a = compose(layout, [load_face(_save(render, tmp_path / "r.png"), DEVICE)], (800, 400))
    b = compose(layout, [load_face(_save(capture, tmp_path / "c.png"), DEVICE)], (800, 400))
    assert np.abs(np.asarray(a).astype(int) - np.asarray(b).astype(int)).mean() <= 1


def test_face_modes(make_layout, tmp_path):
    layout = load_layout(make_layout("m", [SQUARE]))
    card = test_card(DEVICE, 1)
    grey = card.convert("L")
    faces = {
        "RGB": card,
        "P": card.convert("P"),
        "RGBA": card.convert("RGBA"),
        "L": grey,
        "I;16": Image.fromarray(np.asarray(grey).astype(np.uint16) * 257),
    }
    out = {}
    for mode, image in faces.items():
        assert image.mode == mode
        path = _save(image, tmp_path / f"{mode.replace(';', '')}.png")
        out[mode] = np.asarray(compose(layout, [load_face(path, DEVICE)], (800, 400))).astype(int)
    assert np.abs(out["P"] - out["RGB"]).mean() <= 2
    assert np.abs(out["RGBA"] - out["RGB"]).mean() <= 2
    assert np.abs(out["I;16"] - out["L"]).mean() <= 2


def test_wrong_face_count(tmp_path):
    face = load_face(_save(test_card(DEVICE, 1), tmp_path / "f.png"), DEVICE)
    with pytest.raises(GhgError) as error:
        compose(get_layout("4b-white"), [face] * 3)
    assert "3" in str(error.value) and "4" in str(error.value)


@pytest.mark.parametrize("text", ["1440*720", "abc", "0x0", "1440x721"])
def test_bad_size(text):
    with pytest.raises(GhgError, match=text.replace("*", r"\*")):
        parse_size(text)


def test_good_size():
    assert parse_size("900x450") == (900, 450)


def _faces(tmp_path, n=4):
    return [str(_save(test_card(DEVICE, k), tmp_path / f"face{k}.png")) for k in range(1, n + 1)]


def test_cli_generate(tmp_path, capsys):
    out = tmp_path / "hero.png"
    args = ["generate", "--layout", "4b-white", "--faces", *_faces(tmp_path), "-o", str(out)]
    assert main(args) == 0
    with Image.open(out) as image:
        assert image.size == (1440, 720)
    assert main(args) == 1
    assert str(out) in capsys.readouterr().err
    assert main([*args, "--force"]) == 0


def test_output_dir_missing(tmp_path, capsys):
    out = tmp_path / "missing" / "hero.png"
    args = ["generate", "--layout", "4b-white", "--faces", *_faces(tmp_path), "-o", str(out)]
    assert main(args) == 1
    assert "missing" in capsys.readouterr().err


def test_face_missing(tmp_path, capsys):
    faces = _faces(tmp_path, 3) + [str(tmp_path / "nowhere.png")]
    out = tmp_path / "hero.png"
    assert main(["generate", "--layout", "4b-white", "--faces", *faces, "-o", str(out)]) == 1
    assert "nowhere.png" in capsys.readouterr().err


def test_test_card():
    card = test_card(DEVICE, 3)
    assert card.size == (416, 416) and card.mode == "RGB"
    assert card.getpixel((208, round(208 - 0.87 * 208 + 4))) == (255, 255, 255)
    assert (0, 255, 0) in [card.getpixel((x, 208)) for x in range(408, 416)]
