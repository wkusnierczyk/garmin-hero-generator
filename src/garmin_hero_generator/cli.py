"""The ``ghg`` command line."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .devices import load_devices
from .errors import GhgError


def cmd_devices(args: argparse.Namespace) -> int:
    for device in load_devices().values():
        w, h = device.display_size
        print(f"{device.id}  {w}x{h} {device.shape}  {device.name}")
    return 0


def add_devices(subparsers) -> None:
    parser = subparsers.add_parser("devices", help="list the watch models the tool knows")
    parser.set_defaults(func=cmd_devices)


COMMANDS: list = [add_devices]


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
