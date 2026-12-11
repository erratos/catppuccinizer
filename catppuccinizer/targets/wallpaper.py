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

from ..core.system import which
from ..core.wallpapers import IMAGE_PLUGIN, WallpaperTarget, url_of

SHELL = ("org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell")
MAX_SCREENS = 32


class DesktopWallpaper(WallpaperTarget):
    name = "wallpaper"
    help = "recolour the KDE Plasma desktop wallpaper and set it"
    touches = "your Plasma desktop: its wallpaper and ~/.local/share/wallpapers"
    what = "the wallpaper of each screen"
    shown_title = "On your desktop now"
    apply_help = "install, then set it as the wallpaper (every screen; 'current': each screen its own)"
    apply_explain = ("Here: Plasma's wallpaper is set at once, screen by screen, over D-Bus, as "
                     "the wallpaper settings would do; the previous one is remembered.")
    tips = ["Plasma sets the wallpaper per screen; 'current' recolours each screen's own, "
            "an image given goes to every screen."]

    def now(self):
        return screens()

    def shown(self, now):
        return now

    def show(self, system, screen, image, plugin):
        plugin = plugin or IMAGE_PLUGIN
        params = ["1", "Image", "s", url_of(image)] if image and plugin == IMAGE_PLUGIN else ["0"]
        code = system.run(["busctl", "--user", "call", *SHELL, "setWallpaper", "sa{sv}u", plugin,
                           *params, str(screen)])
        if code:
            raise SystemExit(f"Plasma did not take the wallpaper of screen {screen} (busctl: {code})")

    def place_of(self, key):
        return int(key)

    def describe(self, screen):
        return f"screen {screen}"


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


TARGET = DesktopWallpaper()
