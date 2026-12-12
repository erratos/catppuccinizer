# KDE splash screen

[← Back to the README](../README.md) · [Getting started](getting-started.md)

The Plasma splash screen (KSplash, shown after login) is the `contents/splash/`
folder of a look-and-feel package. Any of them can be recoloured: an installed
one by id, a package folder, or an archive of one (`.zip`, `.tar.*`, as
downloaded):

```bash
catppuccinize ksplash --list                           # installed splash screens (* = selected), the KDE Store
catppuccinize gui                                      # Other sources…: browse the KDE Store, click to use
catppuccinize ksplash org.kde.breeze.desktop -a mauve --test
catppuccinize ksplash CachyOS-Nord -f macchiato -a teal --apply
catppuccinize ksplash --restore                        # your previous splash screen
catppuccinize ksplash ~/Downloads/some-splash -m '#3daee9=peach'
```

![KDE splash](../assets/demo-ksplash.png)

```
Breeze (/usr/share/plasma/look-and-feel/org.kde.breeze.desktop)
  QML / SVG colours
    gray       #31363b -> surface1  (x6)
    blue       #3daee9 -> accent  (x6)
    white      #eff0f1 -> text  (x5)
    ...
```

## What is recoloured

| Part | How it is recoloured |
|---|---|
| `Splash.qml` | `"#rrggbb"` / `"#aarrggbb"` strings, `"black"`/`"white"`, `Qt.rgba()` |
| SVG / SVGZ | `fill`, `stroke`, `stop-color`, `color`, as `#rrggbb`, `white` / `black` or `rgb()` / `rgba()`; Plasma's colour-scheme style by role, as in an [icon theme](icons.md#plasmas-colour-scheme) |
| PNG / JPEG | like the [image](images.md) target (keys for flat art, LUT for photos) |
| animated GIF or WebP | every frame, with one mapping detected over the animation (keys, whatever `--method`: `--separation` applies) |
| `contents/previews/splash.png` | the thumbnail shown in System Settings: when it is a still of the animation, it takes the animation's colours and `-m`, so it matches the splash (and `--colours` does not list it on its own) |

QML/SVG colours: grays go to the neutral ramp (`base` … `text`, by lightness),
the most used saturated colour becomes the **accent**, the others the closest
Catppuccin hue; `-m` remaps any of them by name or `#rrggbb`. `--colours`
lists them (QML / SVG colours, then each image and animation) without building
anything; a name applies to every part that has it. The parts are `vector`
(QML / SVG), `animations` and `images`: `-a mauve animations=peach` gives the
animations their own accent ([parts](colours.md#parts-an-accent-each)).

`--method` chooses how the images are recoloured; the QML / SVG colours stay
mapped whatever it is. With a LUT method (`lut`, `lut-accent`, `lutgen`),
`--text-lut` sends them through the same LUT as the images: each colour keeps
its hue, toned down like the photos, instead of becoming a Catppuccin colour
(`-m` does not apply to them then; with `lut-accent`, the dominant hue of the
QML / SVG colours takes the accent).

## Steps

No step needs root. Install, apply and test need a single flavour and accent;
add `--dry-run` to only list what they would copy and run.

### Build (default)

A new look-and-feel package (`themes/catppuccin-<flavor>-<name>[-<accent>][-<suffix>]/`)
containing only the splash screen. As a derived work, its `metadata.json` keeps
the original authors, licence and website (catppuccinizer is added as an
author), and the original licence file is copied when there is one.

### Preview

Nothing is built; only the first flavour and accent are rendered
([previews](colours.md#previews)):

- `--preview` writes the thumbnail System Settings shows
  (`contents/previews/splash.png`) before and after, into `<out>/previews/`;
  without one, the middle frame of the longest animation, or the largest image;
- `--preview-animation` writes the longest animated GIF or WebP, before |
  after, as an animated WebP.

A splash screen moved by its QML only (no image, no animation) has neither:
`--test` shows it.

### Install

`--install` copies it to `~/.local/share/plasma/look-and-feel/`, where
*System Settings → Colours & Themes → Splash Screen* lists it.

### Apply

`--apply` installs, then selects it as the splash screen (`kwriteconfig6`,
`ksplashrc`). The splash screen in use before is remembered (in
`~/.local/state/catppuccinizer/ksplash.json`) for `--restore`.

### Test

`--test` shows the built package in a window (`ksplashqml --test --window`);
it closes by itself, or click it.

### Restore

`--restore` selects the previous splash screen again and removes the packages
catppuccinizer installed. It builds nothing.

## Display settings

`--configure --splash off` shows no splash screen at login (a black screen
until the desktop), as System Settings, Splash Screen, None does; `on` brings
it back, `default` what `ksplashrc` had before (`Engine` of `[KSplash]`,
through `kwriteconfig6`; the value replaced is remembered in
`~/.local/state/catppuccinizer/ksplash-settings.json`). `--configure` alone
prints the current value. It builds nothing and leaves the selected splash
screen as it is.

See `catppuccinize ksplash --help` for all options.
