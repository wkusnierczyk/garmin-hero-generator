import webbrowser

import pytest
from PIL import Image

from garmin_hero_generator.cli import main
from garmin_hero_generator.errors import GhgError
from garmin_hero_generator.gallery import write_gallery
from garmin_hero_generator.layouts import find_layouts

FOUR = [
    [[10, 10], [90, 10], [90, 90], [10, 90]],
    [[110, 10], [190, 10], [190, 90], [110, 90]],
    [[210, 10], [290, 10], [290, 90], [210, 90]],
    [[310, 10], [390, 10], [390, 90], [310, 90]],
]


@pytest.fixture
def root(tmp_path, make_layout):
    for layout_id, slots in (("4x-white", FOUR), ("2x-black", FOUR[:2])):
        directory = make_layout(layout_id, slots)
        Image.new("RGB", (1440, 720), "#808080").save(directory / "preview.png")
    return tmp_path


def layouts(root, only=None):
    found, _ = find_layouts(root)
    return [layout for layout in found if only is None or layout.id == only]


def test_writes_page_and_images(root, tmp_path):
    out = tmp_path / "site"
    page = write_gallery(layouts(root), out)
    assert page == out / "index.html"
    text = page.read_text()
    for layout_id in ("4x-white", "2x-black"):
        for name in ("layout.png", "preview.png"):
            copied = out / layout_id / name
            assert copied.read_bytes() == (root / layout_id / name).read_bytes()
            assert f'src="{layout_id}/{name}"' in text
        assert layout_id in text
        assert f"test layout {layout_id}" in text
    assert "epix2pro47mm" in text
    assert "<li>slot 4</li>" in text


def test_escapes_text(root, tmp_path):
    json_path = root / "4x-white" / "layout.json"
    json_path.write_text(json_path.read_text().replace("test layout 4x-white", 'a <b> & \\"c\\"'))
    text = write_gallery(layouts(root, "4x-white"), tmp_path / "site").read_text()
    assert "a &lt;b&gt; &amp; &quot;c&quot;" in text
    assert "<b>" not in text


def test_pointer_is_an_error(root, tmp_path):
    (root / "2x-black" / "preview.png").write_bytes(b"version https://git-lfs.github.com/spec/v1\n")
    with pytest.raises(GhgError, match="git lfs"):
        write_gallery(layouts(root), tmp_path / "site")
    assert not (tmp_path / "site").exists()


def test_missing_preview_is_an_error(root, tmp_path):
    (root / "2x-black" / "preview.png").unlink()
    with pytest.raises(GhgError, match="--write-previews"):
        write_gallery(layouts(root), tmp_path / "site")
    assert not (tmp_path / "site").exists()


@pytest.mark.parametrize("where", ["root", "layout", "other-root"])
def test_out_holding_layouts_is_refused(root, tmp_path, make_layout, where):
    before = (root / "4x-white" / "layout.png").read_bytes()
    if where == "root":
        out = root
    elif where == "layout":
        out = root / "4x-white"
    else:
        other = tmp_path / "other"
        (other / "4x-white").mkdir(parents=True)
        (other / "4x-white" / "layout.json").write_text("{}")
        out = other
    with pytest.raises(GhgError, match="holds layouts"):
        write_gallery(layouts(root), out)
    assert (root / "4x-white" / "layout.png").read_bytes() == before
    assert not (out / "index.html").exists()


def test_conflict_on_a_later_layout_writes_nothing(root, tmp_path):
    out = tmp_path / "site"
    out.mkdir()
    (out / "4x-white").write_text("in the way")
    with pytest.raises(GhgError, match="4x-white"):
        write_gallery(layouts(root), out)
    assert not (out / "2x-black").exists()


def test_index_in_the_way_writes_nothing(root, tmp_path):
    out = tmp_path / "site"
    (out / "index.html").mkdir(parents=True)
    with pytest.raises(GhgError, match="index.html"):
        write_gallery(layouts(root), out)
    assert not (out / "4x-white").exists()


def test_unreadable_parent_is_an_error(root, tmp_path):
    found = layouts(root)
    locked = tmp_path / "locked"
    locked.mkdir()
    locked.chmod(0)
    try:
        with pytest.raises(GhgError):
            write_gallery(found, locked / "site")
    finally:
        locked.chmod(0o755)


def test_parser_does_not_need_a_temp_dir(monkeypatch):
    import tempfile

    from garmin_hero_generator.cli import build_parser

    def no_temp():
        raise FileNotFoundError("no usable temporary directory")

    monkeypatch.setattr(tempfile, "gettempdir", no_temp)
    build_parser()


def test_id_is_quoted_in_links(root, tmp_path):
    (root / "4x-white").rename(root / "a b#c")
    json_path = root / "a b#c" / "layout.json"
    json_path.write_text(json_path.read_text().replace('"id": "4x-white"', '"id": "a b#c"'))
    text = write_gallery(layouts(root, "a b#c"), tmp_path / "site").read_text()
    assert 'src="a%20b%23c/layout.png"' in text


def test_cli_relative_out_opens_absolute_uri(root, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    monkeypatch.chdir(tmp_path)
    assert main(["list", "--preview", "--out", "site", "--layouts", str(root)]) == 0
    assert opened == [(tmp_path / "site" / "index.html").resolve().as_uri()]


def test_empty_selection(tmp_path):
    text = write_gallery([], tmp_path / "site").read_text()
    assert "No layouts" in text


def test_cli_preview_opens(root, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(webbrowser, "open", opened.append)
    out = tmp_path / "site"
    assert main(["list", "--preview", "--out", str(out), "--layouts", str(root)]) == 0
    assert opened == [(out / "index.html").as_uri()]
    opened.clear()
    assert main(["list", "--preview", "--no-open", "--out", str(out), "--layouts", str(root)]) == 0
    assert opened == []


def test_cli_preview_filters(root, tmp_path, monkeypatch):
    monkeypatch.setattr(webbrowser, "open", lambda uri: None)
    out = tmp_path / "site"
    main(["list", "--preview", "--watches", "2", "--out", str(out), "--layouts", str(root)])
    text = (out / "index.html").read_text()
    assert "2x-black" in text
    assert "4x-white" not in text


def test_cli_out_is_a_file(root, tmp_path, capsys):
    out = tmp_path / "a-file"
    out.write_text("")
    code = main(["list", "--preview", "--no-open", "--out", str(out), "--layouts", str(root)])
    assert code == 1
    assert "a-file" in capsys.readouterr().err


def test_cli_out_needs_preview(root, tmp_path, capsys):
    code = main(["list", "--out", str(tmp_path / "site"), "--layouts", str(root)])
    assert code != 0
    assert "--preview" in capsys.readouterr().err
