# Garmin Hero Generator: design

Status: draft for the owner's review, 2026-12-08. Origin: `wkusnierczyk/garmin-watch-faces#55`.

Lines marked **(call)** are choices made while writing this document, not decisions of the owner.
They are collected under [Calls to confirm](#calls-to-confirm).

## Why

A watch face's store listing opens with a hero image: several watches showing the face, 1440x720.
Until now each face composed its hero in an image model from its captured frames. The model redraws
the screens while composing, and it slips: a band limit, dots, a gauge curve drawn as two smooth
arcs. A re-roll or an edit moves the slips elsewhere.

The fix is to split the job. The image model draws only what it is good at: the hardware, the
arrangement, the light. It draws the watches with **blank screens**, once, and the result is kept as
a *layout*. A face is then put into a layout locally, by a perspective warp of its own captured
frames. The screens in the hero are the face's own pixels, and no screen is ever redrawn.

This was done by hand for Heartrate Time's Lite hero on 2026-12-08 and the face's text landed
exactly where the model had drawn it.

## Goals

- A hero for any face, from a stored layout and the face's frames, in one command, the same output
  every run.
- A collection of ready layouts in this repository, varied in the number of watches and their
  arrangement, that can be browsed as pictures before choosing.
- Prompts for an external image model that produce new blank-screen layouts, and a command that
  turns a plain description of a layout into such a prompt.
- A proper package: built, released, installed with one command, used in the terminal as
  `garmin-hero-generator` or `ghg`.

## Non-goals

- Calling an image model. The tool writes prompts; a person runs them in the model of their choice
  and brings the image back.
- Capturing the faces. Frames come from each face's own `make graphics` (`garmin-graphics-generator`).
- Gallery screenshots, covers, launcher icons: `garmin-graphics-generator` keeps those, and its
  `hero` command (the flat draft) stays as it is.
- Windows.

## Anti-goals

- A screen pixel in the output that does not come from an input frame.
- A fill that can come out differently from one run to the next.
- A layout in the collection that nobody has looked at filled.

## Words

| Word | Meaning |
|:--|:--|
| **layout** | an image of N watches with blank screens on a plain background, with its metadata |
| **slot** | one watch's screen in a layout: where a face goes |
| **face** | an image to put into a slot: a capture of a watch face's screen |
| **registration** | finding, once per layout, where each slot's screen lies, in perspective |
| **fill** | warping the faces into a layout's slots; the result is a hero |
| **device** | the watch model a layout shows and the faces were captured on |

## The command line

Two names for one program: `garmin-hero-generator` and `ghg`.

```
ghg list [--preview] [--watches N] [--device ID]
ghg show <layout>
ghg generate --layout <id> --faces <image>... [-o hero.png] [--size 1440x720]
ghg prompt [<description>] [--watches N] [--device ID] [--size WxH] [--background ...]
ghg register <image> --id <id> --device <id> [--prompt-file <file>]
ghg check [<layout>...]
ghg devices
```

Every command takes `--layouts <dir>` to work on a directory of layouts other than the ones
installed with the tool, such as this repository's `layouts/` while adding one.

### `ghg list`

Prints the layouts, one per line: id, number of watches, device, a one-line description.

```
$ ghg list
three-fan       3  epix2pro47mm  three watches fanned, the middle one largest
four-scatter    4  epix2pro47mm  four scattered, two tucked behind
five-arc        5  epix2pro47mm  five in a loose arc, sizes falling to the right
```

`--preview` writes a gallery page of the layouts (each shown blank and filled with a test card,
with its id and slots numbered) and opens it in the browser. **(call)** The page is built locally
from the layouts the tool has, so it works offline and shows a `--layouts` directory too; the same
page is published on this repository's GitHub Pages site for browsing without the tool.

### `ghg show <layout>`

Prints one layout's metadata: its size, device, and the slots in order with each one's relative
size and a note on its position, so the caller can decide which face goes where.

### `ghg generate`

```
ghg generate --layout four-scatter \
    --faces timeline.png distribution.png zones.png always-on.png \
    -o store/lite/graphics/HeartrateTimeHero.png
```

- `--faces` are assigned to slots in the layout's slot order, which is left to right by the
  centre of each screen. The number of faces must equal the number of slots; anything else is an
  error that names both numbers. **(call)**
- A face is either a **screen capture** (the device's display, such as 416x416) or a **full watch
  render** as `make preview` writes it (646x887 for the epix Pro). The tool tells them apart by
  their size against the device's metadata, and crops the screen out of a render at the position
  the device records. An image of any other size is an error. **(call)**
- `--size` defaults to 1440x720, the only size the store accepts. `--size 900x450` gives the
  README banner from the same composition. The size must be 2:1.
- `-o` defaults to `hero.png` in the current directory. An existing file is overwritten only with
  `--force`. **(call)**

### `ghg prompt`

Turns a plain description of a layout into a full prompt for an image model.

```
$ ghg prompt --watches 4 "two large in front, two smaller tucked behind on the right, all tilted away"
```

The description comes from the argument, from standard input when it is piped, or from a question
asked in the terminal when neither is there. The prompt goes to standard output; what to attach to
it (the device's blank reference render) is said on standard error.

**(call)** The prompt is built from a template, with no language model involved: the description
goes into the template's layout section, and the options fill in the count, the canvas size, the
background and the limits. The template carries the parts that must never vary: blank screens,
the hardware kept as the reference shows it, the count, no covered screen, the self-check block.
It descends from the family's hero prompt (`playbook/reference/hero-prompt.md`), with everything
about screen content replaced by one rule: every screen is pure black, switched off, with no
reflection on the glass and nothing drawn on it.

`ghg prompt --preset <name>` prints one of the stored prompts in `prompts/` unchanged, and
`ghg prompt --presets` lists them.

### `ghg register`

Adds a layout from an image the model returned. It:

1. checks the image (2:1 or trimmable to it, at least 2880x1440, a plain background);
2. finds the watches and, for each, the perspective mapping from the device's display to the
   screen in the image (see [Registration](#registration));
3. writes `layouts/<id>/` with the image, the metadata and a preview filled with a test card;
4. prints what it found and asks the person to look at the preview.

A slot the tool cannot register, or registers badly, can be given by hand:
`--slot 2=x1,y1,x2,y2,x3,y3,x4,y4`, the four corners read off the image.

### `ghg check`

Validates layouts: the metadata against its schema, every slot inside the image, no two slots
overlapping, the preview up to date with the image and the metadata. CI runs it on `layouts/`.

### `ghg devices`

Lists the devices the tool knows, with their display size.

## A layout on disk

```
layouts/
  four-scatter/
    layout.png       the model's image, trimmed to 2:1, at its full size   (Git LFS)
    layout.json      the metadata
    preview.png      the layout filled with the test card, 1440x720        (Git LFS)
    prompt.txt       the prompt that produced it
```

```json
{
  "id": "four-scatter",
  "description": "four scattered, two tucked behind",
  "device": "epix2pro47mm",
  "size": [2880, 1440],
  "background": "#ffffff",
  "source": {"model": "…", "date": "2026-12-09"},
  "slots": [
    {
      "corners": [[412.3, 301.8], [806.1, 344.0], [771.5, 742.9], [380.2, 690.4]],
      "note": "front left, the largest"
    }
  ]
}
```

`corners` are where the four corners of the display's bounding square land in the layout, clockwise
from the top left, in the layout's pixels. Four points define the perspective mapping completely,
they can be read and corrected by hand, and they are all the fill needs.

## Registration

Done once per layout, by `ghg register`; never at fill time. Every face of the family is captured
on the same device render, so the mapping from a display to a slot belongs to the layout, not to
the face.

The method is the one that worked by hand: SIFT features of the device's reference render (bezel,
screws, case, buttons) are matched to each watch in the layout, and a RANSAC homography maps the
render onto it. The display's bounding square, known from the device's metadata, is carried through
that homography to give the slot's corners.

**Not proven yet.** The hand fix matched a frame against a hero that already had the face drawn on
its screens, and the face's own features were among the matches. A blank layout offers the hardware
only. The first piece of work is a spike that tests this on one real blank layout (see
[Order of work](#order-of-work)). If the hardware alone does not register well enough, the
fallbacks, in order: refine the homography with the outline of the black screen, which is a sharp
ellipse on every watch; then corners given by hand with `--slot`, which the format already allows.

Each watch is matched separately. The tool first finds the watches as the connected regions that
differ from the background, then the black screen inside each, and matches within that region, so
that features of one watch are never matched to another.

The preview is the check that matters: a test card (a grid, a ring at the display's edge, the slot's
number, an arrow to 12 o'clock) filled into every slot. A slot that is off shows as a ring that does
not follow the bezel. A person looks at it before the layout is committed.

## Fill

For each slot, in order:

1. Bring the face to the display's size and mask it to the display's shape (a disc for a round
   display), inset by 2 px so that the render's edge line never comes through, with a soft edge.
2. Warp it by the perspective mapping the slot's corners define.
3. Composite it over the layout through the warped mask.

Then scale the whole image to the requested size.

The fill works at the layout's full size and scales down at the end, since scaling down sharpens
and hides the seam. Where a slot is much smaller than the face, the face is scaled down first so
that the warp does not alias. No randomness, no feature matching, no model: the same inputs give
the same bytes.

**(call)** The fill uses Pillow and numpy only. OpenCV is needed by `register` alone and is an
optional extra (`pip install 'garmin-hero-generator[register]'`), so that a face's `make hero`
installs something small.

## Devices

```
src/garmin_hero_generator/data/devices/
  epix2pro47mm/
    device.json      name, display size and shape, the screen's centre and radius in the render
    blank.png        the reference render with a black screen
```

One device to start with: the epix Pro (Gen 2) 47 mm, 416x416, round, which every face of the family
is captured on. A second device is a directory here and layouts drawn for it.

The blank reference render is what a person attaches to the prompt, and what `register` matches
against. Whether it may be shipped in a public repository is a question for the owner, under
[Open questions](#open-questions).

## Prompts

```
prompts/
  template.txt         the template `ghg prompt` fills
  three-fan.txt        presets: complete prompts, each of which produced a stored layout
  four-scatter.txt
  …
```

What a layout prompt fixes, whatever the description says:

- the number of watches, counted again before the image is returned;
- every screen pure black and whole: never covered by another watch, never cut by the canvas;
- the hardware as in the reference: case, bezel, buttons, strap;
- real three-dimensional watches seen from different angles, within stated limits of roll, pitch
  and yaw; none turned so far that its screen becomes a sliver (**(call)** pitch and yaw at most
  35 degrees, the limit the family's heroes have used);
- the largest watch at most a stated multiple of the smallest;
- every watch inside a stated margin; the canvas filled evenly;
- a flat background (white by default), one light, a soft contact shadow under each watch;
- twice as wide as tall, as large as the model offers.

## Package

- **Language:** Python, 3.10 or later. A `src/` layout, with
  `pyproject.toml` and two console scripts, `garmin-hero-generator` and `ghg`.
- **Dependencies:** Pillow, numpy. Extra `register`: `opencv-python-headless`.
- **Layouts ship inside the package (call).** The wheel carries `layouts/` and `prompts/`, so an
  installed tool works offline and its layouts match its version. Ten layouts at full size are a few
  tens of megabytes, which a wheel can carry. If the collection outgrows that, the tool can fetch
  layouts by release tag into a cache instead; the `--layouts` option is already the seam for it.
- **Git LFS** for `*.png` under `layouts/` and the device renders. CI checks them out with LFS
  before building, or the wheel would carry pointers; `ghg check` fails on a pointer file.
- **Install:** `uv tool install garmin-hero-generator` or `pipx install garmin-hero-generator`.
  **(call)** Releases are GitHub releases with the wheel and the source archive attached, and the
  package is also published on PyPI under the same name, so that the install line needs no URL.
- **Release:** a tag `v<version>` on `main` builds, runs the tests and `ghg check`, and publishes.
- **CI:** on Linux, for every push: lint, tests, `ghg check`, a build of the wheel, and an install
  of that wheel followed by `ghg list` and a `ghg generate` on a stored layout.
- **Platforms:** macOS and Linux.

### Tests

- The fill, against synthetic layouts: a layout whose slots are known exactly, filled with a test
  card, compared with the expected image; a slot given as an identity mapping returns the face
  unchanged inside the mask.
- Determinism: two fills of the same inputs are byte-identical.
- The command line: every error named above (wrong number of faces, a face of the wrong size, a
  size that is not 2:1, an unknown layout, an existing output without `--force`).
- Every stored layout: `ghg check`, and a fill with the test card that matches its `preview.png`.
- `register`, on a synthetic layout made by warping the reference render to known corners: the
  corners found are within a pixel or two of the corners used.

## Approaches considered

1. **A new command in `garmin-graphics-generator`, layouts in `garmin-watch-faces`.** The issue's
   first proposal. It keeps one tool for all store imagery, but ties the layouts and prompts to a
   repository that is about the faces, and adds a second, unrelated job to a tool that drives the
   simulator in a container.
2. **A tool of its own, with its layouts and prompts beside it (chosen by the owner, 2026-12-08).**
   One repository holds everything about heroes; it is released and installed on its own; a face
   needs nothing but the command.
3. **Register at every fill**, as the hand fix did. Dropped: it needs OpenCV wherever a hero is
   made, it can fail or drift from run to run, and it repeats work whose answer never changes for
   a given layout.
4. **Screens marked for registration** (a coloured target on each screen instead of black). More
   certain to register, but the model redraws targets as loosely as it redraws faces, and a blank
   screen is what the owner asked for. Kept in reserve should the spike fail.

## Order of work

1. **Spike: one blank layout, registered on the hardware alone.** The owner generates one layout
   with a first prompt; registration is tried on it and Heartrate Time's frames are filled in. This
   settles the one unproven part before anything is built on it. Throwaway code.
2. **The package and the fill:** the skeleton, CI, `list`, `show`, `generate`, `devices`, `check`,
   with the spike's layout as the first stored one.
3. **`register`** and the preview gallery (`list --preview`, the Pages site).
4. **`prompt`**, the template and the presets; the owner generates the first collection of layouts,
   each registered, looked at and committed.
5. **Release 0.1.0.** Then, outside this repository: each face's `make hero` calls `ghg generate`,
   the playbook's hero recipe becomes "pick a layout, fill it", and
   `wkusnierczyk/garmin-watch-faces#55` closes.

Steps only the owner can do: running the prompts in an image model, judging the layouts and the
filled heroes by eye, and setting up publishing to PyPI if that call stands.

## Calls to confirm

| Call | Alternative |
|:--|:--|
| The number of faces must equal the number of slots | fewer faces leave watches blank, or repeat faces |
| A face is a screen capture or a full watch render, told apart by size | screen captures only |
| The output is not overwritten without `--force` | overwrite silently, as `make` targets usually expect |
| `ghg prompt` fills a template, with no language model | ask a model to write the prompt from the description |
| `list --preview` builds a local page; the same page on GitHub Pages | the Pages site only |
| The fill needs Pillow and numpy only; OpenCV is an extra for `register` | one install with everything |
| Layouts ship inside the package | fetched on demand from the repository |
| Published on PyPI as well as GitHub releases | GitHub releases only, installed by URL |
| Pitch and yaw limited to 35 degrees in the template | another limit |

## Open questions

1. **The device's reference render.** It is derived from Garmin's device image in the Connect IQ
   SDK. May it be committed to this public repository and shipped in the package? If not, the tool
   takes it from the caller's own SDK (`--reference`, or found through the SDK's device directory),
   and nothing of Garmin's is stored here.
2. **Licence** of this repository (`garmin-graphics-generator` is MIT), and whether the layouts,
   being a model's output, carry the same one.
3. **How many layouts** make the first collection, and with how many watches (3, 4 and 5 were named
   in the issue).
