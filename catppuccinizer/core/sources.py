"""Where a target's sources come from, besides the file browser:

- system locations (Target.locations()): what is on this computer, the installed
  themes, the wallpaper folders;
- other sources (Target.links): web pages where themes or wallpapers can be seen
  and downloaded, to be chosen afterwards with the file browser (or a path).

The GUI offers both next to its file browser; `--list` prints them.

locations() returns sections, each with its items:

    [{"section": "Installed themes (/usr/share/plymouth/themes)", "items": [item, ...]},
     {"section": "Installed (/boot/grub/themes)", "items": [], "error": "only root can read it"}]

An item (item()) is {"value", "label", "note", "current", "thumb"}: value is what
goes into the source argument (a path or a name), current marks what the
system uses now (the active theme), thumb is an image or folder the GUI shows.
A section is made with section(), which turns a failure into its "error": one
section that cannot be read (an ESP only root can read) does not hide the others.

A link (link()) is {"name", "url", "note"}: an https:// page, and what is found there.

An archive (.zip, .tar.*) is a source too, as a downloaded theme often is:
unpacked() unpacks it once into the cache, theme_in() gives the theme folder in it.
"""
import hashlib
import json
import os
import re
from pathlib import Path

from .archives import MAX_THEMES, ArchiveError, archive_stem, extract, is_archive, theme_dirs
from .paths import cache_dir, give_back, prune, user_home

IMAGES = {".png", ".jpg", ".jpeg", ".webp"}
MAX_ITEMS = 500                 # per section
ARCHIVES_KEPT = 30 * 86400      # seconds an unpacked archive unused is kept
PACKAGE = "contents/images"     # what a KDE wallpaper package has


def item(value, label=None, note="", current=False, thumb=None):
    return {"value": str(value), "label": label or str(value), "note": note or "",
            "current": bool(current), "thumb": str(thumb) if thumb else None}


def section(title, make):
    """{"section": title, "items": make()}, or the error make() raised (a message,
    not a traceback: the GUI shows it in the section, --list prints it)."""
    try:
        return {"section": title, "items": list(make())[:MAX_ITEMS]}
    except (SystemExit, Exception) as e:         # noqa: BLE001 - shown to the user
        msg = e.code if isinstance(e, SystemExit) else str(e)
        return {"section": title, "items": [], "error": str(msg or type(e).__name__)}


def link(name, url, note=""):
    if not url.startswith("https://"):
        raise ValueError(f"{name}: a link must be an https:// address, not {url}")
    return {"name": name, "url": url, "note": note}


def format_sources(sections, links=()):
    """The text of --list: a heading per section, '*' before what is in use, then the
    other sources (links)."""
    lines = []
    for sec in sections:
        if not sec["items"] and not sec.get("error"):
            continue
        lines.append(sec["section"])
        if sec.get("error"):
            lines.append(f"  ({sec['error']})")
        for it in sec["items"]:
            extra = "  ".join(x for x in (it["label"] if it["label"] != it["value"] else "",
                                          f"({it['note']})" if it["note"] else "") if x)
            lines.append(f"  {'*' if it['current'] else ' '} {it['value']}" + (f"  {extra}" if extra else ""))
        lines.append("")
    if links:
        lines.append("Other sources (download there, then give the downloaded folder or file)")
        for ln in links:
            lines.append(f"  {ln['name']}  {ln['url']}")
            if ln["note"]:
                lines.append(f"      {ln['note']}")
    return "\n".join(lines).rstrip() or "Nothing found."


def tidy(path):
    """~/… for a path in the user's home."""
    try:
        return "~/" + str(Path(path).relative_to(user_home()))
    except ValueError:
        return str(path)


def theme_folders(base, marker):
    """The theme folders of base, by name: the folders with a file matching marker, a
    glob relative to the folder ("*.plymouth", "contents/splash/Splash.qml")."""
    base = Path(base)
    if not base.is_dir():
        return []
    return [d for d in sorted(base.iterdir(), key=lambda d: d.name)
            if d.is_dir() and any(d.glob(marker))]


# ----------------------------------------------------------------- archives
def is_archive_file(arg):
    """Whether arg (a path given as a source) is an archive file."""
    p = Path(arg).expanduser()
    return is_archive(p.name) and p.is_file()


def unpacked(archive):
    """The folder an archive given as a source is unpacked into (core.archives:
    safely), once: <cache>/archives/<its digest>/<its name>/, reused while the
    archive is the same, removed after ARCHIVES_KEPT unused. SystemExit when it
    cannot be unpacked."""
    archive = Path(archive).expanduser()
    base = cache_dir() / "archives"
    prune(base, ARCHIVES_KEPT)
    h = hashlib.sha256()
    try:
        with open(archive, "rb") as f:
            while b := f.read(1 << 20):
                h.update(b)
    except OSError as e:
        raise SystemExit(f"{archive}: {e.strerror}") from None
    root = base / h.hexdigest()[:16] / archive_stem(archive.name)
    if not root.is_dir():
        try:
            extract(archive, root)
        except ArchiveError as e:
            raise SystemExit(str(e)) from None
        finally:
            give_back(cache_dir())              # made under sudo: the user's cache still
    os.utime(root.parent)                       # used now: prune() keeps it
    return root


def theme_in(arg, marker, what):
    """The theme folder (the one with a file matching marker) of an archive given as
    a source, or None when arg is not an archive file. SystemExit when the archive
    has none, or several: then their folders, one of which to give instead."""
    if not is_archive_file(arg):
        return None
    name = Path(arg).name
    found = theme_dirs(unpacked(arg), marker)
    if len(found) == 1:
        return found[0]
    if not found:
        raise SystemExit(f"{name} is not a {what}: no {marker} in it")
    some = "at least " if len(found) >= MAX_THEMES else ""
    raise SystemExit(f"{name} holds {some}{len(found)} {what}s: give one of these folders\n"
                     + "\n".join(f"  {tidy(d)}" for d in found))


# --------------------------------------------------------------- wallpapers
def wallpaper_dirs():
    return [("System wallpapers", Path("/usr/share/wallpapers")),
            ("Backgrounds", Path("/usr/share/backgrounds")),
            ("Your wallpapers", user_home() / ".local/share/wallpapers")]


WALLPAPER_LINKS = [         # Wallhaven, the KDE Store: online sources (core.online)
    link("Unsplash", "https://unsplash.com/wallpapers",
         "photos free to use (Unsplash licence)"),
]


def wallpaper_sections():
    """One section per wallpaper folder that exists (image, limine)."""
    return [section(f"{title} ({tidy(d)})", lambda d=d: wallpapers(d))
            for title, d in wallpaper_dirs() if d.is_dir()]


def package_label(pkg):
    """Name of a KDE wallpaper package (metadata.json, or metadata.desktop)."""
    try:
        return json.loads((pkg / "metadata.json").read_text())["KPlugin"]["Name"]
    except (OSError, KeyError, ValueError, TypeError):
        pass
    try:
        m = re.search(r"^Name=(.+)$", (pkg / "metadata.desktop").read_text(), re.M)
        if m:
            return m.group(1).strip()
    except OSError:
        pass
    return pkg.name


def largest_image(folder, exts=IMAGES):
    """The largest image of a KDE package's contents/images (1920x1080.jpg,
    3840x2160.png…): by the size in its name, else by file size."""
    def size(f):
        m = re.match(r"(\d+)x(\d+)", f.stem)
        return (int(m.group(1)) * int(m.group(2)) if m else 0, f.stat().st_size)
    imgs = [f for f in folder.iterdir() if f.suffix.lower() in exts and f.is_file()]
    return max(imgs, key=size) if imgs else None


def image_files(base, exts=IMAGES):
    """The images under base, by path: its files, and of a KDE wallpaper package
    (a folder with contents/images/) only its largest image, not the same picture
    at every size."""
    found = []
    for d, dirs, files in os.walk(base):
        d = Path(d)
        if (d / PACKAGE).is_dir():
            img = largest_image(d / PACKAGE, exts)
            found += [img] if img else []
            dirs.clear()
            continue
        dirs.sort()
        found += [d / f for f in files if Path(f).suffix.lower() in exts]
    return sorted(found)


def wallpapers(base, depth=3):
    """Items of the images under base: loose files, and KDE wallpaper packages
    (a folder with contents/images/: its largest image, named after the package)."""
    base = Path(base)
    for dirpath, dirnames, filenames in os.walk(base):
        d = Path(dirpath)
        rel = d.relative_to(base)
        where = str(rel.parent if (d / PACKAGE).is_dir() else rel)
        where = "" if where == "." else where
        if (d / PACKAGE).is_dir():
            img = largest_image(d / PACKAGE)
            if img:
                shot = next((s for s in (d / "contents").glob("screenshot.*")
                             if s.suffix.lower() in IMAGES), img)
                yield item(img, package_label(d), " · ".join(x for x in (where, "KDE package") if x),
                           thumb=shot)
            dirnames.clear()
            continue
        dirnames[:] = sorted(n for n in dirnames if not n.startswith(".")) if len(rel.parts) < depth else []
        for f in sorted(filenames):
            if Path(f).suffix.lower() in IMAGES and not f.startswith("."):
                yield item(d / f, Path(f).stem, where, thumb=d / f)
