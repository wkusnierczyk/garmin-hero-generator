# Garmin Hero Generator

[![PyPI](https://img.shields.io/pypi/v/garmin-hero-generator)](https://pypi.org/project/garmin-hero-generator/)
[![Python](https://img.shields.io/pypi/pyversions/garmin-hero-generator)](https://pypi.org/project/garmin-hero-generator/)
[![CI](https://github.com/wkusnierczyk/garmin-hero-generator/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/wkusnierczyk/garmin-hero-generator/actions/workflows/ci.yml)

![The layout 5d-white filled by this tool with its test cards: five epix Pro watches in a row on white, the larger centre one facing forward and two smaller on each side turned slightly outwards, each screen a numbered grid with a green ring and an arrow to 12 o'clock, warped to its watch's angle](https://raw.githubusercontent.com/wkusnierczyk/garmin-hero-generator/main/docs/images/5d-white-test-cards.jpg)

Store hero images for Garmin watch faces. An image model draws a few layouts of watches with
blank screens, once; this tool fills a face's own captured frames into a layout's screens by a
perspective warp, so the screens in the hero are the face's own pixels. It is on
**[PyPI](https://pypi.org/project/garmin-hero-generator/)**:
`uv tool install garmin-hero-generator`. The layouts come with the package; they and the prompts
that made them are kept in the
[GitHub repository](https://github.com/wkusnierczyk/garmin-hero-generator).

Above, the layout `5d-white` filled with the tool's test cards: on each screen the green ring sits
inside the bezel and the arrow points to the watch's 12 o'clock, showing where, and which way up, a
face's frames will sit. The [gallery](https://wkusnierczyk.github.io/garmin-hero-generator/) shows
every layout this way, blank and filled.

The design is in
[`docs/design.md`](https://github.com/wkusnierczyk/garmin-hero-generator/blob/main/docs/design.md).

## Install

From [PyPI](https://pypi.org/project/garmin-hero-generator/), Python 3.10 or later:

```bash
uv tool install garmin-hero-generator    # or: pipx install garmin-hero-generator
```

The command is `ghg`, or `garmin-hero-generator` in full; `ghg --version` prints its version, and
`ghg --about` the version with the developer, the source and the licence. The layouts come with the
package, so a version's layouts are the ones it was released with; the
[releases](https://github.com/wkusnierczyk/garmin-hero-generator/releases) list what each added.

The next release's work, while it is under way, is on a branch `dev-<version>` (`main` holds the
releases; the [branches](https://github.com/wkusnierczyk/garmin-hero-generator/branches) show
which, if any, is open). It installs from GitHub, with [Git LFS](https://git-lfs.com) set up first
(`git lfs install`), since the layouts' images are stored in it; without it the install carries
pointer files in their place and `ghg generate` says so. `--force` replaces an existing install;
put the branch's version in place of `<version>`:

```bash
pipx install --force 'git+https://github.com/wkusnierczyk/garmin-hero-generator@dev-<version>'
```

## Use

```bash
ghg devices        # the watch models the tool knows, with their display size
ghg list           # the layouts: id, watches, device, description (--watches N, --device ID)
ghg show 4b-white  # one layout's slots, left to right, with their relative sizes
ghg list --preview # a gallery page of the layouts, each blank and filled with test cards
```

The gallery is also on the web, for choosing a layout without the tool:
<https://wkusnierczyk.github.io/garmin-hero-generator/>. `ghg list --preview` builds the same page
from the layouts the tool has (a `--layouts` directory too) and opens it in the browser; `--out DIR`
writes it elsewhere, `--no-open` leaves the browser alone.

Fill a layout with a face's frames, one per slot, left to right (the output's directory must
exist):

```bash
ghg generate --layout 4b-white \
    --faces timeline.png distribution.png zones.png always-on.png \
    -o HeartrateTimeHero.png
```

A face is a screen capture at the display's size (416x416 for the epix Pro) or a full watch
render (646x887); only the display's disc is used. `--size` sets the output, 1440x720 by default
(the size the store requires; `900x450` for a README banner), always 2:1. An existing output is
overwritten only with `--force`.

Check the layouts: the metadata, the image's size, every screen inside the image, the slots left to
right and not overlapping, and the preview (the layout filled with test cards) up to date:

```bash
ghg check          # every installed layout
```

`--layouts DIR` points `list`, `show`, `generate`, `check` and `prompt` at a directory of layouts other than
the installed ones.

## Add a layout

A layout starts as a prompt to an image model. `ghg prompt` writes it from a description of the
arrangement, in plain words; what must be exact comes from options:

```bash
ghg prompt --watches 4 "two large in front, two smaller tucked behind on the right" > prompt.txt
ghg prompt --watches 3 < description.txt > prompt.txt   # a description over several lines
ghg prompt --watches 3 > prompt.txt                     # asks for the description
```

The prompt goes to standard output and nothing else does; on standard error it says what to attach
and how to write it. The description goes into the prompt as written, and the tool reads no number
or angle out of it: it can ask for a row, an arc or a scatter, and wherever it contradicts the
prompt's fixed rules (black screens, the count, every bezel whole, every watch inside the canvas)
those rules win.

| Option | Default | What it sets |
|:--|:--|:--|
| `--watches N` | required | the number of watches |
| `--roll`, `--pitch`, `--yaw` | 15, 30, 35 | each rotation's limit in degrees; 0 for none |
| `--size-ratio` | 2 | the largest watch against the smallest, linear; 1 for all the same |
| `--overlap` | 25 | the most of a watch another may hide, in percent; 0 for none |
| `--margin` | 3 | the clear band inside each edge, in percent of the height |
| `--background` | `white` | `white`, `black` or `#rrggbb`; always flat |
| `--canvas` | `2:1` | `16:9` or `3:2` for a model with no 2:1: the watches then stay in its central 2:1 band |
| `--device ID` | the only one | the watch the reference render shows |

`ghg prompt --presets` lists the layouts that come with their prompt, and `ghg prompt --preset
4b-white` prints the layout's stored prompt, the one it was made with (with a later fix to the
template where that fix bears on its arrangement, as for `5d-white`), to make another like it; for
a layout made by editing another (a black twin of a white one), it names that layout's image as the
one to attach.

The image to attach is the device's blank render, flattened onto the background the layout is to
have:

```bash
ghg reference                       # blank-white.png: the epix Pro on white
ghg reference --background black    # blank-black.png
ghg reference --background '#1a2b3c' -o blank.png
```

`--background` is `white` (the default), `black` or a colour as `#rrggbb`, and the file is named
after it unless `-o` names another; an existing file is overwritten only with `--force`.
`--device ID` picks the watch when the tool knows more than one.

Registering the image the model returns needs OpenCV, an optional extra that making heroes does not need:

```bash
uv tool install 'garmin-hero-generator[register]'
```

or `pipx install --force 'garmin-hero-generator[register]'`: without `--force`, pipx leaves an
existing install as it is, without OpenCV.

`ghg register` takes the image the model returned, the prompt that made it, and what the
metadata needs:

```bash
ghg register gemini-output.png --id 3a-white --watches 3 --device epix2pro47mm \
    --prompt-file prompt.txt --description "three in a row, the middle one nearest" \
    --model "Gemini (neon)"
```

It brings the image to 2:1 (JPEG or PNG, at least 2000 px wide at 2:1, on a plain background),
finds each screen, maps the device's display onto it, and writes `layouts/3a-white/` (`--layouts
DIR` for another place) with the image, scaled to 2000x1000, `layout.json`, the prompt, and
`preview.png`, the layout filled with test cards.
The other commands read it with `--layouts layouts`: `ghg generate --layouts layouts --layout
3a-white ...`, and `ghg check 3a-white --layouts layouts --write-previews` writes its preview again
(after editing `layout.json` by hand, say) and checks it. `--write-previews` is for layouts being
added; on the installed ones it would rewrite the package's own previews.
`--roll LIMIT` is the roll limit the prompt set (15 by default); `--made-from ID` names the layout
this one was edited from (a black twin's white one), whose roll limit it then takes. When the
image's screens line up with that layout's (an edit that moved nothing), it is also framed as that
layout was, so the pair is stored at the same scale, and each watch's roll starts from its twin's;
otherwise it warns and registers the image on its own. An existing layout is replaced only with
`--force`.

It prints, for each slot, how well the screen's ellipses fitted, the roll it found (and where from:
inside the search window, past a best match at its edge, or a twin), how far the two estimates of
the display (the dark disc's and the drawn tick ring's) agree, how far the bezel's ticks and
lettering turned the roll at the end, and, for a twin, how far its corners lie from its twin's. A
slot it doubts is named in a warning; a twin's slot more than 10 px from its twin's is offered the
twin's corners as a ready `--slot` value. **Look at the preview** before committing a layout: each
test card's green ring should sit evenly inside its bezel, with the arrow pointing to 12 o'clock. A
slot that is off, or a screen it did not find, can be given by hand, its four corners read off the
written `layout.png`, clockwise from the top left: `--slot 2=x1,y1,x2,y2,x3,y3,x4,y4`. A screen
it did not find is numbered by its place from the left among all the slots, found and given; where
every screen was found, a slot is numbered by its place from the left as found, and corners given
by hand can then move a watch past another, so that the report numbers the slots in their new
order. A suggested `--slot` value keeps the number `--slot` gives the watch, and says so where the
two differ. `--roll` is from 0 to 170. Each slot's `note` in `layout.json` is a starting point, to
edit by hand; `--force` keeps the notes and the date of the layout it replaces.

## About

```text
ghg --about

garmin-hero-generator: store hero images for Garmin watch faces
├─ version:    0.2.0
├─ developer:  mailto:waclaw.kusnierczyk@gmail.com
├─ source:     https://github.com/wkusnierczyk/garmin-hero-generator
└─ licence:    MIT https://opensource.org/licenses/MIT
```

## Licence

[MIT](https://github.com/wkusnierczyk/garmin-hero-generator/blob/main/LICENSE). Layouts included.
