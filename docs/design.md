# Garmin Hero Generator: design

Status: agreed with the owner, 2026-12-08. Origin: `wkusnierczyk/garmin-watch-faces#55`.

Lines marked **(call)** were choices made while writing this document; the owner confirmed all of
them on 2026-12-08 ([Calls](#calls)). The owner's answers to the open questions are under
[Decisions](#decisions).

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

- A hero for any face, from a stored layout and the face's frames, in one command, the same picture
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

- Screen content in the output that does not come from an input frame. Inside each screen every
  pixel is the frame's, resampled by the warp; only the 2 px soft edge mixes the frame with the
  layout.
- A fill that involves chance: no random placement, no feature matching, no model at fill time.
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
ghg prompt [<description>] --watches N [--device ID] [limits and canvas options]
ghg register <image> --id <id> --watches N --device <id> --prompt-file <file>
             [--roll D] [--made-from <layout>] [--layouts <dir>]
ghg check [<layout>...]
ghg devices
ghg reference [--device ID] [--background ...] [-o blank.png]
```

The reading commands (`list`, `show`, `generate`, `check`, `prompt --preset`) take
`--layouts <dir>` to work on a directory of layouts other than the ones installed with the tool,
such as this repository's while one is being added.

### `ghg list`

Prints the layouts, one per line: id, number of watches, device, a one-line description.

```
$ ghg list
3a-white   3  epix2pro47mm  three nearly face-on, the middle one largest
3a-black   3  epix2pro47mm  three nearly face-on, the middle one largest
4b-white   4  epix2pro47mm  four scattered, two near and two further back
...
```

`--preview` writes a gallery page of the layouts (each shown blank and filled with a test card,
with its id and slots numbered) and opens it in the browser. **(call)** The page is built locally
from the layouts the tool has, so it works offline and shows a `--layouts` directory too. The same
page is published on this repository's GitHub Pages site for browsing without the tool; that site
is deployed by a workflow that checks the images out of Git LFS and builds the page, since Pages
served straight from a branch would serve LFS pointer files in place of the images.

### `ghg show <layout>`

Prints one layout's metadata: its size, device, and the slots in order with each one's relative
size and a note on its position, so the caller can decide which face goes where.

### `ghg generate`

```
ghg generate --layout 4b-white \
    --faces timeline.png distribution.png zones.png always-on.png \
    -o store/lite/graphics/HeartrateTimeHero.png
```

- `--faces` are assigned to slots in the layout's slot order, which is left to right by the
  centre of each screen. The number of faces must equal the number of slots; anything else is an
  error that names both numbers. **(call)**
- A face is either a **screen capture** (the device's display, such as 416x416) or a **full watch
  render** as `make preview` writes it (646x887 for the epix Pro). The tool tells them apart by
  their size against the device's metadata, and crops the screen out of a render at the position
  the device records. An image of any other size is an error. **(call)** Only the display's disc is
  used, so a render's transparent surroundings never reach the output; a face with transparency
  inside the display is flattened over black.
- `--size` defaults to 1440x720, the only size the store accepts. `--size 900x450` gives the
  README banner from the same composition. The size must be 2:1.
- `-o` defaults to `hero.png` in the current directory. An existing file is overwritten only with
  `--force`. **(call)**

### `ghg prompt`

Turns a plain description of a layout into a full prompt for an image model.

```
$ ghg prompt --watches 4 "two large in front, two smaller tucked behind on the right, all tilted away"
```

**Where the description comes from**, in this order: the argument, if there is one (standard input
is then not read); standard input, read to its end, when it is not a terminal, so a description may
run over several lines; otherwise a question asked in the terminal. The question and every other
message go to standard error, so that `ghg prompt > prompt.txt` holds the prompt and nothing else.
An empty description is an error.

**(call)** The prompt is built from a template, with no language model involved, so the tool cannot
read a number or an angle out of the description. What must be exact is therefore given as options:

| Option | Default | What it sets |
|:--|:--|:--|
| `--watches N` | required | the number of watches, stated in the prompt and in its self-check |
| `--roll`, `--pitch`, `--yaw` | 15, 30, 35 | the limits of each rotation, in degrees; 0 for watches square to the camera |
| `--size-ratio` | 2 | the largest watch against the smallest, linear |
| `--overlap` | 25 | the most of any watch another may hide, in percent |
| `--margin` | 3 | the clear band inside each edge, in percent of the height |
| `--background` | `white` | `white`, `black`, or a colour as `#rrggbb`; always flat |
| `--canvas` | `2:1` | `2:1`, or `16:9` or `3:2` for a model that has no 2:1: the prompt then keeps every watch inside the central 2:1 band |
| `--device ID` | the only device | whose reference render the prompt speaks of |

The rotation, ratio and overlap defaults are the values Climber Time's and Heartrate Time's adopted
heroes were made with.

**What the description governs:** the arrangement. It goes into the prompt's layout section as
written, and the template says nothing there of its own: a row, an arc and a scatter are all
legitimate, and the family prompt's "do not line them up" is not carried over.

**What the template fixes**, and a description cannot override: every screen pure black, switched
off, whole and uncovered; the count; the hardware as the reference shows it; every watch inside the
canvas; a flat background, one light, a soft contact shadow; the image as large as the model
offers; and the self-check block. Where a description contradicts one of these (a watch running
off the canvas, say), the prompt tells the model the fixed rule wins.

The template descends from the family's hero prompt (`playbook/reference/hero-prompt.md`), with
everything about screen content replaced by the blank-screen rule.

`ghg prompt --preset <layout>` prints the prompt a stored layout was made with, unchanged, and
`ghg prompt --presets` lists the layouts that have one. On standard error the command names what
to attach: the device's blank reference render on the prompt's background, with the
`ghg reference` command that writes it, for a layout generated afresh, or, for a layout
made by editing another (its metadata's `made_from`), that other layout's image.

### `ghg register`

Adds a layout from an image the model returned. It writes into `--layouts <dir>`, by default
`./layouts`, and never into the installed package; in this repository the directory is
`src/garmin_hero_generator/data/layouts`. It:

1. brings the image to 2:1, evenly on both sides, with the background colour for any padding. An
   image narrower than 2:1 (a 16:9 one, say) has its height trimmed where the margins allow, and
   otherwise its sides padded. An image wider than 2:1 has its width trimmed where the margins
   allow, and otherwise its top and bottom padded. The result must be at least 2000 px wide (the
   hand fix worked at that size) and have a plain background;
2. finds the watches and, for each, the perspective mapping from the device's display to the
   screen in the image (see [Registration](#registration));
3. writes `<dir>/<id>/` with the image, the metadata, the prompt and a preview filled with the
   test card;
4. prints what it found and asks the person to look at the preview.

A slot the tool cannot register, or registers badly, can be given by hand:
`--slot 2=x1,y1,x2,y2,x3,y3,x4,y4`, the four corners read off the image.

### `ghg check`

Validates layouts: the metadata against its schema, every slot inside the image, no two screens
overlapping (the warped display discs, not their bounding squares, which may), no image that is a
Git LFS pointer, and the preview matching a fresh fill with the test card. CI runs it on the
repository's layouts.

### `ghg devices`

Lists the devices the tool knows, with their display size.

### `ghg reference`

```
ghg reference [--device ID] [--background white|black|#rrggbb] [-o blank.png]
```

Writes the device's blank reference render flattened onto the background, the image to attach to
a prompt. `--background` takes the same values as `ghg prompt`'s, white by default; `-o` defaults
to `blank-<background>.png` in the current directory, and is overwritten only with `--force`.

## A layout on disk

Everything the installed tool needs lives under the package, so that it is package data and the
wheel carries it without special handling:

```
src/garmin_hero_generator/data/
  template.txt             the prompt template
  devices/<device>/        see Devices
  layouts/
    4b-white/
      layout.png           the model's image, brought to 2:1, at its full size   (Git LFS)
      layout.json          the metadata
      preview.png          the layout filled with the test card, 1440x720        (Git LFS)
      prompt.txt           the prompt that produced it; the one copy, and what --preset prints
```

```json
{
  "id": "4b-white",
  "description": "four scattered, two near and two further back",
  "device": "epix2pro47mm",
  "size": [2880, 1440],
  "background": "#ffffff",
  "source": {"model": "…", "date": "2026-12-09"},
  "made_from": null,
  "slots": [
    {
      "corners": [[412.3, 301.8], [806.1, 344.0], [771.5, 742.9], [380.2, 690.4]],
      "note": "front left, the largest"
    }
  ]
}
```

`corners` are where the four corners of the display's bounding square land in the layout, clockwise
from the top left. Coordinates are continuous, with (0, 0) at the top-left corner of the top-left
pixel, so that a pixel's centre is at a half; `register` converts from OpenCV's convention, which
puts pixel centres on whole numbers. Four points define the perspective mapping completely, they
can be read and corrected by hand, and they are all the fill needs.

`made_from` is `null` for a layout generated from the blank reference, and the id of the layout it
was edited from otherwise (a black twin's white one, `register --made-from`). Its `prompt.txt` is
then the edit prompt, and the image to attach to it is that layout's `layout.png`.

## Registration

Done once per layout, by `ghg register`; never at fill time. Every face of the family is captured
on the same device render, so the mapping from a display to a slot belongs to the layout, not to
the face.

**Finding the watches.** Each watch is found by its screen. No screen is ever covered (the prompt
forbids it, and `register` checks it), so each shows as a separate large dark blob, however the
cases, straps and shadows touch or tuck. Each blob gives a window around it, and each slot is
registered within its own window, so one watch is never fitted to another. The number of blobs
must equal `--watches`, which `register` requires: the prompt is free text, and an edit prompt
may not state the count at all. On a black background the background is
dark too, but each screen stays a separate blob, closed off by its bezel; blobs that touch the
image's edge are background and are dropped.

**Finding the mapping.** Measured in the spike (#5) on the owner's first layout. Matching
features of the bezel, the method of the hand fix, fails on a blank layout: the model redraws the
bezel too loosely for its details to match, and the fits came out 50 to 130 px wrong. What works
uses the geometry instead, in two steps per slot:

1. **The dark disc's ellipse.** On this device the inner bezel is as black as the screen, so the
   dark blob is the screen and the inner bezel together, a circle of radius 245.7 in the render,
   centred within about a pixel of the display. Its edge in the layout is a sharp ellipse, many
   points long, and an ellipse fitted to it fixes an affine map from the reference's circle onto it,
   up to one free parameter: the roll, how far the watch is turned in the picture. In the spike the
   fitted edge was off by 1.0 px at the median and 2.8 px at worst, on every slot.
2. **The roll, searched around upright.** Each candidate roll warps the reference's bezel ring
   (radius 200 to 305 in the render) onto the layout, and the one whose grey levels correlate best
   with the layout's wins, searched in 1 degree steps and refined to 0.1. The search covers only
   rolls within `--roll` degrees of upright (default 25: the prompt's limit of 15, with a margin),
   never the half turn: the bezel's light and shade look much the same upside down, and a free
   search put two of the four watches upside down. Within that window, every test card's arrow
   landed on the 12 o'clock tick.

The map is an affine, not a full homography. A watch is small against its distance from the
camera, so perspective across one screen is a fraction of a pixel at these sizes, and the ellipse
fits as closely as it does. A dense refinement to a full homography (ECC over the bezel ring) was
tried and diverged by 60 to 240 px on the model's redrawn bezel; it is not used. The display's
bounding square is carried through the map to give the slot's corners, so the layout format is
unchanged and a homography stays possible later.

`register` reports, per slot, the ellipse's fit and the correlation at the chosen roll and at the
best upside-down roll; an upside-down score above the upright one is flagged for the person to
look at. A slot it cannot register, or registers badly, gets its corners by hand (`--slot`).

**The check that matters** is the preview: a test card (a grid, a ring at the display's edge, the
slot's number, an arrow to 12 o'clock) filled into every slot. A slot that is off shows as a ring
that does not sit evenly inside the bezel. A person looks at it before the layout is committed.

## Fill

For each slot, in order:

1. Bring the face to the display's size and mask it to the display's shape (a disc for a round
   display), inset by 2 px so that the render's edge line never comes through, with a soft edge.
2. Warp it by the perspective mapping the slot's corners define.
3. Composite it over the layout through the warped mask.

Then scale the whole image to the requested size.

The fill works at the layout's full size and scales down at the end, since scaling down sharpens
and hides the seam. Where a slot is much smaller than the face, the face is scaled down first so
that the warp does not alias.

Nothing in the fill is left to chance, so the same inputs give the same picture. The same *bytes*
are promised only for one version of Pillow and its libraries; tests and `ghg check` therefore
compare pixels, within a small tolerance, never files.

**(call)** The fill uses Pillow and numpy only. OpenCV is needed by `register` alone and is an
optional extra (`garmin-hero-generator[register]`): making a hero should not need a computer-vision
library, and only whoever adds layouts needs one.

## Devices

```
src/garmin_hero_generator/data/devices/
  epix2pro47mm/
    device.json      name; display size and shape; in the reference render: the display's centre
                     and radius, the dark disc's radius, the bezel ring's inner and outer radius
    blank.png        the reference render with a black screen, its surroundings transparent
```

One device to start with: the epix Pro (Gen 2) 47 mm, 416x416, round, which every face of the family
is captured on. A second device is a directory here and layouts drawn for it.

The figures in `device.json` are measured from the render, not assumed. In the 646x887 render
`garmin-graphics-generator` draws, the display is not at the centre: a circle fitted to the render's
faint violet edge line, the same in all five of Heartrate Time's frames, has its centre at
(329.67, 445.85) and radius 208.3 (residual 0.36 px), against the display's 208.

`blank.png` is such a render with a disc of radius 211 painted black (the display and its violet
edge line), its surroundings left transparent. It is never used as it is: it is flattened onto the
layout's background, whatever colour that is, and the flattened image is what a person attaches
to the prompt (written by `ghg reference`) and what `register` matches against (flattened onto the
`background` of the layout being registered). The owner agreed on 2026-12-08 that the render
and the layouts drawn from it are committed to this public repository and shipped in the package.

## Package

- **Language:** Python, 3.10 or later. The tool is installed on its own (`uv tool`, `pipx`), not
  into a face's graphics environment, so it does not have to share that environment's Python.
- **Build:** `pyproject.toml` with setuptools, a `src/` layout, everything under
  `src/garmin_hero_generator/data/` declared as package data, and two console scripts,
  `garmin-hero-generator` and `ghg`.
- **Dependencies:** Pillow, numpy. Extra `register`: `opencv-python-headless`.
- **Layouts ship inside the package (call).** An installed tool works offline and its layouts match
  its version. Ten layouts at full size are a few tens of megabytes, which a wheel can carry. If the
  collection outgrows that, the tool can fetch layouts by release tag into a cache instead; the
  `--layouts` option is already the seam for it.
- **Git LFS** for the `*.png` under `data/`. Every workflow that builds or publishes checks out
  with LFS. The source archives GitHub generates for a release hold pointer files and are not an
  install route; the wheel and the source distribution built by CI are.
- **Install:** `uv tool install garmin-hero-generator` or `pipx install garmin-hero-generator`.
  **(call)** Releases are GitHub releases with the wheel and the source distribution attached, and
  the package is also published on PyPI under the same name, so that the install line needs no URL.
  The name `garmin-hero-generator` is free on PyPI as of 2026-12-08.
- **Release:** a tag `v<version>` on `main` builds, runs the tests and `ghg check`, and publishes.
- **CI:** on Linux, for every push: lint, tests, `ghg check`, a build of the wheel, and an install
  of that wheel followed by `ghg list` and a `ghg generate` on a stored layout.
- **Platforms:** macOS and Linux.

### Tests

- The fill, against synthetic layouts: a layout whose slots are known exactly, filled with a test
  card, compared with the expected image; a slot given as an identity mapping returns the face
  unchanged inside the solid part of the mask.
- Repeatability: two fills of the same inputs in one environment give identical pixels.
- The command line: every error named above (wrong number of faces, a face of the wrong size, a
  size that is not 2:1, an unknown layout, an existing output without `--force`, an empty
  description), and `ghg prompt` with the description as an argument, piped, and over several lines.
- Every stored layout: `ghg check`.
- `register`, on a synthetic layout made by warping the reference render to known corners, with
  two watches touching and rolls up to the limit either way: the corners found are within 1.5 px of
  the corners used, and none is upside down. One synthetic watch with mild perspective bounds the
  affine's error.
- `register` on the stored `4b-white`, the spike's layout: the corners stay within 1.5 px of those
  committed with it.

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
   screen is what the owner asked for. Kept in reserve; the spike did not need it.
5. **Bezel features and a homography**, the hand fix's method. Dropped after the spike: on a blank
   layout the bezel's redrawn details do not match (11 to 14 inliers, fits 50 to 130 px off).

## Order of work

1. **Spike: one blank layout, registered on the bezel alone** (#5, run 2026-12-08: the bezel's
   features failed and the ellipse with an upright roll search works; see
   [Registration](#registration)). The owner generates `4b-white` with
   a first prompt; registration is tried on it and Heartrate Time's frames are filled in. It
   **passes** if, on every slot of the layout at its full size, the test card's ring sits within
   1.5 px of evenly inside the bezel all the way round, and the owner finds the filled hero
   indistinguishable in sharpness and placement from the hand-fixed one. It also measures the
   device's figures. This settles the one unproven part before anything is built on it. Throwaway
   code.
2. **The package and the fill:** the skeleton, CI, the test card, `list`, `show`, `generate`,
   `devices`, `check`, with the spike's layout as the first stored one.
3. **`register`** and the preview gallery (`list --preview`, the Pages site).
4. **`prompt`** and the template; the owner generates the first collection of layouts
   ([The first collection](#the-first-collection)), each registered, looked at and committed with
   its prompt.
5. **Release 0.1.0.** Then, outside this repository: each face's `make hero` calls `ghg generate`,
   the playbook's hero recipe becomes "pick a layout, fill it", and
   `wkusnierczyk/garmin-watch-faces#55` closes.

Steps only the owner can do: running the prompts in an image model, judging the layouts and the
filled heroes by eye, and setting up publishing to PyPI.

## The first collection

Decided by the owner, 2026-12-08: layouts of **3, 4, 5 and 6 watches**, each in **three orientation
variants**, each variant on a **white and a black** background: 4 x 3 x 2 = **24 layouts**.

- **Ids:** `<watches><variant>-<background>`, as `3a-white`, `6c-black`.
- **The variants** (a proposal, for the owner to correct): they differ in how far the watches are
  turned, so that a face can pick a calm or a lively hero.
  - `a`, calm: nearly face-on, roll up to 10, pitch and yaw up to 15;
  - `b`, the family's default: roll 15, pitch 30, yaw 35, scattered;
  - `c`, lively: roll 20, pitch 35, yaw 40, with more depth and more overlap (30%).

  The arrangement within a variant is the model's, described in the prompt.
- **(call)** A black layout is made from its white twin by an edit in the same model ("replace
  only the background with flat pure black; move nothing"), so the two of a pair show the same
  arrangement. Each is registered on its own all the same, since an edit may move a watch by a
  few pixels, with `made_from` naming its white twin. Where the edit does not hold the arrangement, the black one is generated afresh from
  the white one's prompt with the background changed.
- **Six watches at 1440x720** are small: each screen is about 150 px across in the store's
  image. Whether six still reads is for the owner's eye on the first one.

## Calls

Confirmed by the owner, 2026-12-08.

| Call | Alternative |
|:--|:--|
| The number of faces must equal the number of slots | fewer faces leave watches blank, or repeat faces |
| A face is a screen capture or a full watch render, told apart by size | screen captures only |
| The output is not overwritten without `--force` | overwrite silently, as `make` targets usually expect |
| `ghg prompt` fills a template, with no language model, so counts and limits are options | ask a model to write the prompt from the description alone |
| `list --preview` builds a local page; the same page on GitHub Pages | the Pages site only |
| The fill needs Pillow and numpy only; OpenCV is an extra for `register` | one install with everything |
| Layouts ship inside the package | fetched on demand from the repository |
| Published on PyPI as well as GitHub releases | GitHub releases only, installed by URL |
| The template's default limits: roll 15, pitch 30, yaw 35, size ratio 2, overlap 25 | other defaults |
| Python 3.10 or later | 3.9, to run inside the faces' graphics environment |

## Decisions

The owner's answers, 2026-12-08:

1. **Garmin's hardware in a public repository: yes.** The reference renders and the layouts are
   committed here and shipped in the package, as the faces' public repositories already carry such
   renders in their store images.
2. **Licence: MIT**, for the whole repository, layouts included.
3. **The first collection: 24 layouts** ([The first collection](#the-first-collection)).
