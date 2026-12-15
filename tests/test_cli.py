import re
from importlib.metadata import version
from pathlib import Path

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


def test_the_readme_shows_about_for_the_version_in_pyproject(capsys):
    root = Path(__file__).resolve().parent.parent
    readme, pyproject = root / "README.md", root / "pyproject.toml"
    if not (readme.exists() and pyproject.exists()):
        pytest.skip("not in a source tree")
    declared = re.search(r'^version = "([^"]+)"', pyproject.read_text(), re.MULTILINE)
    assert declared, "pyproject.toml has no version line"
    block = re.search(r"```text\nghg --about\n\n(.*?)```", readme.read_text(), re.DOTALL)
    assert block, "README.md has no About block"
    with pytest.raises(SystemExit) as exc:
        main(["--about"])
    assert exc.value.code == 0
    expected = capsys.readouterr().out.replace(
        f"version:    {INSTALLED}", f"version:    {declared.group(1)}"
    )
    assert block.group(1) == expected


def test_about_wins_over_a_command(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--about", "list"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.startswith("garmin-hero-generator: ")


def test_no_command_prints_help(capsys):
    assert main([]) == 1
    assert "usage:" in capsys.readouterr().err
