import json
import re

import pytest

from garmin_hero_generator.cli import main
from garmin_hero_generator.errors import GhgError
from garmin_hero_generator.layouts import get_layout, load_layout, open_layout_image

SQUARE = [[100, 50], [300, 50], [300, 250], [100, 250]]


def test_load_stored():
    layout = get_layout("4b-white")
    assert len(layout.slots) == 4
    assert layout.size == (2000, 1000)
    assert layout.prompt_path.exists()


def _break(directory, change):
    data = json.loads((directory / "layout.json").read_text())
    change(data)
    (directory / "layout.json").write_text(json.dumps(data))


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.pop("slots"),
        lambda d: d["slots"][0].update(corners=d["slots"][0]["corners"][:3]),
        lambda d: d.update(id="other"),
        lambda d: d.update(device="fenix"),
        lambda d: d.update(size=[2000, 900]),
    ],
    ids=["no-slots", "three-corners", "id-mismatch", "unknown-device", "not-2-to-1"],
)
def test_load_errors(make_layout, change):
    directory = make_layout("x", [SQUARE])
    _break(directory, change)
    with pytest.raises(GhgError) as error:
        load_layout(directory)
    assert str(directory) in str(error.value)


def test_lfs_pointer_image(make_layout):
    directory = make_layout("x", [SQUARE])
    (directory / "layout.png").write_bytes(
        b"version https://git-lfs.github.com/spec/v1\noid sha256:abc\nsize 1\n"
    )
    with pytest.raises(GhgError, match="Git LFS"):
        open_layout_image(load_layout(directory))


def test_list_output(capsys):
    assert main(["list"]) == 0
    out = capsys.readouterr().out
    assert "4b-white    4  epix2pro47mm  four scattered, two near and two further back" in out
    assert main(["list", "--watches", "4"]) == 0
    assert all(line.split()[1] == "4" for line in capsys.readouterr().out.splitlines())
    assert main(["list", "--watches", "99"]) == 0
    assert capsys.readouterr().out == ""
    assert main(["list", "--device", "other"]) == 0
    assert capsys.readouterr().out == ""


def test_list_skips_broken(make_layout, capsys):
    good = make_layout("good", [SQUARE])
    bad = make_layout("bad", [SQUARE])
    _break(bad, lambda d: d.pop("slots"))
    assert main(["list", "--layouts", str(good.parent)]) == 0
    captured = capsys.readouterr()
    assert "good" in captured.out
    assert "bad" not in captured.out
    assert "ghg: warning:" in captured.err and "bad" in captured.err


def test_show(capsys):
    assert main(["show", "4b-white"]) == 0
    out = capsys.readouterr().out
    for text in ("2000x1000", "#ffffff", "epix2pro47mm"):
        assert text in out
    slot_lines = [line for line in out.splitlines() if re.match(r"\s+[1-4]\s+\d+%", line)]
    assert len(slot_lines) == 4
    assert "100%" in out


def test_unknown_layout(capsys):
    assert main(["show", "nope"]) == 1
    assert "4b-white" in capsys.readouterr().err
