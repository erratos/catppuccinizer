"""Wallpaper target: recolour the desktop wallpaper of KDE Plasma, and set it.

The source is an image, or 'current' (the default): the wallpaper each screen
shows now, read from Plasma over D-Bus. A screen that shows something else than
an image (a slideshow, the picture of the day, a plain colour) cannot be
recoloured: give an image then. The wallpaper is recoloured like the image
target (keys for flat art, the LUT for photos; an animated GIF or WebP stays
animated).

--install copies the result to ~/.local/share/wallpapers (where Plasma's
wallpaper settings list it); --apply (which installs first) sets it at once:
an image given on every screen, 'current' each screen with its own wallpaper
recoloured. --restore sets the previous wallpapers again, screen by screen, and
removes the installed ones. Once a recoloured wallpaper is set, 'current' is
still the original one, so another flavour or accent never recolours a recolour.
"""
import json
import subprocess
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from ..core import picture, recolor
from ..core.formats import is_animated
from ..core.naming import source_names
from ..core.online import KDE_WALLPAPERS, WALLHAVEN
from ..core.options import PREVIEW_ANIMATION, Option, previewing, step
from ..core.parts import check_parts, single
from ..core.paths import state_file, user_home
from ..core.sources import (IMAGES, WALLPAPER_LINKS, item, largest_image, section, tidy,
                            wallpaper_sections)
from ..core.system import System, which
from ..core.target import Target

CURRENT = "current"
IMAGE_PLUGIN = "org.kde.image"
PLUGINS = {"org.kde.slideshow": "a slideshow", "org.kde.potd": "the picture of the day",
           "org.kde.color": "a plain colour"}
SHELL = ("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell")
MAX_SCREENS = 32
STILL_OR_ANIMATED = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}   # what Plasma shows


def user_dir():
    """Where --install puts the results: the user's wallpapers, listed by Plasma."""
    return user_home() / ".local/share/wallpapers"


class WallpaperTarget(Target):
    name = "wallpaper"
    help = "recolour the KDE Plasma desktop wallpaper and set it"
    touches = "your Plasma desktop: its wallpaper and ~/.local/share/wallpapers"
    links = WALLPAPER_LINKS
    online = [WALLHAVEN, KDE_WALLPAPERS]
    default_out = "wallpapers"
    tips = ["Plasma sets the wallpaper per screen; 'current' recolours each screen's own, "
            "an image given goes to every screen."]

    def options(self):
        return [
            Option("image", label="Wallpaper", nargs="?", default=CURRENT, metavar="IMAGE",
                   accept="image",
                   help="image to recolour, or 'current' (default): the wallpaper of each screen"),
            *recolor.method_options(),
            PREVIEW_ANIMATION.replace(
                help="only render the animated wallpaper, for the first flavour and accent, as "
                     "an animated WebP of before | after into <out>/previews/"),
            step("install", help=f"copy the result to {tidy(user_dir())}"),
            step("apply", help="install, then set it as the wallpaper (every screen; "
                               "'current': each screen its own)",
                 explain="Here: Plasma's wallpaper is set at once, screen by screen, over D-Bus, "
                         "as the wallpaper settings would do; the previous one is remembered."),
            step("restore", help="set the previous wallpapers again and remove the installed ones"),
        ]

    def check(self, a):
        if not (a.install or a.apply or a.preview_animation or a.part_accents):
            return
        files = sources(a)
        check_parts(a, list(files.values()))
        if (a.install or a.apply) and (len(a.flavor) > 1 or not single(a, list(files.values()))):
            raise SystemExit("--install / --apply need a single flavour and a single accent "
                             "(-f FLAVOR -a ACCENT)")
        if a.preview_animation and not any(is_animated(f) for f in files):
            raise SystemExit("--preview-animation: the wallpaper is not an animated GIF or WebP "
                             "(--preview shows it)")

    def locations(self):
        return [section("On your desktop now", current_items), *wallpaper_sections()]

    def colours(self, a):
        return [recolor.colour_report(path, *recolor.plan(path, a, verbose=False), part=src)
                for path, src in sources(a).items()]

    def outputs(self, a):
        return [p for path, src in sources(a).items() for p in picture.outputs(path, src, a)]

    def build(self, a):
        files = sources(a)
        a.out.mkdir(parents=True, exist_ok=True)
        built = []
        for path, src in files.items():
            built += [(path, dst) for _, _, dst in picture.build(path, src, a)]
        return None if previewing(a) else built or None

    def install(self, a, built, system):
        for _, dst in built:
            system.install_file(dst, user_dir(), state_file(self.name), "file name")

    def apply(self, a, built, system):
        now = screens()
        state = state_file(self.name)
        system.keep_previous(state, {str(n): s for n, s in now.items()})
        on = screens_of(a, now, state)
        for path, dst in built:
            for n in on.get(path, now):
                set_wallpaper(system, IMAGE_PLUGIN, user_dir() / dst.name, n)

    def restore(self, a, system):
        state, installed = system.restore_state(state_file(self.name), "file name")
        for n, s in state.get("previous", {}).items():
            image = s.get("image") if s.get("plugin") == IMAGE_PLUGIN else None
            set_wallpaper(system, s.get("plugin") or IMAGE_PLUGIN, image, int(n), strict=False)
        system.uninstall(state_file(self.name), user_dir(), installed)


# ------------------------------------------------------------------ Plasma
def screens():
    """{screen number: {"plugin": wallpaper plugin, "image": its Image (a file:// URL)
    or None}} of every screen Plasma shows, read over D-Bus."""
    exe = which("busctl")
    if not exe:
        raise SystemExit("busctl not found (systemd): cannot ask Plasma for its wallpaper")
    out = {}
    for n in range(MAX_SCREENS):
        r = subprocess.run([exe, "--user", "--json=short", "call", *SHELL, "wallpaper", "u", str(n)],
                           capture_output=True, text=True, check=False)
        if r.returncode:
            if n == 0:
                raise SystemExit("Cannot read the wallpaper from Plasma over D-Bus (is Plasma "
                                 f"running?): {r.stderr.strip()}")
            break
        data = json.loads(r.stdout)["data"][0]
        if not data:                          # no such screen: the last one was before
            break
        out[n] = {"plugin": data.get("wallpaperPlugin", {}).get("data"),
                  "image": data.get("Image", {}).get("data") or None}
    return out


def set_wallpaper(system, plugin, image, screen, strict=True):
    """Set a screen's wallpaper plugin, and its image when given (a path or a URL)."""
    params = ["1", "Image", "s", url_of(image)] if image else ["0"]
    code = system.run(["busctl", "--user", "call", *SHELL, "setWallpaper", "sa{sv}u", plugin,
                       *params, str(screen)])
    if code:
        msg = f"Plasma did not take the wallpaper of screen {screen} (busctl: {code})"
        if strict:
            raise SystemExit(msg)
        print(f"  note: {msg}")


def url_of(image):
    image = str(image)
    return image if "://" in image else "file://" + quote(image)


def image_file(value):
    """The image file a wallpaper's Image names (a file:// URL or a path; a KDE
    wallpaper package: its largest image), or None."""
    if not value:
        return None
    path = Path(unquote(urlparse(value).path) if value.startswith("file://") else value)
    if (path / "contents/images").is_dir():
        return largest_image(path / "contents/images")
    return path if path.is_file() else None


def originals(now, state):
    """now, where a screen shows a result installed here: the wallpaper it replaced
    (what --apply remembered), so that 'current' is never a recolour."""
    data = System.load_state(state)
    installed, previous = set(data.get("installed", [])), data.get("previous", {})
    out = {}
    for n, s in now.items():
        f = image_file(s["image"]) if s["plugin"] == IMAGE_PLUGIN else None
        if f and f.parent == user_dir() and f.name in installed and str(n) in previous:
            s = previous[str(n)]
        out[n] = s
    return out


def current_files(now, state):
    """{image file: [screens showing it]}, the originals; fails on a screen that does
    not show an image."""
    files = {}
    for n, s in originals(now, state).items():
        if s["plugin"] != IMAGE_PLUGIN:
            raise SystemExit(f"Screen {n} shows {PLUGINS.get(s['plugin'], s['plugin'])} "
                             f"({s['plugin']}), not an image: give the image to recolour")
        f = image_file(s["image"])
        if f is None:
            raise SystemExit(f"Screen {n}: its wallpaper {s['image']} is not a file here: "
                             "give the image to recolour")
        files.setdefault(f, []).append(n)
    return files


def screens_of(a, now, state):
    """{source file: the screens it goes to} for 'current'; {} for an image given (every
    screen)."""
    return current_files(now, state) if is_current(a) else {}


def is_current(a):
    """'current' (and no file of that name): the wallpaper of each screen."""
    return a.image == CURRENT and not Path(CURRENT).exists()


def sources(a):
    """{image file: its name} (the <source> of the output names, and the part for
    -a NAME=ACCENT)."""
    if is_current(a):
        files = list(current_files(screens(), state_file("wallpaper")))
    else:
        f = Path(a.image).expanduser()
        a.image = str(f)
        if not f.is_file():
            raise SystemExit(f"Not found: {f}")
        if f.suffix.lower() not in STILL_OR_ANIMATED:
            raise SystemExit(f"{f.name}: Plasma shows {', '.join(sorted(STILL_OR_ANIMATED))} "
                             "wallpapers")
        files = [f]
    return source_names(files)


def current_items():
    """The wallpaper of each screen (the original when a recolour is set), or the error."""
    for f, on in current_files(screens(), state_file("wallpaper")).items():
        where = ", ".join(f"screen {n}" for n in on)
        yield item(f, f.name, where, current=True, thumb=f if f.suffix.lower() in IMAGES else None)


TARGET = WallpaperTarget()
