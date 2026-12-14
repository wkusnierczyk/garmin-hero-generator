import io
import json
import math

import pytest

from garmin_hero_generator.cli import main
from garmin_hero_generator.layouts import get_layout
from garmin_hero_generator.prompt import Options, build

SQUARE = [[100, 100], [200, 100], [200, 200], [100, 200]]
DESCRIPTION = "two large in front, two smaller tucked behind on the right, all tilted away"


class Terminal(io.StringIO):
    def isatty(self):
        return True


class Unread(io.StringIO):
    def isatty(self):
        return False

    def read(self, *args):
        raise AssertionError("standard input was read")


def flat(text):
    return " ".join(text.split())


def run(capsys, *argv):
    code = main(["prompt", *argv])
    out, err = capsys.readouterr()
    return code, out, err


def test_default_prompt(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", Unread())
    code, out, err = run(capsys, "--watches", "4", DESCRIPTION)
    assert code == 0
    assert out.startswith("ROLE\n")
    assert f"\n{DESCRIPTION}\n" in out
    assert "Exactly four watches." in out
    assert "If the number is not four" in out
    assert "no smaller than 2880x1440" in out
    assert "on a pure white background" in out
    assert "A flat pure white background" in out
    assert "the epix Pro (Gen 2) 47 mm" in out
    for text in ("up to ±15°", "up to ±30°", "up to ±35°", "at most 2x", "at most 25%"):
        assert text in out
    assert "at least 3% of the picture area's height clear" in flat(out)
    assert "At least three of the four watches show" in out
    assert "that rule wins" in out
    assert "{" not in out and "}" not in out
    assert err == (
        "ghg: attach blank-white.png, the blank render on its background:"
        " ghg reference --background white\n"
    )


def test_lines_fit():
    text = build(DESCRIPTION, Options(watches=12, canvas="3:2", margin=12.5), "x" * 20, "#1a2b3c")
    assert max(len(line) for line in text.splitlines()) <= 86


def test_description_is_written_as_given(capsys):
    description = "first line {braces} kept\n  second line, indented"
    code, out, _ = run(capsys, "--watches", "2", description)
    assert code == 0
    assert f"\n{description}\n" in out


def test_description_from_standard_input(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", io.StringIO("a row\nthe middle one nearest\n"))
    code, out, err = run(capsys, "--watches", "3")
    assert code == 0
    assert "\na row\nthe middle one nearest\nWhere these words" in out
    assert "Describe" not in err


def test_description_asked_in_a_terminal(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", Terminal("an arc\nnot read\n"))
    code, out, err = run(capsys, "--watches", "3")
    assert code == 0
    assert "\nan arc\nWhere these words" in out
    assert "not read" not in out
    assert err.startswith("Describe the arrangement of the watches: ")


@pytest.mark.parametrize("stdin", ["", "  \n\n", "\t"])
def test_empty_description(capsys, monkeypatch, stdin):
    monkeypatch.setattr("sys.stdin", io.StringIO(stdin))
    code, out, err = run(capsys, "--watches", "3")
    assert code == 1 and out == ""
    assert "the description is empty" in err


def test_empty_argument(capsys):
    assert run(capsys, "--watches", "3", "  ")[0] == 1


def test_square_to_the_camera(capsys):
    code, out, _ = run(capsys, "--watches", "2", "--roll", "0", "--pitch", "0", "--yaw", "0", "x")
    assert code == 0
    assert "every watch faces the camera squarely" in out
    assert "three-dimensional" not in out and "up to ±" not in out


def test_roll_only(capsys):
    code, out, err = run(
        capsys, "--watches", "3", "--roll", "10", "--pitch", "0", "--yaw", "0", "x"
    )
    assert code == 0
    assert "up to ±10°" in out
    assert "(top tipping away from or toward the viewer): none" in out
    assert "case depth" not in out
    assert "register the result with --roll 10" in err


def test_one_watch(capsys):
    code, out, _ = run(capsys, "--watches", "1", "centred")
    assert code == 0
    assert "Exactly one watch." in out
    assert "OVERLAP" not in out and "SIZE" not in out
    assert "The watch shows visible case depth" in out
    assert "overlap limit" not in out


def test_no_overlap_same_size(capsys):
    code, out, _ = run(capsys, "--watches", "3", "--overlap", "0", "--size-ratio", "1", "x")
    assert code == 0
    assert "no watch hides any part of another" in out
    assert "every watch is the same size" in out


@pytest.mark.parametrize(
    "canvas, least, share", [("16:9", "2880x1620", 89), ("3:2", "2880x1920", 75)]
)
def test_wider_canvas(capsys, canvas, least, share):
    code, out, err = run(capsys, "--watches", "3", "--canvas", canvas, "x")
    assert code == 0
    assert f"no smaller than {least}" in " ".join(out.split())
    assert f"the middle {share}% of the height" in " ".join(out.split())
    assert f"set the model's aspect ratio to {canvas}" in err


def test_colour_background(capsys):
    code, out, err = run(capsys, "--watches", "2", "--background", "#1A2B3C", "x")
    assert code == 0
    assert "#1a2b3c (red 26, green 43, blue 60)" in " ".join(out.split())
    assert "ghg reference --background '#1a2b3c'" in err


def test_black_background_names_the_device_given(capsys):
    code, _, err = run(
        capsys, "--watches", "2", "--background", "black", "--device", "epix2pro47mm", "x"
    )
    assert code == 0
    assert "blank-black.png" in err
    assert "ghg reference --background black --device epix2pro47mm" in err


@pytest.mark.parametrize(
    "argv, message",
    [
        (["x"], "--watches N is required"),
        (["--watches", "0", "x"], "--watches must be at least 1"),
        (["--watches", "2", "--roll", "-1", "x"], "--roll must be from 0 to 170"),
        (["--watches", "2", "--pitch", "90", "x"], "--pitch must be from 0 to 89"),
        (["--watches", "2", "--yaw", "nan", "x"], "--yaw must be from 0 to 89"),
        (["--watches", "2", "--overlap", "100", "x"], "--overlap must be from 0 to 99"),
        (["--watches", "2", "--margin", "30", "x"], "--margin must be from 0 to 20"),
        (["--watches", "2", "--size-ratio", "0.5", "x"], "--size-ratio must be from 1 to 10"),
        (["--watches", "2", "--canvas", "4:3", "x"], "--canvas must be one of 2:1, 16:9, 3:2"),
        (["--watches", "2", "--background", "red", "x"], "give white, black or a colour"),
        (["--watches", "2", "--device", "fenix9", "x"], "unknown device 'fenix9'"),
    ],
)
def test_bad_options(capsys, monkeypatch, argv, message):
    monkeypatch.setattr("sys.stdin", Unread())
    code, out, err = run(capsys, *argv)
    assert code == 1 and out == ""
    assert message in err


def test_options_are_checked_before_the_question(capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", Terminal("x\n"))
    code, _, err = run(capsys, "--watches", "2", "--roll", "200")
    assert code == 1
    assert "Describe" not in err


def test_preset_prints_the_stored_prompt(capsys):
    stored = get_layout("4b-white").prompt_path.read_text(encoding="utf-8")
    code, out, err = run(capsys, "--preset", "4b-white")
    assert code == 0
    assert out == stored
    assert "ghg reference --background white" in err


def test_presets(capsys):
    code, out, _ = run(capsys, "--presets")
    assert code == 0
    assert any(line.split()[:3] == ["4b-white", "4", "epix2pro47mm"] for line in out.splitlines())


def _with_prompt(make_layout, layout_id, made_from=None, background="#ffffff"):
    directory = make_layout(layout_id, [SQUARE], background=background)
    (directory / "prompt.txt").write_text(f"the prompt of {layout_id}\n")
    data = json.loads((directory / "layout.json").read_text())
    data["made_from"] = made_from
    (directory / "layout.json").write_text(json.dumps(data))
    return directory


def test_preset_made_from_another(capsys, make_layout, tmp_path):
    _with_prompt(make_layout, "1a-white")
    _with_prompt(make_layout, "1a-black", made_from="1a-white", background="#000000")
    code, out, err = run(capsys, "--preset", "1a-black", "--layouts", str(tmp_path))
    assert code == 0
    assert out == "the prompt of 1a-black\n"
    assert "made by editing 1a-white" in err
    assert str(tmp_path / "1a-white" / "layout.png") in err


def test_preset_made_from_an_installed_layout(capsys, make_layout, tmp_path):
    _with_prompt(make_layout, "4b-black", made_from="4b-white", background="#000000")
    code, _, err = run(capsys, "--preset", "4b-black", "--layouts", str(tmp_path))
    assert code == 0
    assert str(get_layout("4b-white").image_path) in err


def test_preset_colour_background(capsys, make_layout, tmp_path):
    _with_prompt(make_layout, "1a-grey", background="#808080")
    code, _, err = run(capsys, "--preset", "1a-grey", "--layouts", str(tmp_path))
    assert code == 0
    assert "attach blank-808080.png" in err
    assert "ghg reference --background '#808080'" in err


def test_presets_skip_a_layout_without_a_prompt(capsys, make_layout, tmp_path):
    _with_prompt(make_layout, "1a-white")
    make_layout("1b-white", [SQUARE])
    code, out, _ = run(capsys, "--presets", "--layouts", str(tmp_path))
    assert code == 0
    assert [line.split()[0] for line in out.splitlines()] == ["1a-white"]


def test_preset_without_a_prompt(capsys, make_layout, tmp_path):
    make_layout("1b-white", [SQUARE])
    code, _, err = run(capsys, "--preset", "1b-white", "--layouts", str(tmp_path))
    assert code == 1
    assert "1b-white has no prompt to print" in err


@pytest.mark.parametrize(
    "argv, message",
    [
        (["--preset", "4b-white", "--watches", "3"], "drop --watches"),
        (["--preset", "4b-white", "x"], "drop a description"),
        (["--presets", "--canvas", "16:9"], "drop --canvas"),
        (["--preset", "4b-white", "--presets"], "not both"),
        (["--preset", "nope"], "nope"),
    ],
)
def test_bad_preset(capsys, argv, message):
    code, out, err = run(capsys, *argv)
    assert code == 1 and out == ""
    assert message in err


def test_build_checks_its_options():
    with pytest.raises(Exception, match="--roll"):
        build("x", Options(watches=2, roll=math.inf), "device", "pure white")


@pytest.mark.parametrize("pitch", ["5", "0.000001", "15"])
def test_a_slight_tilt_asks_for_no_depth(capsys, pitch):
    code, out, _ = run(capsys, "--watches", "3", "--pitch", pitch, "--yaw", "0", "x")
    assert code == 0
    assert "three-dimensional" not in out and "case depth" not in out
    assert "The watches stay nearly face-on" in flat(out)
    assert "square to the camera" not in out


def test_depth_names_only_the_axes_that_tilt(capsys):
    code, out, _ = run(capsys, "--watches", "3", "--yaw", "0", "x")
    assert code == 0
    assert "Near the pitch limit you see" in flat(out)
    assert "pitch and yaw" not in out


@pytest.mark.parametrize(
    "watches, sentence",
    [
        ("2", "At least one of the two watches shows visible case depth"),
        ("4", "At least three of the four watches show visible case depth"),
        ("13", "At least 12 of the 13 watches show visible case depth"),
    ],
)
def test_depth_count(capsys, watches, sentence):
    code, out, _ = run(capsys, "--watches", watches, "x")
    assert code == 0
    assert sentence in flat(out)


def test_one_watch_is_singular(capsys):
    code, out, _ = run(capsys, "--watches", "1", "x")
    assert code == 0
    text = flat(out)
    assert "this is a real three-dimensional watch photographed at an angle" in text
    assert "The watch shows real depth; it is not a flat front-on picture." in text
    assert "This is what makes it a photograph." in text
    assert "watches photographed" not in text and "them one photograph" not in text


def test_one_watch_square(capsys):
    code, out, _ = run(capsys, "--watches", "1", "--roll", "0", "--pitch", "0", "--yaw", "0", "x")
    assert code == 0
    assert "the watch faces the camera squarely" in flat(out)


def test_no_margin(capsys):
    code, out, _ = run(capsys, "--watches", "3", "--margin", "0", "x")
    assert code == 0
    text = flat(out)
    assert "it may touch an edge" in text
    assert "0%" not in text and "keep the margin" not in text


def test_preset_whose_source_is_missing(capsys, make_layout, tmp_path):
    _with_prompt(make_layout, "1a-black", made_from="ghost", background="#000000")
    code, out, err = run(capsys, "--preset", "1a-black", "--layouts", str(tmp_path))
    assert code == 1 and out == ""
    assert "1a-black was made by editing 'ghost', which cannot be found" in err


def test_layouts_needs_a_preset(capsys):
    code, out, err = run(capsys, "--watches", "2", "--layouts", "somewhere", "x")
    assert code == 1 and out == ""
    assert "--layouts goes with --preset or --presets" in err


@pytest.mark.parametrize(
    "text, message",
    [
        ("{input}\n{missing}\n", "missing"),
        ("{input.text}\n", "text"),
        ("{input[missing]}\n", "is broken"),
        ("{0}\n", "is broken"),
        ("{input\n", "is broken"),
        ("{input!z}\n", "is broken"),
        (None, "cannot read the template"),
    ],
)
def test_a_broken_template_is_an_error(capsys, monkeypatch, tmp_path, text, message):
    template = tmp_path / "template.txt"
    if text is not None:
        template.write_text(text)
    monkeypatch.setattr("garmin_hero_generator.prompt.template_path", lambda: template)
    code, out, err = run(capsys, "--watches", "2", "x")
    assert code == 1 and out == ""
    assert message in err


def test_the_calm_variant_is_nearly_face_on(capsys):
    code, out, _ = run(
        capsys, "--watches", "3", "--roll", "10", "--pitch", "15", "--yaw", "15", "x"
    )
    assert code == 0
    assert "nearly face-on" in out and "case depth" not in out


def test_depth_from_twenty_degrees(capsys):
    code, out, _ = run(capsys, "--watches", "3", "--pitch", "20", "--yaw", "0", "x")
    assert code == 0
    assert "Near the pitch limit" in flat(out)


def test_no_watch_square_to_the_camera_yields_to_the_arrangement(capsys):
    face_on = "one larger watch in the centre, facing straight forward"
    code, out, _ = run(capsys, "--watches", "5", "--yaw", "25", face_on)
    assert code == 0
    text = flat(out)
    assert (
        "do not leave any of them square to the camera unless the arrangement asks for one." in text
    )
    assert "a circle only on a watch that faces the camera squarely." in text
    assert "none is a flat front-on picture unless the arrangement asks for one." in text


def test_the_stored_fan_prompt_is_the_generators(capsys):
    stored = get_layout("5d-white").prompt_path.read_text(encoding="utf-8")
    description = stored.split("ARRANGEMENT", 1)[1].splitlines()[1]
    assert "facing straight forward" in description
    options = ["--roll", "5", "--pitch", "10", "--yaw", "25", "--size-ratio", "1.6"]
    code, out, _ = run(capsys, "--watches", "5", *options, "--overlap", "15", description)
    assert code == 0
    assert out == stored


@pytest.mark.parametrize(
    "background, name",
    [("#fefefe", "white"), ("#f3f4f5", "white"), ("#f2ffff", "f2ffff"), ("#0b0000", "black")],
)
def test_preset_names_a_near_white_or_black_background(
    capsys, make_layout, tmp_path, background, name
):
    _with_prompt(make_layout, "1a-x", background=background)
    code, _, err = run(capsys, "--preset", "1a-x", "--layouts", str(tmp_path))
    assert code == 0
    assert f"attach blank-{name}.png" in err
