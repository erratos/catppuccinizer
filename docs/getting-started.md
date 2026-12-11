# Getting started

[← Back to the README](../README.md)

A ten-minute tour: install the tool, recolour a wallpaper, then try a boot
splash without rebooting. Nothing here touches your system until you ask for
it with `--install` or `--apply`.

## 1. Install

You need Python 3.11+ (with `numpy` and `Pillow`, installed automatically by
pipx) and `git`.

```bash
pipx install git+https://github.com/erratos/catppuccinizer.git
```

No pipx? `pip install --user git+https://github.com/erratos/catppuccinizer.git`,
or clone the repository and run `./catppuccinize` from it.

Check that it works:

```bash
catppuccinize --help
```

## 2. Two words to know

[Catppuccin](https://catppuccin.com) comes in four **flavours**, from light to
dark: `latte`, `frappe`, `macchiato`, `mocha`. Pick one with `-f` (default:
`mocha`).

Each flavour has 14 **accent** colours (`mauve`, `blue`, `peach`, `green`…).
Pick the one you like with `-a` (default: `mauve`); `-a all` makes one result
per accent, to compare them.

![flavours](../catppuccinizer/assets/options-flavors.jpg)

That is all you need for most commands.

## 3. Recolour a wallpaper

```bash
catppuccinize image ~/Pictures/wall.jpg
```

The result lands in `./images/catppuccin-mocha-wall.jpg`. The tool decides
on its own whether your image is flat art or a photo, and treats it
accordingly.

Want to see it before building? `--preview` only writes a side-by-side image
(before | after), for the first flavour and accent given:

```bash
catppuccinize image ~/Pictures/wall.jpg -f macchiato --preview
```

Look in `./images/previews/`; change `-f` or `-a` to compare.

## 4. Try a boot splash (Plymouth)

Plymouth draws the animation shown while your computer boots. The tool
recolours the one you use, an installed one by name (`catppuccinize plymouth
--list` shows them, and web pages to download more from), or any theme folder.
To try one of the 80 animations of
[adi1090x/plymouth-themes](https://github.com/adi1090x/plymouth-themes), pick
it in the GUI (`catppuccinize gui`, *Other sources…*), or, on that page,
*Code → Download ZIP*, extract it in `~/Downloads`, then:

```bash
sudo catppuccinize plymouth ~/Downloads/plymouth-themes-master/pack_4/rings_2 -a mauve --test
```

`--test` shows the result for 10 seconds, right now, without rebooting. If you
like it, make it your boot splash:

```bash
sudo catppuccinize plymouth ~/Downloads/plymouth-themes-master/pack_4/rings_2 -a mauve --apply
```

`--apply` copies the theme into `/usr/share/plymouth/themes/` (that is
`--install`), makes it the default and rebuilds the initramfs: you will see it
at the next boot. `sudo catppuccinize plymouth --restore` brings your previous
theme back, and `--dry-run` lists what any of them would change without
doing it (keep `sudo`: the steps may need to read system files).

If `sudo` says *command not found* (pipx installs into `~/.local/bin`, which
sudo does not search), use `sudo "$(command -v catppuccinize)" …`.

## 5. Not happy with a colour?

When it recolours something, the tool prints the colours it found and where
each one goes:

```
Rings 2 [script]
  progress (270 images, background #000000)
    blue       #32bcff -> sapphire  (46%)
    green      #8cff4a -> green  (32%)
    pink       #ff42a5 -> pink  (22%)
```

Use those names with `-m` to send a colour elsewhere:

```bash
sudo catppuccinize plymouth ~/Downloads/plymouth-themes-master/pack_4/rings_2 \
    -m pink=mauve green=peach blue=lavender --test
```

The list of colour names you can use is in [Colours and mapping](colours.md).

## Where to go next

- [Plymouth](plymouth.md): any theme folder, `-status` variants, installing by hand;
- [Images](images.md): wallpapers and logos, methods for photos vs flat art, SVG, lutgen;
- [Limine](limine.md): boot menu colours;
- [KDE splash screen](ksplash.md): the splash shown after login;
- [Icon themes](icons.md): Papirus, Breeze… recoloured as a whole;
- [GRUB](grub.md): GRUB themes;
- [LUT export](lut.md): use the same colours in ffmpeg, GIMP, OBS…;
- [Colours and mapping](colours.md): every colour name and how detection works.

Every command also has its own help: `catppuccinize <target> --help`.
