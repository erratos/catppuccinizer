"""Login target: recolour the wallpaper of the Plasma login screen (plasmalogin),
and set it.

The source is an image, or 'current' (the default): the login screen's wallpaper,
read from /etc/plasmalogin.conf (else from the distribution's defaults in
plasmalogin.conf.d/). That image is kept in /var/lib/plasmalogin/wallpapers/,
which only root can read: run with sudo to recolour it, or give the image. A
login screen set to another wallpaper plugin cannot be recoloured. The wallpaper
is recoloured like the image target (an animated GIF or WebP stays animated).

Every step needs sudo, as System Settings asks for it. --install copies the
result to /var/lib/plasmalogin/wallpapers/ (the greeter runs as the plasmalogin
user, who cannot read your home); --apply (which installs first) writes it into
/etc/plasmalogin.conf (a backup is made), seen at the next login screen;
--restore writes back the values it found there and removes the installed ones.
"""
from pathlib import Path

from ..core.sources import item
from ..core.system import config_text, get_ini, set_ini
from ..core.wallpapers import CURRENT, WallpaperTarget, url_of

CONF = Path("/etc/plasmalogin.conf")
DEFAULTS = [Path("/usr/lib/plasmalogin/plasmalogin.conf.d"), Path("/etc/plasmalogin.conf.d")]
PLUGIN = ("Greeter", "WallpaperPluginId")
IMAGE_GROUP = ["Greeter", "Wallpaper", "org.kde.image", "General"]
KEYS = {"plugin": PLUGIN, "image": (IMAGE_GROUP, "Image"), "preview": (IMAGE_GROUP, "PreviewImage")}
PLACE = "login screen"


class LoginWallpaper(WallpaperTarget):
    name = "login"
    help = "recolour the Plasma login screen wallpaper (plasmalogin) and set it"
    touches = "the login screen: /etc/plasmalogin.conf and /var/lib/plasmalogin/wallpapers"
    what = "the login screen's wallpaper (sudo: only root can read it)"
    shown_title = "On your login screen now"
    apply_help = "install, then set it as the login screen wallpaper in /etc/plasmalogin.conf"
    apply_explain = ("Here: Image and PreviewImage in /etc/plasmalogin.conf, as System Settings "
                     "would do (a backup is made); seen at the next login screen. The values "
                     "found there are remembered.")
    system_wide = True
    tips = ["The login screen runs as the plasmalogin user, who cannot read your home: the "
            "result is copied to /var/lib/plasmalogin/wallpapers/."]

    @property
    def install_dir(self):
        return Path("/var/lib/plasmalogin/wallpapers")

    def now(self):
        text = config_text(CONF)
        written = {k: get_ini(text, *where) or None for k, where in KEYS.items()}
        defaults = default_values()
        return {"written": written,
                "plugin": written["plugin"] or defaults["plugin"],
                "image": written["image"] or defaults["image"]}

    def shown(self, now):
        return {PLACE: {"plugin": now["plugin"], "image": now["image"]}}

    def remember(self, now):
        return {PLACE: {**self.shown(now)[PLACE], "written": now["written"]}}

    def show(self, system, place, image, plugin):
        url = url_of(image) if image else None
        write(system, {"plugin": plugin, "image": url, "preview": url})

    def put_back(self, system, place, kept):
        write(system, kept["written"])            # the values found, a missing one removed

    def describe(self, place):
        return f"the {place}"

    def current_items(self):
        try:
            yield from super().current_items()
        except SystemExit as e:
            if "only be read by root" not in str(e):
                raise
            yield item(CURRENT, "Current login screen wallpaper",
                       "the one /etc/plasmalogin.conf sets, read when the command runs (only "
                       "root can read it: run with sudo)", current=True)


def default_values():
    """The values of the distribution's plasmalogin.conf.d files (the last one wins)."""
    out = dict.fromkeys(KEYS)
    for d in DEFAULTS:
        for f in sorted(d.glob("*.conf")) if d.is_dir() else []:
            text = config_text(f)
            out.update({k: v for k, where in KEYS.items() if (v := get_ini(text, *where))})
    return out


def write(system, values):
    """Set these keys of /etc/plasmalogin.conf ({"plugin", "image", "preview"}: a
    value, or None to remove the key), in one write, after a backup."""
    text = config_text(CONF)
    new = text
    for k, v in values.items():
        new = set_ini(new, *KEYS[k], v)
    if new != text:
        system.write_text(CONF, new, backup=True)
    else:
        print(f"  {CONF}: nothing to change")


TARGET = LoginWallpaper()
