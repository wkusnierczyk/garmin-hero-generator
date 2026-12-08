import pytest
from PIL import Image

from garmin_hero_generator.cli import main
from garmin_hero_generator.devices import get_device
from garmin_hero_generator.errors import GhgError


def test_load_epix():
    device = get_device("epix2pro47mm")
    assert device.display_size == (416, 416)
    assert device.render_size == (646, 887)
    with Image.open(device.blank_path) as image:
        assert image.size == (646, 887)
        assert image.mode == "RGBA"


def test_source_square_capture():
    device = get_device("epix2pro47mm")
    assert device.source_square((416, 416)) == [(0, 0), (416, 0), (416, 416), (0, 416)]


def test_source_square_render():
    square = get_device("epix2pro47mm").source_square((646, 887))
    assert square[0] == pytest.approx((121.67, 237.85), abs=1e-6)
    assert square[2] == pytest.approx((537.67, 653.85), abs=1e-6)


def test_source_square_wrong_size():
    with pytest.raises(GhgError) as error:
        get_device("epix2pro47mm").source_square((500, 500))
    for text in ("500x500", "416x416", "646x887"):
        assert text in str(error.value)


def test_unknown_device():
    with pytest.raises(GhgError, match="epix2pro47mm"):
        get_device("fenix")


def test_cli_devices(capsys):
    assert main(["devices"]) == 0
    assert "epix2pro47mm  416x416 round  epix Pro (Gen 2) 47 mm" in capsys.readouterr().out


def test_device_tick_ring():
    device = get_device("epix2pro47mm")
    assert device.tick_ring_centre == (329.10, 446.34)
    assert device.tick_ring_radius == 228.85
