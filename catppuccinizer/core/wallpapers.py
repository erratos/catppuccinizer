"""What the wallpaper targets share (the desktop, the lock screen…): the current
wallpaper -> recoloured (core.picture) -> installed -> set -> set back.

A WallpaperTarget subclass says where the wallpaper is shown (its places: the
screens of the desktop, the lock screen…), how to read it and how to set it:

    now()                    what is shown now, read from the system (JSON-able)
    shown(now)               {place: {"plugin": its wallpaper plugin or None (the
                             default), "image": its Image (a file:// URL) or None}}
    show(system, place, image, plugin)
                             set it (image: a path or a URL, or None)
    remember(now) / put_back(system, place, kept)
                             what apply keeps of each place, and restore sets back
                             (by default shown(now) and show())

system_wide: the state file is the system's (/var/lib/catppuccinizer), the steps
need sudo.

The source is an image, or 'current' (the default): the image each place shows
(several places, several images: each one recoloured for its places). --install
copies the results to install_dir, --apply sets them, remembering what each
place showed (in the target's state file), --restore sets that back and removes
the copies. When a place shows a result installed here, 'current' is what it
replaced: another flavour or accent never recolours a recolour.
"""
import os
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from . import picture, recolor
from .formats import is_animated
from .naming import source_names
from .online import KDE_WALLPAPERS, WALLHAVEN
from .options import PREVIEW_ANIMATION, Option, previewing, step
from .parts import check_parts, single
from .paths import state_file, user_home
from .sources import (IMAGES, PACKAGE, WALLPAPER_LINKS, image_files, is_archive_file, item, largest_image,
                      section, tidy, unpacked, wallpaper_sections)
from .system import System
from .target import Target

CURRENT = "current"
IMAGE_PLUGIN = "org.kde.image"
PLUGINS = {"org.kde.slideshow": "a slideshow", "org.kde.potd": "the picture of the day",
           "org.kde.color": "a plain colour"}
SHOWN = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}     # what Plasma shows


def user_wallpapers():
    """The user's wallpapers, which Plasma's wallpaper settings list."""
    return user_home() / ".local/share/wallpapers"


def url_of(image):
    image = str(image)
    return image if "://" in image else "file://" + quote(image)


def image_file(value):
    """The image file a wallpaper's Image names (a file:// URL or a path; a KDE
    wallpaper package: its largest image), or None."""
    if not value:
        return None
    path = Path(unquote(urlparse(value).path) if value.startswith("file://") else value)
    if (path / PACKAGE).is_dir():
        return largest_image(path / PACKAGE)
    return path if path.is_file() else None


def given_image(path):
    """The image a wallpaper given as path is: path, the largest image of a KDE
    wallpaper package, or the one image of an archive (SystemExit when it has
    several: the files to give instead)."""
    if is_archive_file(path):
        found = image_files(unpacked(path), SHOWN)
        if len(found) == 1:
            return found[0]
        if not found:
            raise SystemExit(f"{path.name}: no image in it ({', '.join(sorted(SHOWN))})")
        raise SystemExit(f"{path.name} holds {len(found)} images: give one of these\n"
                         + "\n".join(f"  {tidy(f)}" for f in found))
    if path.is_dir():
        img = largest_image(path / PACKAGE, SHOWN) if (path / PACKAGE).is_dir() else None
        if not img:
            raise SystemExit(f"{path} is a folder, not an image or a KDE wallpaper package")
        return img
    return path


class WallpaperTarget(Target):
    links = WALLPAPER_LINKS
    online = [WALLHAVEN, KDE_WALLPAPERS]
    default_out = "wallpapers"
    what = "the wallpaper"           # what is recoloured, in the help
    shown_title = "Shown now"        # the section of --list with the current image(s)
    apply_help = "install, then set it"
    apply_explain = None
    system_wide = False
    own_install_dir = False          # install_dir is the target's own: removed once empty

    @property
    def install_dir(self):
        return user_wallpapers()

    @property
    def state(self):
        return state_file(self.name, system=self.system_wide)

    # --------------------------------------------------- the subclass's part
    def now(self):
        raise NotImplementedError

    def shown(self, now):
        raise NotImplementedError

    def show(self, system, place, image, plugin):
        raise NotImplementedError

    def remember(self, now):
        """{place: what apply keeps of it}: by default what shown() gives."""
        return self.shown(now)

    def put_back(self, system, place, kept):
        """restore: set back what remember() kept of a place."""
        self.show(system, place, kept.get("image"), kept.get("plugin"))

    def place_of(self, key):
        """A place from its key in the state file (a str)."""
        return key

    def describe(self, place):
        """A place, in a message ('screen 0', 'the lock screen')."""
        return str(place)

    # ------------------------------------------------------------ options
    def options(self):
        sudo = "run" if self.system_wide else None
        root = " (sudo)" if self.system_wide else ""
        return [
            Option("image", label="Wallpaper", nargs="?", default=CURRENT, metavar="IMAGE",
                   accept="image", help=f"image, KDE wallpaper package or archive (.zip, .tar.*) to "
                                        f"recolour, or 'current' (default): {self.what}"),
            *recolor.method_options(),
            PREVIEW_ANIMATION.replace(
                help="only render the animated wallpaper, for the first flavour and accent, as "
                     "an animated WebP of before | after into <out>/previews/"),
            step("install", sudo=sudo, help=f"copy the result to {tidy(self.install_dir)}{root}"),
            step("apply", sudo=sudo, help=self.apply_help + root, explain=self.apply_explain),
            step("restore", sudo=sudo,
                 help=f"set the previous wallpaper again and remove the installed ones{root}"),
        ]

    def check(self, a):
        if not (a.install or a.apply or a.preview_animation or a.part_accents):
            return
        files = self.sources(a)
        names = list(files.values())
        check_parts(a, names)
        if (a.install or a.apply) and (len(a.flavor) > 1 or not single(a, names)):
            raise SystemExit("--install / --apply need a single flavour and a single accent "
                             "(-f FLAVOR -a ACCENT)")
        if a.preview_animation and not any(is_animated(f) for f in files):
            raise SystemExit("--preview-animation: the wallpaper is not an animated GIF or WebP "
                             "(--preview shows it)")

    def locations(self):
        return [section(self.shown_title, self.current_items), *wallpaper_sections()]

    # -------------------------------------------------------------- build
    def colours(self, a):
        return [recolor.colour_report(path, *recolor.plan(path, a, verbose=False), part=src)
                for path, src in self.sources(a).items()]

    def outputs(self, a):
        return [p for path, src in self.sources(a).items() for p in picture.outputs(path, src, a)]

    def build(self, a):
        files = self.sources(a)
        a.out.mkdir(parents=True, exist_ok=True)
        built = []
        for path, src in files.items():
            built += [(path, dst) for _, _, dst in picture.build(path, src, a)]
        return None if previewing(a) else built or None

    # -------------------------------------------------------------- steps
    def install(self, a, built, system):
        for _, dst in built:
            system.install_file(dst, self.install_dir, self.state, "file name")

    def apply(self, a, built, system):
        now = self.now()
        shown = self.shown(now)
        system.keep_previous(self.state, {str(p): s for p, s in self.remember(now).items()})
        on = self.current_files(shown) if is_current(a) else {}
        for path, dst in built:
            for place in on.get(path, shown):
                self.show(system, place, self.install_dir / dst.name, IMAGE_PLUGIN)

    def restore(self, a, system):
        state, installed = system.restore_state(self.state, "file name")
        for key, s in state.get("previous", {}).items():
            try:
                self.put_back(system, self.place_of(key), s)
            except SystemExit as e:            # a screen gone since: the others still
                print(f"  note: {e}")
        system.uninstall(self.state, self.install_dir, installed)
        d = self.install_dir
        if self.own_install_dir and d.is_dir() and not any(d.iterdir()):
            system.remove(d)                   # a folder of its own, left empty

    # ------------------------------------------------------------ sources
    def sources(self, a):
        """{image file: its name} (the <source> of the output names, and the part for
        -a NAME=ACCENT)."""
        if is_current(a):
            return source_names(list(self.current_files(self.shown(self.now()))))
        f = given_image(Path(a.image).expanduser())
        a.image = str(f)
        if not f.is_file():
            raise SystemExit(f"Not found: {f}")
        if f.suffix.lower() not in SHOWN:
            raise SystemExit(f"{f.name}: Plasma shows {', '.join(sorted(SHOWN))} wallpapers")
        return source_names([f])

    def originals(self, shown):
        """shown, where a place shows a result installed here: what it replaced (as
        --apply remembered it)."""
        data = System.load_state(self.state)
        installed, previous = set(data.get("installed", [])), data.get("previous", {})
        out = {}
        for place, s in shown.items():
            f = image_file(s["image"]) if (s["plugin"] or IMAGE_PLUGIN) == IMAGE_PLUGIN else None
            if (f and f.parent == self.install_dir and f.name in installed
                    and str(place) in previous):
                s = previous[str(place)]
            out[place] = s
        return out

    def current_files(self, shown):
        """{image file: [places showing it]}, the originals; fails on a place that does
        not show an image file."""
        files = {}
        for place, s in self.originals(shown).items():
            plugin = s["plugin"] or IMAGE_PLUGIN
            where = self.describe(place)
            if plugin != IMAGE_PLUGIN:
                raise SystemExit(f"{where[0].upper()}{where[1:]} shows {PLUGINS.get(plugin, plugin)} "
                                 f"({plugin}), not an image: give the image to recolour")
            f = image_file(s["image"])
            if f is None:
                why = ("can only be read by root: run with sudo, or give the image to recolour"
                       if unreadable(s["image"]) else "is not a file here: give the image to recolour")
                raise SystemExit(f"{where[0].upper()}{where[1:]}: its wallpaper {s['image']} {why}")
            files.setdefault(f, []).append(place)
        return files

    def current_items(self):
        """The image of each place (the original when a recolour is shown), or the error."""
        for f, places in self.current_files(self.shown(self.now())).items():
            yield item(f, f.name, ", ".join(self.describe(p) for p in places), current=True,
                       thumb=f if f.suffix.lower() in IMAGES else None)


def unreadable(value):
    """Whether the file a wallpaper's Image names exists but this user may not read it."""
    if not value:
        return False
    path = unquote(urlparse(value).path) if value.startswith("file://") else value
    try:
        os.stat(path)
    except PermissionError:
        return True
    except OSError:
        return False
    return not os.access(path, os.R_OK)


def is_current(a):
    """'current' (and no file of that name): what is shown now."""
    return a.image == CURRENT and not Path(CURRENT).exists()
