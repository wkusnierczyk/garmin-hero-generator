"""Layouts on disk: ``<root>/<id>/layout.json`` with ``layout.png``, ``preview.png``, ``prompt.txt``."""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from .devices import get_device
from .errors import GhgError

LFS_POINTER = b"version https://git-lfs"


@dataclass(frozen=True)
class Slot:
    corners: tuple[tuple[float, float], ...]
    note: str


@dataclass(frozen=True)
class Layout:
    id: str
    description: str
    device: str
    size: tuple[int, int]
    background: str
    source: dict
    made_from: str | None
    roll_limit: float
    slots: tuple[Slot, ...]
    path: Path

    @property
    def image_path(self) -> Path:
        return self.path / "layout.png"

    @property
    def preview_path(self) -> Path:
        return self.path / "preview.png"

    @property
    def prompt_path(self) -> Path:
        return self.path / "prompt.txt"


def layouts_root() -> Path:
    return Path(__file__).parent / "data" / "layouts"


def _field(data: dict, key: str, kind, where: Path):
    if key not in data:
        raise GhgError(f"{where}: layout.json has no {key!r}")
    if not isinstance(data[key], kind):
        raise GhgError(f"{where}: layout.json's {key!r} has the wrong type")
    return data[key]


def _number_pair(value) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
    )


def convex_clockwise(corners) -> bool:
    """Finite, and every turn the same way: clockwise on screen (y down), so not mirrored."""
    if not all(math.isfinite(v) for corner in corners for v in corner):
        return False
    turns = []
    for i in range(4):
        (ax, ay), (bx, by), (cx, cy) = corners[i], corners[(i + 1) % 4], corners[(i + 2) % 4]
        turns.append((bx - ax) * (cy - by) - (by - ay) * (cx - bx))
    return all(turn > 1e-6 for turn in turns)


def load_layout(directory: Path) -> Layout:
    directory = Path(directory)
    try:
        data = json.loads((directory / "layout.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise GhgError(f"{directory}: no layout.json") from None
    except json.JSONDecodeError as error:
        raise GhgError(f"{directory}: layout.json is not valid JSON ({error})") from None
    except (OSError, UnicodeDecodeError) as error:
        raise GhgError(f"{directory}: cannot read layout.json ({error})") from None
    if not isinstance(data, dict):
        raise GhgError(f"{directory}: layout.json is not an object")
    layout_id = _field(data, "id", str, directory)
    if layout_id != directory.name:
        raise GhgError(f"{directory}: id {layout_id!r} differs from the directory's name")
    device = _field(data, "device", str, directory)
    try:
        get_device(device)
    except GhgError as error:
        raise GhgError(f"{directory}: {error}") from None
    size = _field(data, "size", list, directory)
    if not (_number_pair(size) and all(isinstance(v, int) and v > 0 for v in size)):
        raise GhgError(f"{directory}: size must be two positive whole numbers")
    if size[0] != 2 * size[1]:
        raise GhgError(f"{directory}: size {size[0]}x{size[1]} is not 2:1")
    slots = []
    for k, slot in enumerate(_field(data, "slots", list, directory), 1):
        corners = slot.get("corners") if isinstance(slot, dict) else None
        if not (
            isinstance(corners, list) and len(corners) == 4 and all(map(_number_pair, corners))
        ):
            raise GhgError(f"{directory}: slot {k} needs four corners, each two numbers")
        if not convex_clockwise(corners):
            raise GhgError(
                f"{directory}: slot {k}'s corners must be finite and form a convex quadrilateral,"
                " clockwise from the top left"
            )
        slots.append(Slot(tuple(tuple(map(float, c)) for c in corners), str(slot.get("note", ""))))
    if not slots:
        raise GhgError(f"{directory}: layout.json has no slots")
    made_from = data.get("made_from")
    if made_from is not None and not isinstance(made_from, str):
        raise GhgError(f"{directory}: made_from must be a layout id or null")
    return Layout(
        id=layout_id,
        description=_field(data, "description", str, directory),
        device=device,
        size=(size[0], size[1]),
        background=_field(data, "background", str, directory),
        source=_field(data, "source", dict, directory),
        made_from=made_from,
        roll_limit=float(_field(data, "roll_limit", (int, float), directory)),
        slots=tuple(slots),
        path=directory,
    )


def find_layouts(root: Path | None = None) -> tuple[list[Layout], list[tuple[Path, str]]]:
    root = Path(root) if root else layouts_root()
    if not root.is_dir():
        raise GhgError(f"no layouts directory at {root}")
    good, broken = [], []
    for directory in sorted(p for p in root.iterdir() if (p / "layout.json").exists()):
        try:
            good.append(load_layout(directory))
        except GhgError as error:
            broken.append((directory, str(error)))
    return sorted(good, key=lambda layout: layout.id), broken


def get_layout(layout_id: str, root: Path | None = None) -> Layout:
    root = Path(root) if root else layouts_root()
    directory = root / layout_id
    if not (directory / "layout.json").exists():
        known = ", ".join(layout.id for layout in find_layouts(root)[0]) or "none"
        raise GhgError(f"unknown layout {layout_id!r}; known: {known}")
    return load_layout(directory)


def is_lfs_pointer(path: Path) -> bool:
    try:
        if not path.is_file() or path.stat().st_size >= 1024:
            return False
        return path.read_bytes().startswith(LFS_POINTER)
    except OSError:
        return False


def open_lfs_checked(path: Path) -> Image.Image:
    """The image at ``path``, decoded; any failure is a ``GhgError`` naming the file."""
    if is_lfs_pointer(path):
        raise GhgError(
            f"{path} is a Git LFS pointer, not an image: install a release wheel, or install from"
            " Git with Git LFS set up (`git lfs install`), or run `git lfs pull` in a clone"
        )
    try:
        image = Image.open(path)
        image.load()
        return image
    except FileNotFoundError:
        raise GhgError(f"{path} does not exist") from None
    except (UnidentifiedImageError, OSError) as error:
        raise GhgError(f"{path} is not an image this tool can read ({error})") from None


def open_layout_image(layout: Layout) -> Image.Image:
    with open_lfs_checked(layout.image_path) as image:
        return image.convert("RGB")


def write_layout(directory: Path, data: dict) -> None:
    """``layout.json``, with each slot on a line of its own."""
    head = [f"  {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}," for k, v in data.items()]
    head = [line for line, key in zip(head, data) if key != "slots"]
    slots = [json.dumps(slot, ensure_ascii=False) for slot in data["slots"]]
    body = ",\n".join(f"    {slot}" for slot in slots)
    text = "{\n" + "\n".join(head) + '\n  "slots": [\n' + body + "\n  ]\n}\n"
    (Path(directory) / "layout.json").write_text(text, encoding="utf-8")
