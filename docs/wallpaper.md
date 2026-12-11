# Desktop and lock screen wallpapers

[← Back to the README](../README.md) · [Getting started](getting-started.md)

`wallpaper` recolours the wallpaper of the KDE Plasma desktop, and sets it;
`lockscreen` does the same for the lock screen. Both work alike: what follows
is said of `wallpaper`, the [lock screen](#lock-screen) section says what
differs.

```bash
catppuccinize wallpaper --list                     # the wallpaper of each screen now, your wallpaper folders
catppuccinize wallpaper --preview                  # the current wallpaper, before | after
catppuccinize wallpaper -f macchiato -a teal --apply
catppuccinize wallpaper ~/Pictures/wall.jpg -f mocha --apply
catppuccinize wallpaper --restore                  # the wallpapers you had before
```

## Source

The source is an image, or `current` (the default): the wallpaper each screen
shows now, which Plasma gives over D-Bus (`busctl`). A wallpaper that is a KDE
wallpaper package (a folder with `contents/images/`) gives its largest image.
A screen that shows something else than an image (a slideshow, the picture of
the day, a plain colour) cannot be recoloured: the command says so, and an
image must be given.

Once a recoloured wallpaper is set, `current` is still the original one (as
`--apply` remembered it), so another flavour or accent recolours the original,
never a recolour.

The image is recoloured like the [image](images.md) target: keys for flat art,
the LUT for photos, `--method`, `-m` and the other options alike; an animated
GIF or WebP stays animated. `--colours` lists its colours.

## Steps

No step needs root. Install and apply need a single flavour and accent; add
`--dry-run` to only list what they would copy and run.

- **Build** (default): `wallpapers/catppuccin-<flavor>-<name>[-<accent>][-<suffix>].<ext>`.
- **Preview**: before | after into `wallpapers/previews/` (`--preview`; an
  animation: `--preview-animation`).
- **Install**: copies the result to `~/.local/share/wallpapers/`, where
  Plasma's wallpaper settings list it. The wallpaper never points into the
  output folder: emptying or moving it changes nothing.
- **Apply** (installs first): sets it at once, screen by screen, as the
  wallpaper settings would. An image given goes to every screen; `current`
  gives each screen its own wallpaper recoloured. The wallpaper each screen
  had is remembered (`~/.local/state/catppuccinizer/wallpaper.json`).
- **Restore**: sets the remembered wallpapers again, screen by screen (a screen
  that showed a slideshow or the picture of the day gets that back), and
  removes the installed results.

## Lock screen

```bash
catppuccinize lockscreen --list                    # the lock screen's wallpaper now
catppuccinize lockscreen -f mocha -a peach --apply
catppuccinize lockscreen --restore
```

- `current` is the lock screen's wallpaper, read from `kscreenlockerrc`
  (`[Greeter][Wallpaper][org.kde.image][General]`, `Image`); a lock screen set
  to another wallpaper plugin (`WallpaperPlugin` in `[Greeter]`) cannot be
  recoloured.
- **Install** copies the result to
  `~/.local/share/wallpapers/catppuccinizer-lockscreen/`: a folder of its own,
  so the desktop's results and the lock screen's never replace each other.
- **Apply** writes `Image` and `PreviewImage` (and `WallpaperPlugin`) with
  `kwriteconfig6`, as System Settings does; it is seen the next time the
  screen locks.
- **Restore** writes back the values it found, and removes a key that was not
  set (`WallpaperPlugin` usually).
