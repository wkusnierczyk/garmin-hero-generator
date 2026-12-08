import datetime
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("cv2")

from synth import synth_layout, two_touching

import garmin_hero_generator
from garmin_hero_generator.check import check_layout
from garmin_hero_generator.cli import main
from garmin_hero_generator.devices import get_device
from garmin_hero_generator.layouts import is_lfs_pointer, layouts_root, load_layout

DEVICE = get_device("epix2pro47mm")
PROMPT = "Two watches, screens black.\nLine two, ünïcode.\n"


@pytest.fixture
def inputs(tmp_path):
    image = tmp_path / "model.png"
    synth_layout(DEVICE, two_touching(DEVICE)).save(image)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(PROMPT, encoding="utf-8")
    return image, prompt, tmp_path / "layouts"


def run(image, prompt, layouts, *extra, layout_id="2t-white"):
    args = ["register", str(image), "--id", layout_id, "--watches", "2"]
    args += ["--device", "epix2pro47mm", "--prompt-file", str(prompt)]
    args += ["--description", "two touching", "--model", "test model", "--layouts", str(layouts)]
    return main(args + list(extra))


def test_register_writes_layout(inputs, capsys):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts) == 0
    out = capsys.readouterr().out
    layout = load_layout(layouts / "2t-white")
    assert layout.description == "two touching"
    assert layout.source == {"model": "test model", "date": datetime.date.today().isoformat()}
    assert layout.roll_limit == 15 and layout.made_from is None
    assert layout.size == (2000, 1000) and layout.background == "#ffffff"
    assert [slot.note for slot in layout.slots] == [
        "left of centre, the smallest",
        "right of centre, the largest",
    ]
    assert layout.prompt_path.read_text(encoding="utf-8") == PROMPT
    assert check_layout(layout) == []
    assert "slot 1:" in out and "slot 2:" in out and "preview.png" in out
    lines = (layouts / "2t-white" / "layout.json").read_text().splitlines()
    assert sum('"corners"' in line for line in lines) == 2  # one slot per line


def test_register_refuses_existing(inputs, capsys):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts) == 0
    assert run(image, prompt, layouts) == 1
    assert "--force" in capsys.readouterr().err
    assert run(image, prompt, layouts, "--force") == 0


def test_register_in_place(inputs):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts) == 0
    target = layouts / "2t-white"
    before = np.asarray(Image.open(target / "layout.png"))
    assert run(target / "layout.png", target / "prompt.txt", layouts, "--force") == 0
    assert np.array_equal(np.asarray(Image.open(target / "layout.png")), before)
    assert (target / "prompt.txt").read_text(encoding="utf-8") == PROMPT


def test_register_slot_override(inputs, capsys):
    image, prompt, layouts = inputs
    corners = "560,360,840,360,840,640,560,640"
    assert run(image, prompt, layouts, "--slot", f"1={corners}") == 0
    layout = load_layout(layouts / "2t-white")
    assert layout.slots[0].corners == ((560, 360), (840, 360), (840, 640), (560, 640))
    assert "by hand" in capsys.readouterr().out
    for bad in ("1=1,2,3", "x=" + corners, "3=" + corners, "1=" + corners[::-1].replace(",", ";")):
        assert run(image, prompt, layouts, "--force", "--slot", bad) == 1
        assert "--slot" in capsys.readouterr().err


def test_register_slot_not_clockwise(inputs, capsys):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts, "--slot", "1=560,360,560,640,840,640,840,360") == 1
    assert "clockwise" in capsys.readouterr().err
    assert not (layouts / "2t-white").exists()


def test_register_made_from(inputs, capsys):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts, "--roll", "20") == 0
    assert run(image, prompt, layouts, "--made-from", "2t-white", layout_id="2t-black") == 0
    twin = load_layout(layouts / "2t-black")
    assert twin.roll_limit == 20 and twin.made_from == "2t-white"
    assert run(image, prompt, layouts, "--made-from", "nope", layout_id="2t-grey") == 1
    assert "nope" in capsys.readouterr().err


def test_register_without_opencv(inputs, monkeypatch, capsys):
    image, prompt, layouts = inputs
    monkeypatch.setitem(sys.modules, "cv2", None)
    monkeypatch.delitem(sys.modules, "garmin_hero_generator.register", raising=False)
    monkeypatch.delattr(garmin_hero_generator, "register", raising=False)
    assert run(image, prompt, layouts) == 1
    assert "garmin-hero-generator[register]" in capsys.readouterr().err


@pytest.mark.parametrize("bad", ["a/b", "..", "Upper", ""])
def test_register_bad_id(inputs, capsys, bad):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts, layout_id=bad) == 1
    assert "id" in capsys.readouterr().err


def test_register_missing_prompt(inputs, capsys):
    image, _, layouts = inputs
    assert run(image, image.parent / "none.txt", layouts) == 1
    assert "none.txt" in capsys.readouterr().err


def test_4b_white_oracle():
    from garmin_hero_generator import register as reg

    path = layouts_root() / "4b-white" / "layout.png"
    if is_lfs_pointer(path):
        pytest.skip("layout.png is a Git LFS pointer")
    oracle = json.loads((Path(__file__).parent / "data" / "4b-white-tick-corners.json").read_text())
    image, background = reg.normalise(Image.open(path))
    slots = reg.register_image(image, DEVICE, 4, 15, background)
    for slot, expected in zip(slots, oracle["slots"], strict=True):
        assert np.abs(np.array(slot.corners) - expected).max() < 1.5
        assert slot.flags == []
