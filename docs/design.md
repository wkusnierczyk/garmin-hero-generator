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
             [--roll LIMIT] [--made-from <layout>] [--layouts <dir>]
ghg check [<layout>...]
ghg devices
ghg reference [--device ID] [--background ...] [-o blank.png] [--force]
```

The reading commands (`list`, `show`, `generate`, `check`, `prompt --preset`) take
`--layouts <dir>` to work on a directory of layouts other than the ones installed with the tool,
such as this repository's while one is being added.

### `ghg list`

Prints the layouts, one per line: id, number of watches, device, a one-line description.

```
$ ghg list
3a-black    3  epix2pro47mm  three across, the middle one nearer, nearly face-on
3a-white    3  epix2pro47mm  three across, the middle one nearer, nearly face-on
4b-white    4  epix2pro47mm  four scattered, two near and two further back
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

The rotation limits accept 0 to 170 for the roll (as `ghg register`'s `--roll`) and 0 to 89 for
the pitch and yaw; the size ratio 1 to 10, the overlap 0 to 99, the margin 0 to 20. With every
rotation at 0 the prompt asks for watches square to the camera. It asks to see the case's side
wall, and for most watches to show case depth, only where the pitch or yaw limit is 20° or more,
naming those axes; below that the watches stay nearly face-on. With that depth it also asks that
no watch be left square to the camera, and checks that none is a flat front-on picture, each
unless the arrangement asks for one (as variant `d`'s centre watch, facing forward); a screen is
an ellipse save on a watch that faces the camera squarely. The rules yield in their own words,
since the conflict order puts the arrangement last (#35). A margin of 0 lets a watch touch the
picture area's edge. One watch has no overlap or size rule, and the prompt speaks of it in
the singular. A canvas other than 2:1 makes the prompt name a
*picture area*, the central band of the canvas that is 2:1 (the middle 89% of a 16:9 canvas's
height, 75% of a 3:2's), and keep every case and screen inside it; standard error then reminds the
person to set the model's aspect ratio, which models honour where they ignore the words. A roll
limit other than 15 is named on standard error too, as the `--roll` to give `ghg register`.

**What the description governs:** the arrangement. It goes into the prompt's layout section as
written, and the template says nothing there of its own: a row, an arc and a scatter are all
legitimate, and the family prompt's "do not line them up" is not carried over.

**What the template fixes**, and a description cannot override: every screen pure black, switched
off, whole and uncovered; the count; the hardware as the reference shows it; every watch inside the
canvas; a flat background, one light, a soft contact shadow; the image as large as the model
offers; and the self-check block. Where a description contradicts one of these (a watch running
off the canvas, say), the prompt tells the model the fixed rule wins: the arrangement comes last in
the prompt's order of precedence, after the option limits too.

The template is `src/garmin_hero_generator/data/template.txt`. The sentences that depend on the
options (the canvas, the limits, their checks, the order of precedence) are built in
`prompt.py` and wrapped there, so the template holds the fixed text and the slots for them.

The template descends from the family's hero prompt (`playbook/reference/hero-prompt.md`), with
everything about screen content replaced by the blank-screen rule.

`ghg prompt --preset <layout>` prints the prompt a stored layout was made with, unchanged, save
where a later fix to the template bears on that layout's arrangement: then it is the same prompt
with the fix, so that it can be run again (`5d-white`'s, by #35), and
`ghg prompt --presets` lists the layouts that have one. On standard error the command names what
to attach: the device's blank reference render on the prompt's background, with the
`ghg reference` command that writes it, for a layout generated afresh, or, for a layout
made by editing another (its metadata's `made_from`), that other layout's image. A layout's background
within 12 levels of white or black, as a JPEG's "pure white" measures, is named white or black. `--presets` prints
one line per layout that has a `prompt.txt`, in `ghg list`'s form; `--preset` and `--presets` take
`--layouts DIR` (which a fresh prompt refuses), and a `made_from` layout is looked for there
first, then among the installed ones; a preset whose `made_from` cannot be found is an error, with
nothing written to standard output.

### `ghg register`

Adds a layout from an image the model returned. It writes into `--layouts <dir>`, by default
`./layouts`, and never into the installed package; in this repository the directory is
`src/garmin_hero_generator/data/layouts`. It:

1. brings the image to 2:1, evenly on both sides, with the background colour for any padding. An
   image narrower than 2:1 (a 16:9 one, say) has its height trimmed where the margins allow, and
   otherwise its sides padded. An image wider than 2:1 has its width trimmed where the margins
   allow, and otherwise its top and bottom padded. The result must be at least 2000 px wide (the
   hand fix worked at that size) and have a plain background. An image edited from another layout
   (`--made-from`) whose screens line up with that layout's is cut or padded to that layout's
   frame instead, so that the two are stored at the same scale (see
   [Twins](#twins));
2. finds the watches and, for each, the perspective mapping from the device's display to the
   screen in the image (see [Registration](#registration));
3. writes `<dir>/<id>/` with the image, the metadata, the prompt and a preview filled with the
   test card. The image is stored at **2000x1000**, scaled down (Lanczos) after registration,
   and the corners with it; registration itself runs on the full-size image, whose edges are the
   model's own, so a screen the image cuts is told from a whole one exactly as before (owner,
   2026-12-09: the model returns 2720 to 3060 px images, about 2.5 MB of `layout.png` each, and
   the wheel, which ships every layout, would have neared PyPI's 100 MB limit at 24). `--slot`
   corners are read off the stored image;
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
ghg reference [--device ID] [--background white|black|#rrggbb] [-o blank.png] [--force]
```

Writes the device's blank reference render flattened onto the background, the image to attach to
a prompt. It is the same flattening `ghg register` matches against, so the model is shown what
registration looks for. `--background` takes the same values as `ghg prompt`'s, white by default;
`-o` defaults to `blank-<background>.png` in the current directory (`blank-1a2b3c.png` for
`#1A2B3C`: the digits in lower case, without the `#`), and an existing file is overwritten only
with `--force`. `--device` defaults to the only device the tool knows; with several, it must be
given.

## A layout on disk

Everything the installed tool needs lives under the package, so that it is package data and the
wheel carries it without special handling:

```
src/garmin_hero_generator/data/
  template.txt             the prompt template
  devices/<device>/        see Devices
  layouts/
    4b-white/
      layout.png           the model's image, brought to 2:1, at 2000x1000       (Git LFS)
      layout.json          the metadata
      preview.png          the layout filled with the test card, 1440x720        (Git LFS)
      prompt.txt           the prompt that produced it; the one copy, and what --preset prints
```

```json
{
  "id": "4b-white",
  "description": "four scattered, two near and two further back",
  "device": "epix2pro47mm",
  "size": [2000, 1000],
  "background": "#ffffff",
  "source": {"model": "…", "date": "2026-12-09"},
  "made_from": null,
  "roll_limit": 15,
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

`roll_limit` is the roll limit in degrees that the layout's prompt set (`register --roll`); a
twin made with `--made-from` takes its source's unless given, and its frame and rolls too where
its screens line up with the source's ([Twins](#twins)). Registration searches 10 degrees
beyond it.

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
uses the geometry instead, in four steps per slot: the dark disc finds the screen and gives a
first estimate, the roll is searched on it, the drawn tick ring gives the final anchor, and the
bezel face's marks set the final roll.

All geometry is in the continuous coordinates of [A layout on disk](#a-layout-on-disk): a point
OpenCV reports at whole-number pixel indices (a contour point, say) is moved by +0.5 before use.
Angles are in degrees, measured in the image, where y points down: a positive roll turns the 12
o'clock direction clockwise as seen on the screen, and 0 is upright.

1. **The dark disc's ellipse.** On this device the inner bezel is as black as the screen, so the
   dark blob is the screen and the inner bezel together: in the render, a circle of radius
   r0 = 245.7 centred at d = (329.04, 445.79), 0.6 px from the display's centre. An ellipse is
   fitted to the blob's outer contour in the layout (centre e, semi-axes a and b, angle θ of the
   axis a). A circle-to-ellipse affine is then fixed up to one free parameter, the roll ρ:

   ```
   A(ρ) = R(θ) · diag(a / r0, b / r0) · R(ρ − θ)        p_layout = A(ρ) · (p_ref − d) + e
   ```

   where R(α) is the rotation [[cos α, −sin α], [sin α, cos α]] (clockwise on screen, y down).
   Written this way the map does not depend on how the fit labels the ellipse: `fitEllipse`'s θ
   is arbitrary by quarter turns (with a and b swapped) and by half turns, and unstable on a
   near-circle. Searching the bare R(·) term instead would have broken three of the spike's four
   watches: their bare angles were −193, −3, −174 and −184 degrees, for ρ of −16.4, +4.7, +4.3
   and −14.4. ρ is the affine's own rotation, not quite the angle at which the watch's 12 o'clock
   appears: the two are equal only when a = b. The spike's 12 o'clock directions were −15.4,
   +5.0, +3.9 and −14.1 degrees. The window below is therefore on that direction: the direction of
   A(ρ) · (0, −1) measured from straight up, clockwise positive. In the spike the
   contour sat 0.36 to 0.74 px from its ellipse at the median and 2.5 to 3.1 px at worst, the
   worst points being where the bezel's tick marks notch the dark edge.
2. **The roll.** Each candidate ρ warps the reference's bezel ring (radius 200 to 305 around the
   display's centre) onto the layout, and the grey levels inside the warped ring are compared by
   normalised correlation. The search runs over ρ in 1 degree steps, keeping only the candidates
   whose 12 o'clock direction lies within [−L, L], then in 0.1 degree steps within 2 degrees of
   the best, clamped to the same window. L is the roll limit the layout's prompt used plus 10 (the
   spike's watches reached 15.4 under a limit of 15); `--roll` gives the prompt's limit, 15 by
   default, and is stored in the layout's metadata as `roll_limit`.

   **A best roll at the window's edge** (#30). On the first collection's 3-watch layouts plain
   correlation did not peak on four slots: it rose steadily to the window's edge and settled there
   (their 12 o'clock at −30.0 on `3c-white` slots 1 and 2, under a window of ±30; −19.9 on
   `3a-black` slot 3, under ±20; −25.0 on `3b-black` slot 1, under ±25; the rolls ρ −31.5, −31.7,
   −19.9 and −26.7), about 20 to 30 degrees from the true roll, too far for step 4 to bring back. That rise is the lighting, not the watch, and widening the window
   does not help: past the edge it goes on rising (`3a-black` beyond −60) or finds another false
   peak (`3c-white` slot 1 at −52). A match is a peak, with lower scores on both sides. So when
   the best coarse roll puts 12 o'clock within 2 degrees of the window's bounds (inclusive; a
   window of a whole turn has none), steps 3–4 run twice: from it, and from the best coarse peak (a
   roll scoring above both neighbours) whose 12 o'clock is more than 2 degrees inside them, refined as above, or, where there is none, from upright. The start whose step 4
   correlation is higher wins: the bezel's marks, not the lighting, choose. When the two final 12
   o'clock directions differ by more than 2 degrees the slot is flagged, naming both starts' 12
   o'clock directions and both scores; when
   they agree, the two starts confirm each other. On the four slots the inside start wins and
   lands on the hand-corrected roll (all within 0.2 px of the committed corners); on `3a-black`
   slots 1 and 2, whose best also lay at the edge, both starts end on the same roll. No other slot
   of the 27 in `3*`, `4b-white` and `5d-white` has its best at the edge, so none of them changes.

   **Never the half turn.** The bezel's light and shade look much the same upside down: in the
   spike, plain correlation scored the upside-down roll higher on two of the four watches
   (0.60 to 0.63 against 0.46 to 0.50). So plain correlation chooses the angle, only within the
   window. A second, high-pass correlation guards the half turn. Each image is blurred at sigma 1
   and has its own Gaussian blur subtracted, at sigma 6 in the render and sigma 4 in the layout;
   that keeps the ticks and labels and drops the shading. The guard compares the high-pass
   score at the chosen roll with the high-pass score at the roll plain correlation found best in
   the window turned 180 degrees. In the spike, that pair preferred the right way up on all four
   watches by at least 0.024. Other pairings fail it: high-pass at the chosen roll against
   high-pass's own best upside down flags slot 4 (0.159 against 0.160). The sigmas matter too: 6
   in both images flips slots 3 and 4. A slot whose high-pass score is higher upside down is
   flagged for the person to look at. On `5d-white` (#27) slots 1 and 2 were flagged (the right way
   up 0.117 against upside down 0.129, and 0.220 against 0.296), and the preview shows both the right way up: a false
   alarm, on the two left-hand watches turned outwards. A sigma scaled to the slot's size
   (6 · (a + b) / 2r0) is the obvious generalisation, untested.

3. **The anchor: the drawn tick ring** (spike #10). The thin bright ring the model draws inside
   the dark area, of radius r_t = 228.85 centred at c_t = (329.10, 446.34) in the render (0.75
   px from the display's centre), is the visible circle nearest the display's edge (208), and
   what the eye compares the face against.
   - **Rays.** 720 rays, evenly spaced in angle in the render, start at the display's centre and
     cover radii r_t − 5 to r_t + 4.75 in 0.25 px steps. Each sample is mapped into the layout
     through steps 1–2's map, so the rays are not evenly spaced in the layout. The layout is
     blurred at sigma 0.8 and sampled bilinearly.
   - **A ray finds the ring** when its brightest sample is at least 15 grey levels above the
     median of that ray's samples. The ring's point is that brightest sample's layout position. A
     ray that leaves the image finds nothing.
   - **Coverage first.** If fewer than half the rays (360) find the ring, the slot keeps steps 1–2's
     map, the dark-disc affine with step 2's roll, and is flagged. On `4b-white` the ring was found
     on 65% to 89% of rays (slot 2 lowest), so small watches will come close to this limit. That is
     only because the model draws the ring bolder than the render: the render's own ring, warped
     to half size, is found on 12% to 25% of rays. On `5d-white` (#27, 2026-12-14) the two outer
     watches, their displays about 200 px across in the 2000x1000 layout and turned outwards,
     found it on 240 and 215 rays and kept the dark disc's map; their previews sit right.
   - **The fit.** A conic is fitted by least squares to the found points (Hartley-normalised:
     centred, scaled to unit RMS distance). Each point's residual is the first-order distance
     |pᵀCp| / ‖∇(pᵀCp)‖, in layout pixels. A point is dropped when its residual is at least
     max(1.5 px, twice the 70th percentile of the kept points' residuals), and the conic is
     refitted, four rounds in all; every found point is tested again each round, so a dropped
     point can come back. The ellipse's centre e_t, semi-axes a_t ≥ b_t and angle θ_t
     all come from that final conic.
   - **The map.** The circle-to-ellipse affine of step 1, with the ring in place of the dark disc:
     A_t(ρ) = R(θ_t) · diag(a_t / r_t, b_t / r_t) · R(ρ − θ_t), p_layout = A_t(ρ) · (p_ref − c_t) +
     e_t. ρ is the one value for which A_t(ρ) · (0, −1) points the same way as steps 1–2's map's
     12 o'clock direction, u = A(ρ₂) · (0, −1). With S = R(θ_t) · diag(a_t / r_t, b_t / r_t),
     R(ρ − θ_t) · (0, −1) must be a positive multiple of v = S⁻¹ u (not merely parallel: the
     opposite direction is the half turn). As R(φ) · (0, −1) = (sin φ, −cos φ), that is
     ρ − θ_t = atan2(v_x, −v_y).
   - **Background.** The ring lies inside the dark area, so the background should not reach it. That
     holds on white (`4b-white`) and on black (the first collection's `3a`, `3b` and `3c`).

4. **The roll, again, from the bezel's marks** (#16). Step 2's roll can settle beside the true one:
   on `4b-white` slots 1 and 4 came out about 10 degrees counterclockwise of the drawn 12 o'clock,
   which the owner saw in the preview. Plain correlation follows the bezel's lighting, which the
   model draws its own way, and on a tilted watch the outer part of the ring (the lugs, the case's
   sides, the background between them) is not in the display's plane. Narrowing the ring does not
   help: the lighting still decides, and the roll runs to the window's edge. The bezel face's
   marks, the ticks and the lettering, do fix it. The band of radius 205 to 285 around c_t, high-passed
   as for the guard, is unrolled from the render and, through step 3's map, from the layout: one
   column per 0.25 degree clockwise from 12 o'clock, rows every 0.5 px. Each row is taken about
   its own mean: about half of each band (the display's edge, the ring's circle) looks the same
   at every angle and would otherwise lift every score to about 0.4. The two are compared by
   normalised correlation at every circular shift within ±20 degrees (the hour marks repeat every
   30, and at ±30 slot 3's alias scored within 0.006 of the right answer), and a parabola through
   the best score and its neighbours gives the turn to a fraction of a step. The final map is
   step 3's (or steps 1–2's, where step 3 fell back) after turning the render by that much about
   c_t. A slot is flagged when the best score stands less than 0.01 above the best more than 3
   degrees from it, when the best score itself is under 0.1 (`4b-white`'s slots reach 0.14 to
   0.23), when the turn reaches the ±20 limit, or when the final 12 o'clock lies
   beyond the roll limit and 10. On `4b-white` the turns are about 10 degrees on slots 1 and 4
   and under 1 on slots 2 and 3, each best by 0.024 to 0.082; the tick band alone (radius 206 to
   222) agrees with the whole face to 0.5 degree. A synthetic face with its lettering painted out
   still turns right on its ticks; with the whole face painted out, or only circles left (one with
   a 5 degree break, whose peak stands apart but matches almost nothing), it is flagged. Steps 2 and 3
   stay as they are: step 3's rays need a first map, and step 2's guard keeps the watch the right
   way up, beyond step 4's ±20 degrees. Step 4's correlation also chooses between the two starts
   of a slot whose step 2 settled at its window's edge (step 2).

**Why an affine, and why the tick ring.** A circle seen in perspective is still an exact ellipse,
whose centre is not the projected centre of the disc; for a real camera the offset is about
r² / f. Two routes to a full homography were tried in spike #10 and dropped. The first used two
concentric circles. Every candidate fits well on `4b-white` (median residual: dark edge
0.11 to 0.19 px, tick ring 0.16 to 0.20, the bezel's outer edge 0.33 to 0.38), but the projected
centre a pair implies swings by 5 to 15 px between pairs. The circles do not share a plane: the
bezel stands above the glass and the inner bezel slopes. And their radii are close (tick to dark,
0.93), so a pair amplifies small errors several times over. The second route, one circle and an
assumed lens, rests on a camera that a model's drawing does not have. What a viewer sees is the
face against the drawn ring, so the ring is the anchor. Anchored on it, the spread (p95 − p5) of
the gap between the filled display's edge and the ring falls from 2.2 to 4.0 px to 1.5 to 2.2
px on the four watches. Much of what is left is the ellipse's own anisotropy: the gap scales with
the local axis. The dark-disc anchor's offset of 0.3 to 1.2 px was the narrowing the owner saw on
slot 3's right side. A dense refinement (ECC over the bezel ring) had already diverged by 60 to
240 px in spike #5.

The display's bounding square is carried through the map to give the slot's corners; the layout
format does not change.

**The spike's values**, as the builder's starting points:

| What | Value |
|:--|:--|
| dark threshold (grey level, 0 to 255) | 25 |
| a screen blob | over 0.2% of the image's area, width over height 0.5 to 2, filling over half its box, not touching the image's edge |
| the window round a blob | the blob's box widened by 0.35 of its larger side each way |
| blur before correlating | Gaussian, sigma 1 px, both images |
| r0 | the mean of the fitted semi-axes of the reference's own dark disc, at the same threshold |
| the bezel ring | radius 200 to 305 in the render, centred on the display |
| high-pass for the half-turn guard | blurred at sigma 1, minus a Gaussian blur at sigma 6 (render) and 4 (layout) |
| the tick ring (reference) | measured on the render flattened on white, blurred at sigma 0.8: rays from the display's centre at 223 to 232.75, fitted as above; the centre from the conic, the radius the mean of its semi-axes. Circular to 0.16 px |
| the tick ring (search) | 720 rays at r_t − 5 to r_t + 4.75, 0.25 px steps; a peak 15 grey levels over the ray's median; at least 360 rays; outliers at max(1.5 px, 2 × p70), four rounds |
| the anchors' cross-check | a slot is flagged when the two maps' display edges differ by more than 4 px |
| the final roll (step 4, #16) | the face band, radius 205 to 285 around c_t, high-passed, each row about its mean; 0.25 degree columns, shifts within ±20 degrees, a parabola at the peak; flagged when best by under 0.01 over any shift 3 degrees away, under 0.1, at the limit, or past the roll window |
| a best roll at the window's edge (#30) | its 12 o'clock within 2 degrees of the window's bounds, inclusive (none on a whole turn); steps 3–4 also from the best peak more than 2 degrees inside, or upright; the higher step 4 correlation wins; flagged when the two final 12 o'clocks differ by more than 2 degrees |
| twins (`--made-from`, #30) | screens paired left to right, at least two, each within 10 px (the source's stored pixels) of its twin's after a least-squares scale and shift; the source's frame and each slot's 12 o'clock taken; flagged when the final 12 o'clock is more than 2 degrees from the twin's, or when a corner lies more than 10 px (the stored image's) from those of the twin's slot nearest it, paired one to one (#43) |

`register` reports, per slot: both ellipses' fits (points found, points kept, median residual),
the roll (and whether it came from inside the window, past a best match at its edge, or from a
twin), both correlations, a cross-check between the two anchors, step 4's turn with its
correlation, and for a twin how far its corners lie from its twin's. The cross-check is the
largest distance, in layout pixels, between the same point of the display's edge under steps 1–2's
map and under step 3's map, before step 4's turn, over 720 points round the edge (point for
point, not curve to curve; after the turn it would measure the turn, about 36 px on slots 1 and
4). On `4b-white` it is 1.28, 1.40, 2.35 and 1.40 px. A slot over 4 px is flagged: the ring
or the disc has likely been found on something else. (A spread of the gap to the ring, measured on
the final map, would only repeat the ring's own fit.) A slot it cannot register, or registers
badly, gets its corners by hand (`--slot`).

**The affine, for every variant.** The map is an affine for every layout, the steep variant `c`
(pitch 35, yaw 40) included. Interior points may then sit a few pixels from where a true
perspective would put them (4.6 to 9.3 px for a real 40 degree lens at those angles, simulated in
review). Nothing in a blank layout shows where they should be, and the face's edge sits on the
drawn ring. The preview judges each `c` layout by eye. If one looks wrong, the fallback is a
screen marked for registration ([Approaches](#approaches-considered), 4) for that layout.

**On black as on white.** On black, each screen is still closed off by its bezel and the background
blobs touch the edge. The first collection's 3-watch layouts (#27, 2026-12-09) were registered on
both: on all 18 slots the display was found, its ring even in the bezel. The roll needed a hand
correction on two of the nine white slots (`3c-white` 1 and 2) and two of the nine black ones
(`3a-black` 3, `3b-black` 1), where the search settled at its window's edge; since #30 step 2's
edge rule finds all four, and `--made-from` takes a black twin's rolls and frame from its white
one ([Twins](#twins)).

**The check that matters** is the preview: a test card (a grid, a ring at the display's edge, the
slot's number, an arrow to 12 o'clock) filled into every slot. A slot that is off shows as a ring
that does not sit evenly inside the bezel. A person looks at it before the layout is committed.

### Twins

A black layout is made from its white twin by an edit that moves nothing (see
[The first collection](#the-first-collection)) and registered with `--made-from`, and the white one registers better: on black the
high-pass correlations are weaker, and two of the nine black slots of the first collection needed
a hand correction of the roll (#30). So `register --made-from <layout>` first lines the image up
with that layout's stored image, by their screens: each screen's dark-disc centre (step 1) in the
image as given and in the stored image, paired left to right, and the scale and shift that carry
one set onto the other by least squares. On the first collection's three pairs every screen lands
within 0.5 px of its twin's (in the stored image's pixels). When the counts differ, there are fewer
than two screens, or a screen lands more than 10 px from its twin's, the edit has moved something:
`register` says so and frames and registers the image on its own, as before. So it does when the
source's frame, carried into the image, would be under 2000 px wide (a 2000 px source and a twin
a pixel or two smaller), would miss the image, or would cut a screen (one near the source's edge,
moved outwards by a few pixels), which registration would then not find. (With two screens, a move along the line between
them reads as a change of scale; only a move across it is caught.)

Lined up, the image takes its twin's **frame**: the stored image's rectangle carried back into the
image, its width made even, and the image cut or padded with its own background to it. Each twin
is otherwise brought to 2:1 on its own, and the two can differ: `3a-white`'s shadows left no
margin to trim, so it was padded to 2:1, while its black twin, with margins, would have been
trimmed, and the pair would have been stored at scales 12.5% apart (#27, found by Codex on #33;
then fixed by padding the black image by hand). From `3a-black.jpeg` as the model returned it,
`register --made-from 3a-white` now gives the committed corners to within 0.11 px.

Each slot then takes its **roll** from its twin's slot (the one whose display centre, carried into
the image, lies nearest the screen): the direction of 12 o'clock through the twin's corners, and the
roll ρ that puts the dark disc's map's 12 o'clock there (solved as in step 3), in place of step 2's
search. Steps 3 and 4 run as usual, so a watch the edit did move or turn a little is still fitted
on its own, and the half-turn guard still runs. As for a searched roll, the guard's high-pass
score is taken at the roll steps 3–4 start from (here the twin's), not at the final one. A slot whose final 12 o'clock lies more than 2
degrees from its twin's is flagged. On the first collection's 3-watch layouts the final rolls stay
within 0.2 degree of the twins' and the corners within 0.8 px of the committed ones, with no hand
correction. On the five-watch ones the rolls stay within about 0.5 degree, but one slot came out
skewed with its roll right and only "the bezel's marks fix the roll poorly" flagged: `5a-black`'s
slot 4, up to 34 px from its twin's corners; it was taken from the twin by hand. The roll check
does not see a wrong shape.

So each slot's **corners** are also compared with its twin's slot's (#43), the twin's carried into
the stored image through the line-up and the frame. Each slot is paired with the twin's slot whose
display centre lies nearest its own, as for its roll, not by number: two watches at nearly the same
x, one above the other, may sort either way in the two layouts (found by Codex on #48), and corners
given by hand may renumber the slots. The pairing must be one to one; when two slots lie nearest the
same twin's slot, or the counts differ, `register` says so and compares nothing. It reports, per
slot, the largest distance between a corner and its twin's, and flags a slot over 10 px. The flag
offers the twin's corners as a `--slot` value, numbered as `--slot` addresses its watch (by the
order the watches were found in, before corners given by hand reorder the slots, and the warning
says so when the two differ; found by Codex on #48), shifted by the mean offset, corner for corner,
of the other slots that lie within 10 px of their twins' (by what the edit moved them), or as they
are when none does; a slot given by hand is neither paired, flagged nor counted. (The shift leaves
out the flagged slot's own screen's move, which the line-up allows up to 10 px; on `5a` the screens
moved up to 7.8 px.) Registered again from the models' images, every black twin's good slots lie
within 0.4 px of their twins' on the 3-watch layouts, and within 4.7 px on the five-watch ones
(`5a-black` 2.8, 2.1, 2.9 and 4.7 px; `5b-black` up to 2.8; `5c-black` and `5d-black` up to 1.1),
while `5a-black`'s skewed slot 4 lies 33.7 px from its twin's and `5c-black`'s slot 3, which the
bezel's marks turn to their 20 degree limit, its 12 o'clock 19.3 degrees from its twin's (flagged
for that too), 60.1 px. 10 px is twice the farthest good slot and a third of the nearest bad one,
and the most a screen may move for the image to count as a twin at all. On both, the offered corners
match, to 0.25 px, the hand fixes committed in #40, which were made the same way (the twin's corners
shifted by the other screens' mean offset); they confirm the arithmetic, not the method.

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
                     and radius, the dark disc's centre and radius, the tick ring's centre and radius,
                     the bezel ring's inner and outer radius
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
- **Release:** a tag `v<version>` on `main` (`.github/workflows/release.yml`) checks that the tag
  is on `main` and matches `pyproject.toml`, lints, runs the tests and `ghg check`, builds the wheel
  and the sdist (refusing files not named after the tag), smoke-tests the installed wheel, and
  attaches both to a **draft** GitHub release. Publishing the draft, with the notes written in the
  release PR, publishes to PyPI by trusted publishing, from the environment `pypi`, which admits
  `v*` tags only: the files of that tag build's own artifact, and only if the release's files have
  the same SHA-256, so that nothing built elsewhere reaches PyPI. A draft, because PyPI cannot take
  a version back; it is published within the artifact's 90 days, or tagged again. Work for a release goes through `dev-<version>`, as in the faces (the
  family's release runbook): its issues are labelled `release:<version>`, every PR targets the
  branch, the release PR is its last, and the owner fast-forwards `main` to it before the tag.
- **CI:** on Linux, for pushes to `main` and `dev-*` and for every pull request: lint, tests,
  `ghg check`, a build of the wheel and the sdist, an install of that wheel followed by `ghg list`
  and a `ghg generate` on a stored layout, and the sdist's own tests against that install. A second
  job runs the tests and `ghg check` on the declared minimums: Python 3.10, Pillow 10.1, numpy 1.24,
  OpenCV 4.8 (#9).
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
- `register`, on synthetic layouts made by warping the reference render with **known affines**
  (so the method can recover them exactly), at scale 0.7 or more, with two watches touching and
  rolls of up to L − 3 either way: the corners found are within 0.5 px of the corners used.
- **The tick-ring anchor**:
  - **The ring decides.** A synthetic layout whose watch is at scale 0.7 or more (the render's
    own ring is too faint to be found at 0.5; see step 3), where the dark disc is grown by 4 px in
    the render (an arc of 90 degrees painted screen-black outside it), while the ring keeps its
    known affine. The final corners are within 0.5 px of that affine turned to step 2's 12
    o'clock (the painted arc lies in the bezel ring step 2 correlates on, and moved the roll by
    0.12 degree in review), and differ from steps 1–2's by more than 1 px. The growth moves steps 1–2's
    corners by about 2.8 to 4.8 px, so the cross-check may flag the slot; the test does not
    depend on it. (A 6 px growth shifts the first estimate by the whole ±5 px search window
    and the ring's peak to its edge: 0.5 to 0.9 px off in review. The owner chose the smaller
    growth over a wider window, which would reach a faint line at r ≈ 221.)
  - **Fallback.** The ring painted screen-black on more than half the rays of one watch: that
    slot keeps steps 1–2's map and is flagged.
- `register` on the stored `4b-white`, the spike's layout: the corners stay within 1.5 px of the
  oracle (`tests/data/4b-white-tick-corners.json`), and none is flagged. The oracle was first
  spike #10's tick-anchored corners, frozen before `4b-white` was re-registered in #14. Those kept
  step 2's roll, about 10 degrees off on slots 1 and 4, so step 4 (#16) moved it. Slots 2 and 3
  moved by about 1 px, slots 1 and 4 by 21 to 32 px at the corners; the owner judges the result by
  eye in the preview:

  | slot | corners |
  |:--|:--|
  | 1 | `[[264.83, 409.4], [546.91, 380.49], [577.86, 688.66], [295.78, 717.57]]` |
  | 2 | `[[664.19, 186.03], [861.55, 201.0], [840.88, 417.75], [643.52, 402.78]]` |
  | 3 | `[[1057.53, 408.0], [1346.93, 431.84], [1323.79, 742.73], [1034.38, 718.89]]` |
  | 4 | `[[1679.67, 250.15], [1879.1, 236.43], [1899.55, 454.08], [1700.12, 467.8]]` |

  This, not the synthetic layouts (whose texture matches exactly), is what tests the half-turn
  guard. A synthetic slot whose step 2 is forced 10 or 12 degrees off tests step 4.
- **A best roll at the window's edge** (#30): a synthetic watch turned past its window (30 under a
  window of ±20, 40 under ±15) is found at the edge, with a start inside it (the hour marks' alias,
  or upright); a slot whose step 2 is forced to an edge 26 degrees off, with a start 3 degrees off
  inside, ends on the true roll and is flagged as matching better inside; one forced 2 degrees off,
  with a start 27 off inside, ends on it from the edge and is flagged as matching better at the
  edge; one forced 12 degrees off, with a start 5 off, ends there unflagged; the report line says
  which start it took. The edge is judged on the 12 o'clock direction, not ρ: on a disc of axes
  180 and 95, at either orientation, 12 o'clock at ±23.001 is at the edge of ±25 and 22.999 is not.
- **Twins** (#30): the same two watches on black, 1.5 times the size, in a taller frame, line up
  with their source (scale, frame, each slot's centre and 12 o'clock), are cut to its frame and
  register to its corners; moved across the line between them, or one of them missing, they are
  not twins; nor is a twin whose source's frame would be under 2000 px wide (a 2000 px source
  and a twin 0.2% smaller: 1996), or whose frame would cut a screen (screens 5 px from the
  source's top, moved −9 and +9 px), which is registered on its own. A twin's roll is taken unsearched, and one 8 degrees off is turned back by step 4 and
  flagged. Through the command line, a taller black twin of a layout registered from a 3000x1500 image is stored with its
  source's corners. A twin's slot whose corners lie up to 10 px from its twin's passes, with that
  distance reported; one beyond is flagged, offered its twin's corners shifted by the mean offset of
  the other slots within 10 px (by none, or by those not given by hand), and through the command
  line (the source's slot moved 15 px) offered a `--slot` value that, given, is taken (#43). Slots
  are paired with their twin's by position: two watches one above the other, at nearly the same x
  and in the other order in the twin, pair crosswise, and corners given by hand that renumber the
  slots leave the watch now numbered 1 paired with its twin's slot 2; slots that do not pair one to
  one (two nearest the same twin's slot, or the counts differing) are not compared (#48). A flagged
  slot renumbered so by corners given by hand is offered a `--slot` value numbered as `--slot`
  addresses its watch, which, given back, fixes that watch and leaves the hand-placed one alone.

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
6. **A homography from two concentric circles, or from one circle and an assumed lens.** Dropped
   after spike #10: the model's circles are not coplanar and too close in radius (centres
   swinging 5 to 15 px), and a drawing has no lens to assume. The drawn tick ring as the affine's
   anchor was chosen instead (owner, 2026-12-08).

## Order of work

1. **Spike: one blank layout, registered on the bezel alone** (#5, run 2026-12-08: the bezel's
   features failed and the ellipse with an upright roll search works; see
   [Registration](#registration)). Its numerical criterion was not met: the ellipse residuals
   (0.36 to 0.74 px at the median, 3.1 px at worst) measure the dark contour's fit, not where the
   display lands, and the display's placement could only be judged by eye. The owner judged the
   filled hero good on 2026-12-08 and passed the spike on that, an exception to the 1.5 px rule
   recorded here. The owner generates `4b-white` with
   a first prompt; registration is tried on it and Heartrate Time's frames are filled in. It
   **passes** if, on every slot of the layout at its full size, the test card's ring sits within
   1.5 px of evenly inside the bezel all the way round, and the owner finds the filled hero
   indistinguishable in sharpness and placement from the hand-fixed one. It also measures the
   device's figures. This settles the one unproven part before anything is built on it. Throwaway
   code.
2. **The package and the fill:** the skeleton, CI, the test card, `list`, `show`, `generate`,
   `devices`, `check`, with the spike's layout as the first stored one.
3. **`register`**, anchored on the tick ring (spike #10, 2026-12-08), re-registering `4b-white`
   with it; and the preview gallery (`list --preview`, the Pages site).
4. **Release 0.1.0**, with `4b-white` as its one layout: the tool does its job, and the wheel carries
   the layouts' images, so installing it needs no Git LFS. Moved ahead of the collection by the
   owner, 2026-12-08. Then, outside this repository: each face's `make hero` can call
   `ghg generate`.
5. **`prompt`** and the template; the owner generates the first collection of layouts
   ([The first collection](#the-first-collection)), each registered, looked at and committed with
   its prompt; released as 0.2.0, since the layouts ship with the version. Then the playbook's hero
   recipe becomes "pick a layout, fill it", and `wkusnierczyk/garmin-watch-faces#55` closes.

Steps only the owner can do: running the prompts in an image model, judging the layouts and the
filled heroes by eye, and setting up publishing to PyPI.

## The first collection

Planned by the owner, 2026-12-08, as layouts of 3, 4, 5 and 6 watches in three variants each, white
and black (24 layouts); settled on 2026-12-14 (below) as **3 and 5 watches**: `3a`, `3b`, `3c` and
`5a`, `5b`, `5c`, `5d`, each on a **white and a black** background, with `4b-white` kept: **15
layouts** (#27).

- **Ids:** `<watches><variant>-<background>`, as `3a-white`, `5c-black`.
- **The variants** (the owner's, 2026-12-09): they differ in how far the watches are turned, so
  that a face can pick a calm or a lively hero.
  - `a`, calm: nearly face-on, roll up to 10, pitch and yaw up to 15;
  - `b`, the family's default: roll 15, pitch 30, yaw 35, scattered;
  - `c`, lively: roll 20, pitch 35, yaw 40, with more depth and more overlap (30%).
  - `d`, the fan (the owner's, 2026-12-14): symmetric, the centre watch the largest and facing
    forward, the others smaller towards the edges and turned slightly outwards; roll up to 5,
    pitch up to 10, yaw up to 25. The first is `5d-white`, from the owner's own image: its slots
    measure 1.71 from largest to smallest, past the prompt's 1.6.

  The arrangement within `a`, `b` and `c` is the model's, described in the prompt; `d` fixes it.
- **How many watches** (the owner's, 2026-12-14): an odd number of watches reads better than an
  even one, so the collection goes on with five-watch layouts, not four- or six-watch ones; five
  is enough. `4b-white`, already released and in use, stays.
- **(call)** A black layout is made from its white twin by an edit in the same model ("replace
  only the background with flat pure black; move nothing"), so the two of a pair show the same
  arrangement. Each watch's position is registered on its own all the same, since an edit may
  move a watch by a few pixels; its frame and its roll come from the white twin, with `made_from`
  naming it ([Twins](#twins), #30). Where the edit does not hold the arrangement, the black one is generated afresh from
  the white one's prompt with the background changed.
- **The five-watch layouts** (2026-12-14): `5a`, `5b` and `5c` from their prompts, `5d-black` an
  edit of `5d-white`'s stored image; every black one registered `--made-from` its white twin, the
  screens lining up within 0.4 to 7.8 px. Two slots were placed by hand. `5c-white`'s slot 3 (the
  middle of the cascade), whose bezel's marks turned it to their ±20 degree limit, 40 degrees off;
  its 12 o'clock taken from the drawn tick and lettering, and `5c-black`'s slot 3 from it. And
  `5a-black`'s slot 4, registered skewed (up to 34 px from its twin's corners, its roll right),
  taken from `5a-white`'s, shifted by the mean offset of the other four screens (under 3 px).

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
3. **The first collection: 15 layouts** ([The first collection](#the-first-collection); 24 as
   first planned).
