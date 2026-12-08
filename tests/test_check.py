import json

from PIL import Image

from garmin_hero_generator.check import check_layout, write_preview
from garmin_hero_generator.cli import main
from garmin_hero_generator.layouts import get_layout, load_layout

LEFT = [[100, 50], [300, 50], [300, 250], [100, 250]]
RIGHT = [[450, 100], [650, 100], [650, 300], [450, 300]]


def _problems(directory):
    return " ".join(check_layout(load_layout(directory)))


def test_stored_layouts_pass():
    assert check_layout(get_layout("4b-white")) == []


def test_clean_synthetic(make_layout):
    directory = make_layout("ok", [LEFT, RIGHT])
    write_preview(load_layout(directory))
    assert check_layout(load_layout(directory)) == []


def test_overlap(make_layout):
    directory = make_layout("o", [LEFT, [[110, 50], [310, 50], [310, 250], [110, 250]]])
    write_preview(load_layout(directory))
    assert "overlap" in _problems(directory)


def test_outside(make_layout):
    directory = make_layout("x", [[[-50, 50], [150, 50], [150, 250], [-50, 250]]])
    write_preview(load_layout(directory))
    assert "outside" in _problems(directory)


def test_order(make_layout):
    directory = make_layout("d", [RIGHT, LEFT])
    write_preview(load_layout(directory))
    assert "order" in _problems(directory)


def test_stale_preview(make_layout):
    directory = make_layout("s", [LEFT])
    Image.new("RGB", (1440, 720), "red").save(directory / "preview.png")
    assert "preview" in _problems(directory)


def test_missing_preview(make_layout):
    assert "preview" in _problems(make_layout("m", [LEFT]))


def test_lfs_preview(make_layout):
    directory = make_layout("l", [LEFT])
    (directory / "preview.png").write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
    assert "Git LFS" in _problems(directory)


def test_image_size_differs(make_layout):
    directory = make_layout("z", [LEFT])
    data = json.loads((directory / "layout.json").read_text())
    data["size"] = [1000, 500]
    (directory / "layout.json").write_text(json.dumps(data))
    assert "size" in _problems(directory)


def test_cli_check(make_layout, capsys):
    assert main(["check"]) == 0
    assert "4b-white: ok" in capsys.readouterr().out
    directory = make_layout("w", [LEFT])
    root = str(directory.parent)
    assert main(["check", "--layouts", root]) == 1
    assert main(["check", "--layouts", root, "--write-previews"]) == 0
    assert (directory / "preview.png").exists()
    assert "w: ok" in capsys.readouterr().out
