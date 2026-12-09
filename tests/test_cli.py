from importlib.metadata import version

import pytest

import garmin_hero_generator
from garmin_hero_generator.cli import main

INSTALLED = version("garmin-hero-generator")


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out == f"ghg {INSTALLED}\n"


def test_version_is_the_installed_distributions():
    assert garmin_hero_generator.__version__ == INSTALLED


def test_about(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--about"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.splitlines() == [
        "garmin-hero-generator: store hero images for Garmin watch faces",
        f"├─ version:    {INSTALLED}",
        "├─ developer:  mailto:waclaw.kusnierczyk@gmail.com",
        "├─ source:     https://github.com/wkusnierczyk/garmin-hero-generator",
        "└─ licence:    MIT https://opensource.org/licenses/MIT",
    ]


def test_about_wins_over_a_command(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--about", "list"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith("garmin-hero-generator: ")


def test_no_command_prints_help(capsys):
    assert main([]) == 1
    assert "usage:" in capsys.readouterr().err
