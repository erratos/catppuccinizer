"""Icon theme target: recolour a freedesktop icon theme (a folder with index.theme).

The whole theme is read as one: every SVG / SVGZ counted together gives a single
colour table (a colour gives the same result in every icon, -m applies to the whole
theme); the colours of its folder icon go to the accent. Plasma's colour-scheme
style of an icon (<style id="current-color-scheme">) is not counted: each of its
classes gets the colour of its meaning (core.mapping.CLASS_ROLES), as Plasma does at
load with the colour scheme, so GTK applications show the same. PNG icons are
recoloured as the images of a theme folder (auto: keys or lut), a colour the same as
one of the table taking its target. Links stay links (core.system.copy_folder
keep_links); a theme built on another beside it (Papirus-Dark on Papirus) is read
with it, and recoloured with it.
"""
import os
import re
from pathlib import Path

from ..core import folder
from ..core.formats import RASTER, collect_icon_colours, collect_text_colours
from ..core.mapping import CLASS_ROLES, apply_maps, choose_accent, map_colour_counts, print_colours
from ..core.palette import saturated

SEARCH = [Path.home() / ".local/share/icons", Path("/usr/share/icons")]
MARKER = "index.theme"
NOT_THEMES = ("hicolor",)                     # the fallback every theme inherits
LEFT_OUT = ("icon-theme.cache", "*.rcc")      # GTK's index; Breeze's icons a second time
SVG = (".svg", ".svgz")
PART = "icons"
PARTS = [folder.Part(PART, "text", tuple(f"*{s}" for s in SVG), label="SVG icons", syntax="icon")]


# ------------------------------------------------------------------ themes
def theme_entry(root, key):
    """A value of the [Icon Theme] group of index.theme ("" when missing)."""
    try:
        text = (Path(root) / MARKER).read_text(errors="replace")
    except OSError:
        return ""
    group = re.search(r"^\[Icon Theme\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
    m = re.search(rf"^{re.escape(key)}\s*=\s*(.*?)\s*$", group.group(1) if group else "", re.M)
    return m.group(1) if m else ""


def is_icon_theme(d):
    """An icon theme: index.theme listing Directories= (cursor themes have none), not
    hicolor."""
    return d.name not in NOT_THEMES and bool(theme_entry(d, "Directories"))


def left_out(name):
    return any(Path(name).match(p) for p in LEFT_OUT)


def links_of(root):
    """The links of a theme (to files and folders), without entering linked folders."""
    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        yield from (d / n for n in dirnames + filenames if (d / n).is_symlink())


def siblings(root):
    """The themes beside root (in the same folder) that it links into, and those they
    link into: Papirus-Dark -> [Papirus]."""
    root = Path(root)
    found, todo = [], [root]
    while todo:
        here = todo.pop()
        home = here.parent.resolve()
        for link in links_of(here):
            try:
                real = link.resolve(strict=True)
            except (OSError, RuntimeError):
                continue
            if real.is_relative_to(here.resolve()) or not real.is_relative_to(home):
                continue
            theme = root.parent / real.relative_to(home).parts[0]
            if theme.resolve() != root.resolve() and theme not in found and is_icon_theme(theme):
                found.append(theme)
                todo.append(theme)
    return found


def files_of(root):
    """The regular files of a theme (links left out: they stay links), but LEFT_OUT."""
    for dirpath, dirnames, filenames in os.walk(root):
        d = Path(dirpath)
        dirnames[:] = [n for n in dirnames if not (d / n).is_symlink()]
        yield from (d / n for n in sorted(filenames)
                    if not (d / n).is_symlink() and (d / n).is_file() and not left_out(n))


SIZE_RE = re.compile(r"^(\d+)(?:x\d+)?(?:@(\d+)x)?$")


def size_of(path):
    """The size of an icon from its folders (64x64, 48, 48@2x, scalable: largest)."""
    for part in path.parts:
        if part == "scalable":
            return 10 ** 6
        if (m := SIZE_RE.match(part)):
            return int(m.group(1)) * int(m.group(2) or 1)
    return 0


def folder_icon(roots):
    """The largest folder icon (places/folder.svg) of the themes, its link followed
    (inside them), or None."""
    homes = [r.resolve() for r in roots]
    found = [f for r in roots for pattern in ("*/places/folder.svg", "places/*/folder.svg")
             for f in r.glob(pattern)]
    best = None
    for f in sorted(found, key=size_of, reverse=True):
        try:
            real = f.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        if real.is_file() and any(real.is_relative_to(h) for h in homes):
            best = real
            break
    return best


def folder_colours(roots):
    """The saturated colours of the folder icon: they go to the accent (--accent-rule
    theme); None when the theme has no folder icon (it takes it from a theme it
    inherits: klassy from breeze)."""
    f = folder_icon(roots)
    if f is None:
        return None
    return [hx for hx in collect_text_colours([f], "icon") if saturated(hx)]


# ------------------------------------------------------------------ analysis
def analyse(root, a, verbose=True):
    """The theme root and the ones it is built on (siblings), as a core.folder.Folder:
    one text part (the SVG, one colour table) and the pictures (PNG…), each taking the
    table's target for a colour the same as one of it. Returns (fold, siblings,
    unread: SVG that are not UTF-8, copied as they are)."""
    root = Path(root)
    roots = [root, *siblings(root)]
    svgs, pics = [], []
    for r in roots:
        for f in files_of(r):
            ext = f.suffix.lower()
            if ext in SVG:
                svgs.append(f)
            elif ext in RASTER | {".gif"}:
                pics.append(f)
    counts, classes, unread = collect_icon_colours(svgs)
    svgs = [f for f in svgs if f not in set(unread)]
    colors = map_colour_counts(counts)
    rule, like = getattr(a, "accent_rule", "theme"), folder_colours(roots)
    if like is None:
        rule = "dominant"           # no folder icon: the most used saturated colour, as a text
    choose_accent(colors, rule, "icons", like or ())
    a.strict_map = False                          # a name of -m may be in the PNG only
    apply_maps({"groups": {PART: {"colors": colors}}}, a.map, strict=False)
    style_accent = any(CLASS_ROLES.get(c) == "accent" for c in classes)
    fold = folder.Folder(root)
    fold.texts[PART] = folder.Texts("SVG icons", "icon", svgs, colors, style_accent)
    if verbose:
        print(f"  {len(svgs)} SVG icons, {len(colors)} colours"
              + (f"; Plasma's colour-scheme style ({', '.join(sorted(classes))})" if classes else ""))
        print_colours(dict(list(colors.items())[:12]))
        if len(colors) > 12:
            print(f"    … {len(colors) - 12} more (--colours lists them)")
    table = {c["source"]: c["target"] for c in colors.values()}
    for f in pics:
        fold.pictures[f] = folder.picture(f, PART, a, name_in(f, roots), verbose, like=table)
    return fold, roots[1:], unread


def name_in(f, roots):
    """A file of the themes, named from its theme's folder (Papirus/64x64/…)."""
    r = next(r for r in roots if f.is_relative_to(r))
    return Path(r.name) / f.relative_to(r)
