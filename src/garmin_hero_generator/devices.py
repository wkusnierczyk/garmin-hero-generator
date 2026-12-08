"""The watch models a layout can show, from ``data/devices/<id>/device.json``."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .errors import GhgError


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    display_size: tuple[int, int]
    shape: str
    render_size: tuple[int, int]
    display_centre: tuple[float, float]
    display_radius: float
    dark_disc_centre: tuple[float, float]
    dark_disc_radius: float
    bezel_ring: tuple[float, float]
    tick_ring_centre: tuple[float, float]
    tick_ring_radius: float
    blank_path: Path

    def source_square(self, face_size: tuple[int, int]) -> list[tuple[float, float]]:
        """The display's bounding square in a face's coordinates, clockwise from the top left."""
        face_size = tuple(face_size)
        if face_size == self.display_size:
            w, h = face_size
            return [(0, 0), (w, 0), (w, h), (0, h)]
        if face_size == self.render_size:
            (cx, cy), r = self.display_centre, self.display_radius
            return [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
        raise GhgError(
            f"a face of {_size(face_size)} is neither a screen capture ({_size(self.display_size)})"
            f" nor a watch render ({_size(self.render_size)}) of the {self.name}"
        )


def _size(size: tuple[int, int]) -> str:
    return f"{size[0]}x{size[1]}"


def devices_root() -> Path:
    return Path(__file__).parent / "data" / "devices"


def load_devices(root: Path | None = None) -> dict[str, Device]:
    root = root or devices_root()
    devices = {}
    for path in sorted(root.glob("*/device.json")):
        data = json.loads(path.read_text())
        devices[data["id"]] = Device(
            id=data["id"],
            name=data["name"],
            display_size=tuple(data["display_size"]),
            shape=data["shape"],
            render_size=tuple(data["render_size"]),
            display_centre=tuple(data["display_centre"]),
            display_radius=float(data["display_radius"]),
            dark_disc_centre=tuple(data["dark_disc_centre"]),
            dark_disc_radius=float(data["dark_disc_radius"]),
            bezel_ring=tuple(data["bezel_ring"]),
            tick_ring_centre=tuple(data["tick_ring_centre"]),
            tick_ring_radius=float(data["tick_ring_radius"]),
            blank_path=path.parent / "blank.png",
        )
    return devices


def get_device(device_id: str, root: Path | None = None) -> Device:
    devices = load_devices(root)
    if device_id not in devices:
        known = ", ".join(devices) or "none"
        raise GhgError(f"unknown device {device_id!r}; known: {known}")
    return devices[device_id]
