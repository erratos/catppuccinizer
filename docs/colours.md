# Colours and mapping

[← Back to the README](../README.md) · [Getting started](getting-started.md)

What the options shared by every target mean, and how colours are chosen.

## Shared options

| Option | Meaning |
|---|---|
| `-f, --flavor` | `latte`, `frappe`, `macchiato`, `mocha` (default) or `all`; several can be given |
| `-a, --accent` | accent colour(s) used for colours mapped to `accent` (default: `mauve`), or `all` (the 14 accents: one result per accent for what uses one; `--install` / `--apply` / `--test` need a single one); `PART=ACCENT` for one [part](#parts-an-accent-each) |
| `--accent-rule` | which source colour goes to the accent: `theme` (default), `dominant` or `single` ([accent rule](#which-colour-goes-to-the-accent)) |
| `-m, --map` | `NAME=TARGET …`: change where a source colour goes; repeated `-m` add up |
| `--preview` | only render one before/after image per source, for the first flavour and accent, in `<out>/previews/`, nothing else ([previews](#previews)) |
| `-o, --out` | output folder (`themes/`, `images/` or `luts/` by default) |
| `-s, --suffix` | extra word at the end of the output names (lowercase letters, digits, `-`) |

## Previews

A preview shows the result without building it, for the first flavour and the
first accent given (`-f all -a mauve peach --preview` renders Latte, mauve):
change them to compare. It is written into `<out>/previews/`, and no system
step runs.

| Option | What it renders | Targets |
|---|---|---|
| `--preview` | one image per source: the original on the left, the result on the right (and, with `keys`, [what the detection sees](#separating-colours)) | image, Plymouth (each group of images), Limine (the [boot menu as it will look](limine.md#preview)), ksplash, GRUB (the largest image), icons (a few icons on one sheet) |
| `--preview-animation` | the main animation, before \| after, as an animated WebP that a browser plays | Plymouth (the longest numbered sequence, at its boot speed), ksplash (the longest animated GIF or WebP), image (each animated GIF or WebP) |

The GUI shows them as the **Preview image** and **Preview animation** buttons.
The real thing on screen stays a system step: `--test` (Plymouth: `plymouthd`,
sudo; ksplash: `ksplashqml`, in a window).

## Parts: an accent each

A result is made of parts, each recoloured on its own:

| Target | Parts (main one first) |
|---|---|
| `limine` | `menu` (title and highlighted help in the accent, text in the flavour's `text`), `wallpaper` |
| `plymouth` | each group of images (`animation`, `throbber`, `progress`… biggest first, `ui`), `bar` (the progress bar, when the theme has one) |
| `ksplash` | `vector` (QML / SVG colours), `animations` (with the preview when it is a still of one), `images` |
| `grub` | `text` (`theme.txt` colours), `icons`, `images` |
| `icons` | `icons` (the whole theme: SVG and PNG) |
| `image` | each image, by its file name (`photo` for `photo.jpg`) |

`--colours` lists them, each with what uses the accent. A part takes the
accents given plainly (one result each); `PART=ACCENT` gives it its own,
the same in every result:

```bash
catppuccinize limine --wallpaper wall.png -a mauve wallpaper=peach      # mauve menu, peach wallpaper
catppuccinize limine --wallpaper wall.png -a mauve blue wallpaper=peach  # two results, both peach walls
catppuccinize plymouth glow -a mauve throbber=green bar=red
```

The output name carries the accent of the main part that uses one, then
`-<part>-<accent>` for each other part whose accent differs:
`catppuccin-mocha-limine-mauve-wallpaper-peach`. A part that does not use the
accent (a wallpaper recoloured with `lut`) keeps no accent of its own, and the
command says so. The progress bar of Plymouth follows the accent; with
nothing mapped to the accent it takes the theme's main colour.

## Output names

Every command names what it writes the same way:

```
catppuccin-<flavor>-<source>[-<accent>][-<suffix>]
```

`<source>` is what was recoloured (image file name, theme, splash screen,
`limine`, `lut`…) in lowercase letters, digits and `-` (`My Wall.jpg` →
`my-wall`). The accent only appears when the output uses it, so a photo
recoloured with the `lut` method gives one file per flavour. Examples:
`catppuccin-mocha-wall.jpg`, `catppuccin-mocha-rings-2-mauve/`,
`catppuccin-mocha-limine-peach/`, `catppuccin-mocha-lut.cube`.

Several images never share a name: when two have the same one, the extension
is added (`a.png`, `a.jpg` → `a-png`, `a-jpg`), else the folders that tell
them apart (`x/a.png`, `y/a.png` → `x-a`, `y-a`). That name is also the part
`-a NAME=ACCENT` gives an accent to (`--colours` lists them). An image given
twice (on its own and in its folder) is recoloured once.

`--names` lists what a command would write, without writing anything, and
marks what already exists (a build replaces it); `--json` for JSON:

```bash
catppuccinize image ~/Pictures/walls -f latte mocha --names
```

It analyses what it must to know whether the accent is used (like
`--colours`). The GUI shows the same list under the *Command* box.

## Flavours

![flavours](../catppuccinizer/assets/options-flavors.jpg)

Latte is the light flavour: its palette spans from dark text to a light
background and its accents are more saturated, so results stay brighter and
more colourful. Frappé, Macchiato and Mocha are progressively darker and
softer.

## Colour targets

A colour can be sent to any Catppuccin colour of the flavour:

- the 14 accents: `rosewater`, `flamingo`, `pink`, `mauve`, `red`, `maroon`,
  `peach`, `yellow`, `green`, `teal`, `sky`, `sapphire`, `blue`, `lavender`;
- the neutrals, from light to dark (in Mocha): `text`, `subtext1`, `subtext0`,
  `overlay2`, `overlay1`, `overlay0`, `surface2`, `surface1`, `surface0`,
  `base`, `mantle`, `crust`;
- `accent`: whatever is passed with `-a`. One output is produced per accent,
  so `-a all` gives 14 variants.

## Which method, and does the accent count?

Each target recolours in its own way, so `-a` and `-m` do not always have an
effect:

| Target | Method (default) | Why | Accent (`-a`) used | `--map` (`-m`) used |
|---|---|---|---|---|
| `plymouth` | always `keys` (no `--method`) | boot themes are flat art; colours are detected at each run | when a colour goes to `accent` ([which one](#which-colour-goes-to-the-accent)); the progress bar follows it (`-a bar=ACCENT` for its own) | yes |
| `image` | `auto`: `keys` or `lut` | `keys` when the detected colours rebuild the image (fit error under 6), a plain background covers at least 35 % of it and its edges are crisp; `lut` otherwise. `auto` never picks `lut-accent` or `lutgen` | `keys`: when a colour goes to `accent` ([which one](#which-colour-goes-to-the-accent)). `lut-accent`: the dominant hue. `lut`, `lutgen`: never | `keys` only |
| `image` (SVG) | vector, colours replaced in the file (Plasma's colour-scheme style by role); `lut`, `lut-accent`, `lutgen`: every colour through the LUT | nothing is rasterised | when a colour goes to `accent` ([which one](#which-colour-goes-to-the-accent)) or a colour-scheme class does (`Highlight`); `lut-accent`: the dominant hue | yes, except with a LUT |
| `limine` | menu: fixed colours; wallpaper: `auto`, like `image` | | always, for the menu (branding and highlighted help); the wallpaper as for `image` | wallpaper, with `keys` |
| `ksplash` | QML / SVG colours replaced (`--text-lut` with a LUT method: through the LUT); images `auto`, like `image`; animations `keys` | | when a QML / SVG colour or an image recoloured with `keys` goes to `accent`; `--text-lut` with `lut-accent`: the dominant hue of the QML / SVG colours | everywhere, except what goes through a LUT |
| `grub` | `theme.txt` colours replaced (`--text-lut` with a LUT method: through the LUT); images `auto`, like `image` | | when a `theme.txt` colour or an image recoloured with `keys` goes to `accent`; `--text-lut` with `lut-accent`: the dominant hue of the text colours | everywhere, except what goes through a LUT |
| `icons` | `auto`: SVG colours replaced, each by its own rule; PNG like `image`. `lut`, `lut-accent`, `lutgen`: the SVG through the LUT too | | table: when the theme has a folder icon of its own colours (they go to the accent), or a colour-scheme style with `Highlight` / `Accent`; `lut-accent`: the folder's hue | with the table, except PNG recoloured with a LUT |
| `lut` | `lut` (or `lutgen`; `keys`, `lut-accent` are refused) | it writes the LUT itself, without an image to find a dominant hue in | never | never |

When the accent is not used, a single result is written per flavour (no
`-<accent>` in its name). If you passed `-a` and it has no effect, the command
says so:

```
photo.jpg: lut (fit error 44.5, background 0%, sharpness 0.87)
  note: accent ignored by the lut method (--method lut-accent uses it)
logo.png: keys (fit error 0.0, background 94%, sharpness 0.99)
  ...
  note: accent ignored as no colour is mapped to accent (map one with -m NAME=accent)
```

`--map` is reported the same way (`note: --map is ignored by the lut method`).
To give the accent to a photo, use `--method lut-accent` (its dominant hue
takes the accent); on flat art, `--method keys` and map a colour to it
(`-m white=accent`). The [graphical interface](gui.md) dims the accents when
the chosen method cannot use them.

## Which colour goes to the accent

Each source colour goes to the closest Catppuccin colour; one of them, at
most, goes to the accent (`-a`) instead. `--accent-rule` says which, for the
images recoloured with `keys` (animations included) and the colours written
in text files (QML, SVG, `theme.txt`). A photo recoloured with a LUT has no
source colour to choose from; `-m` still changes any colour afterwards.

| Rule | Image (`keys`) | Text (QML, SVG, `theme.txt`) |
|---|---|---|
| `theme` (default) | a colour alone goes to the accent; with several, none | the most used saturated colour |
| | in a theme that has both (ksplash, GRUB, a TOML target with a text part): an image colour the same as a text colour that goes to the accent goes to it too | |
| `dominant` | the most present saturated colour, also among several | the most used saturated colour |
| `single` | a colour alone; with several, none | the only saturated colour; with several, none |

So `theme` changes nothing for an image alone (`image`, the wallpapers,
Limine, Plymouth), and keeps a theme's logo and its text in the same colour.
`dominant` makes the accent recolour the main colour of an image of several
colours (a wallpaper turns to the accent); `single` keeps a text of several
colours in its own hues, the accent changing nothing there. Plymouth's UI
group (the password box) never goes to the accent.

The [graphical interface](gui.md) shows the rule under the accents only when
the rules give different results for the source chosen; with
`--colours`, the command says when the rule given changes nothing.

When a theme's image colour and a different text colour both go to the
accent (a white spinner and blue text in a splash screen), they end up the
same: text drawn over that image may no longer read. The command and
`--colours` add a note; look at it with `--preview` (or `--test`) and change
one with `-m` if needed:

```
  images/spin.gif: 3 frames
    white      #ffffff -> accent
    note: #ffffff and the text colour #3daee9 both go to the accent: check that text over it still reads (--preview), or change one with -m
```

## Automatic detection

The original colours are detected and given a name (`white`, `blue`,
`blue-2`, `orange`…). The tool prints them with the colour each one goes to:

```
angular: background #000000
  blue       #0129aa -> blue  (24%)
  orange     #ff8800 -> peach  (19%)
  ...
```

In short: whites and grays go to `text` (or the neutral ramp, by lightness),
each hue to the closest Catppuccin colour, and a design made of a single
colour goes to `accent` (see [which colour goes to the accent](#which-colour-goes-to-the-accent)). Anti-aliasing, glow, shading and transparency are
preserved.

### What is a gray

A colour is a gray when its HSV saturation is under 0.25, when it is near
black, or when its Oklab chroma is under `--gray-chroma` (0.04 by default). The
last one catches the slightly bluish grays themes draw backgrounds, shadows and
emblems in (slates such as `#313244` or `#1b2030`): colourful enough in HSV to
go to blue, they go to the neutrals instead. It works the same for every target
that maps colours: the keys method of images, animations and Plymouth, the
colours written in text files (QML, SVG, `theme.txt`) and icon themes. Raise it
to send more tinted grays to the neutrals; `--gray-chroma 0` keeps their hue. A
LUT has no source colours: it does not apply there.

## Separating colours

An element that has no source colour of its own is rebuilt from its
neighbour's, with little intensity: it fades into the background or takes the
wrong colour. Typically a yellow sun on an orange sky, next to white clouds
that are far more contrasted, or a shape darker than the background.
`--separation` (0 to 1, `keys` only) sets how the colours are told apart:

- higher keeps faint and small colours apart and, above the default (`0.5`),
  also finds colours **darker than the background**;
- lower merges close colours into fewer source colours.

![--separation](../catppuccinizer/assets/options-separation.jpg)

The default is the detection as it has always been. With `--preview`, a
picture recoloured with `keys` gets a third panel that shows what `keys` sees:
each source colour in its own plain colour (named in the corner), as bright as
the pixel is made of it, black for the background. A part shown in its
neighbour's colour, or dark, has no colour of its own. `--colours` lists the
colours of the chosen setting. With `auto`, more colours also rebuild a
picture better, so `keys` may be picked where `lut` was.

### Adding a missing colour

Instead of (or as well as) raising the setting, add the colour yourself: a
`#rrggbb` that `-m` does not find among the source colours becomes a source
colour of its own.

```bash
catppuccinize image poster.png --method keys -m '#fad23c=yellow'
```

In the [graphical interface](gui.md#parts-and-remapping-a-colour), click it in the
original image of a preview.

## Manual mapping

To see the names first, `--colours` lists the colours `-m` can remap and
exits, without writing anything (no output folder):

```bash
catppuccinize plymouth /usr/share/plymouth/themes/glow --colours
```

```
glow / progress: keys, background transparent (33 images)
    progress.white  #ffffff -> accent  (100%)
glow / throbber: keys, background transparent (20 images)
    throbber.white   #ffffff -> text  (87%)
    throbber.yellow  #f9a905 -> yellow  (13%)
glow / ui: keys, background transparent (4 images)
    ui.white  #ffffff -> text  (100%)
```

Each line is a name `-m` accepts (with its group when there are several),
the source colour, its current target (after the `-m` already given) and its
share. A source that cannot be remapped says why (`photo.jpg: lut (no remap:
the lut method uses no source colours)`); with `--method auto`, the method
shown is the one a run would use. `--json` prints the same list as JSON.
`lut` has no source colours, so it has no `--colours`.

`-m` takes those names, or a `#rrggbb` source colour:

```bash
catppuccinize plymouth ~/Downloads/plymouth-themes-master/pack_4/rings_2 -m pink=mauve green=peach blue=lavender
catppuccinize image logo.svg -m '#3daee9=peach'
catppuccinize plymouth /usr/share/plymouth/themes/glow \
    -m throbber.white=accent ui.white=lavender      # per group of images (Plymouth)
```

Quote `#…` values in the shell. Repeated `-m` options add up instead of the
last one winning.

## How it works

- **Detection** (per image group): on ~24 images, the background is the most
  common border colour (or none for transparent images); the pixels far enough
  from it (half the distance of the most contrasted ones, by default) are split
  into grays and hues, hue clusters are found from histogram peaks (plus extra
  centres for spread-out rainbows), and each cluster's brightest pixels give
  its source colour. A colour must cover a few percent of these pixels, and at
  most 8 are kept; `--separation` moves all these thresholds together.
- **Recolouring**: every pixel is modelled as `background + t × (source −
  background)`. For each pixel the source colour and intensity `t` that explain
  it best are found, then it is rebuilt as `base + t × (target − base)`.
  Single-colour themes are stored as indexed PNGs whose palette is the exact
  `base → target` ramp (lossless). Transparent images keep their alpha channel.
- **Images, LUT method**: a 33³ colour look-up table built in Oklab. Each
  colour's lightness is mapped onto the flavour's neutral ramp (`crust` →
  `text`) and blended with the original (`--keep-lum`); its hue goes to a soft
  mix of the nearest accents (`--smooth`), in proportion to its original
  chroma (fully from `--chroma` on), so grays stay neutral and saturated
  colours become Catppuccin accents; dark colours get less of the accent
  (`--dark-fade`), so shadows do not glow.
- **lutgen method**: `lutgen generate` builds a Hald CLUT from the flavour's 26
  colours with the chosen algorithm. catppuccinizer reads it back as a cube and
  applies it with trilinear interpolation, like its own LUT. The table is
  generated once per flavour and set of options.
- **Limits**: where two colours blend (overlapping lines, gradients between
  hues) a pixel is attached to one of them; very photographic themes keep their
  shapes but lose subtle hue variations. A faint, small or darker element can
  be missed: see [Separating colours](#separating-colours).
