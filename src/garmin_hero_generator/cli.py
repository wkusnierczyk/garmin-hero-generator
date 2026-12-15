"""The ``ghg`` command line."""

from __future__ import annotations

import argparse
import datetime
import io
import math
import re
import sys
import webbrowser
from pathlib import Path

from PIL import Image

from . import __version__
from .check import check_and_report, check_layout, write_preview
from .devices import get_device, load_devices
from .errors import GhgError
from .fill import compose, load_face, parse_size
from .gallery import default_out, write_gallery
from .geometry import apply, homography
from .layouts import (
    convex_clockwise,
    find_layouts,
    get_layout,
    layouts_root,
    load_layout,
    open_layout_image,
    open_lfs_checked,
    write_layout,
)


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
    if not args.preview and (args.out is not None or args.no_open):
        raise GhgError("--out and --no-open go with --preview")
    layouts, broken = find_layouts(args.layouts)
    for directory, message in broken:
        warn(f"skipped {directory.name}: {message}")
    chosen = [
        layout
        for layout in layouts
        if (args.watches is None or len(layout.slots) == args.watches)
        and (args.device is None or layout.device == args.device)
    ]
    if args.preview:
        out = Path(args.out) if args.out is not None else default_out()
        page = write_gallery(chosen, out)
        print(f"wrote {page}")
        if not args.no_open:
            webbrowser.open(page.resolve().as_uri())
        return 0
    for layout in chosen:
        n = len(layout.slots)
        print(f"{layout.id:<10} {n:>2}  {layout.device:<13} {layout.description}")
    return 0


def add_list(subparsers) -> None:
    parser = subparsers.add_parser("list", help="list the layouts")
    parser.add_argument("--watches", type=int, metavar="N", help="only layouts of N watches")
    parser.add_argument("--device", metavar="ID", help="only layouts of this device")
    parser.add_argument(
        "--preview",
        action="store_true",
        help="write a gallery page of the layouts and open it in the browser",
    )
    parser.add_argument(
        "--out",
        metavar="DIR",
        help="where --preview writes the page (default: ghg-gallery in the temporary directory)",
    )
    parser.add_argument("--no-open", action="store_true", help="with --preview: do not open it")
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


def _output(path: str, force: bool, example: str) -> Path:
    """An image file to write: its directory exists, its type is one Pillow writes, and it is
    not there already unless ``force``."""
    out = Path(path)
    if not out.parent.is_dir():
        raise GhgError(f"the output's directory {out.parent} does not exist")
    if out.is_dir():
        raise GhgError(f"{out} is a directory; give a file name, such as {out / example}")
    Image.init()
    if Image.registered_extensions().get(out.suffix.lower()) not in Image.SAVE:
        kind = out.suffix or "no extension"
        raise GhgError(f"{out}: {kind} is not an image type this tool can write; use .png")
    if out.exists() and not force:
        raise GhgError(f"{out} exists; pass --force to overwrite it")
    return out


def _save(image: Image.Image, out: Path) -> None:
    """Writes the image to ``out``, encoded first, so a format that cannot hold the image leaves
    an existing file as it was."""
    buffer = io.BytesIO()
    buffer.name = str(out)  # Pillow reads the name: .j2k is a raw codestream, .jp2 a container
    try:
        image.save(buffer, format=Image.registered_extensions()[out.suffix.lower()])
        out.write_bytes(buffer.getvalue())
    except (OSError, ValueError) as error:
        raise GhgError(f"cannot write {out} ({error})") from None


def cmd_generate(args: argparse.Namespace) -> int:
    out = _output(args.output, args.force, "hero.png")
    size = parse_size(args.size)
    layout = get_layout(args.layout, args.layouts)
    device = get_device(layout.device)
    faces = [load_face(Path(path), device) for path in args.faces]
    _save(compose(layout, faces, size), out)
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


BACKGROUNDS = {"white": (255, 255, 255), "black": (0, 0, 0)}
HEX_COLOUR = re.compile(r"#([0-9a-fA-F]{6})\Z")


def parse_background(text: str) -> tuple[str, tuple[int, int, int]]:
    """``--background``: white, black or ``#rrggbb``, as a name for a file and the colour."""
    if text in BACKGROUNDS:
        return text, BACKGROUNDS[text]
    match = HEX_COLOUR.match(text)
    if not match:
        raise GhgError(f"--background {text!r}: give white, black or a colour as #rrggbb")
    digits = match.group(1).lower()
    return digits, tuple(int(digits[i : i + 2], 16) for i in (0, 2, 4))


def _device_or_only(device_id: str | None):
    """The device named, or the only one the tool knows when none is."""
    if device_id is not None:
        return get_device(device_id)
    devices = load_devices()
    if len(devices) != 1:
        raise GhgError(f"give --device, one of: {', '.join(devices) or 'none'}")
    return next(iter(devices.values()))


def cmd_reference(args: argparse.Namespace) -> int:
    name, colour = parse_background(args.background)
    device = _device_or_only(args.device)
    path = args.output if args.output is not None else f"blank-{name}.png"
    out = _output(path, args.force, "blank.png")
    _save(Image.fromarray(device.blank_on(colour), "RGB"), out)
    print(out)
    return 0


def add_reference(subparsers) -> None:
    parser = subparsers.add_parser(
        "reference", help="write the device's blank render on a background, to attach to a prompt"
    )
    parser.add_argument("--device", metavar="ID", help="the device (default: the only one)")
    parser.add_argument(
        "--background",
        default="white",
        metavar="COLOUR",
        help="white, black or #rrggbb (default white); flat",
    )
    parser.add_argument(
        "-o", "--output", metavar="PATH", help="default blank-<background>.png, as blank-white.png"
    )
    parser.add_argument("--force", action="store_true", help="overwrite an existing output")
    parser.set_defaults(func=cmd_reference)


def _reference_command(name: str, device_id: str | None) -> str:
    background = name if name in BACKGROUNDS else f"'#{name}'"
    device = f" --device {device_id}" if device_id else ""
    return f"ghg reference --background {background}{device}"


def _description(args: argparse.Namespace) -> str:
    """The argument; else standard input, when it is not a terminal; else a question."""
    if args.description is not None:
        return args.description
    if not sys.stdin.isatty():
        return sys.stdin.read()
    sys.stderr.write("Describe the arrangement of the watches: ")
    sys.stderr.flush()
    return sys.stdin.readline()


def _layout_named(layout_id: str, root: str | None):
    """A layout in ``root`` if given and it is there, else among the installed ones."""
    if root is not None and (Path(root) / layout_id / "layout.json").exists():
        return get_layout(layout_id, root)
    return get_layout(layout_id)


def cmd_presets(args: argparse.Namespace) -> int:
    layouts, broken = find_layouts(args.layouts)
    for directory, message in broken:
        warn(f"skipped {directory.name}: {message}")
    for layout in layouts:
        if layout.prompt_path.is_file():
            print(
                f"{layout.id:<10} {len(layout.slots):>2}  {layout.device:<13} {layout.description}"
            )
    return 0


NEAR = 12  # levels on a channel: a model's "pure white" JPEG measures #fefefe or so


def _background_name(colour: str) -> str:
    """The ``--background`` a layout's measured background stands for: white and black for
    colours within ``NEAR`` of them, else the colour's digits."""
    digits = colour.lstrip("#").lower()
    rgb = [int(digits[i : i + 2], 16) for i in (0, 2, 4)]
    for name, value in (("white", 255), ("black", 0)):
        if all(abs(v - value) <= NEAR for v in rgb):
            return name
    return digits


def cmd_preset(args: argparse.Namespace) -> int:
    layout = get_layout(args.preset, args.layouts)
    try:
        text = layout.prompt_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise GhgError(f"{layout.id} has no prompt to print ({error})") from None
    if layout.made_from:
        try:
            source = _layout_named(layout.made_from, args.layouts)
        except GhgError as error:
            raise GhgError(
                f"{layout.id} was made by editing {layout.made_from!r}, which cannot be found"
                f" ({error})"
            ) from None
        notes = [
            f"{layout.id} was made by editing {source.id}: attach its image, {source.image_path}"
        ]
    else:
        name = _background_name(layout.background)
        several = len(load_devices()) > 1
        command = _reference_command(name, layout.device if several else None)
        notes = [f"attach blank-{name}.png, the blank render on its background: {command}"]
    if layout.roll_limit != DEFAULT_ROLL:
        notes.append(f"register the result with --roll {layout.roll_limit:g}")
    sys.stdout.write(text)
    for line in notes:
        note(line)
    return 0


def cmd_prompt(args: argparse.Namespace) -> int:
    from .prompt import Options, background_words, build

    if args.presets or args.preset:
        made = [o for o in PROMPT_ONLY if getattr(args, o) is not None]
        if args.description is not None or made:
            given = ["a description"] if args.description is not None else []
            given += ["--" + o.replace("_", "-") for o in made]
            which = "--presets" if args.presets else "--preset"
            raise GhgError(f"{which} prints a stored prompt; drop {', '.join(given)}")
        if args.presets and args.preset:
            raise GhgError("give --preset LAYOUT or --presets, not both")
        return cmd_presets(args) if args.presets else cmd_preset(args)
    if args.watches is None:
        raise GhgError("--watches N is required (or --preset LAYOUT, or --presets)")
    if args.layouts is not None:
        raise GhgError("--layouts goes with --preset or --presets")
    name, colour = parse_background(args.background or "white")
    device = _device_or_only(args.device)
    given = {o: getattr(args, o) for o in PROMPT_ONLY if getattr(args, o) is not None}
    given.pop("background", None)
    given.pop("device", None)
    options = Options(**given)
    options.check()
    description = _description(args)
    text = build(description, options, device.name, background_words(name, colour))
    sys.stdout.write(text)
    attach = _reference_command(name, args.device)
    note(f"attach blank-{name}.png, the blank render on its background: {attach}")
    if options.canvas != "2:1":
        note(
            f"set the model's aspect ratio to {options.canvas} where it has the setting;"
            " ghg register trims the image to 2:1"
        )
    if options.roll != DEFAULT_ROLL:
        note(f"register the result with --roll {options.roll:g}")
    return 0


PROMPT_ONLY = [
    "watches",
    "roll",
    "pitch",
    "yaw",
    "size_ratio",
    "overlap",
    "margin",
    "background",
    "canvas",
    "device",
]


def add_prompt(subparsers) -> None:
    parser = subparsers.add_parser(
        "prompt",
        help="write a prompt for an image model to draw a layout",
        description="Turns a plain description of a layout into a full prompt for an image"
        " model. The prompt goes to standard output, everything else to standard error.",
    )
    parser.add_argument(
        "description",
        nargs="?",
        help="the arrangement, in words (default: standard input, or a question)",
    )
    parser.add_argument("--watches", type=int, metavar="N", help="the number of watches")
    for name, default, what in (
        ("roll", 15, "spin in the picture plane"),
        ("pitch", 30, "top tipping toward or away"),
        ("yaw", 35, "a side turning away"),
    ):
        parser.add_argument(
            f"--{name}", type=float, metavar="DEG", help=f"limit of {what} (default {default})"
        )
    parser.add_argument(
        "--size-ratio",
        type=float,
        metavar="R",
        help="the largest watch against the smallest, linear (default 2)",
    )
    parser.add_argument(
        "--overlap", type=float, metavar="PCT", help="the most of a watch another may hide (25)"
    )
    parser.add_argument(
        "--margin", type=float, metavar="PCT", help="clear band inside each edge, of the height (3)"
    )
    parser.add_argument(
        "--background", metavar="COLOUR", help="white, black or #rrggbb (default white); flat"
    )
    parser.add_argument(
        "--canvas", metavar="RATIO", help="2:1 (default), or 16:9 or 3:2 for a model without 2:1"
    )
    parser.add_argument("--device", metavar="ID", help="the device (default: the only one)")
    parser.add_argument(
        "--preset", metavar="LAYOUT", help="print the prompt a layout was made with"
    )
    parser.add_argument("--presets", action="store_true", help="list the layouts with a prompt")
    _layouts_option(parser)
    parser.set_defaults(func=cmd_prompt)


ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
SLOT_FORM = "--slot K=x1,y1,x2,y2,x3,y3,x4,y4"
DEFAULT_ROLL = 15.0


def _hand_slots(texts: list[str], watches: int) -> dict[int, list[list[float]]]:
    """``--slot`` values: slot number (from 1) to its four corners, clockwise from the top left."""
    slots = {}
    for text in texts:
        number, _, values = text.partition("=")
        try:
            k = int(number)
            numbers = [float(v) for v in values.split(",")]
        except ValueError:
            numbers, k = [], 0
        if len(numbers) != 8 or not 1 <= k <= watches:
            raise GhgError(f"{text!r}: give {SLOT_FORM}, K from 1 to {watches}")
        corners = [numbers[i : i + 2] for i in range(0, 8, 2)]
        if not convex_clockwise(corners):
            raise GhgError(
                f"--slot {text}: the corners must form a convex quadrilateral, clockwise from the"
                " top left"
            )
        slots[k] = corners
    return slots


def _note(centre_x: float, width: int, size: float, sizes: list[float]) -> str:
    share = centre_x / width
    for limit, name in ((0.3, "left"), (0.45, "left of centre"), (0.55, "centre")):
        if share < limit:
            break
    else:
        name = "right of centre" if share <= 0.7 else "right"
    if len(sizes) > 1 and size == max(sizes):
        name += ", the largest"
    elif len(sizes) > 1 and size == min(sizes):
        name += ", the smallest"
    return name


def _area(corners) -> float:
    xs, ys = zip(*corners)
    return 0.5 * abs(sum(xs[i] * ys[i - 1] - xs[i - 1] * ys[i] for i in range(4)))


def _report(k: int, slot, hand: bool, shape=None, twin_id: str = "") -> str:
    if hand:
        return f"slot {k}: corners given by hand"
    disc, roll, tick = slot.disc, slot.roll, slot.tick
    if roll.seed is not None:
        where = f" from its twin's 12 o'clock, {roll.seed:+.1f}°"
    elif slot.edge is not None:
        where = f" inside the window, not {slot.edge.rho:+.1f} at its edge"
    elif roll.edge:
        where = " at the window's edge"
    else:
        where = ""
    text = (
        f"slot {k}: dark disc {disc.points} points, median {disc.residual:.2f} px;"
        f" roll {roll.rho:+.1f}{where} (correlation {roll.ncc:.3f}; high-pass {roll.high:.3f},"
        f" upside down {roll.high_flipped:.3f}); tick ring on {tick.rays} of 720 rays"
    )
    if tick.affine is not None:
        text = (
            f"{text}, {tick.kept} kept, median {tick.residual:.2f} px;"
            f" the anchors agree to {slot.cross_check:.2f} px"
        )
    turn = slot.turn
    text = (
        f"{text}; turned {turn.degrees:+.2f}° by the bezel's marks (correlation {turn.ncc:.3f},"
        f" best by {turn.gap:.3f})"
    )
    if shape is not None:
        text = (
            f"{text}; corners up to {shape.distance:.1f} px from {twin_id}'s slot {shape.twin + 1}"
        )
    return text


def _twin_warning(k: int, address: int, shape, twin_id: str, limit: float) -> str:
    """Slot ``k`` (by its place from the left) whose corners stray from its twin's, with its twin's
    corners as a ``--slot`` value, numbered ``address``: as ``_arrange`` applies ``--slot``, by the
    watches' order before any corners given by hand reorder them."""
    value = ",".join(f"{round(float(v), 2):g}" for v in shape.suggestion.ravel())
    if shape.shift is None:
        how = f"as they are (no other slot lies within {limit:g} px of its twin's)"
    else:
        dx, dy = shape.shift
        how = f"shifted by the other slots' mean offset ({dx:+.2f}, {dy:+.2f} px)"
    text = (
        f"slot {k}: its corners are up to {shape.distance:.1f} px from {twin_id}'s slot"
        f" {shape.twin + 1} (over {limit:g}): check its preview, or take its twin's corners,"
        f" {how}, with --slot {address}={value}"
    )
    if address != k:
        text += (
            f" (--slot {address}, not {k}: --slot numbers the watches as found, before the corners"
            " given by hand reordered them)"
        )
    return text


def _twin_shapes(reg, twin, source, corners: list, by_hand: list, scale: float) -> list:
    """Each slot's corners against its twin's, both in the stored image, or Nones when the image
    was not lined up with its source, or (saying so) its slots do not pair up with the source's."""
    if twin is None:
        return [None] * len(corners)
    twins = [twin.in_frame(slot.corners) * scale for slot in source.slots]
    try:
        return reg.compare_twins(corners, twins, {k for k, hand in enumerate(by_hand) if hand})
    except reg.NotPaired as error:
        note(f"corners not compared with {source.id}'s: {error}")
        return [None] * len(corners)


MAX_ROLL = 170.0  # so that the searched window, 10 more, stays within a half turn


def _made_from(layout_id: str, root: Path, device):
    """The source layout, looked up in ``root`` and then among the installed ones."""
    for place in (root, layouts_root()):
        if (place / layout_id / "layout.json").exists():
            source = get_layout(layout_id, place)
            if source.device != device.id:
                raise GhgError(
                    f"--made-from {layout_id} shows {source.device}, not {device.id} (--device)"
                )
            return source
    raise GhgError(f"--made-from: no layout {layout_id!r} in {root} or among the installed ones")


def _twin(reg, image, source, device):
    """The image lined up with the layout it was edited from, or None (with a warning) when its
    screens do not line up with that layout's."""
    try:
        twin = reg.match_twin(
            image, open_layout_image(source), [slot.corners for slot in source.slots], device
        )
    except GhgError as error:
        warn(f"--made-from {source.id}: {error}; framed and registered on its own")
        return None
    print(
        f"lined up with {source.id}, its screens within {twin.shift:.1f} px: framed as it,"
        " each roll taken from its slot"
    )
    return twin


def _centre_x(corners) -> float:
    """The x of the display's centre under the slot's mapping, as ``ghg check`` orders slots."""
    square = [(0, 0), (1, 0), (1, 1), (0, 1)]
    return float(apply(homography(square, corners), [(0.5, 0.5)])[0, 0])


def _arrange(slots: list, hand: dict, watches: int) -> list:
    """(corners, registered slot or None for a slot given by hand) in left-to-right order. With
    every screen found, ``--slot K`` replaces slot K's corners; with some missing, the hand slots
    fill them, and each must land at its own number among all the slots."""
    if len(slots) == watches:
        rows = [(hand.get(k, slot.corners), slot) for k, slot in enumerate(slots, 1)]
        ordered = sorted(rows, key=lambda row: _centre_x(row[0]))
        if [id(row[1]) for row in ordered] != [id(row[1]) for row in rows]:
            warn(
                "the corners given by hand change the slots' order; they are renumbered left to right"
            )
        return ordered
    rows = sorted(
        [(slot.corners, slot) for slot in slots] + [(c, None) for c in hand.values()],
        key=lambda row: _centre_x(row[0]),
    )
    for k, corners in hand.items():
        place = next(i for i, row in enumerate(rows, 1) if row[0] is corners)
        if place != k:
            raise GhgError(
                f"--slot {k}: its corners put it at place {place} from the left among the"
                f" {watches} slots; number a missing screen by its place"
            )
    return rows


def _kept(target: Path, count: int) -> tuple[list[str] | None, str | None]:
    """A replaced layout's notes and source date, kept when it has the same number of slots."""
    try:
        old = load_layout(target)
    except GhgError:
        return None, None
    if len(old.slots) != count:
        return None, None
    return [slot.note for slot in old.slots], old.source.get("date")


def cmd_register(args: argparse.Namespace) -> int:
    if not ID_PATTERN.match(args.id):
        raise GhgError(f"the id {args.id!r} must be lower-case letters, digits and hyphens")
    from . import register as reg

    device = get_device(args.device)
    if args.watches < 1:
        raise GhgError("--watches must be at least 1")
    if args.roll is not None and not (math.isfinite(args.roll) and 0 <= args.roll <= MAX_ROLL):
        raise GhgError(f"--roll must be from 0 to {MAX_ROLL:g} degrees")
    root = Path(args.layouts or "layouts")
    target = root / args.id
    for place in (root, target):
        if place.exists() and not place.is_dir():
            raise GhgError(f"{place} is not a directory")
    if (target / "layout.json").exists() and not args.force:
        raise GhgError(f"{target} exists; pass --force to replace it")
    roll_limit = DEFAULT_ROLL if args.roll is None else args.roll
    source = _made_from(args.made_from, root, device) if args.made_from else None
    if source is not None and args.roll is None:
        roll_limit = source.roll_limit
    hand = _hand_slots(args.slot or [], args.watches)
    try:
        prompt = Path(args.prompt_file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise GhgError(f"cannot read the prompt {args.prompt_file} ({error})") from None
    if not prompt.strip():
        raise GhgError(f"the prompt {args.prompt_file} is empty")
    with open_lfs_checked(Path(args.image)) as image:
        twin = _twin(reg, image, source, device) if source is not None else None
        full, background, content = reg.normalise(image, twin.frame if twin else None)
    layout_image, scale = reg.stored(full)
    width, height = layout_image.size
    # Registration runs at full size; --slot corners are read off the stored image, and are
    # stored exactly as given.
    full_hand = {k: [[x / scale, y / scale] for x, y in c] for k, c in hand.items()}
    given = {id(full_hand[k]): hand[k] for k in hand}
    hand = full_hand
    slots = reg.register_image(
        full,
        device,
        args.watches,
        roll_limit,
        background,
        content,
        len(hand),
        twin.seeds() if twin else None,
    )
    rows = _arrange(slots, hand, args.watches)
    by_hand = [slot is None or c is not slot.corners for c, slot in rows]
    corners = [
        given.get(id(c)) or [[round(x * scale, 2), round(y * scale, 2)] for x, y in c]
        for c, _ in rows
    ]
    sizes = [math.sqrt(_area(c)) for c in corners]
    notes = [_note(_centre_x(c), width, size, sizes) for c, size in zip(corners, sizes)]
    date = datetime.date.today().isoformat()
    if args.force:
        old_notes, old_date = _kept(target, len(rows))
        if old_notes is not None:
            notes, date = old_notes, old_date or date
            print(f"kept the replaced layout's slot notes and date ({date})")
    data = {
        "id": args.id,
        "description": args.description,
        "device": device.id,
        "size": [width, height],
        "background": "#{:02x}{:02x}{:02x}".format(*background),
        "source": {"model": args.model, "date": date},
        "made_from": args.made_from,
        "roll_limit": int(roll_limit) if float(roll_limit).is_integer() else roll_limit,
        "slots": [{"corners": c, "note": note} for c, note in zip(corners, notes)],
    }
    try:
        target.mkdir(parents=True, exist_ok=True)
        layout_image.save(target / "layout.png")
        (target / "prompt.txt").write_text(prompt, encoding="utf-8")
        write_layout(target, data)
    except OSError as error:
        raise GhgError(f"cannot write {target} ({error})") from None
    layout = load_layout(target)
    write_preview(layout)
    shapes = _twin_shapes(reg, twin, source, corners, by_hand, scale)

    def address(slot, k: int) -> int:
        """The number --slot gives this watch: with every screen found, its place among them
        before the corners given by hand were sorted in (``_arrange``); otherwise its place."""
        if len(slots) == args.watches:
            return next(i for i, other in enumerate(slots, 1) if other is slot)
        return k

    twin_id = source.id if source is not None else ""
    for k, ((_, slot), hand_given, shape) in enumerate(zip(rows, by_hand, shapes), 1):
        print(_report(k, slot, hand_given, shape, twin_id))
    for k, ((_, slot), hand_given, shape) in enumerate(zip(rows, by_hand, shapes), 1):
        if not hand_given:
            for flag in slot.flags:
                warn(f"slot {k}: {flag}")
        if shape is not None and shape.flagged:
            warn(_twin_warning(k, address(slot, k), shape, twin_id, reg.TWIN_SHAPE))
    for problem in check_layout(layout):
        warn(problem)
    print(f"wrote {target}; look at {layout.preview_path} before committing it")
    return 0


def add_register(subparsers) -> None:
    parser = subparsers.add_parser("register", help="add a layout from a model's image")
    parser.add_argument("image", help="the image the model returned")
    parser.add_argument("--id", required=True, help="the layout's id, such as 4b-white")
    parser.add_argument("--watches", required=True, type=int, metavar="N", help="watches drawn")
    parser.add_argument("--device", required=True, metavar="ID", help="the device drawn")
    parser.add_argument("--prompt-file", required=True, metavar="FILE", help="the prompt used")
    parser.add_argument("--description", required=True, help="one line, for ghg list")
    parser.add_argument("--model", required=True, help="the image model, for the metadata")
    parser.add_argument(
        "--roll",
        type=float,
        metavar="LIMIT",
        help=f"the prompt's roll limit (default {DEFAULT_ROLL:g})",
    )
    parser.add_argument("--made-from", metavar="LAYOUT", help="the layout this one was edited from")
    parser.add_argument(
        "--slot",
        action="append",
        metavar="K=x1,y1,...,x4,y4",
        help="slot K's corners by hand, in the written layout.png, clockwise from the top left",
    )
    parser.add_argument("--force", action="store_true", help="replace an existing layout")
    parser.add_argument(
        "--layouts", metavar="DIR", help="where to write the layout (default ./layouts)"
    )
    parser.set_defaults(func=cmd_register)


COMMANDS: list = [
    add_devices,
    add_list,
    add_show,
    add_generate,
    add_check,
    add_register,
    add_reference,
    add_prompt,
]


ABOUT = """\
garmin-hero-generator: store hero images for Garmin watch faces
├─ version:    {version}
├─ developer:  mailto:waclaw.kusnierczyk@gmail.com
├─ source:     https://github.com/wkusnierczyk/garmin-hero-generator
└─ licence:    MIT https://opensource.org/licenses/MIT"""


class AboutAction(argparse.Action):
    """``--about``: the stanza the family's tools print, then exit, as ``--version`` does."""

    def __init__(self, option_strings, dest, **kwargs):
        super().__init__(option_strings, dest, nargs=0, **kwargs)

    def __call__(self, parser, namespace, values, option_string=None):
        print(ABOUT.format(version=__version__))
        parser.exit()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ghg",
        description="Store hero images for Garmin watch faces, from blank-screen layouts.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--about", action=AboutAction, help="show the about stanza and exit")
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


def note(message: str) -> None:
    print(f"ghg: {message}", file=sys.stderr)
