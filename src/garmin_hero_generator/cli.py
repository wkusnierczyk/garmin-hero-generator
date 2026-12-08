"""The ``ghg`` command line."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PIL import Image

from . import __version__
from .check import check_and_report
from .devices import get_device, load_devices
from .errors import GhgError
from .fill import compose, load_face, parse_size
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


def cmd_generate(args: argparse.Namespace) -> int:
    out = Path(args.output)
    if not out.parent.is_dir():
        raise GhgError(f"the output's directory {out.parent} does not exist")
    if out.is_dir():
        raise GhgError(f"{out} is a directory; give a file name, such as {out / 'hero.png'}")
    Image.init()
    if Image.registered_extensions().get(out.suffix.lower()) not in Image.SAVE:
        kind = out.suffix or "no extension"
        raise GhgError(f"{out}: {kind} is not an image type this tool can write; use .png")
    if out.exists() and not args.force:
        raise GhgError(f"{out} exists; pass --force to overwrite it")
    size = parse_size(args.size)
    layout = get_layout(args.layout, args.layouts)
    device = get_device(layout.device)
    faces = [load_face(Path(path), device) for path in args.faces]
    hero = compose(layout, faces, size)
    try:
        hero.save(out)
    except (OSError, ValueError) as error:
        raise GhgError(f"cannot write {out} ({error})") from None
    print(out)
    return 0


def add_generate(subparsers) -> None:
    parser = subparsers.add_parser("generate", help="fill a layout with faces")
    parser.add_argument("--layout", required=True, metavar="ID", help="the layout's id")
    parser.add_argument(
        "--faces", required=True, nargs="+", metavar="IMAGE", help="one face per slot, in order"
    )
    parser.add_argument("-o", "--output", default="hero.png", metavar="PATH")
    parser.add_argument("--size", default="1440x720", metavar="WxH", help="2:1 (1440x720)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing output")
    _layouts_option(parser)
    parser.set_defaults(func=cmd_generate)


def cmd_check(args: argparse.Namespace) -> int:
    if args.ids:
        layouts, broken = [], []
        for layout_id in args.ids:
            try:
                layouts.append(get_layout(layout_id, args.layouts))
            except GhgError as error:
                broken.append((Path(layout_id), str(error)))
    else:
        layouts, broken = find_layouts(args.layouts)
    failed = bool(broken)
    for directory, message in broken:
        print(f"{directory.name}: {message}")
    for layout in layouts:
        problems = check_and_report(layout, args.write_previews)
        failed = failed or bool(problems)
        for problem in problems or ["ok"]:
            print(f"{layout.id}: {problem}")
    return 1 if failed else 0


def add_check(subparsers) -> None:
    parser = subparsers.add_parser("check", help="check layouts and their previews")
    parser.add_argument("ids", nargs="*", metavar="ID", help="the layouts to check (all if none)")
    parser.add_argument(
        "--write-previews", action="store_true", help="write each preview before checking it"
    )
    _layouts_option(parser)
    parser.set_defaults(func=cmd_check)


COMMANDS: list = [add_devices, add_list, add_show, add_generate, add_check]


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
