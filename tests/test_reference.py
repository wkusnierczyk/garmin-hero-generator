import numpy as np
import pytest
from PIL import Image

from garmin_hero_generator import cli
from garmin_hero_generator.cli import main, parse_background
from garmin_hero_generator.devices import get_device

DEVICE = get_device("epix2pro47mm")
CENTRE = tuple(round(v) for v in DEVICE.display_centre)


@pytest.fixture(autouse=True)
def in_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


def test_default_is_the_only_device_on_white(tmp_path, capsys):
    assert main(["reference"]) == 0
    out = tmp_path / "blank-white.png"
    assert capsys.readouterr().out == "blank-white.png\n"
    with Image.open(out) as image:
        assert image.mode == "RGB"
        assert image.size == DEVICE.render_size
        assert image.getpixel((0, 0)) == (255, 255, 255)
        assert image.getpixel(CENTRE) == (0, 0, 0)


@pytest.mark.parametrize(
    "background, name, colour",
    [
        ("black", "blank-black.png", (0, 0, 0)),
        ("#1A2b3C", "blank-1a2b3c.png", (0x1A, 0x2B, 0x3C)),
    ],
)
def test_background(tmp_path, background, name, colour):
    assert main(["reference", "--background", background]) == 0
    with Image.open(tmp_path / name) as image:
        assert image.getpixel((0, 0)) == colour
        assert image.getpixel(CENTRE) == (0, 0, 0)


def test_is_the_render_flattened_on_the_background(tmp_path):
    assert main(["reference", "--background", "#808080", "-o", "ref.png"]) == 0
    with Image.open(DEVICE.blank_path) as blank, Image.open(tmp_path / "ref.png") as written:
        expected = Image.new("RGBA", blank.size, (128, 128, 128, 255))
        expected.alpha_composite(blank.convert("RGBA"))
        diff = np.abs(np.asarray(written, int) - np.asarray(expected.convert("RGB"), int))
    assert diff.max() <= 1


@pytest.mark.parametrize("text", ["red", "#12345", "#1234567", "1a2b3c", "#gg0000", ""])
def test_bad_background(text, capsys):
    assert main(["reference", "--background", text]) == 1
    assert "give white, black or a colour as #rrggbb" in capsys.readouterr().err


def test_parse_background():
    assert parse_background("white") == ("white", (255, 255, 255))
    assert parse_background("#FFa500") == ("ffa500", (255, 165, 0))


def test_overwrites_only_with_force(tmp_path, capsys):
    (tmp_path / "blank-white.png").write_bytes(b"old")
    assert main(["reference"]) == 1
    assert "pass --force" in capsys.readouterr().err
    assert (tmp_path / "blank-white.png").read_bytes() == b"old"
    assert main(["reference", "--force"]) == 0
    with Image.open(tmp_path / "blank-white.png") as image:
        assert image.size == DEVICE.render_size


def test_output(tmp_path):
    (tmp_path / "sub").mkdir()
    assert main(["reference", "-o", "sub/attach.png"]) == 0
    assert (tmp_path / "sub" / "attach.png").exists()


@pytest.mark.parametrize(
    "path, message",
    [
        ("missing/blank.png", "does not exist"),
        (".", "is a directory"),
        ("blank.txt", "not an image type"),
    ],
)
def test_bad_output(path, message, capsys):
    assert main(["reference", "-o", path]) == 1
    assert message in capsys.readouterr().err


def test_unknown_device(capsys):
    assert main(["reference", "--device", "fenix9"]) == 1
    assert "unknown device 'fenix9'" in capsys.readouterr().err


def test_named_device():
    assert main(["reference", "--device", "epix2pro47mm"]) == 0


def test_several_devices_need_one_named(monkeypatch, capsys):
    monkeypatch.setattr(cli, "load_devices", lambda: {"a": DEVICE, "b": DEVICE})
    assert main(["reference"]) == 1
    assert "give --device, one of: a, b" in capsys.readouterr().err
