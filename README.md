# Garmin Hero Generator

Store hero images for Garmin watch faces. An image model draws a few layouts of watches with
blank screens, once; this tool fills a face's own captured frames into a layout's screens by a
perspective warp, so the screens in the hero are the face's own pixels. The layouts and the
prompts that made them live in this repository.

The design is in [`docs/design.md`](docs/design.md).

## Install

Not on PyPI yet. From GitHub, with [Git LFS](https://git-lfs.com) set up first (`git lfs install`),
since the layouts' images are stored in it; without it the install carries pointer files in their
place and `ghg generate` says so:

```bash
git lfs install
pipx install git+https://github.com/wkusnierczyk/garmin-hero-generator
```

Once published: `uv tool install garmin-hero-generator` or `pipx install garmin-hero-generator`.
The command is `ghg`, or `garmin-hero-generator` in full.

## Use

```bash
ghg devices        # the watch models the tool knows, with their display size
ghg list           # the layouts: id, watches, device, description (--watches N, --device ID)
ghg show 4b-white  # one layout's slots, left to right, with their relative sizes
```

Fill a layout with a face's frames, one per slot, left to right:

```bash
ghg generate --layout 4b-white \
    --faces timeline.png distribution.png zones.png always-on.png \
    -o store/lite/graphics/HeartrateTimeHero.png
```

A face is a screen capture at the display's size (416x416 for the epix Pro) or a full watch
render (646x887); only the display's disc is used. `--size` sets the output, 1440x720 by default
(the size the store requires; `900x450` for a README banner), always 2:1. An existing output is
overwritten only with `--force`.

Check the layouts: the metadata, the image's size, every screen inside the image, the slots left to
right and not overlapping, and the preview (the layout filled with test cards) up to date:

```bash
ghg check                              # every installed layout
ghg check 4b-white --write-previews    # write the preview first, then check
```

`--layouts DIR` points `list`, `show`, `generate` and `check` at a directory of layouts other than the installed ones.

## Licence

MIT, layouts included.
