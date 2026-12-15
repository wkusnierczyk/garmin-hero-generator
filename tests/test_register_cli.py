import datetime
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

pytest.importorskip("cv2")

from synth import paint_ring, synth_layout, true_corners, two_touching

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
    assert out.count("by the bezel's marks") == 2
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
    capsys.readouterr()
    assert run(image, prompt, layouts, "--made-from", "2t-white", layout_id="2t-black") == 0
    assert "lined up with 2t-white" in capsys.readouterr().out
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
    image, background, box = reg.normalise(Image.open(path))
    slots = reg.register_image(image, DEVICE, 4, 15, background, box)
    for slot, expected in zip(slots, oracle["slots"], strict=True):
        assert np.abs(np.array(slot.corners) - expected).max() < 1.5
        assert slot.flags == []


def test_register_layouts_not_a_directory(inputs, capsys):
    image, prompt, layouts = inputs
    layouts.write_text("a file")
    assert run(image, prompt, layouts) == 1
    assert "not a directory" in capsys.readouterr().err


def test_register_made_from_installed(inputs, capsys):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts, "--made-from", "4b-white", layout_id="2t-black") == 0
    twin = load_layout(layouts / "2t-black")
    assert twin.made_from == "4b-white" and twin.roll_limit == 15
    err = capsys.readouterr().err
    assert "registered on its own" in err
    if not is_lfs_pointer(layouts_root() / "4b-white" / "layout.png"):
        assert "--made-from 4b-white: its 4 screens and this image's 2 do not pair up" in err


@pytest.mark.parametrize("roll", ["inf", "nan", "-5", "400"])
def test_register_roll_range(inputs, capsys, roll):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts, "--roll", roll) == 1
    assert "--roll must be" in capsys.readouterr().err


def test_register_force_keeps_notes_and_date(inputs, capsys):
    image, prompt, layouts = inputs
    assert run(image, prompt, layouts) == 0
    path = layouts / "2t-white" / "layout.json"
    data = json.loads(path.read_text())
    data["slots"][0]["note"] = "edited by hand"
    data["source"]["date"] = "2026-01-02"
    path.write_text(json.dumps(data))
    assert run(image, prompt, layouts, "--force") == 0
    layout = load_layout(layouts / "2t-white")
    assert layout.slots[0].note == "edited by hand" and layout.source["date"] == "2026-01-02"
    assert "kept" in capsys.readouterr().out


def _one_screen_hidden(tmp_path):
    """Two watches, the second's screen painted grey so that it is not found."""
    truths = two_touching(DEVICE)
    r0, d = DEVICE.dark_disc_radius, DEVICE.dark_disc_centre

    def paint(rgba, k):
        return paint_ring(rgba, d, 0, r0 + 2, 0, 359.99, (128, 128, 128)) if k == 1 else rgba

    path = tmp_path / "hidden.png"
    synth_layout(DEVICE, truths, paint=paint).save(path)
    corners = true_corners(DEVICE, truths[1]).round(2)
    return path, ",".join(f"{v:g}" for v in corners.ravel()), corners


def test_register_hand_slot_for_missing_screen(inputs, tmp_path, capsys):
    _, prompt, layouts = inputs
    image, text, corners = _one_screen_hidden(tmp_path)
    assert run(image, prompt, layouts) == 1
    assert "found 1 screens" in capsys.readouterr().err
    assert run(image, prompt, layouts, "--slot", f"1={text}") == 1
    assert "place 2" in capsys.readouterr().err
    assert run(image, prompt, layouts, "--slot", f"2={text}") == 0
    layout = load_layout(layouts / "2t-white")
    assert np.allclose(layout.slots[1].corners, corners)


def test_register_hand_slot_reorders(inputs, capsys):
    image, prompt, layouts = inputs
    far_right = "1700,360,1900,360,1900,560,1700,560"
    assert run(image, prompt, layouts, "--slot", f"1={far_right}") == 0
    assert "renumbered" in capsys.readouterr().err
    layout = load_layout(layouts / "2t-white")
    assert layout.slots[1].corners[0] == (1700, 360)
    assert check_layout(layout) == []


@pytest.fixture
def large(tmp_path):
    """Two watches on a 3000x1500 canvas, stored at 2000x1000: a scale of 2/3."""
    from synth import make_affine

    truths = [make_affine(DEVICE, (1050, 760), 1.2, -5), make_affine(DEVICE, (1950, 740), 1.3, 8)]
    image = tmp_path / "large.png"
    synth_layout(DEVICE, truths, size=(3000, 1500)).save(image)
    prompt = tmp_path / "prompt.txt"
    prompt.write_text(PROMPT, encoding="utf-8")
    expected = [true_corners(DEVICE, t) * 2000 / 3000 for t in truths]
    return image, prompt, tmp_path / "layouts", expected


def test_register_stores_2000x1000(large, capsys):
    image, prompt, layouts, expected = large
    assert run(image, prompt, layouts) == 0
    layout = load_layout(layouts / "2t-white")
    assert layout.size == (2000, 1000)
    with Image.open(layout.image_path) as stored:
        assert stored.size == (2000, 1000)
    for slot, truth in zip(layout.slots, expected, strict=True):
        assert np.abs(np.array(slot.corners) - truth).max() < 0.5
    assert check_layout(layout) == []


def test_register_hand_slot_in_stored_pixels(large, capsys):
    image, prompt, layouts, expected = large
    given = np.round(expected[0] + [[3, 0], [3, 0], [3, 0], [3, 0]], 2)
    text = ",".join(f"{v:g}" for v in given.ravel())
    assert run(image, prompt, layouts, "--slot", f"1={text}") == 0
    layout = load_layout(layouts / "2t-white")
    assert np.array_equal(np.array(layout.slots[0].corners), given)
    assert np.abs(np.array(layout.slots[1].corners) - expected[1]).max() < 0.5
    out = capsys.readouterr().out
    assert "slot 1: corners given by hand" in out


@pytest.mark.parametrize("source", ["inputs", "large"])
def test_register_stores_hand_corners_as_given(source, request):
    """At either scale, to the last decimal given."""
    image, prompt, layouts, *_ = request.getfixturevalue(source)
    assert run(image, prompt, layouts) == 0
    auto = load_layout(layouts / "2t-white").slots[0].corners
    given = [[x + 0.123, y + 0.456] for x, y in auto]
    text = ",".join(repr(v) for point in given for v in point)
    assert run(image, prompt, layouts, "--force", "--slot", f"1={text}") == 0
    stored = load_layout(layouts / "2t-white").slots[0].corners
    assert [list(corner) for corner in stored] == given


def test_register_twin_framed_as_its_source(large, tmp_path, capsys):
    """A black twin whose image is framed otherwise (taller, the watches 100 px lower) is cut to
    its source's frame, so the two are stored at the same scale (#30)."""
    from synth import make_affine

    image, prompt, layouts, expected = large
    assert run(image, prompt, layouts) == 0
    truths = [make_affine(DEVICE, (1050, 860), 1.2, -5), make_affine(DEVICE, (1950, 840), 1.3, 8)]
    black = tmp_path / "black.png"
    synth_layout(DEVICE, truths, size=(3000, 1800), background="#000000").save(black)
    capsys.readouterr()
    assert run(black, prompt, layouts, "--made-from", "2t-white", layout_id="2t-black") == 0
    out, err = capsys.readouterr()
    assert "lined up with 2t-white" in out and "from its twin's 12 o'clock" in out
    assert "from 2t-white's slot 1" in out and "from 2t-white's slot 2" in out
    assert "corners are up to" not in err and "not compared" not in err
    layout = load_layout(layouts / "2t-black")
    assert layout.size == (2000, 1000) and layout.background == "#000000"
    for slot, truth in zip(layout.slots, expected, strict=True):
        assert np.abs(np.array(slot.corners) - truth).max() < 0.5


def test_register_twin_too_narrow_registers_on_its_own(inputs, tmp_path, capsys):
    """A twin whose source's frame would come out under 2000 px wide is not lined up, and is
    registered on its own (Codex, PR #39)."""
    from garmin_hero_generator.register import Affine

    image, prompt, layouts = inputs
    assert run(image, prompt, layouts) == 0
    smaller = [Affine(0.998 * t.A, 0.998 * t.t) for t in two_touching(DEVICE)]
    black = tmp_path / "black.png"
    synth_layout(DEVICE, smaller, background="#000000").save(black)
    capsys.readouterr()
    assert run(black, prompt, layouts, "--made-from", "2t-white", layout_id="2t-black") == 0
    err = capsys.readouterr().err
    assert "--made-from 2t-white: its frame here would be 1996x998" in err
    assert "registered on its own" in err
    assert load_layout(layouts / "2t-black").size == (2000, 1000)


def test_register_twin_slot_off_its_twin(large, tmp_path, capsys):
    """A slot whose corners lie more than 10 px from its twin's is flagged, with its twin's corners,
    shifted by the other slot's offset, as a --slot value (#43). The twin's slot 2 is moved 15 px
    right, as if the black one had come out skewed."""
    from synth import make_affine

    image, prompt, layouts, _ = large
    assert run(image, prompt, layouts) == 0
    path = layouts / "2t-white" / "layout.json"
    data = json.loads(path.read_text())
    moved = [[round(x + 15, 2), y] for x, y in data["slots"][1]["corners"]]
    data["slots"][1]["corners"] = moved
    path.write_text(json.dumps(data))
    truths = [make_affine(DEVICE, (1050, 860), 1.2, -5), make_affine(DEVICE, (1950, 840), 1.3, 8)]
    black = tmp_path / "black.png"
    synth_layout(DEVICE, truths, size=(3000, 1800), background="#000000").save(black)
    capsys.readouterr()
    assert run(black, prompt, layouts, "--made-from", "2t-white", layout_id="2t-black") == 0
    out, err = capsys.readouterr()
    assert "slot 1: its corners" not in err
    assert "slot 2: its corners are up to 15." in err and "from 2t-white's slot 2 (over 10)" in err
    assert "shifted by the other slots' mean offset" in err
    value = err.split("--slot 2=")[1].split()[0]
    suggested = np.array([float(v) for v in value.split(",")]).reshape(4, 2)
    assert np.abs(suggested - moved).max() < 0.5
    assert (
        run(
            black,
            prompt,
            layouts,
            "--made-from",
            "2t-white",
            "--force",
            "--slot",
            f"2={value}",
            layout_id="2t-black",
        )
        == 0
    )
    out, err = capsys.readouterr()
    assert "slot 2: corners given by hand" in out and "corners are up to" not in err


def test_register_twin_paired_when_hand_slot_renumbers(large, tmp_path, capsys):
    """Corners given by hand that renumber the slots do not pair a slot with the wrong twin: the
    watch that becomes slot 1 is compared with its twin's slot 2 (Claude, PR #48)."""
    from synth import make_affine

    image, prompt, layouts, _ = large
    assert run(image, prompt, layouts) == 0
    truths = [make_affine(DEVICE, (1050, 860), 1.2, -5), make_affine(DEVICE, (1950, 840), 1.3, 8)]
    black = tmp_path / "black.png"
    synth_layout(DEVICE, truths, size=(3000, 1800), background="#000000").save(black)
    capsys.readouterr()
    far_right = "1700,360,1900,360,1900,560,1700,560"
    args = ["--made-from", "2t-white", "--slot", f"1={far_right}"]
    assert run(black, prompt, layouts, *args, layout_id="2t-black") == 0
    out, err = capsys.readouterr()
    assert "renumbered" in err and "corners are up to" not in err and "not compared" not in err
    line = next(line for line in out.splitlines() if line.startswith("slot 1:"))
    distance = float(line.split("corners up to ")[1].split(" px")[0])
    assert line.endswith("from 2t-white's slot 2") and distance < 1
    assert "slot 2: corners given by hand" in out


def test_register_twin_suggestion_addresses_the_watch(large, tmp_path, capsys):
    """With corners given by hand that renumber the slots, a flagged slot's suggestion is numbered
    as --slot addresses its watch (the order found), not by its new place, so that passing it back
    fixes that watch and leaves the hand-placed one alone (Codex, PR #48). Watch 1 is placed far
    right by hand, so watch 2 becomes slot 1; its twin's slot is moved 15 px, so it is flagged."""
    from synth import make_affine

    image, prompt, layouts, _ = large
    assert run(image, prompt, layouts) == 0
    path = layouts / "2t-white" / "layout.json"
    data = json.loads(path.read_text())
    moved = [[round(x + 15, 2), y] for x, y in data["slots"][1]["corners"]]
    data["slots"][1]["corners"] = moved
    path.write_text(json.dumps(data))
    truths = [make_affine(DEVICE, (1050, 860), 1.2, -5), make_affine(DEVICE, (1950, 840), 1.3, 8)]
    black = tmp_path / "black.png"
    synth_layout(DEVICE, truths, size=(3000, 1800), background="#000000").save(black)
    capsys.readouterr()
    far_right = "1700,360,1900,360,1900,560,1700,560"
    args = ["--made-from", "2t-white", "--slot", f"1={far_right}"]
    assert run(black, prompt, layouts, *args, layout_id="2t-black") == 0
    err = capsys.readouterr().err
    assert "slot 1: its corners are up to 15." in err and "from 2t-white's slot 2" in err
    assert "--slot 2, not 1" in err and "--slot 1=" not in err
    value = err.split("--slot 2=")[1].split()[0]
    args += ["--slot", f"2={value}", "--force"]
    assert run(black, prompt, layouts, *args, layout_id="2t-black") == 0
    out, err = capsys.readouterr()
    assert "corners are up to" not in err
    assert out.count("corners given by hand") == 2
    layout = load_layout(layouts / "2t-black")
    suggested = [float(v) for v in value.split(",")]
    assert [list(c) for c in layout.slots[0].corners] == [
        suggested[i : i + 2] for i in (0, 2, 4, 6)
    ]
    assert layout.slots[1].corners[0] == (1700, 360)
