# Garmin Hero Generator

Store hero images for Garmin watch faces. An image model draws a few layouts of watches with
blank screens, once; this tool fills a face's own captured frames into a layout's screens by a
perspective warp, so the screens in the hero are the face's own pixels. The layouts and the
prompts that made them live in this repository.

The design is in [`docs/design.md`](docs/design.md).

## Install

Not on PyPI yet. From GitHub:

```bash
pipx install git+https://github.com/wkusnierczyk/garmin-hero-generator
```

Once published: `uv tool install garmin-hero-generator` or `pipx install garmin-hero-generator`.
The command is `ghg`, or `garmin-hero-generator` in full.

## Use

```bash
ghg devices        # the watch models the tool knows, with their display size
```

## Licence

MIT, layouts included.
