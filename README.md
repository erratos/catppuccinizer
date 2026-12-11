# catppuccinizer

Recolour your boot chain and desktop with [Catppuccin](https://catppuccin.com)
(Latte, Frappé, Macchiato, Mocha). The original colours are **detected
automatically** and mapped to the palette; anti-aliasing, glow, shading and
transparency are preserved, and any colour can be remapped by hand.

![before / after](assets/other-themes.png)

## What it recolours

| Command | What | Guide |
|---|---|---|
| `catppuccinize image` | images: wallpapers, photos, flat art, SVG logos | [Images](docs/images.md) |
| `catppuccinize plymouth` | boot splash themes: yours, or downloaded ones such as the 80 of [adi1090x](https://github.com/adi1090x/plymouth-themes) | [Plymouth](docs/plymouth.md) |
| `catppuccinize limine` | the Limine boot menu, with its wallpaper | [Limine](docs/limine.md) |
| `catppuccinize wallpaper` | the KDE Plasma desktop wallpaper, recoloured and set | [Wallpaper](docs/wallpaper.md) |
| `catppuccinize lockscreen` | the KDE Plasma lock screen wallpaper, recoloured and set | [Wallpaper](docs/wallpaper.md#lock-screen) |
| `catppuccinize login` | the Plasma login screen (plasmalogin) wallpaper, recoloured and set | [Wallpaper](docs/wallpaper.md#login-screen) |
| `catppuccinize ksplash` | the KDE Plasma splash screen shown after login | [KDE splash](docs/ksplash.md) |
| `catppuccinize icons` | icon themes (Papirus, Breeze…), the one in use by default | [Icon themes](docs/icons.md) |
| `catppuccinize grub` | GRUB themes (`theme.txt`, images, icons) | [GRUB](docs/grub.md) |
| `catppuccinize lut` | a colour table (`.cube`, Hald CLUT) for ffmpeg, GIMP, OBS… | [LUT export](docs/lut.md) |

## Quick start

```bash
pipx install git+https://github.com/erratos/catppuccinizer.git
```

```bash
catppuccinize image ~/Pictures/wall.jpg -f macchiato     # -> ./images/
sudo catppuccinize plymouth -a mauve --test              # your boot splash, shown without rebooting
```

`-f` picks the flavour (default: mocha), `-a` the accent colour (default:
mauve; `-a all` for one result per accent), `--preview` writes a
before/after image instead of the result (`--preview-animation`: the animation
of a boot splash or of an animated GIF / WebP, as an animated WebP). Nothing is installed on your system
unless you pass `--install` or `--apply` (`--dry-run` lists what they would
change, `--restore` undoes them). Apart from the theme, `--configure` sets how
it is shown (Limine's timeout and resolution, Plymouth's delay, GRUB's
resolution…): `sudo catppuccinize limine --configure` prints the current values.

Every command names its outputs `catppuccin-<flavor>-<source>[-<accent>][-<suffix>]`
([output names](docs/colours.md#output-names)).

Prefer clicking? `catppuccinize gui` opens the [graphical interface](#graphical-interface).

**New here?** Follow the [getting started guide](docs/getting-started.md).

Ready-made themes built with the tool (Plymouth, KDE splash screens, Limine,
images) are published in [catppuccinized-themes](https://github.com/erratos/catppuccinized-themes).

## Graphical interface

```bash
catppuccinize gui
```

opens a page in your browser with everything the command line does, one tab
per target. It is served by catppuccinizer itself on `127.0.0.1`: nothing
leaves your computer, nothing more to install.

![the graphical interface](assets/gui.png)

- **Source**: the wallpapers and themes installed on your system (the one in
  use marked), any file or folder (or drop images on the page), or the web:
  Wallhaven, Gnome-look, the KDE Store and adi1090x's themes are searched and
  downloaded right in the page.
- **Colours**: click a flavour and an accent, and the page itself takes them.
  The colours found in the source are listed before any run: click one to send
  it elsewhere (`-m`), or pick one in a preview.
- **Method**: one button per method (*flat art*, *photos*…), with only the
  settings of the one chosen; with `auto`, those of the method it picked for
  your image come first.
- **Options**: every option of the target, each with a **?** that explains it
  and, for the colour options, a picture comparing their values. Those without
  effect with the current choices are greyed, with the reason.
- **Live preview**: an image is shown recoloured as you move the options; drag
  across it to compare with the original.
- **Run**: *Preview image*, *Preview animation* (a boot splash or an animated
  picture, played in the page), *Build* (into `catppuccinizer/` in your Pictures folder, unless you
  choose another), then *Install*, *Apply*, *Test*, *Restore* for the targets
  that change the system, in a *System* tab of their own (marked *sudo* when
  they ask for your password), each confirmed after a dry run that lists what
  it would change; the password for `sudo` is asked by a graphical prompt.
  There too, a *System settings* card shows and changes how the theme is
  displayed (timeout, resolution, delay…).
- **Guided**: each card says whether it is ready or what it lacks, and the
  top of the right column what to do next (*Preview image or Build*, then
  *Ready to install*).
- **Show all settings**: one switch unfolds everything, every option on
  screen, the ones that do not count now greyed with the reason.
- **Command**: the files *Build* would write are listed as you go, and the
  exact `catppuccinize …` line the page runs is one click away (*Equivalent
  command*): copy it to script the same thing.

More in the [GUI guide](docs/gui.md).

## Documentation

- [Getting started](docs/getting-started.md): install and first steps
- [Graphical interface](docs/gui.md): `catppuccinize gui`
- [Colours and mapping](docs/colours.md): shared options, colour names, `-m`, how it works
- [Images](docs/images.md): photo vs flat art, SVG, built-in `lut` vs lutgen,
  every option shown side by side
- [Plymouth](docs/plymouth.md) ·
  [Limine](docs/limine.md) · [Wallpaper](docs/wallpaper.md) · [KDE splash](docs/ksplash.md) · [Icon themes](docs/icons.md) · [GRUB](docs/grub.md) ·
  [LUT export](docs/lut.md)
- [Architecture](docs/architecture.md): code layout, core API, writing a new target
  (in Python, or in TOML for a theme folder)

## Requirements

Python 3.11+ with `numpy` and `Pillow`. Optional:
[lutgen](https://github.com/ozwaldorf/lutgen-rs) for the
[`lutgen` method](docs/images.md#lutgen-method), `rsvg-convert` for SVG
previews.

## Credits & licence

- Original animations and scripts: [Aditya Shakya (@adi1090x)](https://github.com/adi1090x/plymouth-themes), GPL-3.0.
- Colours: [Catppuccin](https://github.com/catppuccin/catppuccin).
- This project is released under the GPL-3.0, like the original themes.
  Not affiliated with the official [catppuccin/plymouth](https://github.com/catppuccin/plymouth) port.
