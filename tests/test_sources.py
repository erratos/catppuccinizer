"""Where sources come from (core.sources): the system locations (Target.locations,
sections of items: what is installed on the system), the other sources
(Target.links, web pages), for the GUI and --list, and an archive given as a
source."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True

from catppuccinizer.cli import main  # noqa: E402
from catppuccinizer.core import sources, wallpapers  # noqa: E402
from catppuccinizer.core.naming import source_names  # noqa: E402
from catppuccinizer.core.target import discover  # noqa: E402
from catppuccinizer.targets import image, ksplash, limine  # noqa: E402
from catppuccinizer.targets.plymouth import target as plymouth  # noqa: E402
from test_regression import FIXTURES, LIMINE_CONF, make_splash  # noqa: E402

ITEM_KEYS = {"value", "label", "note", "current", "thumb"}


def png(path, size=(4, 4)):
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (30, 30, 46)).save(path)


class Tmp(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)


class Sections(unittest.TestCase):
    def test_section_keeps_errors(self):
        def fails():
            raise SystemExit("cannot read /boot")
        self.assertEqual(sources.section("A", fails), {"section": "A", "items": [], "error": "cannot read /boot"})
        self.assertEqual(sources.section("B", lambda: iter([sources.item("x")]))["items"][0]["value"], "x")

    def test_format(self):
        text = sources.format_sources([
            {"section": "Installed", "items": [sources.item("/t/a", "A", "two-step", current=True),
                                               sources.item("b")]},
            {"section": "Empty", "items": []},
            {"section": "Installed (/boot)", "items": [], "error": "only root can read it"}],
            [sources.link("Site", "https://example.org/themes", "many themes"), sources.link("Bare", "https://b.example")])
        self.assertEqual(text, "Installed\n  * /t/a  A  (two-step)\n    b\n\nInstalled (/boot)\n  (only root can read it)\n\n"
                               "Other sources (download there, then give the downloaded folder or file)\n"
                               "  Site  https://example.org/themes\n      many themes\n  Bare  https://b.example")
        self.assertEqual(sources.format_sources([]), "Nothing found.")

    def test_links_are_https(self):
        for url in ("http://example.org", "javascript:alert(1)", "file:///etc/passwd", "//example.org"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                sources.link("x", url)

    def test_every_target(self):
        """Every target that offers system locations gives sections of well-formed
        items; every target with a source (lut has none) has other sources, https."""
        for name, t in discover().items():
            with self.subTest(target=name):
                flags = [f for o in t.all_options() for f in o.flags]
                if name == "lut":
                    self.assertEqual((t.has_locations, tuple(t.links), "--list" in flags), (False, (), False))
                    continue
                self.assertTrue(t.other_sources)
                for ln in t.other_sources:
                    self.assertEqual(set(ln), {"name", "url", "note"})
                    self.assertTrue(ln["url"].startswith("https://"))
                self.assertIn("--list", flags)
                if not t.has_locations:
                    continue
                with contextlib.redirect_stdout(io.StringIO()):
                    secs = t.locations()
                self.assertIsInstance(secs, list)
                for sec in secs:
                    self.assertTrue(sec["section"])
                    for it in sec["items"]:
                        self.assertEqual(set(it), ITEM_KEYS)

    def test_list_shows_other_sources(self):
        with mock.patch.object(plymouth, "INSTALL_DIR", "/nonexistent"), \
                contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit) as e:
            main(["plymouth", "--list"])
        self.assertEqual(e.exception.code, 0)
        self.assertIn("Other sources", out.getvalue())
        self.assertIn("https://github.com/adi1090x/plymouth-themes", out.getvalue())


class Wallpapers(Tmp):
    def test_files_and_kde_packages(self):
        png(self.tmp / "a.png")
        png(self.tmp / "set/b.jpg")
        png(self.tmp / ".hidden/c.png")
        png(self.tmp / "a/b/c/d/too-deep.png")       # 4 folders down
        (self.tmp / "notes.txt").write_text("x")
        pkg = self.tmp / "Pack/Monterey"
        png(pkg / "contents/images/1920x1080.png")
        png(pkg / "contents/images/3840x2160.png")
        png(pkg / "contents/screenshot.png")
        (pkg / "metadata.desktop").write_text("[Desktop Entry]\nName=Monterey Day\n")
        items = {Path(i["value"]).relative_to(self.tmp).as_posix(): i for i in sources.wallpapers(self.tmp)}
        self.assertEqual(sorted(items), ["Pack/Monterey/contents/images/3840x2160.png", "a.png", "set/b.jpg"])
        mon = items["Pack/Monterey/contents/images/3840x2160.png"]
        self.assertEqual((mon["label"], mon["note"]), ("Monterey Day", "Pack · KDE package"))
        self.assertEqual(mon["thumb"], str(pkg / "contents/screenshot.png"))
        self.assertEqual((items["set/b.jpg"]["label"], items["set/b.jpg"]["note"]), ("b", "set"))

    def test_sections(self):
        png(self.tmp / "mine/w.png")
        dirs = [("System wallpapers", self.tmp / "none"), ("Your wallpapers", self.tmp / "mine")]
        with mock.patch.object(sources, "wallpaper_dirs", return_value=dirs):
            secs = sources.wallpaper_sections()
            self.assertEqual([s["section"] for s in secs], [f"Your wallpapers ({self.tmp / 'mine'})"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as e:
                main(["image", "--list"])                # no image needed to list them
            self.assertEqual(e.exception.code, 0)
        self.assertIn(str(self.tmp / "mine/w.png"), out.getvalue())


class Installed(Tmp):
    def test_plymouth(self):
        for name in ("glow_mini", "hexa_mini"):
            shutil.copytree(FIXTURES / name, self.tmp / name)
        (self.tmp / "text").mkdir()                          # no image: nothing to recolour
        (self.tmp / "text/text.plymouth").write_text("[Plymouth Theme]\nName=Text\nModuleName=text\n")
        with mock.patch.object(plymouth, "INSTALL_DIR", str(self.tmp)), \
                mock.patch.object(plymouth, "default_theme", return_value="hexa_mini"):
            items = list(plymouth.installed_themes())
        self.assertEqual([Path(i["value"]).name for i in items], ["glow_mini", "hexa_mini"])
        self.assertEqual([i["current"] for i in items], [False, True])
        self.assertEqual(items[0]["thumb"], str(self.tmp / "glow_mini"))

    def test_plymouth_theme_in_use(self):
        """No theme given: the theme in use; installed themes by name; a catppuccinizer
        result in use: the theme it replaced, else the installed one its name says it was
        made from, or a clear message."""
        import argparse
        import json
        shutil.copytree(FIXTURES / "glow_mini", self.tmp / "glow_mini")
        os.environ["CATPPUCCINIZER_STATE"] = str(self.tmp / "state")
        self.addCleanup(os.environ.pop, "CATPPUCCINIZER_STATE", None)
        a = argparse.Namespace(themes=[])
        with mock.patch.object(plymouth, "INSTALL_DIR", str(self.tmp)), \
                mock.patch.object(plymouth, "default_theme", return_value="glow_mini"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(plymouth.themes_of(a), ["glow_mini"])
            self.assertEqual(plymouth.find_theme("glow_mini"), self.tmp / "glow_mini")
            with self.assertRaises(SystemExit) as e:
                plymouth.find_theme("angular")                  # not installed, not a folder
            self.assertIn("Theme not found: angular", str(e.exception))
        self.assertIn("Theme in use: glow_mini", out.getvalue())
        self.assertEqual(plymouth.themes_of(argparse.Namespace(themes=["x"])), ["x"])
        (self.tmp / "state").mkdir()
        shutil.copytree(FIXTURES / "glow_mini", self.tmp / "catppuccin-mocha-glow-mini-mauve")
        in_dir = mock.patch.object(plymouth, "INSTALL_DIR", str(self.tmp))
        with in_dir, mock.patch.object(plymouth, "default_theme",
                                       return_value="catppuccin-mocha-glow-mini-mauve"), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(plymouth.themes_of(argparse.Namespace(themes=[])), ["glow_mini"])
        self.assertIn("glow_mini (catppuccin-mocha-glow-mini-mauve was made from it)", out.getvalue())
        with in_dir, mock.patch.object(plymouth, "default_theme", return_value="catppuccin-mocha-glow"):
            with self.assertRaises(SystemExit) as e:         # glow is not installed here
                plymouth.themes_of(argparse.Namespace(themes=[]))
            self.assertIn("catppuccinizer result, and the theme it was made from is not "
                          "installed", str(e.exception))
            (self.tmp / "state/plymouth.json").write_text(json.dumps(
                {"installed": ["catppuccin-mocha-glow"], "previous": "bgrt"}))
            with contextlib.redirect_stdout(io.StringIO()):     # what it replaced comes first
                self.assertEqual(plymouth.themes_of(argparse.Namespace(themes=[])), ["bgrt"])

    def test_ksplash(self):
        make_splash(self.tmp / "test.splash")
        (self.tmp / "other").mkdir()                         # not a splash screen
        items = list(ksplash.installed(self.tmp, "test.splash"))
        self.assertEqual([(i["value"], i["label"], i["current"]) for i in items],
                         [("test.splash", "Test Splash", True)])
        self.assertEqual(items[0]["thumb"], str(self.tmp / "test.splash/contents/previews/splash.png"))

    def test_limine(self):
        esp = self.tmp / "esp"
        png(esp / "limine-splash.png")
        (esp / "limine.conf").write_text(LIMINE_CONF)
        with mock.patch.object(limine, "default_esp", return_value=esp):
            items = list(limine.current_wallpapers())
            self.assertEqual([(i["value"], i["current"]) for i in items],
                             [(str(esp / "limine-splash.png"), True)])
            if os.geteuid() != 0:
                esp.chmod(0)
                try:
                    sec = sources.section("Set in limine.conf", limine.current_wallpapers)
                finally:
                    esp.chmod(0o755)
                # only root can read it: "current", read when the command runs (with sudo)
                self.assertEqual([(i["value"], i["current"]) for i in sec["items"]], [("current", True)])
                self.assertIn("run with sudo", sec["items"][0]["note"])


if __name__ == "__main__":
    unittest.main()


def zip_of(arc, folders):
    """arc, a .zip of folders (each under its own name), returned."""
    with zipfile.ZipFile(arc, "w") as z:
        for d in folders:
            for f in sorted(d.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(d.parent).as_posix())
    return arc


class Archives(Tmp):
    """An archive given as a source: unpacked once into the cache, then the theme
    folder (or the images) found in it."""

    def setUp(self):
        super().setUp()
        env = mock.patch.dict(os.environ, {"CATPPUCCINIZER_CACHE": str(self.tmp / "cache")})
        env.start()
        self.addCleanup(env.stop)

    def themes(self, *names, marker="theme.txt"):
        out = []
        for n in names:
            (self.tmp / "src" / n).mkdir(parents=True)
            (self.tmp / "src" / n / marker).write_text("x")
            out.append(self.tmp / "src" / n)
        return out

    def test_unpacked_once(self):
        arc = zip_of(self.tmp / "My Theme.zip", self.themes("neon"))
        root = sources.unpacked(arc)
        self.assertEqual((root.name, root.parent.parent), ("my-theme", self.tmp / "cache/archives"))
        made = (root / "neon/theme.txt").stat().st_mtime_ns
        os.utime(root / "neon/theme.txt", ns=(1, 1))
        self.assertEqual(sources.unpacked(arc), root)                      # reused, not unpacked again
        self.assertEqual((root / "neon/theme.txt").stat().st_mtime_ns, 1)
        self.assertNotEqual(made, 1)
        zip_of(arc, self.themes("other"))                                  # another archive, same name
        self.assertNotEqual(sources.unpacked(arc), root)
        (self.tmp / "bad.zip").write_bytes(b"not a zip")
        with self.assertRaisesRegex(SystemExit, "bad.zip"):
            sources.unpacked(self.tmp / "bad.zip")

    def test_theme_in(self):
        self.assertIsNone(sources.theme_in(str(self.tmp), "theme.txt", "theme"))     # a folder
        self.assertIsNone(sources.theme_in(str(self.tmp / "none.zip"), "theme.txt", "theme"))
        one = zip_of(self.tmp / "one.zip", self.themes("a"))
        self.assertEqual(sources.theme_in(str(one), "theme.txt", "theme").name, "a")
        two = zip_of(self.tmp / "two.zip", self.themes("b", "c"))
        with self.assertRaisesRegex(SystemExit, r"two.zip holds 2 themes: give one of these folders\n.*/b\n.*/c$"):
            sources.theme_in(str(two), "theme.txt", "theme")
        with self.assertRaisesRegex(SystemExit, "none.zip is not a theme: no x.txt in it"):
            sources.theme_in(str(zip_of(self.tmp / "none.zip", self.themes("d"))), "x.txt", "theme")

    def test_every_folder_target(self):
        grub = zip_of(self.tmp / "grub.zip", self.themes("vimix"))
        self.assertEqual(discover()["grub"].resolve(str(grub)).name, "vimix")
        ply = self.tmp / "src/glow"
        shutil.copytree(FIXTURES / "glow_mini", ply)
        self.assertEqual(plymouth.find_theme(str(zip_of(self.tmp / "glow.zip", [ply]))).name, "glow")
        splash = self.tmp / "src/Splash Pack"
        make_splash(splash)
        self.assertEqual(ksplash.resolve(str(zip_of(self.tmp / "splash.zip", [splash]))).name, "Splash Pack")

    def test_image_archive(self):
        pkg = self.tmp / "src/Mountain"
        png(pkg / "contents/images/1920x1080.png", (8, 4))
        png(pkg / "contents/images/3840x2160.png", (16, 8))
        png(self.tmp / "src/loose/sky.jpg")
        arc = zip_of(self.tmp / "walls.zip", [pkg, self.tmp / "src/loose"])
        files = image.collect([arc])
        self.assertEqual([f.relative_to(sources.unpacked(arc)).as_posix() for f in files],
                         ["Mountain/contents/images/3840x2160.png", "loose/sky.jpg"])
        self.assertEqual(list(source_names(files).values()), ["mountain", "sky"])
        self.assertEqual([f.name for f in image.collect([self.tmp / "src"])], ["3840x2160.png", "sky.jpg"])
        out = self.tmp / "out"
        with contextlib.redirect_stdout(io.StringIO()):
            main(["image", str(arc), "-o", str(out), "-f", "mocha", "--method", "lut"])
        self.assertEqual(sorted(f.name for f in out.iterdir()),
                         ["catppuccin-mocha-mountain.png", "catppuccin-mocha-sky.jpg"])      # lut: no accent

    def test_wallpaper_given(self):
        pkg = self.tmp / "src/Mountain"
        png(pkg / "contents/images/1920x1080.png", (8, 4))
        png(pkg / "contents/images/3840x2160.png", (16, 8))
        self.assertEqual(wallpapers.given_image(pkg).name, "3840x2160.png")
        self.assertEqual(wallpapers.given_image(zip_of(self.tmp / "one.zip", [pkg])).name, "3840x2160.png")
        png(self.tmp / "src/loose/a.png")
        png(self.tmp / "src/loose/b.png")
        with self.assertRaisesRegex(SystemExit, "two.zip holds 2 images: give one of these"):
            wallpapers.given_image(zip_of(self.tmp / "two.zip", [self.tmp / "src/loose"]))
        with self.assertRaisesRegex(SystemExit, "is a folder, not an image or a KDE wallpaper package"):
            wallpapers.given_image(self.tmp / "src/loose")
        (self.tmp / "src/text").mkdir()
        (self.tmp / "src/text/x.txt").write_text("x")
        with self.assertRaisesRegex(SystemExit, "empty.zip: no image in it"):
            wallpapers.given_image(zip_of(self.tmp / "empty.zip", [self.tmp / "src/text"]))
