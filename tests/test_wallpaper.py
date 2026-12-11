"""The wallpaper target against a Plasma simulated here: its screens are read and set
through wallpaper.screens() and busctl, which the tests replace."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.dont_write_bytecode = True

from catppuccinizer.cli import main  # noqa: E402
from catppuccinizer.core.system import System  # noqa: E402
from catppuccinizer.core import wallpapers  # noqa: E402
from catppuccinizer.targets import wallpaper  # noqa: E402


def flat(path, colour):
    im = Image.new("RGB", (96, 64), (20, 22, 34))
    ImageDraw.Draw(im).ellipse([20, 12, 60, 52], outline=colour, width=4)
    im.save(path)
    return path


class Plasma:
    """Screens as Plasma would give them, changed by the busctl commands run."""

    def __init__(self, screens):
        self.screens = screens
        self.calls = []

    def read(self):
        return {n: dict(s) for n, s in self.screens.items()}

    def run(self, system, cmd):
        cmd = [str(c) for c in cmd]
        self.calls.append(cmd)
        assert cmd[:2] == ["busctl", "--user"] and cmd[6:8] == ["setWallpaper", "sa{sv}u"], cmd
        if system.dry_run:
            return 0
        plugin, count, screen = cmd[8], cmd[9], int(cmd[-1])
        self.screens[screen] = {"plugin": plugin,
                                "image": cmd[12] if count == "1" else self.screens[screen]["image"]}
        return 0


class Wallpaper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.home = self.d / "home"
        self.home.mkdir()
        env = mock.patch.dict(os.environ, {"HOME": str(self.home),
                                           "CATPPUCCINIZER_STATE": str(self.d / "state")})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)
        self.a = flat(self.d / "a.png", (230, 120, 200))
        self.b = flat(self.d / "b.png", (120, 200, 240))

    def plasma(self, screens):
        p = Plasma(screens)
        for patch in (mock.patch.object(wallpaper, "screens", p.read),
                      mock.patch.object(System, "run", lambda system, cmd: p.run(system, cmd))):
            patch.start()
            self.addCleanup(patch.stop)
        return p

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            main(["wallpaper", *map(str, args), "-o", str(self.d / "out")])
        return out.getvalue()

    def url(self, path):
        return "file://" + str(path)

    def test_current_each_screen_its_own(self):
        p = self.plasma({0: {"plugin": "org.kde.image", "image": self.url(self.a)},
                         1: {"plugin": "org.kde.image", "image": self.url(self.b)}})
        self.cli("-f", "mocha", "--apply")
        walls = self.home / ".local/share/wallpapers"
        shown = {n: Path(s["image"][len("file://"):]) for n, s in p.screens.items()}
        self.assertEqual({n: f.parent for n, f in shown.items()}, {0: walls, 1: walls})
        self.assertEqual((shown[0].name, shown[1].name),
                         ("catppuccin-mocha-a-mauve.png", "catppuccin-mocha-b-mauve.png"))
        self.assertTrue(all(f.is_file() for f in shown.values()))
        # 'current' is still the original: another flavour recolours a.png and b.png again
        self.cli("-f", "latte", "--apply")
        self.assertEqual(sorted(f.name for f in walls.iterdir()),
                         ["catppuccin-latte-a-mauve.png", "catppuccin-latte-b-mauve.png",
                          "catppuccin-mocha-a-mauve.png", "catppuccin-mocha-b-mauve.png"])
        self.assertTrue(p.screens[1]["image"].endswith("/catppuccin-latte-b-mauve.png"))
        # restore: the wallpapers before the first apply, the installed ones removed
        self.cli("--restore")
        self.assertEqual(p.screens, {0: {"plugin": "org.kde.image", "image": self.url(self.a)},
                                     1: {"plugin": "org.kde.image", "image": self.url(self.b)}})
        self.assertEqual(list(walls.iterdir()), [])
        self.assertFalse((self.d / "state/wallpaper.json").exists())

    def test_image_given_every_screen(self):
        p = self.plasma({0: {"plugin": "org.kde.potd", "image": None},
                         1: {"plugin": "org.kde.image", "image": self.url(self.b)}})
        with self.assertRaises(SystemExit) as e:       # the picture of the day: no image
            self.cli("--names")
        self.assertIn("Screen 0 shows the picture of the day", str(e.exception))
        self.cli(self.a, "-f", "mocha", "--apply")
        self.assertEqual({s["image"].rsplit("/", 1)[1] for s in p.screens.values()},
                         {"catppuccin-mocha-a-mauve.png"})
        self.cli("--restore")
        self.assertEqual(p.screens[0]["plugin"], "org.kde.potd")
        self.assertIn(["busctl", "--user", "call", "org.kde.plasmashell", "/PlasmaShell",
                       "org.kde.PlasmaShell", "setWallpaper", "sa{sv}u", "org.kde.potd", "0", "0"],
                      p.calls)
        self.assertEqual(p.screens[1]["image"], self.url(self.b))

    def test_checks(self):
        p = self.plasma({0: {"plugin": "org.kde.image", "image": self.url(self.a)}})
        with self.assertRaises(SystemExit) as e:
            self.cli("-f", "mocha", "latte", "--apply")
        self.assertIn("single flavour", str(e.exception))
        with self.assertRaises(SystemExit) as e:
            self.cli("--preview-animation")
        self.assertIn("not an animated", str(e.exception))
        with self.assertRaises(SystemExit) as e:
            self.cli(self.d / "missing.png")
        self.assertIn("Not found", str(e.exception))
        out = self.cli("-f", "mocha", "--apply", "--dry-run")
        self.assertIn("would copy", out)
        self.assertEqual((len(p.calls), p.screens[0]["image"]), (1, self.url(self.a)))
        self.assertFalse((self.home / ".local/share/wallpapers").exists())

    def test_screens_read_over_dbus(self):
        """busctl's JSON, screen after screen until an empty one."""
        replies = [{"type": "a{sv}", "data": [{"wallpaperPlugin": {"type": "s", "data": "org.kde.image"},
                                                "Image": {"type": "s", "data": "file:///w/a%20b.png"}}]},
                   {"type": "a{sv}", "data": [{}]}]

        def run(cmd, **kw):
            n = int(cmd[-1])
            return subprocess.CompletedProcess(cmd, 0, json.dumps(replies[n]), "")
        with mock.patch.object(wallpaper.subprocess, "run", run), \
                mock.patch.object(wallpaper, "which", return_value="/usr/bin/busctl"):
            self.assertEqual(wallpaper.screens(),
                             {0: {"plugin": "org.kde.image", "image": "file:///w/a%20b.png"}})
        self.assertEqual(wallpapers.image_file(self.url(self.a)), self.a)
        self.assertEqual(wallpapers.url_of(Path("/w/a b.png")), "file:///w/a%20b.png")


@unittest.skipUnless(shutil.which("kwriteconfig6") and shutil.which("kreadconfig6"),
                     "KDE's kreadconfig6 / kwriteconfig6 are not installed")
class LockScreen(unittest.TestCase):
    """The lockscreen target with the real kreadconfig6 / kwriteconfig6, on a
    kscreenlockerrc in a temporary home."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.home = self.d / "home"
        (self.home / ".config").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"HOME": str(self.home),
                                           "XDG_CONFIG_HOME": str(self.home / ".config"),
                                           "CATPPUCCINIZER_STATE": str(self.d / "state")})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(self.tmp.cleanup)
        self.a = flat(self.d / "a.png", (230, 120, 200))
        self.rc = self.home / ".config/kscreenlockerrc"
        self.before = ("[Daemon]\nTimeout=15\n\n[Greeter][Wallpaper][org.kde.image][General]\n"
                       f"Image=file://{self.a}\nPreviewImage=file://{self.a}\n")
        self.rc.write_text(self.before)

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            main(["lockscreen", *map(str, args), "-o", str(self.d / "out")])

    def test_apply_restore(self):
        from catppuccinizer.targets import lockscreen
        self.cli("-f", "mocha", "--apply")
        installed = self.home / ".local/share/wallpapers/catppuccinizer-lockscreen/catppuccin-mocha-a-mauve.png"
        self.assertTrue(installed.is_file())
        self.assertEqual(lockscreen.TARGET.now(), {"plugin": "org.kde.image",
                                                   "image": f"file://{installed}"})
        self.assertIn(f"PreviewImage=file://{installed}", self.rc.read_text())
        # 'current' is still a.png: another flavour recolours it, not the recolour
        self.cli("-f", "latte", "--apply")
        self.assertTrue(lockscreen.TARGET.now()["image"].endswith("/catppuccin-latte-a-mauve.png"))
        self.cli("--restore")
        self.assertEqual(lockscreen.TARGET.now(), {"plugin": None, "image": f"file://{self.a}"})
        self.assertIn("Timeout=15", self.rc.read_text())
        self.assertNotIn("WallpaperPlugin", self.rc.read_text())
        self.assertFalse(installed.parent.exists())           # its own folder, left empty: removed

    def test_not_an_image(self):
        self.rc.write_text("[Greeter]\nWallpaperPlugin=org.kde.potd\n")
        with self.assertRaises(SystemExit) as e:
            self.cli("--names")
        self.assertIn("The lock screen shows the picture of the day", str(e.exception))

class Login(unittest.TestCase):
    """The login target on a plasmalogin.conf, its defaults and its wallpapers folder
    in a temporary folder (the real ones need root)."""

    def setUp(self):
        from catppuccinizer.targets import login
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.conf, self.walls = self.d / "etc/plasmalogin.conf", self.d / "plasmalogin/wallpapers"
        (self.d / "lib/conf.d").mkdir(parents=True)
        (self.d / "lib/conf.d/10-distro.conf").write_text(
            "[Greeter]\nWallpaperPluginId=org.kde.image\n\n"
            "[Greeter][Wallpaper][org.kde.image][General]\nImage=file:///usr/share/default.jpg\n")
        self.a = flat(self.d / "a.png", (230, 120, 200))
        self.conf.parent.mkdir()
        self.before = ("[Greeter]\nPreselectedUser=someone\n\n"
                       f"[Greeter][Wallpaper][org.kde.image][General]\nImage=file://{self.a}\n")
        self.conf.write_text(self.before)
        for patch in (mock.patch.object(login, "CONF", self.conf),
                      mock.patch.object(login, "DEFAULTS", [self.d / "lib/conf.d"]),
                      mock.patch.object(type(login.TARGET), "install_dir", property(lambda t: self.walls)),
                      mock.patch.dict(os.environ, {"CATPPUCCINIZER_STATE": str(self.d / "state")})):
            patch.start()
            self.addCleanup(patch.stop)
        self.login = login

    def cli(self, *args):
        with contextlib.redirect_stdout(io.StringIO()):
            main(["login", *map(str, args), "-o", str(self.d / "out")])

    def test_apply_restore(self):
        self.cli("-f", "mocha", "--apply")
        installed = self.walls / "catppuccin-mocha-a-mauve.png"
        self.assertTrue(installed.is_file())
        text = self.conf.read_text()
        self.assertIn(f"Image=file://{installed}\nPreviewImage=file://{installed}\n", text)
        self.assertIn("PreselectedUser=someone\nWallpaperPluginId=org.kde.image\n", text)
        self.assertEqual(len(list(self.conf.parent.glob("plasmalogin.conf.*.bak"))), 1)
        self.cli("-f", "latte", "--apply")          # 'current' is still a.png
        self.assertIn("catppuccin-latte-a-mauve.png", self.conf.read_text())
        self.cli("--restore")
        self.assertEqual(self.conf.read_text(), self.before)      # byte for byte
        self.assertEqual(list(self.walls.iterdir()), [])          # the system's folder stays

    def test_defaults_and_errors(self):
        self.conf.write_text("[Greeter]\nPreselectedUser=someone\n")
        self.assertEqual(self.login.TARGET.now()["image"], "file:///usr/share/default.jpg")
        with self.assertRaises(SystemExit) as e:   # the default image does not exist here
            self.cli("--names")
        self.assertIn("is not a file here", str(e.exception))
        self.conf.write_text("[Greeter]\nWallpaperPluginId=org.kde.potd\n")
        with self.assertRaises(SystemExit) as e:
            self.cli("--names")
        self.assertIn("The login screen shows the picture of the day", str(e.exception))

if __name__ == "__main__":
    unittest.main()
