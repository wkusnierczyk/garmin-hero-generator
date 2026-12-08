"""The ``ghg`` command line."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .devices import load_devices
from .errors import GhgError
from .layouts import find_layouts, get_layout


def cmd_devices(args: argparse.Namespace) -> int:
    for device in load_devices().values():
        w, h = device.display_size
        print(f"{device.id}  {w}x{h} {device.shape}  {device.name}")
    return 0


def add_devices(subparsers) -> None:
    parser = subparsers.add_parser("devices", help="list the watch models the tool knows")
    parser.set_defaults(func=cmd_devices)


def _layouts_option(parser) -> None:
    parser.add_argument(
        "--layouts", metavar="DIR", help="a directory of layouts instead of the installed ones"
    )


def cmd_list(args: argparse.Namespace) -> int:
    layouts, broken = find_layouts(args.layouts)
    for directory, message in broken:
        warn(f"skipped {directory.name}: {message}")
    for layout in layouts:
        if args.watches is not None and len(layout.slots) != args.watches:
            continue
        if args.device is not None and layout.device != args.device:
            continue
        n = len(layout.slots)
        print(f"{layout.id:<10} {n:>2}  {layout.device:<13} {layout.description}")
    return 0


def add_list(subparsers) -> None:
    parser = subparsers.add_parser("list", help="list the layouts")
    parser.add_argument("--watches", type=int, metavar="N", help="only layouts of N watches")
    parser.add_argument("--device", metavar="ID", help="only layouts of this device")
    _layouts_option(parser)
    parser.set_defaults(func=cmd_list)


def _quad_area(corners) -> float:
    xs, ys = zip(*corners)
    return 0.5 * abs(sum(xs[i] * ys[i - 1] - xs[i - 1] * ys[i] for i in range(len(xs))))


def cmd_show(args: argparse.Namespace) -> int:
    layout = get_layout(args.layout, args.layouts)
    device = load_devices()[layout.device]
    w, h = layout.size
    areas = [_quad_area(slot.corners) for slot in layout.slots]
    print(f"{layout.id}  {layout.description}")
    print(f"  image   {w}x{h}, background {layout.background}")
    print(f"  device  {layout.device} ({device.name})")
    print(f"  slots   {len(layout.slots)}, left to right, with their linear size:")
    for k, (slot, area) in enumerate(zip(layout.slots, areas), 1):
        print(f"    {k}  {round(100 * (area / max(areas)) ** 0.5):>3}%  {slot.note}")
    return 0


def add_show(subparsers) -> None:
    parser = subparsers.add_parser("show", help="show one layout's slots")
    parser.add_argument("layout", help="the layout's id")
    _layouts_option(parser)
    parser.set_defaults(func=cmd_show)


COMMANDS: list = [add_devices, add_list, add_show]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ghg",
        description="Store hero images for Garmin watch faces, from blank-screen layouts.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command", metavar="<command>")
    for add in COMMANDS:
        add(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help(sys.stderr)
        return 1
    try:
        return args.func(args)
    except GhgError as error:
        print(f"ghg: error: {error}", file=sys.stderr)
        return 1


def warn(message: str) -> None:
    print(f"ghg: warning: {message}", file=sys.stderr)
