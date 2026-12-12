# Icon themes

[← Back to the README](../README.md) · [Getting started](getting-started.md)

An icon theme (a folder with `index.theme`: Papirus, Breeze, candy-icons…) is
recoloured as a whole: the one in use by default, an installed one by name, or
a theme folder.

```bash
catppuccinize icons --list                             # installed icon themes (* = in use)
catppuccinize icons --preview                          # the theme in use: a few icons before / after
catppuccinize icons Papirus-Dark -f mocha -a lavender
catppuccinize icons candy-icons --colours              # its colour table, the PNG icons
catppuccinize icons breeze-dark -m '#da4453=maroon'
```

```
Papirus-Dark (/usr/share/icons/Papirus-Dark)
  69959 SVG icons, 7174 colours; Plasma's colour-scheme style (Highlight, NegativeText, …)
    white      #ffffff -> text  (x63331)
    ...
  built on Papirus (beside it): recoloured with it
  the result: 142 MB in 69961 files and 47834 links (about 328 MB on disk)
```

## What is recoloured

| Part | How it is recoloured |
|---|---|
| SVG / SVGZ icons | stay vector: every colour written in them (`fill`, `stroke`, `stop-color`…, as `#rrggbb`, `white` or `rgb()`) is replaced, **each colour by its own rule**: a colour gives the same result in every icon, and `-m` changes it everywhere |
| Plasma's colour-scheme style | the `<style id="current-color-scheme">` of an icon (most symbolic and action icons): each class gets the Catppuccin colour of its role (below) |
| PNG icons | like the [image](images.md) target (`--method`: keys for flat art, LUT for photos), the colours found taking the rule of the SVG: the same colour, the same Catppuccin colour |
| links | stay links: an icon theme names the same icon many times (Papirus: 44 000 links) |

The rule is that of text colours: grays go to the neutral ramp
(`base` … `text`, by lightness), the other colours to the closest Catppuccin
hue. A gray is also a colour of an Oklab chroma under `--gray-chroma` (0.04
by default, as for every target: [what is a gray](colours.md#what-is-a-gray)):
icon themes draw shadows and emblems in slightly bluish grays (Papirus:
`#313244`, the emblems of its Catppuccin folders) that the HSV saturation alone
takes for blue; `--gray-chroma 0` keeps that rule. **The accent** is the colour of the theme's folder icon (`places/folder.svg`,
its link followed: in Papirus, the folder colour chosen with `papirus-folders`):
exactly its colours, each one as a shade of the accent, lighter or darker as it
was, so the back, the front and the emblem of a folder stay apart. A theme
whose folder icon is drawn in Plasma's colour-scheme style (Breeze) sends no
colour of its own to the accent; a theme without a folder icon (klassy: it takes
breeze's) sends the most used saturated colour. `--accent-rule dominant` uses
that rule in every theme ([which colour goes to the
accent](colours.md#which-colour-goes-to-the-accent)).

No icon is read before writing, but those beside the folder icon (its
colours). `--colours` reads them all and lists the 60 most used colours of the
theme and those of the accent (Papirus has 7 174); `-m` takes any colour by its
`#rrggbb`, or one listed by its name (`blue-3`: the theme is then read first,
as with `--accent-rule dominant` and for a theme without a folder icon).

### Methods

`--method` chooses how the whole theme is recoloured, SVG and PNG:

| `--method` | SVG icons | PNG icons | Accent |
|---|---|---|---|
| `auto` (default) | the rule above | `keys` or `lut`, image by image | the folder's colours |
| `keys` | the rule | `keys` | the folder's colours |
| `lut` | every colour through the colour table of photos (`--keep-lum`, `--smooth`, `--chroma`, `--dark-fade`): each hue stays near its own, toned down; Plasma's style too | `lut` | none: one result per flavour |
| `lut-accent` | as `lut`, the hues around the folder's (or, without one, the theme's dominant hue) to the accent | `lut-accent` | the folder's hue |
| `lutgen` | as `lut`, a table made by lutgen | `lutgen` | none |

The rule gives bright pastel colours and folders in the accent, but two close
colours may become the same one; a LUT keeps the theme's own colours apart
(Breeze's folders stay blue), darker and duller. `-m` works with `auto` and
`keys` only.

### Plasma's colour scheme

Plasma draws the colour-scheme style of an icon in the colours of its colour
scheme, whatever the file says: with a Catppuccin colour scheme, those icons are
Catppuccin already. GTK applications (Firefox, GIMP, GTK file dialogs) use the
same icon theme but draw the file as written: the result gives them the colours
of the role of each class, as the Catppuccin colour schemes do.

| Class | Colour |
|---|---|
| `Text`, `ViewText`, `ButtonText` | text |
| `Background`, `ViewBackground` | base |
| `ButtonBackground` | surface0 |
| `Highlight`, `Accent`, `*Focus`, `*Hover` | the accent |
| `PositiveText` / `NeutralText` / `NegativeText` | green / yellow / red |

Another class keeps its colour.

## A theme built on another

Papirus-Dark and Papirus-Light hold only their small icons; their larger sizes
are links to `../Papirus`. Such a theme is recoloured with the one it is built
on: a result is then two folders, side by side, the links of one leading into
the other:

```
themes/
├── catppuccin-mocha-papirus-dark-mauve/
│   ├── 16x16/ …                                  recoloured
│   └── 64x64 -> ../catppuccin-mocha-papirus-mauve/64x64
└── catppuccin-mocha-papirus-mauve/               Papirus, recoloured
```

`Inherits=` keeps its value (breeze-dark, hicolor): the icons the theme does not
have come from there, as they are.

## Build

A new icon theme per flavour (and accent, when it is used):
`themes/catppuccin-<flavor>-<name>[-<accent>][-<suffix>]/`. Its `index.theme`
gets its own name (*Papirus-Dark Catppuccin Mocha Mauve*; the translations of
the old name are left out), and `X-Catppuccinizer-Source=` the theme it was made
from: when the theme in use is a result, `catppuccinize icons` recolours that
one. GTK's `icon-theme.cache` and Breeze's `breeze-icons.rcc` (its icons a second
time, in a binary form) are left out.

The size is said before anything is written: a result of Papirus is 142 MB in
70 000 files (about 330 MB on disk), and `-f all -a all` makes 56 of them.
Building Papirus-Dark with Papirus takes about 17 s.

## Steps

No step needs root. Install and apply need a single flavour and accent; add
`--dry-run` to only list what they would copy and run.

```bash
catppuccinize icons Papirus-Dark -a lavender --apply
catppuccinize icons --restore                          # your previous icon theme
```

### Install

`--install` copies the result to `~/.local/share/icons/`, where *System
Settings → Colours & Themes → Icons* lists it. A theme built on another is
installed with it, the two folders side by side, the links kept.

### Apply

`--apply` installs, then selects it with Plasma's `plasma-changeicons`, as
System Settings does: `kdeglobals`, the running applications, and the icon
theme of GTK applications (`~/.config/gtk-3.0/settings.ini`, `gtk-4.0`,
`~/.gtkrc-2.0`). The icon theme in use before is remembered (in
`~/.local/state/catppuccinizer/icons.json`) for `--restore`.

### Restore

`--restore` selects the previous icon theme again and removes the themes
catppuccinizer installed. It builds nothing.

## Preview

`--preview` draws a few icons of the theme (folder, home, downloads, trash,
common applications, actions) before (top) and after (bottom), on the flavour's
`base`, for the first flavour and accent, into `themes/previews/`, without
building the theme. It needs `rsvg-convert` (librsvg).

## Sources

`--list` shows the icon themes of `~/.local/share/icons` and `/usr/share/icons`
(not cursor themes, nor `hicolor`, the fallback every theme inherits). Other
themes: the [KDE Store](https://store.kde.org/browse?cat=132). Unpack the archive
yourself (`tar xf`), then give its folder: an archive given as a source loses its
links, which an icon theme is made of.
