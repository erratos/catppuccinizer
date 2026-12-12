"""Icon themes (targets/icons.py): one colour table per theme, Plasma's colour-scheme
style recoloured by meaning, the folder colour as the accent, PNG icons taking the
table's targets, a theme built on another read with it."""
import argparse
import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.dont_write_bytecode = True

from catppuccinizer.core import folder, recolor                              # noqa: E402
from catppuccinizer.core.formats import collect_icon_colours, recolour_text  # noqa: E402
from catppuccinizer.core.mapping import choose_accent, scheme_lookup         # noqa: E402
from catppuccinizer.core.options import defaults                            # noqa: E402
from catppuccinizer.core.palette import rgb, rgb2hex                         # noqa: E402
from catppuccinizer.core.system import System, copy_folder                  # noqa: E402
from catppuccinizer.targets import icons                                    # noqa: E402

STYLE = ('<style id="current-color-scheme" type="text/css">.ColorScheme-Text { color:#232629; } '
         '.ColorScheme-Highlight { color:#3daee980; } .ColorScheme-Other { color:#123456; }</style>')
SVG_HEAD = '<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16">'
SYMBOLIC = f'{SVG_HEAD}{STYLE}<path class="ColorScheme-Text" style="fill:currentColor"/></svg>'
FOLDER = SVG_HEAD + '<path d="M0 0h16v16H0z" fill="#5294e2"/><path style="fill:#4877b1"/><path fill="#ffffff"/></svg>'
APP = (SVG_HEAD + '<path fill="#5294e2"/><path fill="#5395e4"/><path fill="#da4453"/>'
       '<path fill="#da4453"/><path fill="#da4453"/></svg>')
INDEX = "[Icon Theme]\nName={name}\nInherits=hicolor\nDirectories={dirs}\n"


def args(**kw):
    a = defaults(recolor.method_options(), **{"flavor": ["mocha"], "accent": ["mauve"], "map": [],
                                              "part_accents": {}, **kw})
    return argparse.Namespace(**vars(a))


def quiet(fn, *a, **kw):
    with contextlib.redirect_stdout(io.StringIO()):
        return fn(*a, **kw)


def make_themes(icons_dir):
    """Base (a folder icon, an app, a PNG app) and Base-Dark (its symbolic icons;
    its 64x64 a link to Base's, as Papirus-Dark to Papirus)."""
    base, dark = icons_dir / "Base", icons_dir / "Base-Dark"
    (base / "64x64/places").mkdir(parents=True)
    (base / "64x64/apps").mkdir()
    (base / "index.theme").write_text(INDEX.format(name="Base", dirs="64x64/places,64x64/apps"))
    (base / "64x64/places/folder-blue.svg").write_text(FOLDER)
    (base / "64x64/places/folder.svg").symlink_to("folder-blue.svg")
    (base / "64x64/apps/app.svg").write_text(APP)
    im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    ImageDraw.Draw(im).ellipse([4, 4, 60, 60], fill=(0x52, 0x94, 0xe2, 255))
    im.save(base / "64x64/apps/png-app.png")
    (base / "icon-theme.cache").write_bytes(b"cache")
    (dark / "16x16/actions").mkdir(parents=True)
    (dark / "index.theme").write_text(INDEX.format(name="Base Dark", dirs="16x16/actions,64x64/apps"))
    (dark / "16x16/actions/go.svg").write_text(SYMBOLIC)
    (dark / "64x64").symlink_to("../Base/64x64")
    return base, dark


class IconSyntax(unittest.TestCase):
    def test_style_not_counted(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.svg"
            f.write_text(SYMBOLIC.replace("</svg>", '<path fill="#da4453"/></svg>'))
            bad = Path(tmp) / "b.svg"
            bad.write_bytes(b"<svg>\xff\xfe</svg>")
            counts, classes, unread = collect_icon_colours([f, bad])
        self.assertEqual(counts, {"#da4453": 1})
        self.assertEqual(classes, {"Text", "Highlight", "Other"})
        self.assertEqual(unread, [bad])                    # not UTF-8: copied as it is

    def test_style_by_meaning(self):
        new = recolour_text(SYMBOLIC.replace("</svg>", '<path fill="#da4453"/></svg>'), "svg",
                            {"#da4453": "#f38ba8"}, scheme_lookup("mocha", "peach"))
        self.assertIn(f".ColorScheme-Text {{ color:{rgb2hex(rgb('mocha', 'text'))}; }}", new)
        self.assertIn(f".ColorScheme-Highlight {{ color:{rgb2hex(rgb('mocha', 'peach'))}80; }}", new)
        self.assertIn(".ColorScheme-Other { color:#123456; }", new)       # unknown class: kept
        self.assertIn('fill="#f38ba8"', new)


class Accent(unittest.TestCase):
    def table(self):
        return {"blue": {"source": "#5294e2", "target": "blue", "count": 9},
                "blue-2": {"source": "#5395e4", "target": "accent", "count": 20},
                "red": {"source": "#da4453", "target": "red", "count": 3}}

    def test_folder_colours_exactly(self):
        colors = self.table()
        choose_accent(colors, "theme", "icons", ["#5294e2"])
        self.assertEqual({n: c["target"] for n, c in colors.items()},
                         {"blue": "accent", "blue-2": "blue", "red": "red"})   # close is not same
        colors = self.table()
        choose_accent(colors, "dominant", "icons", ["#5294e2"])
        self.assertEqual(colors["blue-2"]["target"], "accent")               # the text rule

    def test_table_for_images(self):
        img = {"blue": {"source": "#5395e3", "target": "sapphire", "share": 0.9},
               "green": {"source": "#40a02b", "target": "green", "share": 0.1}}
        choose_accent(img, "theme", "image", {"#5294e2": "accent", "#da4453": "red"})
        self.assertEqual(img["blue"]["target"], "accent")
        self.assertEqual(img["green"]["target"], "green")


class Theme(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base, self.dark = make_themes(self.tmp / "icons")

    def test_which_folders(self):
        cursors = self.tmp / "icons/cursors-only"
        (cursors / "cursors").mkdir(parents=True)
        (cursors / "index.theme").write_text("[Icon Theme]\nName=Cursors\n")
        hicolor = self.tmp / "icons/hicolor"
        hicolor.mkdir()
        (hicolor / "index.theme").write_text(INDEX.format(name="Hicolor", dirs="48x48/apps"))
        self.assertTrue(icons.is_icon_theme(self.base))
        self.assertFalse(icons.is_icon_theme(cursors))
        self.assertFalse(icons.is_icon_theme(hicolor))
        self.assertEqual(icons.siblings(self.dark), [self.tmp / "icons/Base"])
        self.assertEqual(icons.siblings(self.base), [])
        self.assertEqual(icons.folder_icon([self.dark, self.base]),
                         (self.base / "64x64/places/folder-blue.svg").resolve())

    def test_analyse(self):
        fold, sibs, unread = quiet(icons.analyse, self.dark, args())
        self.assertEqual(sibs, [self.base])
        t = fold.texts[icons.PART]
        self.assertEqual(sorted(f.name for f in t.files), ["app.svg", "folder-blue.svg", "go.svg"])
        self.assertEqual(t.colors, {})                         # no table: each colour by its rule
        targets = t.rule["targets"]
        self.assertEqual(targets["#5294e2"][0], "accent")      # the folder's colours
        self.assertEqual(targets["#4877b1"][0], "accent")
        self.assertNotIn("#5395e4", targets)                   # close to it, but another one
        self.assertTrue(t.uses_accent())
        # with a table (--colours): the same targets
        fold2, _, _ = quiet(icons.analyse, self.dark, args(), table=True)
        t2 = fold2.texts[icons.PART]
        table = {c["source"]: c["target"] for c in t2.colors.values()}
        self.assertEqual(table["#5294e2"], "accent")
        self.assertEqual(table["#4877b1"], "accent")
        self.assertNotEqual(table["#5395e4"], "accent")
        self.assertTrue(t2.style_accent)                       # Highlight in go.svg
        png = fold.pictures[self.base / "64x64/apps/png-app.png"]
        self.assertEqual(png.method, "keys")
        self.assertIn("accent", [c["target"] for c in png.grp["colors"].values()])
        self.assertNotIn("icon-theme.cache", [f.name for f in fold.pictures])

    def test_no_folder_icon(self):
        """A theme without a folder icon (it inherits it): the most used saturated
        colour goes to the accent, as in a text."""
        (self.base / "64x64/places/folder.svg").unlink()
        (self.base / "64x64/places/folder-blue.svg").unlink()
        fold, _, _ = quiet(icons.analyse, self.base, args())
        targets = {c["source"]: c["target"] for c in fold.texts[icons.PART].colors.values()}
        self.assertEqual(targets["#da4453"], "accent")

    def test_write(self):
        """The themes copied with their links, then recoloured: the SVG and the PNG of
        Base through Base-Dark's link, the colour-scheme style by meaning."""
        a = args()
        fold, sibs, _ = quiet(icons.analyse, self.dark, a)
        out = self.tmp / "out"
        dst = {self.dark: out / "dark", self.base: out / "base"}
        quiet(copy_folder, self.base, dst[self.base], ignore=icons.LEFT_OUT, keep_links=True)
        quiet(copy_folder, self.dark, dst[self.dark], ignore=icons.LEFT_OUT, keep_links=True,
              siblings={self.base: dst[self.base]})

        def out_of(f):
            r = next(r for r in dst if f.is_relative_to(r))
            return dst[r] / f.relative_to(r)
        quiet(folder.write, fold, "mocha", {icons.PART: "peach"}, a, out_of, {})
        peach = rgb2hex(rgb("mocha", "peach"))
        self.assertIn(f'fill="{peach}"', (out / "dark/64x64/places/folder.svg").read_text())
        self.assertIn(f"color:{rgb2hex(rgb('mocha', 'text'))}", (out / "dark/16x16/actions/go.svg").read_text())
        self.assertTrue((out / "dark/64x64").is_symlink())
        self.assertFalse((out / "base/icon-theme.cache").exists())
        im = Image.open(out / "base/64x64/apps/png-app.png").convert("RGB")
        self.assertLess(max(abs(x - y) for x, y in zip(im.getpixel((32, 32)), rgb("mocha", "peach"))), 4)


if __name__ == "__main__":
    unittest.main()


class Target(unittest.TestCase):
    """The icons command on two themes, Base-Dark built on Base."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base, self.dark = make_themes(self.tmp / "icons")
        (self.dark / "index.theme").write_text(
            "[Icon Theme]\nName=Base Dark\nName[fr]=Base sombre\nInherits=Base,hicolor\n"
            "Directories=16x16/actions,64x64/apps\n\n[16x16/actions]\nSize=16\n")

    def run_cli(self, *argv):
        from catppuccinizer.cli import main
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            main(["icons", *argv])
        return out.getvalue(), err.getvalue()

    def test_resolve(self):
        from unittest import mock
        self.assertEqual(icons.resolve(str(self.dark)), self.dark.absolute())
        cursors = self.tmp / "icons/cursors-only"
        cursors.mkdir()
        (cursors / "index.theme").write_text("[Icon Theme]\nName=Cursors\n")
        with self.assertRaises(SystemExit) as e:
            icons.resolve(str(cursors))
        self.assertIn("not an icon theme", str(e.exception))
        # the theme in use, a result of ours: the theme it was made from
        ours = self.tmp / "icons/catppuccin-mocha-base-mauve"
        shutil.copytree(self.base, ours, symlinks=True)
        (ours / "index.theme").write_text(icons.index_theme(self.base, {self.base: ours.name}, "mocha", "mauve",
                                                            args(suffix="")))
        with mock.patch.object(icons, "SEARCH", [self.tmp / "icons"]), \
                mock.patch.object(icons, "theme_in_use", lambda: ours.name):
            self.assertEqual(quiet(icons.resolve, None), self.base)

    def test_index_theme(self):
        names = {self.dark: "catppuccin-mocha-base-dark-peach", self.base: "catppuccin-mocha-base-peach"}
        text = icons.index_theme(self.dark, names, "mocha", "peach", args(suffix=""))
        self.assertIn("Name=Base Dark Catppuccin Mocha Peach\n", text)
        self.assertNotIn("Name[fr]", text)                    # a translation keeps the old name
        self.assertIn("Inherits=catppuccin-mocha-base-peach,hicolor\n", text)
        self.assertIn(f"{icons.SOURCE_KEY}=Base-Dark\n", text)
        self.assertIn("[16x16/actions]\nSize=16", text)

    def test_build(self):
        out = self.tmp / "out"
        said, _ = self.run_cli(str(self.dark), "-o", str(out), "-a", "peach")
        dark, base = out / "catppuccin-mocha-base-dark-peach", out / "catppuccin-mocha-base-peach"
        self.assertEqual(sorted(p.name for p in out.iterdir()), sorted([dark.name, base.name]))
        self.assertIn("the result: ", said)                   # the size, announced
        self.assertEqual(str((dark / "64x64").readlink()), f"../{base.name}/64x64")
        self.assertEqual((base / "64x64/places/folder.svg").readlink(), Path("folder-blue.svg"))
        peach = rgb2hex(rgb("mocha", "peach"))
        self.assertIn(f'fill="{peach}"', (dark / "64x64/places/folder.svg").read_text())
        self.assertIn("Name=Base Catppuccin Mocha Peach", (base / "index.theme").read_text())
        # the folder's darker part: a darker peach, not peach (the parts stay apart)
        from catppuccinizer.core.mapping import lightness
        darker = re.search(r'style="fill:(#[0-9a-f]{6})', (dark / "64x64/places/folder.svg").read_text())[1]
        self.assertLess(lightness(darker), lightness(peach) - 0.05)
        self.assertFalse((base / "icon-theme.cache").exists())
        names, _ = self.run_cli(str(self.dark), "-o", str(out), "-a", "peach", "-f", "mocha", "latte", "--names")
        written = [line for line in names.splitlines() if "/catppuccin-" in line]
        self.assertEqual(len(written), 4, names)                # two themes, two flavours

    def test_colours(self):
        from unittest import mock
        with mock.patch.object(icons, "SHOWN", 1):
            items = quiet(icons.colours, args(theme=str(self.dark)))
        text = next(e for e in items if e["method"] == "text")
        self.assertIn("1 most used", text["note"])
        targets = [c["target"] for c in text["colours"]]
        self.assertEqual(targets.count("accent"), 2)           # the folder's, always listed

    @unittest.skipUnless(shutil.which("rsvg-convert"), "rsvg-convert is not installed")
    def test_preview(self):
        out = self.tmp / "out"
        self.run_cli(str(self.dark), "-o", str(out), "--preview")
        with Image.open(out / "previews/catppuccin-mocha-base-dark-mauve.png") as im:
            self.assertEqual(im.height, 2 * 96 + 3 * 16)
        self.assertEqual([p.name for p in out.iterdir()], ["previews"])     # nothing built


class Steps(unittest.TestCase):
    """install / apply / restore, in a folder of the test: plasma-changeicons is never
    run (it takes no option: any argument becomes the icon theme)."""

    def setUp(self):
        from unittest import mock
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base, self.dark = make_themes(self.tmp / "icons")
        self.user = self.tmp / "user-icons"
        self.selected = []
        for patch in (mock.patch.dict(os.environ, {"CATPPUCCINIZER_STATE": str(self.tmp / "state")}),
                      mock.patch.object(icons, "USER_DIR", self.user),
                      mock.patch.object(icons, "theme_in_use", lambda: "klassy-dark"),
                      mock.patch.object(icons, "change_icons_tool", lambda: Path("/nonexistent/plasma-changeicons")),
                      mock.patch.object(System, "run", lambda s, cmd: s._say("run", " ".join(map(str, cmd)), cmd)
                                        and self.selected.append(cmd[-1]) and 0)):
            patch.start()
            self.addCleanup(patch.stop)

    def run_cli(self, *argv):
        from catppuccinizer.cli import main
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            main(["icons", *argv])
        return out.getvalue()

    def test_dry_run(self):
        out = self.run_cli(str(self.dark), "-a", "peach", "--apply", "--dry-run", "-o", str(self.tmp / "out"))
        self.assertIn(f"-> {self.user}/catppuccin-mocha-base-peach", out)
        self.assertIn(f"-> {self.user}/catppuccin-mocha-base-dark-peach", out)
        self.assertIn("would run /nonexistent/plasma-changeicons catppuccin-mocha-base-dark-peach", out)
        self.assertFalse(self.user.exists())
        self.assertFalse((self.tmp / "state").exists())
        self.assertEqual(self.selected, [])

    def test_apply_restore(self):
        self.run_cli(str(self.dark), "-a", "peach", "--apply", "-o", str(self.tmp / "out"))
        dark, base = self.user / "catppuccin-mocha-base-dark-peach", self.user / "catppuccin-mocha-base-peach"
        self.assertEqual(str((dark / "64x64").readlink()), f"../{base.name}/64x64")
        self.assertTrue((dark / "64x64/places/folder.svg").is_file())     # through the link
        self.assertEqual(self.selected, [dark.name])
        state = json.loads((self.tmp / "state/icons.json").read_text())
        self.assertEqual(state, {"installed": sorted([dark.name, base.name]), "previous": "klassy-dark"})
        self.run_cli("--restore")
        self.assertEqual(self.selected, [dark.name, "klassy-dark"])
        self.assertEqual(list(self.user.iterdir()), [])
        self.assertFalse((self.tmp / "state/icons.json").exists())

    def test_checks(self):
        with self.assertRaises(SystemExit) as e:
            self.run_cli(str(self.dark), "-a", "peach", "-f", "mocha", "latte", "--install")
        self.assertIn("single flavour", str(e.exception))
        with self.assertRaises(SystemExit) as e:
            icons.change_icons(System(), "--help")
        self.assertEqual(self.selected, [])


class Methods(unittest.TestCase):
    """--gray-chroma and --method: the table (auto, keys) or a LUT for the SVG too."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base, self.dark = make_themes(self.tmp / "icons")

    def build(self, *argv):
        from catppuccinizer.cli import main
        out = self.tmp / "out"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            main(["icons", str(self.dark), "-o", str(out), *argv])
        return sorted(p.name for p in out.iterdir()), out

    def test_gray_chroma(self):
        from catppuccinizer.core.mapping import RAMP, map_colour_counts
        slate = {"#313244": 5, "#5294e2": 3}               # HSV saturation 0.28, Oklab chroma 0.03
        def target(colors, hx):
            return next(c for c in colors.values() if c["source"] == hx)["target"]
        self.assertNotIn(target(map_colour_counts(slate, 0), "#313244"), RAMP)  # a colour for HSV
        colors = map_colour_counts(slate)                   # --gray-chroma 0.04 by default
        self.assertIn(target(colors, "#313244"), RAMP)
        self.assertNotIn(target(colors, "#5294e2"), RAMP)

    def test_gray_chroma_detection(self):
        """The keys method's detection follows --gray-chroma too, and every target that
        maps colours has the option (a LUT has none to map)."""
        from catppuccinizer.core.detect import detect_group, detect_params
        from catppuccinizer.core.palette import GRAY_CHROMA
        from catppuccinizer.core.target import discover
        im = Image.new("RGB", (96, 64), (0, 0, 0))            # the border: the background
        im.paste((0x4c, 0x50, 0x67), (8, 8, 44, 56))          # a slate: HSV saturation 0.27
        im.paste((0x30, 0x80, 0x50), (52, 8, 88, 56))         # no brighter: both are sampled
        def targets(gray):
            grp = detect_group([im], False, detect_params(gray_chroma=gray))
            return {c["source"]: c["target"] for c in grp["colors"].values()}
        self.assertEqual(targets(0)["#4c5067"], "blue")
        self.assertEqual(targets(GRAY_CHROMA)["#4c5067"], "overlay2")
        targets = discover()
        for name in ("image", "plymouth", "ksplash", "limine", "grub", "icons", "lut"):
            has = any(o.dest == "gray_chroma" for o in targets[name].all_options())
            self.assertEqual(has, name != "lut", name)

    def test_lut_lookup(self):
        cube = recolor.lut_for("lut", "mocha", args())
        lookup = recolor.LutLookup(cube, ["#5294e2"])
        self.assertEqual(list(lookup), ["#5294e2"])
        self.assertNotIn("rgb(218, 68, 83)", recolour_text('<path fill="rgb(218, 68, 83)"/>', "svg", lookup))
        new = lookup.get("#da4453")                         # not in the table: worked out
        self.assertRegex(new, r"^#[0-9a-f]{6}$")
        self.assertNotEqual(new, "#da4453")

    def test_lut(self):
        names, out = self.build("--method", "lut", "-a", "peach")
        self.assertEqual(names, ["catppuccin-mocha-base", "catppuccin-mocha-base-dark"])   # no accent
        go = (out / "catppuccin-mocha-base-dark/16x16/actions/go.svg").read_text()
        text = rgb2hex(rgb("mocha", "text"))
        self.assertNotIn(f"color:{text}", go)                # the style through the LUT, not by role
        self.assertNotIn("#232629", go)
        folder_svg = (out / "catppuccin-mocha-base/64x64/places/folder-blue.svg").read_text()
        self.assertNotIn(rgb2hex(rgb("mocha", "peach")), folder_svg)
        self.assertNotIn("#5294e2", folder_svg)

    def test_lut_accent(self):
        names, out = self.build("--method", "lut-accent", "-a", "peach", "green")
        self.assertEqual(len(names), 4)                      # the accent is used: two results each
        a = (out / "catppuccin-mocha-base-peach/64x64/places/folder-blue.svg").read_text()
        b = (out / "catppuccin-mocha-base-green/64x64/places/folder-blue.svg").read_text()
        self.assertNotEqual(a, b)

    def test_colours(self):
        items = quiet(icons.colours, args(theme=str(self.dark), method="lut"))
        svg = next(e for e in items if e["part"] == icons.PART and e["method"] == "lut")
        self.assertFalse(svg["colours"])                     # nothing for -m to remap


class PlasmaStyleEverywhere(unittest.TestCase):
    """Plasma's colour-scheme style by role in any SVG (image, theme folders), and the
    LUT methods for the SVG of the image target."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.svg = self.tmp / "symbolic.svg"
        self.svg.write_text(SYMBOLIC)

    def run_cli(self, *argv):
        from catppuccinizer.cli import main
        out = self.tmp / "out"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            main([*argv, "-o", str(out)])
        return {p.name: p.read_text() for p in out.iterdir()}

    def test_syntax(self):
        from catppuccinizer.core.formats import collect_text_colours
        text = SYMBOLIC.replace("</svg>", '<path fill="#da4453"/></svg>')
        self.assertEqual(collect_text_colours([self.svg]), {})            # the style is not counted
        new = recolour_text(text, "svg", {"#da4453": "#f38ba8", "#232629": "#000001"})
        self.assertIn("color:#000001", new)                                # no scheme: as the others
        new = recolour_text(text, "svg", {"#da4453": "#f38ba8"}, scheme_lookup("mocha", None))
        self.assertIn(".ColorScheme-Highlight { color:#3daee980; }", new)  # no accent: kept
        self.assertIn(f"color:{rgb2hex(rgb('mocha', 'text'))}", new)

    def test_image(self):
        out = self.run_cli("image", str(self.svg), "-a", "peach")
        self.assertEqual(list(out), ["catppuccin-mocha-symbolic-peach.svg"])   # Highlight: the accent
        new = out["catppuccin-mocha-symbolic-peach.svg"]
        self.assertIn(f".ColorScheme-Highlight {{ color:{rgb2hex(rgb('mocha', 'peach'))}80; }}", new)
        self.assertIn(f".ColorScheme-Text {{ color:{rgb2hex(rgb('mocha', 'text'))}; }}", new)

    def test_image_lut(self):
        app = self.tmp / "app.svg"
        app.write_text(APP)
        out = self.run_cli("image", str(app), "-a", "peach", "--method", "lut")
        self.assertEqual(list(out), ["catppuccin-mocha-app.svg"])          # no accent
        self.assertNotIn("#da4453", out["catppuccin-mocha-app.svg"])
        out = self.run_cli("image", str(app), "-a", "peach", "green", "--method", "lut-accent")
        self.assertEqual(sorted(out)[:2], ["catppuccin-mocha-app-green.svg", "catppuccin-mocha-app-peach.svg"])
        self.assertNotEqual(out["catppuccin-mocha-app-green.svg"], out["catppuccin-mocha-app-peach.svg"])

    def test_folder_part(self):
        theme = self.tmp / "theme"
        theme.mkdir()
        shutil.copy(self.svg, theme / "a.svg")
        parts = [folder.Part("vector", "text", ("*.svg",))]
        fold = quiet(folder.analyse, theme, parts, args())
        self.assertTrue(fold.texts["vector"].style_accent)                # Highlight: uses the accent
        self.assertEqual(folder.results(args(), fold, parts)[0], ["vector"])

    def test_empty_path(self):
        with self.assertRaises(SystemExit) as e:
            self.run_cli("image", "")
        self.assertIn("empty path", str(e.exception))
