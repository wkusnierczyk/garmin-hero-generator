"""The review fixes of PR 8: user errors stay one line, odd inputs load, geometry is exact."""

import os
import zlib

import numpy as np
import pytest
from PIL import Image

from garmin_hero_generator.check import check_layout, write_preview
from garmin_hero_generator.cli import main
from garmin_hero_generator.devices import get_device
from garmin_hero_generator.errors import GhgError
from garmin_hero_generator.fill import _flatten, compose, load_face, parse_size
from garmin_hero_generator.layouts import load_layout
from garmin_hero_generator.testcard import test_card

DEVICE = get_device("epix2pro47mm")
LEFT = [[100, 50], [300, 50], [300, 250], [100, 250]]


def _faces(tmp_path, n=4):
    paths = []
    for k in range(1, n + 1):
        test_card(DEVICE, k).save(tmp_path / f"f{k}.png")
        paths.append(str(tmp_path / f"f{k}.png"))
    return paths


def _generate(tmp_path, out, *extra):
    return main(
        ["generate", "--layout", "4b-white", "--faces", *_faces(tmp_path), "-o", str(out), *extra]
    )


# --- degenerate corners (Codex 1, Claude I2, Claude minor 3)
@pytest.mark.parametrize(
    "corners",
    [
        [[100, 100]] * 4,
        [[100, 100], [200, 100], [300, 100], [400, 100]],
        [[100, 50], [100, 250], [300, 250], [300, 50]],
        [[100, 50], [float("nan"), 50], [300, 250], [100, 250]],
        [[100, 50], [300, 250], [300, 50], [100, 250]],
    ],
    ids=["repeated", "collinear", "anticlockwise", "nan", "crossed"],
)
def test_degenerate_corners(make_layout, corners):
    with pytest.raises(GhgError, match="slot 1"):
        load_layout(make_layout("g", [corners]))


# --- output errors (Codex 2, Claude I1)
def test_output_unknown_extension(tmp_path, capsys):
    assert _generate(tmp_path, tmp_path / "hero.xyz") == 1
    assert "hero.xyz" in capsys.readouterr().err


def test_output_no_extension(tmp_path, capsys):
    assert _generate(tmp_path, tmp_path / "hero") == 1
    assert "ghg: error:" in capsys.readouterr().err


def test_output_is_directory(tmp_path, capsys):
    (tmp_path / "adir").mkdir()
    assert _generate(tmp_path, tmp_path / "adir", "--force") == 1
    assert "is a directory" in capsys.readouterr().err


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores permissions")
def test_output_not_writable(tmp_path, capsys):
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0o500)
    try:
        assert _generate(tmp_path, locked / "hero.png") == 1
        assert "ghg: error:" in capsys.readouterr().err
    finally:
        locked.chmod(0o700)


# --- unreadable layout images (Codex 2, Claude I2)
def _corrupt(directory, name, how):
    path = directory / name
    if how == "text":
        path.write_text("not an image")
    elif how == "truncated":
        data = path.read_bytes()
        path.write_bytes(data[: len(data) // 2])
    elif how == "directory":
        path.unlink()
        path.mkdir()


@pytest.mark.parametrize("how", ["text", "truncated", "directory"])
def test_unreadable_layout_image(make_layout, tmp_path, capsys, how):
    directory = make_layout("u", [LEFT])
    _corrupt(directory, "layout.png", how)
    problems = check_layout(load_layout(directory))
    assert any("layout.png" in p for p in problems)
    face = tmp_path / "face.png"
    test_card(DEVICE, 1).save(face)
    args = ["generate", "--layouts", str(directory.parent), "--layout", "u"]
    assert main([*args, "--faces", str(face), "-o", str(tmp_path / "h.png")]) == 1
    assert "layout.png" in capsys.readouterr().err


@pytest.mark.parametrize("how", ["text", "truncated"])
def test_unreadable_preview(make_layout, how):
    directory = make_layout("p", [LEFT])
    write_preview(load_layout(directory))
    _corrupt(directory, "preview.png", how)
    assert any("preview.png" in p for p in check_layout(load_layout(directory)))


def test_check_continues_past_a_bad_layout(make_layout, capsys):
    good = make_layout("good", [LEFT])
    write_preview(load_layout(good))
    bad = make_layout("bad", [LEFT])
    _corrupt(bad, "layout.png", "text")
    assert main(["check", "--layouts", str(good.parent)]) == 1
    out = capsys.readouterr().out
    assert "good: ok" in out and "bad: " in out


def test_check_ids_continue(capsys):
    assert main(["check", "nope", "4b-white"]) == 1
    out = capsys.readouterr().out
    assert "nope: " in out and "4b-white: ok" in out


def test_stray_directory_skipped(make_layout, capsys):
    good = make_layout("good", [LEFT])
    write_preview(load_layout(good))
    (good.parent / "scratch").mkdir()
    assert main(["list", "--layouts", str(good.parent)]) == 0
    assert "warning" not in capsys.readouterr().err
    assert main(["check", "--layouts", str(good.parent)]) == 0


def test_layout_json_not_utf8(make_layout):
    directory = make_layout("n", [LEFT])
    (directory / "layout.json").write_bytes(b'{"id": "n\xe9"}')
    with pytest.raises(GhgError, match="layout.json"):
        load_layout(directory)


# --- faces (Codex 3, Claude minor 2)
def test_la_face():
    image = Image.new("La", (416, 416), (128, 255))
    assert _flatten(image).getpixel((10, 10)) == (128, 128, 128)


def test_exif_orientation(tmp_path):
    image = Image.new("RGB", (416, 416), "blue")
    image.paste(Image.new("RGB", (208, 416), "red"), (0, 0))  # left half red
    exif = Image.Exif()
    exif[0x0112] = 6  # shown rotated 90 degrees clockwise: the left half becomes the top
    image.save(tmp_path / "rotated.png", exif=exif)
    face = load_face(tmp_path / "rotated.png", DEVICE)
    assert face.image.getpixel((208, 50)) == (255, 0, 0)
    assert face.image.getpixel((208, 366)) == (0, 0, 255)


# --- the pre-scaled mask (Codex 4, Claude minor 1)
def test_prescaled_slot(make_layout, tmp_path):
    corners = [[300, 100], [400, 100], [400, 200], [300, 200]]  # 100 px: pre-scaled
    layout = load_layout(make_layout("s", [corners], background="#ffffff"))
    test_card(DEVICE, 1).save(tmp_path / "f.png")
    red = Image.new("RGB", (416, 416), "red")
    red.save(tmp_path / "red.png")
    out = np.asarray(compose(layout, [load_face(tmp_path / "red.png", DEVICE)], (800, 400)))
    row = out[150, :, 1].astype(int)  # green channel: 0 inside the red disc, 255 outside
    assert row[350] == 0
    assert row[297] == 255 and row[402] == 255
    blend = np.count_nonzero((row > 25) & (row < 230))
    assert blend <= 4  # a soft edge of a pixel or so each side, not a blur


# --- slot order by the square's centre (Codex 5)
def test_order_uses_the_square_centre(make_layout):
    a = [[0, 0], [200, 0], [100, 200], [0, 200]]
    b = [[18.5, 350], [118.5, 350], [118.5, 450], [18.5, 450]]
    directory = make_layout("c", [a, b], size=(1000, 500))
    assert not any("order" in p for p in check_layout(load_layout(directory)))


# --- the mask's centre (Codex 6, Claude minor 7)
def test_mask_centred(make_layout, tmp_path):
    full = [[0, 0], [416, 0], [416, 416], [0, 416]]
    layout = load_layout(make_layout("m", [full], size=(832, 416), background="#000000"))
    Image.new("RGB", (416, 416), "white").save(tmp_path / "w.png")
    out = np.asarray(compose(layout, [load_face(tmp_path / "w.png", DEVICE)], (832, 416)))
    weight = out[:, :416, 0].astype(float)
    yy, xx = np.mgrid[0:416, 0:416] + 0.5
    centre = ((weight * xx).sum() / weight.sum(), (weight * yy).sum() / weight.sum())
    assert centre == pytest.approx((208, 208), abs=0.02)


# --- sizes (Claude minor 8)
@pytest.mark.parametrize("text", ["２x１", "20000x10000"])
def test_size_limits(text):
    with pytest.raises(GhgError):
        parse_size(text)


# --- second Codex round on 8537842
def _render(surround, display=(0, 0, 0)):
    image = Image.new("RGB", DEVICE.render_size, surround)
    (cx, cy), r = DEVICE.display_centre, DEVICE.display_radius + 1.5  # the whole display, no more
    from PIL import ImageDraw

    ImageDraw.Draw(image).ellipse([cx - r, cy - r, cx + r, cy + r], fill=display)
    return image


@pytest.mark.parametrize("side", [100, 300])
def test_no_hardware_bleed(make_layout, tmp_path, side):
    corners = [[300, 100], [300 + side, 100], [300 + side, 100 + side], [300, 100 + side]]
    layout = load_layout(make_layout("b", [corners], size=(1000, 500)))
    out = []
    for colour in ("red", "lime"):
        _render(colour).save(tmp_path / f"{colour}.png")
        face = load_face(tmp_path / f"{colour}.png", DEVICE)
        out.append(np.asarray(compose(layout, [face], (1000, 500))).astype(int))
    assert np.abs(out[0] - out[1]).max() <= 1


def _add_trns(path, value):
    """Insert a 16-bit grey tRNS chunk before the first IDAT, by hand: Pillow 10.1, the declared
    minimum, reads such a file but refuses to write one."""
    data = path.read_bytes()
    at = data.index(b"IDAT") - 4
    body = b"tRNS" + value.to_bytes(2, "big")
    chunk = (2).to_bytes(4, "big") + body + zlib.crc32(body).to_bytes(4, "big")
    path.write_bytes(data[:at] + chunk + data[at:])


def test_16_bit_transparency(tmp_path):
    grey = np.full((416, 416), 30000, np.uint16)
    grey[:, :208] = 65535  # the left half is the transparent value
    path = tmp_path / "t16.png"
    Image.fromarray(grey).save(path)
    _add_trns(path, 65535)
    with Image.open(path) as image:
        assert image.info["transparency"] == 65535  # the fixture is what it claims
    face = load_face(path, DEVICE)
    assert face.image.getpixel((100, 208)) == (0, 0, 0)
    assert face.image.getpixel((300, 208))[0] == round(30000 / 257)


def test_output_read_only_format(tmp_path, capsys):
    assert _generate(tmp_path, tmp_path / "hero.psd") == 1
    assert "hero.psd" in capsys.readouterr().err


def test_preview_write_failure(make_layout, capsys):
    good = make_layout("good", [LEFT])
    write_preview(load_layout(good))
    stuck = make_layout("stuck", [LEFT])
    (stuck / "preview.png").mkdir()
    assert main(["check", "--layouts", str(good.parent), "--write-previews"]) == 1
    out = capsys.readouterr().out
    assert "stuck: " in out and "preview" in out and "good: ok" in out


def test_overlap_at_pixel_centres(make_layout):
    a = [[100, 100], [300, 100], [300, 300], [100, 300]]
    b = [[300.5, 100], [500.5, 100], [500.5, 300], [300.5, 300]]
    directory = make_layout("q", [a, b])
    write_preview(load_layout(directory))
    assert not any("overlap" in p for p in check_layout(load_layout(directory)))


def _blocks():
    """Eight flat colours in blocks: exact in a palette, and nothing like black."""
    colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0),
               (0, 255, 255), (255, 0, 255), (255, 255, 255), (128, 64, 32)]  # fmt: skip
    image = Image.new("RGB", (416, 416))
    for k, colour in enumerate(colours):
        image.paste(colour, (52 * k, 0, 52 * (k + 1), 416))
    return image


def test_face_modes_keep_the_face(tmp_path):
    rgb = _blocks()
    ramp = Image.fromarray(np.tile(np.arange(416, dtype=np.uint16) * 157, (416, 1)))
    cases = {
        "P": (rgb.convert("P", palette=Image.Palette.ADAPTIVE, colors=8), rgb),
        "RGBA": (rgb.convert("RGBA"), rgb),
        "I;16": (ramp, Image.fromarray((np.asarray(ramp) / 257).round().astype(np.uint8))),
    }
    for name, (image, expected) in cases.items():
        path = tmp_path / f"{name.replace(';', '')}.png"
        image.save(path)
        loaded = np.asarray(load_face(path, DEVICE).image).astype(int)
        want = np.asarray(expected.convert("RGB")).astype(int)
        assert np.abs(loaded - want).max() <= 1, name
