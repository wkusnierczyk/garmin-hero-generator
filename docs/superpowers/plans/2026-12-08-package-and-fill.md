# The Package and the Fill Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An installable `garmin-hero-generator` / `ghg` package that lists the stored layouts and fills a face's frames into one, with `4b-white` as the first stored layout.

**Architecture:** A `src/` Python package. Data (devices, layouts) is package data under `src/garmin_hero_generator/data/`, PNGs in Git LFS. Small modules by responsibility: devices, layouts, geometry, the test card, the fill, the check; `cli.py` wires them into subcommands. The fill is Pillow and numpy only.

**Tech Stack:** Python 3.10+, Pillow ≥ 10.1, numpy, setuptools, pytest, ruff, GitHub Actions, Git LFS.

**Spec:** `docs/design.md` (step 2 of its *Order of work*). Issue `#7`.

## Global Constraints

- Python `>=3.10`; dependencies Pillow and numpy only; extra `register` = `opencv-python-headless` (declared, unused in this plan).
- Two console scripts, `garmin-hero-generator` and `ghg`, both `garmin_hero_generator.cli:main`.
- Everything the installed tool reads lives under `src/garmin_hero_generator/data/`; every `*.png` there is in Git LFS.
- Coordinates are continuous: (0, 0) is the top-left corner of the top-left pixel; a pixel's centre is at a half.
- `corners` are the display's bounding square's four corners in the layout, clockwise from the top left.
- `--size` defaults to `1440x720` and must be 2:1. `-o` defaults to `hero.png`; an existing file is overwritten only with `--force`.
- The number of faces must equal the number of slots; the error names both numbers.
- A face is a screen capture (the device's display size) or a full watch render (the device's render size), told apart by size; anything else is an error. Transparency inside the display is flattened over black.
- Errors: `ghg: error: <message>` on standard error, exit status 1, no traceback. Warnings: `ghg: warning: <message>`.
- Tests and `ghg check` compare pixels within a tolerance, never bytes.
- macOS and Linux; CI on Linux. No Windows handling.
- `README.md` changes in the same commit as any user-visible change.
- Every commit message: a `[KIND]` subject with no issue number, a body saying what and why with identifiers backticked, then `Co-Authored-By:`; no session links. One branch, `7-feature-package-and-fill`, one PR to `main`, `Closes #7`.

## Review Focus

- A face PNG in palette, greyscale or 16-bit mode must fill like an RGB one (Task 4 test `test_face_modes`).
- A layout image that is a Git LFS pointer (an install from GitHub's source archive) must give an error naming LFS, not a Pillow traceback (Task 3 test `test_lfs_pointer_image`).
- A malformed `--size` (`1440*720`, `abc`, `0x0`, `1440x721`) must give a one-line error (Task 4 test `test_bad_size`).
- One broken layout in a `--layouts` directory must not hide the others from `ghg list` (Task 3 test `test_list_skips_broken`).
- An output path in a directory that does not exist must give an error naming the directory (Task 4 test `test_output_dir_missing`).

---

### Task 1: The package skeleton and CI

**Files:**
- Create: `pyproject.toml`, `src/garmin_hero_generator/__init__.py`, `src/garmin_hero_generator/errors.py`, `src/garmin_hero_generator/cli.py`, `.gitattributes`, `.github/workflows/ci.yml`, `README.md`, `tests/test_cli.py`

**Interfaces:**
- Produces: `__version__ = "0.1.0"`; `class GhgError(Exception)` in `errors.py`; `main(argv: list[str] | None = None) -> int` in `cli.py`, with an `argparse` subparser registry that later tasks add to through `add_<command>(subparsers)` functions, each setting `func=<handler>(args) -> int`. `main` catches `GhgError` and prints `ghg: error: <message>` to stderr, returning 1.

- [ ] **Step 1: Write the failing tests** in `tests/test_cli.py`

```python
def test_version(capsys):
    assert (
        main(["--version"]) == 0
    )  # argparse's version action raises SystemExit(0): wrap with pytest.raises
    assert "0.1.0" in capsys.readouterr().out


def test_no_command_prints_help(capsys):
    assert main([]) == 1
    assert "usage:" in capsys.readouterr().err
```

- [ ] **Step 2: Run** `pytest tests/test_cli.py -v`. Expected: FAIL, module not found.
- [ ] **Step 3: Write `pyproject.toml`**: setuptools ≥ 69 backend; `name = "garmin-hero-generator"`, `version = "0.1.0"`, `requires-python = ">=3.10"`, `license = {text = "MIT"}`, dependencies `Pillow>=10.1`, `numpy>=1.24`; extras `register = ["opencv-python-headless>=4.8"]`, `test = ["pytest>=7", "build>=1", "ruff>=0.6"]`; both console scripts; `[tool.setuptools.package-data] garmin_hero_generator = ["data/**/*"]`; `[tool.ruff] line-length = 100`, `target-version = "py310"`; `[tool.pytest.ini_options] testpaths = ["tests"]`. (Ruff, not the graphics generator's pylint/black/isort: one tool, the plan's call.)
- [ ] **Step 4: Implement** `__init__.py`, `errors.py`, `cli.py` (`main` as in Interfaces; no subcommand → print help to stderr, return 1).
- [ ] **Step 5: `.gitattributes`**: `src/garmin_hero_generator/data/**/*.png filter=lfs diff=lfs merge=lfs -text`. Run `git lfs install --local`.
- [ ] **Step 6: `.github/workflows/ci.yml`**: on `push` and `pull_request`; `ubuntu-latest`; Python `3.10` and `3.13`; `actions/checkout` with `lfs: true`; `pip install -e ".[test]"`; `ruff check .`; `ruff format --check .`; `pytest`; `python -m build`; a fresh venv installs `dist/*.whl` and runs `ghg --version`. Later tasks append steps.
- [ ] **Step 7: `README.md`**: one paragraph on what the tool is, the install line (`uv tool install garmin-hero-generator` or `pipx install garmin-hero-generator`, noting it is not published yet: `pipx install git+https://github.com/wkusnierczyk/garmin-hero-generator`), a link to `docs/design.md`, MIT.
- [ ] **Step 8: Run** `pip install -e ".[test]" && pytest -v && ruff check . && ruff format --check . && python -m build`. Expected: all pass, `dist/` holds a wheel.
- [ ] **Step 9: Commit** `[FEATURE] Package skeleton, the ghg command and CI`.

### Task 2: The device

**Files:**
- Create: `src/garmin_hero_generator/devices.py`, `src/garmin_hero_generator/data/devices/epix2pro47mm/device.json`, `src/garmin_hero_generator/data/devices/epix2pro47mm/blank.png` (copy of `.dev/scratchpad/spike/blank.png`, 646x887 RGBA), `tests/test_devices.py`
- Modify: `cli.py` (add `devices`), `README.md`, `ci.yml` (installed wheel runs `ghg devices`)

**Interfaces:**
- Consumes: `GhgError`, the subparser registry.
- Produces:
  - `@dataclass(frozen=True) class Device`: `id: str`, `name: str`, `display_size: tuple[int, int]`, `shape: str`, `render_size: tuple[int, int]`, `display_centre: tuple[float, float]`, `display_radius: float`, `dark_disc_centre: tuple[float, float]`, `dark_disc_radius: float`, `bezel_ring: tuple[float, float]`, `blank_path: Path`.
  - `Device.source_square(face_size: tuple[int, int]) -> list[tuple[float, float]]`: the display's bounding square in a face's coordinates, clockwise from top left; a capture gives `(0,0),(w,0),(w,h),(0,h)`; a render gives the display centre ± radius; any other size raises `GhgError` naming the size and both accepted sizes.
  - `devices_root() -> Path`, `load_devices(root: Path | None = None) -> dict[str, Device]`, `get_device(device_id: str, root: Path | None = None) -> Device` (unknown id: `GhgError` listing the known ids).

`device.json` holds exactly the design's measured values:

```json
{"id": "epix2pro47mm", "name": "epix Pro (Gen 2) 47 mm", "display_size": [416, 416], "shape": "round",
 "render_size": [646, 887], "display_centre": [329.67, 445.85], "display_radius": 208.0,
 "dark_disc_centre": [329.04, 445.79], "dark_disc_radius": 245.7, "bezel_ring": [200, 305]}
```

- [ ] **Step 1: Write the failing tests**: `test_load_epix` (`get_device("epix2pro47mm").display_size == (416, 416)`, `blank_path` exists and opens as 646x887 RGBA); `test_source_square_capture` (`(416, 416)` → `[(0,0),(416,0),(416,416),(0,416)]`); `test_source_square_render` (`(646, 887)` → first corner `(121.67, 237.85)`, third `(537.67, 653.85)`, to 1e-6); `test_source_square_wrong_size` (`(500, 500)` raises `GhgError` whose message contains `500x500`, `416x416` and `646x887`); `test_unknown_device` (message contains `epix2pro47mm`); `test_cli_devices` (`main(["devices"])` prints `epix2pro47mm  416x416 round  epix Pro (Gen 2) 47 mm`).
- [ ] **Step 2: Run** `pytest tests/test_devices.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `devices.py` and the `devices` subcommand. `devices_root()` is `Path(__file__).parent / "data" / "devices"` (`importlib.resources.files` is fine too).
- [ ] **Step 4: Run** the tests. Expected: PASS.
- [ ] **Step 5: README** gains `ghg devices`. **Commit** `[FEATURE] The epix Pro device and ghg devices`.

### Task 3: Layouts, `ghg list`, `ghg show`, and `4b-white`

**Files:**
- Create: `src/garmin_hero_generator/layouts.py`, `src/garmin_hero_generator/data/layouts/4b-white/{layout.png,layout.json,prompt.txt}`, `tests/conftest.py`, `tests/test_layouts.py`
- Modify: `cli.py` (add `list`, `show`), `README.md`, `ci.yml` (installed wheel runs `ghg list`)

**Interfaces:**
- Consumes: `get_device`, `GhgError`.
- Produces:
  - `@dataclass(frozen=True) class Slot`: `corners: tuple[tuple[float, float], ...]` (4), `note: str`.
  - `@dataclass(frozen=True) class Layout`: `id`, `description`, `device: str`, `size: tuple[int, int]`, `background: str`, `source: dict`, `made_from: str | None`, `roll_limit: float`, `slots: tuple[Slot, ...]`, `path: Path`; properties `image_path`, `preview_path`, `prompt_path`.
  - `layouts_root() -> Path`; `load_layout(directory: Path) -> Layout` (raises `GhgError` naming the directory and the field: missing key, wrong type, a slot without 4 corner pairs, `id` differing from the directory name, an unknown device, a size that is not 2:1); `find_layouts(root: Path | None = None) -> tuple[list[Layout], list[tuple[Path, str]]]` (good layouts sorted by id; broken ones with their message); `get_layout(layout_id: str, root: Path | None = None) -> Layout` (unknown id: `GhgError` listing the known ids); `open_layout_image(layout: Layout) -> Image.Image` (RGB; a Git LFS pointer, a file under 1 KiB starting `version https://git-lfs`, raises `GhgError` saying the image is a Git LFS pointer and to install from the wheel or run `git lfs pull`).
  - `tests/conftest.py`: fixture `make_layout(tmp_path)` returning a function `(layout_id, corners_list, size=(800, 400), background="#ffffff") -> Path` that writes a solid-colour `layout.png` and a valid `layout.json` under `tmp_path / layout_id`.

The stored `4b-white`:
- `layout.png`: `.dev/scratchpad/spike/layout-4b-white.png` (2000x1000 RGB, the owner's layout).
- `prompt.txt`: `.dev/scratchpad/spike/prompt-4b-white.txt`.
- `layout.json`: `size` `[2000, 1000]`, `background` `"#ffffff"`, `source` `{"model": "Gemini", "date": "2026-12-08"}`, `made_from` `null`, `roll_limit` `15`, description `"four scattered, two near and two further back"`, slots left to right (corners from the spike's affine, converted to continuous coordinates):

| # | corners | note |
|:--|:--|:--|
| 1 | `[[244.99, 443.53], [517.42, 357.94], [599.19, 654.13], [326.75, 739.72]]` | `left, near` |
| 2 | `[[663.04, 186.19], [859.92, 201.41], [841.18, 417.53], [644.31, 402.31]]` | `left of centre, further back` |
| 3 | `[[1055.02, 407.4], [1345.52, 431.51], [1324.45, 742.08], [1033.94, 717.96]]` | `right of centre, near, the largest` |
| 4 | `[[1667.44, 272.04], [1860.3, 221.15], [1913.11, 432.17], [1720.25, 483.05]]` | `right, further back` |

- [ ] **Step 1: Write the failing tests**: `test_load_stored` (`get_layout("4b-white")` has 4 slots, size `(2000, 1000)`); `test_load_errors` (parametrised over a missing `slots`, a slot with 3 corners, `id` ≠ directory, unknown device, size `[2000, 900]`: each `GhgError` names the directory); `test_lfs_pointer_image` (a `layout.png` holding `b"version https://git-lfs.github.com/spec/v1\noid sha256:...\nsize 1\n"` → `GhgError` containing `Git LFS`); `test_list_output` (`main(["list"])` prints `4b-white   4  epix2pro47mm  four scattered, two near and two further back`; `--watches 3` prints nothing; `--device other` prints nothing); `test_list_skips_broken` (a `--layouts` directory with one good and one broken layout: the good one on stdout, `ghg: warning:` naming the broken one on stderr, exit 0); `test_show` (`main(["show", "4b-white"])` output contains `2000x1000`, `#ffffff`, `epix2pro47mm`, four numbered slot lines, the largest at `100%`); `test_unknown_layout` (`main(["show", "nope"])` returns 1, stderr names `4b-white`).
- [ ] **Step 2: Run** `pytest tests/test_layouts.py -v`. Expected: FAIL.
- [ ] **Step 3: Add the stored layout** files (`git lfs track` is already in `.gitattributes`; confirm with `git lfs ls-files` after `git add`).
- [ ] **Step 4: Implement** `layouts.py`, `list` (`--watches N`, `--device ID`, `--layouts DIR`; line format `f"{id:<10} {n:>2}  {device:<13} {description}"`) and `show` (`--layouts DIR`; relative size per slot is the slot's linear size, the square root of its quad's area over the largest quad's, as a whole percent).
- [ ] **Step 5: Run** the tests. Expected: PASS.
- [ ] **Step 6: README** gains `ghg list` and `ghg show`. **Commit** `[FEATURE] Layouts, ghg list and ghg show, with 4b-white`.

### Task 4: The test card, the fill, and `ghg generate`

**Files:**
- Create: `src/garmin_hero_generator/geometry.py`, `src/garmin_hero_generator/testcard.py`, `src/garmin_hero_generator/fill.py`, `tests/test_fill.py`, `tests/make_faces.py`
- Modify: `cli.py` (add `generate`), `README.md`, `ci.yml` (installed wheel: `python tests/make_faces.py faces 4` then `ghg generate --layout 4b-white --faces faces/*.png -o hero.png`, then assert `hero.png` is 1440x720)

**Interfaces:**
- Consumes: `Device`, `Layout`, `open_layout_image`, `get_layout`, `get_device`, `GhgError`.
- Produces:
  - `geometry.homography(src: Sequence[tuple[float, float]], dst: Sequence[tuple[float, float]]) -> np.ndarray` (3x3, maps src to dst, 4 point pairs); `geometry.apply(h: np.ndarray, points) -> np.ndarray`; `geometry.pillow_coeffs(h: np.ndarray) -> tuple[float, ...]` (the 8 coefficients `Image.transform(..., Image.Transform.PERSPECTIVE, ...)` takes, which map output to input, so built from the inverse, and in Pillow's pixel convention; the identity test below pins the half-pixel question).
  - `testcard.test_card(device: Device, number: int) -> Image.Image`: RGB at `display_size`, black; grey `(60, 60, 60)` grid every 32 px; green `(0, 255, 0)` ring at radius `display_radius - 3`, width 3; white arrow (line width 4, with a head) from the centre towards 12 o'clock, length `0.87 * display_radius`; the number in magenta `(255, 0, 255)` below the centre, `ImageFont.load_default(size=int(0.5 * display_radius))`.
  - `@dataclass class Face`: `image: Image.Image` (RGB), `square: list[tuple[float, float]]`.
  - `fill.load_face(path: Path, device: Device) -> Face`: opens any mode, converts to RGBA and composites over black, then RGB; `square = device.source_square(image.size)`; a missing or unreadable file is a `GhgError` naming the path.
  - `fill.compose(layout: Layout, faces: Sequence[Face], size: tuple[int, int] = (1440, 720)) -> Image.Image`: the design's *Fill*. For each slot in order: the face's mask is a disc of radius `side / 2 - 2` (`side` the square's side) about the square's centre, drawn at 4x and reduced with `BOX`, then `GaussianBlur(1)`; if the slot quad's longest side is under half the square's side, the face, its square and its mask are first scaled by `2 * longest / side` with `LANCZOS`; the face is warped with `BICUBIC` and the mask with `BILINEAR` by `homography(square, slot.corners)` onto the layout's full size, and composited over it with `Image.composite`. Finally the whole image is resized to `size` with `LANCZOS`. Wrong face count: `GhgError` with both numbers.
  - `fill.parse_size(text: str) -> tuple[int, int]`: `WxH`, both positive integers, exactly 2:1; anything else a `GhgError` quoting the text.

- [ ] **Step 1: Write the failing tests** in `tests/test_fill.py`:
  - `test_identity_slot`: a 416x416 black layout (`make_layout` with size `(832, 416)` and one slot at `[[0,0],[416,0],[416,416],[0,416]]`), a seeded-noise 416x416 face; `compose(..., size=(832, 416))`; inside radius 200 of `(208, 208)` the output equals the face, max absolute difference ≤ 2.
  - `test_known_slot`: slot corners `[[100,50],[300,50],[300,250],[100,250]]` on a white 800x400 layout, a face that is solid red inside the display; at full size, the pixel at `(200, 150)` is red within 2, the pixel at `(20, 20)` is white, the pixel at `(200, 52)` (inside the square, outside the disc) is white.
  - `test_repeatable`: two `compose` calls on the same inputs give `np.array_equal` outputs.
  - `test_render_face`: a 646x887 render whose display disc is solid blue and whose surroundings are transparent fills the same as a 416x416 solid-blue capture, mean absolute difference ≤ 1.
  - `test_face_modes`: the same face saved as `P`, `L`, `I;16` and `RGBA` loads and fills without error; the RGB results agree within a mean difference of 2 (`L` and `I;16` compared as grey).
  - `test_wrong_face_count`: 3 faces for `4b-white` → `GhgError` containing `3` and `4`.
  - `test_bad_size`: `parse_size` rejects `1440*720`, `abc`, `0x0`, `1440x721`, each `GhgError` quoting the text; accepts `900x450`.
  - `test_cli_generate` (CLI): writes `hero.png` 1440x720 into `tmp_path`; a second run without `--force` returns 1 and names the file; with `--force` returns 0.
  - `test_output_dir_missing`: `-o missing/hero.png` returns 1 and stderr names `missing`.
  - `test_face_missing`: a non-existent face path returns 1 and stderr names it.
  - `test_test_card`: `test_card(device, 3)` is 416x416 RGB; the pixel at the centre top, `(208, 208 - 0.87 * 208 + 4)`, is white; a pixel on the ring at `(208 + 205, 208)` is green.
- [ ] **Step 2: Run** `pytest tests/test_fill.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `geometry.py` (a direct linear solve of the 8 unknowns with numpy), `testcard.py`, `fill.py`, and `generate` (`--layout ID` required, `--faces PATH...` required, `-o PATH` default `hero.png`, `--size WxH` default `1440x720`, `--force`, `--layouts DIR`).
- [ ] **Step 4: Run** `pytest -v`. Expected: PASS. If `test_identity_slot` fails with a half-pixel shift (a mean difference that a 0.5 px translation explains), adjust `pillow_coeffs` by the half pixel, not the test.
- [ ] **Step 5: Write `tests/make_faces.py`**: `python tests/make_faces.py <dir> <n>` writes `n` 416x416 test-card faces (`test_card(device, i)`), so CI needs no face fixtures.
- [ ] **Step 6: Fill `4b-white` with the spike's Heartrate Time frames** (`.dev/scratchpad/spike/frame-0{1,2,4,5}-*.png`) and compare by eye with `.dev/scratchpad/spike/filled5-frames-1440.png`: the screens must sit where they do there. Not a test, a check against the owner-accepted result.
- [ ] **Step 7: README** gains `ghg generate` with the example from the design. **Commit** `[FEATURE] The test card, the fill and ghg generate`.

### Task 5: `ghg check` and the stored preview

**Files:**
- Create: `src/garmin_hero_generator/check.py`, `src/garmin_hero_generator/data/layouts/4b-white/preview.png`, `tests/test_check.py`
- Modify: `cli.py` (add `check`), `README.md`, `ci.yml` (run `ghg check` after `pytest`, in the source checkout)

**Interfaces:**
- Consumes: `compose`, `test_card`, `Face`, `Layout`, `find_layouts`, `get_layout`, `open_layout_image`, `geometry`.
- Produces: `check.check_layout(layout: Layout) -> list[str]` (problems, empty if none); `check.render_preview(layout: Layout) -> Image.Image` (the layout filled with `test_card(device, k)` for slot k, 1440x720); `check.write_preview(layout: Layout) -> None`.

`check_layout` reports, one string each: the image's size differs from `size`; the image is a Git LFS pointer; a slot's display disc (64 points round the square's inscribed circle, through the slot's homography) leaves the image; slots not left to right by the centre of their square; two slots' discs overlapping (rasterise each disc polygon at the layout's size; overlap is more than 0.01% of the smaller disc's pixels); `preview.png` missing, or differing from `render_preview` by a mean absolute difference over 1.0 or a 99.9th-percentile difference over 16.

`ghg check [ID...] [--layouts DIR] [--write-previews]`: no ids checks every layout (broken ones from `find_layouts` count as problems); prints `<id>: ok` or `<id>: <problem>` per line; exit 1 if any problem. `--write-previews` writes each checked layout's preview before checking it (the plan's call: `register` will write previews in step 3; until then this is how one is made).

- [ ] **Step 1: Write the failing tests** in `tests/test_check.py`: `test_stored_layouts_pass` (`check_layout(get_layout("4b-white")) == []`); `test_overlap` (two slots whose squares coincide → a problem containing `overlap`); `test_outside` (a slot partly off the image → a problem containing `outside`); `test_order` (slots stored right to left → a problem containing `order`); `test_stale_preview` (a preview of a different layout → a problem containing `preview`); `test_lfs_preview` (a pointer `preview.png` → a problem containing `Git LFS`); `test_cli_check` (`main(["check"])` returns 0 and prints `4b-white: ok`; `--write-previews` on a `make_layout` directory creates `preview.png` and then passes).
- [ ] **Step 2: Run** `pytest tests/test_check.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `check.py` and the `check` subcommand.
- [ ] **Step 4: Write the stored preview**: `ghg check --write-previews 4b-white --layouts src/garmin_hero_generator/data/layouts`; look at it (test cards in four screens, arrows at 12 o'clock as in `.dev/scratchpad/spike/filled5-card-1440.png`); `git add` it (LFS).
- [ ] **Step 5: Run** `pytest -v && ghg check`. Expected: PASS, `4b-white: ok`.
- [ ] **Step 6: Run the CI steps locally**: `ruff check . && ruff format --check . && python -m build`, then a fresh venv from the wheel: `ghg --version`, `ghg devices`, `ghg list`, the `generate` smoke. Expected: all pass, `hero.png` 1440x720.
- [ ] **Step 7: README** gains `ghg check`. **Commit** `[FEATURE] ghg check and the 4b-white preview`.
