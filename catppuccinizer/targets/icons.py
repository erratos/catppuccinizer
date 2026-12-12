"""Icon theme target: recolour an icon theme (a folder with index.theme: Papirus,
Breeze, candy-icons…), the one in use by default.

The whole theme is read as one: its SVG icons give a single colour table, so a
colour gives the same result in every icon and -m applies to the whole theme; the
colours of its folder icon go to the accent. SVG icons stay vector. Plasma draws the
colour-scheme part of an icon (most symbolic icons) in the colours of its colour
scheme: there each colour gets the Catppuccin colour of its role (text, accent,
green / yellow / red for positive / neutral / negative), so GTK applications show
the same. PNG icons are recoloured as images (--method), a colour the same as one of
the SVG taking the same Catppuccin colour. Links stay links. A theme built on
another beside it (Papirus-Dark on Papirus) is recoloured with it: a result is then
two folders, side by side, the links of one leading into the other. --preview
shows a few icons (folder, applications, actions) before and after, without
building the theme; it needs rsvg-convert (librsvg).

--install copies the result (both folders, links kept) to ~/.local/share/icons;
--apply selects it with Plasma's plasma-changeicons (kdeglobals, running
applications and the GTK settings), the theme in use before being remembered;
--restore selects that one again and removes what was installed.
"""
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from ..core import folder, naming, recolor
from ..core.formats import (RASTER, collect_icon_colours, collect_text_colours, read_text, recolour_text,
                            style_classes)
from ..core.mapping import (CLASS_ROLES, NO_ACCENT, apply_maps, choose_accent, colour_target, lightness,
                            map_colour_counts, note_accent_ignored, print_colours, same_colour)
from ..core.naming import check_name
from ..core.options import Option, previewing, step
from ..core.palette import FLAVOR_TITLES, TARGETS, hex2rgb, rgb, saturated, srgb_to_oklab
from ..core.parts import check_parts, note_unused, single
from ..core.paths import state_file
from ..core.sources import item, link, section, theme_in, tidy
from ..core.system import copy_folder, get_ini, set_ini, which
from ..core.target import Target

SEARCH = [Path.home() / ".local/share/icons", Path("/usr/share/icons")]
MARKER = "index.theme"
NOT_THEMES = ("hicolor",)                     # the fallback every theme inherits
LEFT_OUT = ("icon-theme.cache", "*.rcc")      # GTK's index; Breeze's icons a second time
SVG = (".svg", ".svgz")
PART = "icons"
GRAY_CHROMA = 0.04      # Oklab chroma under which a colour is a gray (--gray-chroma)
USER_DIR = SEARCH[0]
# Plasma's tool that sets the icon theme (plasma-workspace, not on $PATH): where Arch,
# Fedora and Debian put it
CHANGE_ICONS = ["/usr/lib/plasma-changeicons", "/usr/libexec/plasma-changeicons",
                "/usr/lib/*/libexec/plasma-changeicons", "/usr/lib64/libexec/plasma-changeicons"]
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


def accent_hue(colors):
    """--method lut-accent: (the Oklab hue in degrees that goes to the accent, whose
    hue it is), or (None, None). The hue of the most used colour of the table that goes
    to the accent (the folder's), else the theme's dominant hue (Breeze: its folder
    takes the accent through Plasma's style, not a colour of its own; its blues are
    many close shades, each less used than its red)."""
    main = max((c for c in colors.values() if c["target"] == "accent"),
               key=lambda c: c.get("count", 0), default=None)
    if main is not None:
        return hue_of_hex(main["source"]), "the folder's"
    cs = list(colors.values())
    hue = recolor.peak_hue([hex2rgb(c["source"]) for c in cs], [c.get("count", 1) for c in cs]) if cs else None
    return (hue, "the dominant one") if hue is not None else (None, None)


def folder_colours(roots):
    """The saturated colours of the folder icon: they go to the accent (--accent-rule
    theme); None when the theme has no folder icon (it takes it from a theme it
    inherits: klassy from breeze)."""
    f = folder_icon(roots)
    if f is None:
        return None
    return [hx for hx in collect_text_colours([f], "icon") if saturated(hx)]


# ------------------------------------------------------------------ analysis
HEX_MAP = re.compile(r"#?[0-9a-fA-F]{6}")


def analyse(root, a, verbose=True, table=False):
    """The theme root and the ones it is built on (siblings), as a core.folder.Folder:
    one text part (the SVG) and the pictures (PNG…). Each colour goes by its own rule
    (mapping.colour_target: the same colour, the same result in every icon), the
    folder's colours to the accent (folder_targets), -m #rrggbb=TARGET winning: no
    file is read but the folder icons. A table of every colour (they are all read
    first) only where it is needed: table (--colours), -m by name, --accent-rule
    dominant or single, a theme without a folder icon (its most used colour to the
    accent), lut-accent without the folder's colours (the theme's dominant hue).
    Returns (fold, siblings, unread: SVG that are not UTF-8, copied as they are;
    known with a table only, else said while writing)."""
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
    rule, like = getattr(a, "accent_rule", "theme"), folder_colours(roots)
    gray = getattr(a, "gray_chroma", GRAY_CHROMA)
    lut = a.method if a.method in recolor.LUT_METHODS else None
    by_name = any(not HEX_MAP.fullmatch(m.split("=", 1)[0].strip()) for m in a.map)
    a.strict_map = False                          # a name of -m may be in the PNG only
    fold = folder.Folder(root)
    if table or by_name or rule != "theme" or like is None or (lut == "lut-accent" and not like):
        fold.texts[PART], png_rule, unread = with_table(svgs, roots, a, rule, like, gray, lut, verbose)
    else:
        fold.texts[PART], png_rule, unread = by_rule(svgs, roots, a, like, gray, lut, verbose)
    for f in pics:
        fold.pictures[f] = folder.picture(f, PART, a, name_in(f, roots), verbose, like=png_rule)
    return fold, roots[1:], unread


def with_table(svgs, roots, a, rule, like, gray, lut, verbose):
    """analyse() with a table of every colour of the SVG (read first): (Texts, the rule of
    the PNG colours: the table, unread)."""
    counts, classes, unread = collect_icon_colours(svgs)
    svgs = [f for f in svgs if f not in set(unread)]
    colors = map_colour_counts(counts, gray)
    if like is None:
        rule = "dominant"           # no folder icon: the most used saturated colour, as a text
    choose_accent(colors, rule, "icons", like or ())
    apply_maps({"groups": {PART: {"colors": colors}}}, a.map, strict=False)
    style_accent = any(CLASS_ROLES.get(c) == "accent" for c in classes)
    hue, whose = accent_hue(colors) if lut == "lut-accent" else (None, None)
    texts = folder.Texts("SVG icons", "icon", svgs, colors, style_accent, lut, hue)
    if verbose:
        print(f"  {len(svgs)} SVG icons, {len(colors)} colours"
              + (f"; Plasma's colour-scheme style ({', '.join(sorted(classes))})" if classes else ""))
        if lut:
            say_lut(lut, hue, whose, a)
        else:
            print_colours(dict(list(colors.items())[:12]))
            if len(colors) > 12:
                print(f"    … {len(colors) - 12} more (--colours lists the {SHOWN} most used)")
    return texts, {c["source"]: c["target"] for c in colors.values()}, unread


def by_rule(svgs, roots, a, like, gray, lut, verbose):
    """analyse() without a table: each colour by its own rule, the folder's colours to the
    accent, -m #rrggbb winning: (Texts, the rule of the PNG colours, no unread known)."""
    targets, main = folder_targets(roots, like)
    for m in a.map:
        if "=" not in m:
            raise SystemExit(f"--map expects NAME=TARGET, got '{m}'")
        k, t = (s.strip() for s in m.split("=", 1))
        if t not in TARGETS:
            raise SystemExit(f"--map {m}: unknown target '{t}' (choose from: {', '.join(TARGETS)})")
        targets["#" + k.lstrip("#").lower()] = t
    style_accent = not targets and accent_class_in(svgs)
    hue = hue_of_hex(main) if lut == "lut-accent" else None
    texts = folder.Texts("SVG icons", "icon", svgs, {}, style_accent, lut, hue,
                         rule={"gray_chroma": gray, "targets": targets})
    if verbose:
        print(f"  {len(svgs)} SVG icons, each colour by its own rule (--colours lists them)")
        if lut:
            say_lut(lut, hue, "the folder's", a)
        elif like:
            print(f"    the folder's colours ({', '.join(like)}) -> accent")
        elif style_accent:
            print("    the accent: Plasma's colour-scheme style (Highlight…) only")

    def png_rule(hx):
        # a colour the same as one of the folder's goes to the accent, as with a table
        t = ("accent" if any(same_colour(hx, h) for h in like)
             else targets.get(hx) or colour_target(hx, gray))
        return t[0] if isinstance(t, tuple) else t
    return texts, png_rule, []


def say_lut(lut, hue, whose, a):
    print(f"  every colour through the {lut} method"
          + (f", the hues around {hue:.0f}° ({whose}) to the accent" if hue is not None else " (no accent)"))
    if a.map:
        print(f"  note: --map is ignored by the {lut} method (SVG icons)")


def folder_targets(roots, like):
    """({#colour: ("accent", shade)} of the folder's colours, the most used of them):
    each one lighter or darker than the accent as it is than the most used one
    (mapping.choose_accent), counted in the icons beside the folder icon (places/: its
    variants, in the same colours; the folder icon alone has each once)."""
    if not like:
        return {}, None
    f = folder_icon(roots)
    counts = collect_text_colours([p for p in f.parent.iterdir() if p.suffix.lower() in SVG], "icon")
    main = max(like, key=lambda h: counts.get(h, 0))
    return {h: ("accent", round(lightness(h) - lightness(main), 3)) for h in like}, main


def accent_class_in(files):
    """Whether Plasma's colour-scheme style of one of files has a class that goes to the
    accent (Highlight…): read until one is found."""
    for f in files:
        try:
            text = read_text(f)
        except (UnicodeDecodeError, OSError, EOFError):
            continue
        if "current-color-scheme" in text and any(CLASS_ROLES.get(c) == "accent" for c in style_classes(text)):
            return True
    return False


def hue_of_hex(hx):
    """The Oklab hue (degrees) of a '#rrggbb' colour."""
    lab = srgb_to_oklab(hex2rgb(hx))
    return float(np.degrees(np.arctan2(lab[2], lab[1])) % 360)


def name_in(f, roots):
    """A file of the themes, named from its theme's folder (Papirus/64x64/…)."""
    r = next(r for r in roots if f.is_relative_to(r))
    return Path(r.name) / f.relative_to(r)


# ------------------------------------------------------------------ target
SOURCE_KEY = "X-Catppuccinizer-Source"      # in a result's index.theme: the theme it was made from
SHOWN = 60                                  # --colours: the most used colours of the table
SAMPLES = ["folder", "user-home", "folder-download", "user-trash", "firefox", "org.kde.dolphin",
           "system-file-manager", "utilities-terminal", "org.kde.konsole", "preferences-system",
           "systemsettings", "accessories-text-editor", "multimedia-video-player", "vlc",
           "internet-mail", "edit-copy", "go-next", "document-save", "dialog-ok", "edit-delete"]


METHOD_HELP = ("auto, keys = each colour of the SVG to a Catppuccin colour (one table for the "
               "theme, the folder's colours to the accent), PNG auto or keys; lut = every colour "
               "pulled towards the palette, no accent; lut-accent = lut, the folder's hue to the "
               "accent; lutgen = lut made by lutgen (default: auto)")
METHOD_CHOICES = {
    "auto": ("table, PNG per image", "SVG icons: each colour to a Catppuccin colour, one table for "
             "the whole theme, the folder's colours to the accent; -m works with it. PNG icons: "
             "keys or lut, image by image, as for images."),
    "keys": ("table, PNG keys", "As auto, PNG icons with keys whatever they look like."),
    "lut": ("palette, no accent", "Every colour, SVG and PNG, pulled towards the palette through "
            "the colour table of photos: each hue stays near its own, toned down; the accent "
            "and -m have no effect, one result per flavour."),
    "lut-accent": ("palette + accent", "As lut, except that the hues around the folder's (or the "
                   "theme's dominant hue) go to the accent: one result per accent."),
    "lutgen": ("external tool", "As lut, with a table made by the external lutgen tool.")}
METHOD_EXPLAIN = ("auto and keys replace each colour of the SVG icons with a Catppuccin colour "
                  "(one table for the theme, the folder's colours to the accent, -m to change "
                  "one); lut pulls every colour towards the palette, keeping the hues apart as "
                  "they were, without the accent; lut-accent sends the folder's hue to the accent.")
GRAY = Option("--gray-chroma", label="Gray threshold", type=float, default=GRAY_CHROMA, range=(0, 0.1),
              scope="method", when={"method": ["auto", "keys"]},
              help=f"a colour less colourful than this (Oklab chroma) is a gray, sent to the neutrals "
                   f"by its lightness; 0 = only HSV grays (default: {GRAY_CHROMA:g})",
              explain="Icon themes draw shadows and emblems in slightly bluish grays (Papirus: "
                      "#313244, the emblems of its Catppuccin folders), colourful enough in HSV "
                      "to go to the closest hue, blue. Under this Oklab chroma they are grays: "
                      "they go to the neutral ramp (base … text) by their lightness. 0 keeps "
                      "the rule of the other targets (HSV saturation under 0.25).")


class IconsTarget(Target):
    name = "icons"
    marker = MARKER
    help = "recolour an icon theme (Papirus, Breeze, …)"
    touches = f"your Plasma settings: {tidy(USER_DIR)} and the icon theme (kdeglobals, GTK settings)"
    accent_also = "the SVG colours mapped to accent"
    # not the store itself (core.online): an archive given as a source loses its links
    # (core.archives), and an icon theme needs them; unpacked with tar, they are kept
    links = [link("KDE Store: icon themes", "https://store.kde.org/browse?cat=132",
                  "full icon themes; unpack the archive yourself (tar keeps the links an icon "
                  "theme is made of), then give its folder")]
    tips = ["Plasma draws most symbolic icons (panel, buttons) in the colours of its colour "
            "scheme: a Catppuccin colour scheme makes them Catppuccin already; the result "
            "gives them the same colours in GTK applications."]

    def options(self):
        return [
            Option("theme", label="Icon theme", nargs="?", default=None, metavar="THEME", accept="dir",
                   empty="the theme in use is recoloured (when it is a catppuccinizer result, the "
                         "theme it was made from)",
                   help="installed icon theme name or folder (default: the theme in use)"),
            *[o.replace(help=METHOD_HELP, choice_help=METHOD_CHOICES, explain=METHOD_EXPLAIN)
              if o.dest == "method" else o for o in recolor.method_options()],
            GRAY,
            step("install", help=f"copy the result to {tidy(USER_DIR)}"),
            step("apply", help="install, then select it as the icon theme",
                 explain="Here: Plasma's plasma-changeicons selects it, as System Settings "
                         "would do: kdeglobals, the running applications and the GTK "
                         "settings; the theme in use before is remembered."),
            step("restore", help="select the previous icon theme again and remove the "
                                 "installed ones"),
        ]

    def check(self, a):
        check_parts(a, [PART])
        if (a.install or a.apply) and (len(a.flavor) > 1 or not single(a, [PART])):
            raise SystemExit("--install / --apply need a single flavour and a single accent "
                             "(-f FLAVOR -a ACCENT)")

    def build(self, a):
        return build(a)

    def install(self, a, built, system):
        install(built[0], system)

    def apply(self, a, built, system):
        current = theme_in_use()
        system.keep_previous(state_file("icons"), current)          # for restore
        change_icons(system, built[0][0].name)

    def restore(self, a, system):
        state, installed = system.restore_state(state_file("icons"), "icon theme")
        if "previous" in state:
            change_icons(system, check_name(state["previous"], "icon theme"))
        elif theme_in_use() in installed:
            print("  note: no previous icon theme remembered: select one in System Settings, "
                  "Colours & Themes, Icons")
        system.uninstall(state_file("icons"), USER_DIR, installed)

    def colours(self, a):
        return colours(a)

    def outputs(self, a):
        return outputs(a)

    def locations(self):
        active = theme_in_use()
        return [section(f"{title} ({tidy(base)})", lambda base=base: installed(base, active))
                for title, base in zip(("Your icon themes", "System icon themes"), SEARCH)
                if base.is_dir()]


def theme_in_use():
    """The icon theme Plasma uses (kdeglobals), or None when it cannot be read."""
    exe = which("kreadconfig6")
    if not exe:
        return None
    r = subprocess.run([exe, "--file", "kdeglobals", "--group", "Icons", "--key", "Theme"],
                       capture_output=True, text=True, check=False)
    return r.stdout.strip() or "breeze"         # Plasma's default


def installed_themes():
    """{folder name: folder} of the icon themes, a user's hiding a system one."""
    return {d.name: d for base in reversed(SEARCH) if base.is_dir()
            for d in sorted(base.iterdir()) if d.is_dir() and is_icon_theme(d)}


def installed(base, active):
    for d in sorted(base.iterdir()):
        if d.is_dir() and is_icon_theme(d):
            icon = folder_icon([d])
            yield item(d.name, theme_entry(d, "Name") or d.name, current=d.name == active,
                       thumb=icon if icon and icon.is_relative_to(d.resolve()) else None)


def resolve(arg):
    """The folder of an icon theme: given (a folder, an archive, an installed name),
    or the one in use (when it is a result of ours, the theme it was made from)."""
    if arg is None:
        name = theme_in_use()
        if name is None:
            raise SystemExit("No icon theme given, and the one in use is not known: give one "
                             "(see --list)")
        themes = installed_themes()
        if name in themes and (src := theme_entry(themes[name], SOURCE_KEY)):
            print(f"  {name} is a catppuccinizer result: recolouring {src}, the theme it was made from")
            name = src
        arg = name
    if (d := theme_in(arg, MARKER, "icon theme")):
        return d
    p = Path(arg).expanduser()
    if (p / MARKER).is_file():
        if not is_icon_theme(p):
            raise SystemExit(f"{arg} is not an icon theme (a cursor theme, or hicolor: its "
                             "index.theme lists no Directories=)")
        return p.absolute()
    themes = installed_themes()
    if arg in themes:
        return themes[arg]
    if p.is_dir():
        raise SystemExit(f"{arg} is not an icon theme: no index.theme in it")
    raise SystemExit(f"No icon theme '{arg}' (see --list, or give a folder)")


def title_of(root):
    return theme_entry(root, "Name") or root.name


def result_names(roots, flv, aname, a):
    """{theme folder: the folder name of its result} for one flavour and accent."""
    return {r: naming.output_name(flv, naming.slug(title_of(r), "icons"), aname, a.suffix) for r in roots}


def index_theme(root, names, flv, aname, a):
    """The index.theme of a result: its own name (translations of the name left
    out), the themes it inherits renamed when they are built with it, the theme it
    was made from (SOURCE_KEY: --restore, and recolouring the theme in use again)."""
    text = (root / MARKER).read_text(errors="replace")
    text = re.sub(r"^Name\[[^]]*\]\s*=.*\n?", "", text, flags=re.M)
    title = (f"{title_of(root)} Catppuccin {FLAVOR_TITLES[flv]}" + (f" {aname.title()}" if aname else "")
             + (f" ({a.suffix})" if a.suffix else ""))
    text = set_ini(text, "Icon Theme", "Name", title)
    by_name = {r.name: n for r, n in names.items()}
    inherits = get_ini(text, "Icon Theme", "Inherits")
    if inherits:
        text = set_ini(text, "Icon Theme", "Inherits",
                       ",".join(by_name.get(x.strip(), x.strip()) for x in inherits.split(",")))
    return set_ini(text, "Icon Theme", SOURCE_KEY, root.name)


def sizes(roots):
    """(bytes, bytes on disk, files, links) of what a result copies."""
    total = disk = files = links = 0
    for r in roots:
        for dirpath, dirnames, filenames in os.walk(r):
            d = Path(dirpath)
            for n in dirnames + filenames:
                p = d / n
                if p.is_symlink():
                    links += 1
                elif n in filenames and not left_out(n):
                    st = p.stat()
                    total, disk, files = total + st.st_size, disk + st.st_blocks * 512, files + 1
    return total, disk, files, links


def megabytes(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e9 else f"{n / 1e6:.0f} MB"


def announce(roots, count):
    """The size of the results, before they are written."""
    total, disk, files, links = sizes(roots)
    each = f"{megabytes(total)} in {files} files and {links} links (about {megabytes(disk)} on disk)"
    if count > 1:
        print(f"  {count} results of {each} each: about {megabytes(disk * count)} on disk")
    else:
        print(f"  the result: {each}")


def analysed(a, table=False):
    root = resolve(a.theme)
    print(f"{title_of(root)} ({root})")
    fold, sibs, unread = analyse(root, a, table=table)
    if sibs:
        print(f"  built on {', '.join(s.name for s in sibs)} (beside it): recoloured with it")
    if unread:
        print(f"  note: {len(unread)} SVG are not UTF-8 text: copied as they are")
    return root, fold, sibs


def colours(a):
    """--colours: the table of the SVG (its SHOWN most used colours), then each PNG."""
    root, fold, sibs = analysed(a, table=True)
    roots = [root, *sibs]
    out = folder.colours(fold, name=lambda f: name_in(f, roots))
    for e in out:
        if e["method"] == "text" and len(e["colours"]) > SHOWN:
            # the most used, and those that go to the accent (the folder's) wherever they are
            kept = [c for i, c in enumerate(e["colours"]) if i < SHOWN or c["target"] == "accent"]
            e["note"] = (f"the {SHOWN} most used of {len(e['colours'])} colours, and those of the "
                         "accent; -m also takes any other #rrggbb of the theme")
            e["colours"] = kept
    return out


def outputs(a):
    root, fold, sibs = analysed(a)
    _, sets = folder.results(a, fold, PARTS)
    if previewing(a):
        return [naming.planned(preview_path(a, root, flv, name)) for flv in a.flavor for _, name in sets]
    announce([root, *sibs], len(a.flavor) * len(sets))
    return [naming.planned(a.out / n, folder=True) for flv in a.flavor for _, name in sets
            for n in result_names([root, *sibs], flv, name, a).values()]


def install(folders, system):
    """Copy a result to USER_DIR: the theme and those it is built on, side by side,
    the links of one into the other kept (the latter first: no link left broken)."""
    for f in reversed(folders):
        system.install_tree(f, USER_DIR, state_file("icons"), "icon theme", keep_links=True,
                            siblings={s: USER_DIR / s.name for s in folders if s != f})


def change_icons_tool():
    """Plasma's plasma-changeicons, or None."""
    for pattern in CHANGE_ICONS:
        for exe in sorted(Path("/").glob(pattern.lstrip("/"))):
            if os.access(exe, os.X_OK):
                return exe
    return None


def change_icons(system, name):
    """Select the icon theme name. plasma-changeicons takes no option: whatever it is
    given becomes the icon theme, so the name is checked first (no leading '-')."""
    check_name(name, "icon theme")
    exe = change_icons_tool()
    if exe is None and not system.dry_run:
        raise SystemExit("plasma-changeicons not found (Plasma's plasma-workspace): select the "
                         f"icon theme {name} in System Settings, Colours & Themes, Icons")
    if system.run([exe or "plasma-changeicons", name]):
        raise SystemExit(f"plasma-changeicons could not select {name}")


def build(a):
    root, fold, sibs = analysed(a)
    roots = [root, *sibs]
    using, sets = folder.results(a, fold, PARTS)
    if not using:
        lut = fold.texts[PART].lut
        note_accent_ignored(a, recolor.accent_ignored_reason(lut, {"dominant": None}) if lut else NO_ACCENT)
    note_unused(a, using)
    if previewing(a):
        preview(a, root, roots, fold, sets)
        return None
    announce(roots, len(a.flavor) * len(sets))
    built, done = [], {}
    for flv in a.flavor:
        for accents, aname in sets:
            names = result_names(roots, flv, aname, a)
            dst = {r: a.out / n for r, n in names.items()}
            for r in reversed(roots):                 # the themes it is built on first
                if dst[r].exists():
                    shutil.rmtree(dst[r])
                copy_folder(r, dst[r], ignore=LEFT_OUT, keep_links=True,
                            siblings={s: dst[s] for s in roots if s != r})
                (dst[r] / MARKER).write_text(index_theme(r, names, flv, aname, a))

            def out_of(f, dst=dst):
                r = next(r for r in roots if f.is_relative_to(r))
                return dst[r] / f.relative_to(r)
            folder.write(fold, flv, accents, a, out_of, done)
            built.append([dst[r] for r in roots])
            print(f"  -> {', '.join(str(dst[r]) for r in roots)}")
    return built or None


# ------------------------------------------------------------------ preview
def preview_path(a, root, flv, aname):
    return a.out / "previews" / f"{naming.output_name(flv, naming.slug(title_of(root), 'icons'), aname, a.suffix)}.png"


def samples(roots):
    """A few icons to show: of each name of SAMPLES the themes have, the largest one
    (a link followed, inside the themes)."""
    homes = [r.resolve() for r in roots]
    best = {}
    for r in roots:
        for dirpath, dirnames, filenames in os.walk(r):
            d = Path(dirpath)
            for n in filenames:
                stem, ext = os.path.splitext(n)
                if stem not in SAMPLES or ext.lower() not in (".svg", ".png"):
                    continue
                real = (d / n).resolve()
                if not (real.is_file() and any(real.is_relative_to(h) for h in homes)):
                    continue
                if stem not in best or size_of(d / n) > best[stem][0]:
                    best[stem] = (size_of(d / n), real)
    chosen = list(dict.fromkeys(best[s][1] for s in SAMPLES if s in best))   # names of one icon: once
    return chosen[:12]


def render_icon(path, text=None, size=96):
    """An icon as a size×size RGBA image (an SVG through rsvg-convert, text: its
    recoloured source)."""
    if path.suffix.lower() == ".png":
        im = recolor.open_image(path).convert("RGBA")
        return im.resize((size, size), Image.Resampling.LANCZOS)
    with tempfile.TemporaryDirectory() as tmp:
        src, out = Path(tmp) / "icon.svg", Path(tmp) / "icon.png"
        src.write_text(text if text is not None else read_text(path))
        subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size), "-o", str(out), str(src)],
                       check=True, capture_output=True)
        return Image.open(out).convert("RGBA")


def preview(a, root, roots, fold, sets):
    """--preview: a few icons before (top) and after (bottom), on the flavour's base,
    the first flavour and accent. SVG through rsvg-convert."""
    if not shutil.which("rsvg-convert"):
        raise SystemExit("--preview: rsvg-convert is needed to draw SVG icons (librsvg)")
    flv, (accents, aname) = a.flavor[0], sets[0]
    icons_ = samples(roots)
    if not icons_:
        raise SystemExit("--preview: none of the usual icons (folder, firefox…) in this theme")
    lookup, syntax, scheme = fold.texts[PART].recolouring(flv, accents.get(PART), a)
    size, pad = 96, 16
    sheet = Image.new("RGB", (pad + len(icons_) * (size + pad), 2 * size + 3 * pad), tuple(int(v) for v in rgb(flv, "base")))
    for i, f in enumerate(icons_):
        x = pad + i * (size + pad)
        try:
            before = render_icon(f)
            if f.suffix.lower() == ".png":
                p = fold.pictures.get(f)
                after = (recolor.render(f, p.method, p.grp, flv, p.accent(accents), a).convert("RGBA")
                         .resize((size, size), Image.Resampling.LANCZOS) if p else before)
            else:
                after = render_icon(f, recolour_text(read_text(f), syntax, lookup, scheme))
        except (subprocess.CalledProcessError, OSError, UnicodeDecodeError):
            print(f"  note: {f.name} could not be drawn: left out of the preview")
            continue
        sheet.paste(before, (x, pad), before)
        sheet.paste(after, (x, 2 * pad + size), after)
    dst = preview_path(a, root, flv, aname)
    dst.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(dst)
    print(f"  preview: {dst}  (Catppuccin {FLAVOR_TITLES[flv]}{' ' + aname if aname else ''}: "
          f"{', '.join(f.stem for f in icons_)})")


TARGET = IconsTarget()
