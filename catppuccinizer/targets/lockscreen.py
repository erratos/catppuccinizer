"""Lock screen target: recolour the wallpaper of the KDE Plasma lock screen, and set it.

The source is an image, or 'current' (the default): the lock screen's wallpaper,
read from kscreenlockerrc. A lock screen that shows something else than an image
(a slideshow, the picture of the day, a plain colour) cannot be recoloured: give
an image then. The wallpaper is recoloured like the image target (keys for flat
art, the LUT for photos; an animated GIF or WebP stays animated).

--install copies the result to ~/.local/share/wallpapers/catppuccinizer-lockscreen;
--apply (which installs first) sets it in kscreenlockerrc (kwriteconfig6), seen
the next time the screen locks; --restore sets the previous wallpaper again and
removes the installed ones. Once a recoloured wallpaper is set, 'current' is
still the original one, so another flavour or accent never recolours a recolour.
"""
import subprocess

from ..core.system import which
from ..core.wallpapers import WallpaperTarget, url_of, user_wallpapers

FILE = "kscreenlockerrc"
PLUGIN = (["Greeter"], "WallpaperPlugin")                 # unset: org.kde.image
IMAGE_GROUP = ["Greeter", "Wallpaper", "org.kde.image", "General"]
IMAGE_KEYS = ("Image", "PreviewImage")                    # both name the image
PLACE = "lock screen"


class LockScreenWallpaper(WallpaperTarget):
    name = "lockscreen"
    help = "recolour the KDE Plasma lock screen wallpaper and set it"
    touches = "your Plasma lock screen: kscreenlockerrc and ~/.local/share/wallpapers"
    what = "the lock screen's wallpaper"
    shown_title = "On your lock screen now"
    apply_help = "install, then set it as the lock screen wallpaper"
    apply_explain = ("Here: the lock screen's wallpaper in kscreenlockerrc (kwriteconfig6), as "
                     "System Settings would do; seen the next time the screen locks. The "
                     "previous one is remembered.")

    own_install_dir = True

    @property
    def install_dir(self):
        return user_wallpapers() / "catppuccinizer-lockscreen"

    def now(self):
        return {"plugin": read(*PLUGIN) or None, "image": read(IMAGE_GROUP, "Image") or None}

    def shown(self, now):
        return {PLACE: now}

    def show(self, system, place, image, plugin):
        write(system, *PLUGIN, plugin)
        for key in IMAGE_KEYS:
            write(system, IMAGE_GROUP, key, url_of(image) if image else None)

    def describe(self, place):
        return f"the {place}"


def groups(names):
    return [x for g in names for x in ("--group", g)]


def read(group, key):
    """A value of kscreenlockerrc ('' when unset)."""
    exe = which("kreadconfig6")
    if not exe:
        raise SystemExit("kreadconfig6 not found (KDE Plasma 6)")
    r = subprocess.run([exe, "--file", FILE, *groups(group), "--key", key],
                       capture_output=True, text=True, check=False)
    return r.stdout.strip()


def write(system, group, key, value):
    """Set a value of kscreenlockerrc, or delete it (value None)."""
    code = system.run(["kwriteconfig6", "--file", FILE, *groups(group), "--key", key,
                       *(["--delete"] if value is None else [value])])
    if code:
        raise SystemExit(f"kwriteconfig6 could not write {key} in {FILE} (code {code})")


TARGET = LockScreenWallpaper()
