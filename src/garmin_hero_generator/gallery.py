"""The gallery: one page showing each layout blank and filled with the test card."""

from __future__ import annotations

import shutil
import tempfile
from html import escape
from pathlib import Path
from urllib.parse import quote

from .errors import GhgError
from .layouts import Layout, is_lfs_pointer

REPOSITORY = "https://github.com/wkusnierczyk/garmin-hero-generator"

STYLE = """
:root { color-scheme: light dark; --rule: #8884; }
body { font: 16px/1.5 system-ui, sans-serif; max-width: 1500px; margin: 2rem auto; padding: 0 1rem; }
header p, .meta { color: GrayText; }
section { border-top: 1px solid var(--rule); padding: 1.5rem 0; }
h2 { margin: 0; font-family: ui-monospace, monospace; }
h2 a { color: inherit; text-decoration: none; }
.pair { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 1rem; }
figure { margin: 0; }
img { width: 100%; height: auto; aspect-ratio: 2 / 1; border: 1px solid var(--rule); }
figcaption { font-size: 0.85rem; color: GrayText; }
ol { margin: 0.5rem 0; }
code { font-size: 0.9rem; }
""".strip()


def default_out() -> Path:
    try:
        return Path(tempfile.gettempdir()) / "ghg-gallery"
    except OSError as error:
        raise GhgError(
            f"no temporary directory for the gallery ({error}); give --out DIR"
        ) from error


def _check(layout: Layout) -> None:
    for path in (layout.image_path, layout.preview_path):
        if not path.is_file():
            hint = f"; write it with ghg check {layout.id} --write-previews"
            raise GhgError(f"{path} is missing" + (hint if path == layout.preview_path else ""))
        if is_lfs_pointer(path):
            raise GhgError(
                f"{path} is a Git LFS pointer, not the image; install Git LFS and run git lfs pull"
            )


def _guard(out: Path, layouts: list[Layout]) -> None:
    """Refuse an ``out`` that is, holds or sits inside a layout: the copies would overwrite it."""
    where = out.resolve()
    for layout in layouts:
        path = layout.path.resolve()
        if where in (path, path.parent) or path in where.parents:
            raise GhgError(f"{out} holds layouts; give --out a directory of its own")
    if out.is_dir() and ((out / "layout.json").exists() or any(out.glob("*/layout.json"))):
        raise GhgError(f"{out} holds layouts; give --out a directory of its own")


def _section(layout: Layout) -> str:
    lid = escape(layout.id)
    url = escape(quote(layout.id))
    n = len(layout.slots)
    notes = "\n".join(f"      <li>{escape(slot.note)}</li>" for slot in layout.slots)
    faces = " ".join(f"face{k}.png" for k in range(1, n + 1))
    return f"""
  <section id="{lid}">
    <h2><a href="#{url}">{lid}</a></h2>
    <p class="meta">{n} watches · {escape(layout.device)}</p>
    <p>{escape(layout.description)}</p>
    <div class="pair">
      <figure>
        <img src="{url}/layout.png" alt="{lid}, blank" loading="lazy">
        <figcaption>blank</figcaption>
      </figure>
      <figure>
        <img src="{url}/preview.png" alt="{lid}, filled with test cards" loading="lazy">
        <figcaption>filled with test cards, numbered left to right</figcaption>
      </figure>
    </div>
    <ol>
{notes}
    </ol>
    <p><code>ghg generate --layout {lid} --faces {faces}</code></p>
  </section>"""


def _page(layouts: list[Layout]) -> str:
    if layouts:
        count = f"{len(layouts)} layout{'s' if len(layouts) != 1 else ''}."
        body = "".join(_section(layout) for layout in layouts)
    else:
        count = "No layouts match."
        body = ""
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Garmin Hero Generator: layouts</title>
  <link rel="icon" href="data:,">
  <style>
{STYLE}
  </style>
</head>
<body>
  <header>
    <h1>Garmin Hero Generator: layouts</h1>
    <p>Each layout blank and filled with test cards, its slots numbered left to right. {count}
    Made with <a href="{REPOSITORY}">garmin-hero-generator</a>.</p>
  </header>{body}
</body>
</html>
"""


def write_gallery(layouts: list[Layout], out: Path) -> Path:
    """Write ``out/index.html`` and each layout's two images under ``out/<id>/``."""
    try:
        for layout in layouts:
            _check(layout)
        if out.exists() and not out.is_dir():
            raise GhgError(f"{out} is not a directory")
        _guard(out, layouts)
        page = out / "index.html"
        if page.is_dir() or any(layout.id == page.name for layout in layouts):
            raise GhgError(f"{page} is in the way of the gallery's page")
        for layout in layouts:
            target = out / layout.id
            images = [target / name for name in ("layout.png", "preview.png")]
            if target.exists() and not target.is_dir() or any(p.is_dir() for p in images):
                raise GhgError(f"{target} is in the way of the gallery's copy of {layout.id}")
        for layout in layouts:
            target = out / layout.id
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(layout.image_path, target / "layout.png")
            shutil.copyfile(layout.preview_path, target / "preview.png")
        out.mkdir(parents=True, exist_ok=True)
        page.write_text(_page(layouts), encoding="utf-8")
    except OSError as error:
        raise GhgError(f"could not write the gallery to {out}: {error}") from error
    return page
