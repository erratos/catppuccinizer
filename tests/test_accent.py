"""When the accent passed with -a has no effect, the command says so (and only then)."""
import contextlib
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.dont_write_bytecode = True

from catppuccinizer.cli import parse  # noqa: E402
from catppuccinizer.core import recolor  # noqa: E402
from catppuccinizer.core.mapping import NO_ACCENT, note_accent_ignored  # noqa: E402


def printed(fn, *args, **kw):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        fn(*args, **kw)
    return out.getvalue()


class AccentNotes(unittest.TestCase):
    def test_accent_given(self):
        self.assertTrue(parse(["image", "x.png", "-a", "peach"]).accent_given)
        self.assertFalse(parse(["image", "x.png"]).accent_given)       # default accent

    def test_reason(self):
        keys_accent = {"colors": {"blue": {"source": "#0000ff", "target": "accent"}}}
        keys_plain = {"colors": {"blue": {"source": "#0000ff", "target": "sky"}}}
        self.assertTrue(recolor.accent_ignored_reason("lut", None).startswith("by the lut method"))
        self.assertIn("lut-accent", recolor.accent_ignored_reason("lutgen", None))
        self.assertIsNone(recolor.accent_ignored_reason("lut-accent", {"dominant": 30}))
        self.assertIn("no dominant colour", recolor.accent_ignored_reason("lut-accent", {"dominant": None}))
        self.assertIsNone(recolor.accent_ignored_reason("keys", keys_accent))
        self.assertEqual(recolor.accent_ignored_reason("keys", keys_plain), NO_ACCENT)

    def test_note_only_when_asked(self):
        asked = parse(["image", "x.png", "-a", "peach"])
        self.assertIn("note: accent ignored by the lut method",
                      printed(note_accent_ignored, asked, "by the lut method"))
        self.assertEqual(printed(note_accent_ignored, parse(["image", "x.png"]), "by the lut method"), "")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse(["lut", "-a", "peach"])              # a LUT has no accent: no -a at all


class LutAccent(unittest.TestCase):
    """lut-accent: the image's dominant hue takes the accent; the rest is the lut table."""

    def setUp(self):
        import tempfile
        import numpy as np
        from PIL import Image
        self.np = np
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        y = np.linspace(0, 1, 120)[:, None, None]
        sky = (1 - y) * np.array([250, 120, 40]) + y * np.array([200, 80, 30])      # orange
        Image.fromarray(np.broadcast_to(sky, (120, 160, 3)).astype(np.uint8)).save(self.tmp / "sky.png")
        Image.new("RGB", (64, 64), (128, 128, 128)).save(self.tmp / "gray.png")

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def render(self, name, method, accent):
        a = parse(["image", "x.png", "--method", method])
        with contextlib.redirect_stdout(io.StringIO()):
            m, grp = recolor.plan(self.tmp / name, a)
        im = recolor.render(self.tmp / name, m, grp, "mocha", accent, a)
        return self.np.asarray(im.convert("RGB"), float).mean((0, 1)), grp

    def test_dominant_hue(self):
        hue = recolor.dominant_hue([recolor.open_image(self.tmp / "sky.png")])
        self.assertTrue(30 <= hue <= 75, hue)            # orange, in Oklab degrees
        self.assertIsNone(recolor.dominant_hue([recolor.open_image(self.tmp / "gray.png")]))

    def test_the_accent_counts(self):
        mauve, _ = self.render("sky.png", "lut-accent", "mauve")
        green, _ = self.render("sky.png", "lut-accent", "green")
        lut_m, _ = self.render("sky.png", "lut", "mauve")
        lut_g, _ = self.render("sky.png", "lut", "green")
        self.assertTrue(self.np.allclose(lut_m, lut_g))  # lut: the accent changes nothing
        self.assertGreater(green[1] - green[0], 0)       # the orange sky turned green
        self.assertGreater(mauve[2] - mauve[1], 20)      # ... or mauve (blue over green)

    def test_offered_where_images_are(self):
        self.assertIn("lut-accent", recolor.METHOD.choices)
        self.assertNotIn("lut-accent", recolor.method_options(recolor.NO_ACCENT_METHODS)[0].choices)


if __name__ == "__main__":
    unittest.main()


class AccentRule(unittest.TestCase):
    """--accent-rule: which source colour goes to the accent (core.mapping.choose_accent),
    shown where it changes something (accent_choice), the same in a theme's text and
    images (theme), and a note when two different colours both go to it."""

    @staticmethod
    def image():
        """The colours keys finds in a logo of two saturated colours and white."""
        return {"blue": {"source": "#3daee9", "target": "sapphire", "share": 0.6},
                "red": {"source": "#da4453", "target": "red", "share": 0.3},
                "white": {"source": "#ffffff", "target": "text", "share": 0.1}}

    @staticmethod
    def text():
        """Text colours as map_colour_counts maps them: the most used saturated -> accent."""
        return {"blue": {"source": "#3daee9", "target": "accent", "count": 9},
                "red": {"source": "#da4453", "target": "red", "count": 3},
                "gray": {"source": "#31363b", "target": "surface1", "count": 9}}

    def targets(self, colors, rule, kind, like=()):
        from catppuccinizer.core.mapping import choose_accent
        choose_accent(colors, rule, kind, like)
        return {n: c["target"] for n, c in colors.items()}

    def test_rules(self):
        img, txt = self.image, self.text
        self.assertEqual(self.targets(img(), "theme", "image"), {"blue": "sapphire", "red": "red", "white": "text"})
        self.assertEqual(self.targets(img(), "single", "image"), {"blue": "sapphire", "red": "red", "white": "text"})
        self.assertEqual(self.targets(img(), "dominant", "image")["blue"], "accent")
        # theme: an image colour the same as a text colour going to the accent goes to it too
        self.assertEqual(self.targets(img(), "theme", "image", like=["#3eafe8"])["blue"], "accent")
        self.assertEqual(self.targets(img(), "theme", "image", like=["#1793d1"])["blue"], "sapphire")
        self.assertEqual(self.targets(txt(), "theme", "text"), {"blue": "accent", "red": "red", "gray": "surface1"})
        self.assertEqual(self.targets(txt(), "dominant", "text")["blue"], "accent")
        self.assertEqual(self.targets(txt(), "single", "text"), {"blue": "sapphire", "red": "red", "gray": "surface1"})
        one = {"blue": {"source": "#3daee9", "target": "accent", "count": 2},
               "gray": {"source": "#31363b", "target": "surface1", "count": 9}}
        self.assertEqual(self.targets(one, "single", "text")["blue"], "accent")   # the only saturated one
        alone = {"white": {"source": "#ffffff", "target": "accent", "share": 1.0}}
        for rule in ("theme", "dominant", "single"):
            self.assertEqual(self.targets(dict(alone), rule, "image")["white"], "accent")

    def test_when_it_changes_something(self):
        from catppuccinizer.core.mapping import accent_choice
        entry = lambda method, *hx, **kw: {"method": method, "colours": [{"source": h} for h in hx], **kw}  # noqa: E731
        self.assertFalse(accent_choice([entry("keys", "#3daee9")]))                    # one colour
        self.assertFalse(accent_choice([entry("keys", "#ffffff", "#808080")]))         # grays only
        self.assertTrue(accent_choice([entry("keys", "#3daee9", "#ffffff")]))
        self.assertFalse(accent_choice([entry("keys", "#3daee9", "#da4453", group="ui")]))  # Plymouth's UI
        self.assertFalse(accent_choice([entry("lut")]))
        self.assertFalse(accent_choice([entry("text", "#3daee9", "#ffffff")]))
        self.assertTrue(accent_choice([entry("text", "#3daee9", "#da4453")]))
        self.assertTrue(accent_choice([entry("vector", "#3daee9", "#da4453")]))

    def test_option(self):
        from catppuccinizer.core.target import discover
        self.assertEqual(parse(["image", "x.png"]).accent_rule, "theme")
        self.assertEqual(parse(["ksplash", "--accent-rule", "single"]).accent_rule, "single")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            parse(["image", "x.png", "--accent-rule", "nope"])
        targets = discover()
        self.assertNotIn("accent_rule", [o.dest for o in targets["lut"].all_options()])   # no accent
        self.assertIn("accent_rule", [o.dest for o in targets["grub"].all_options()])

    def test_in_a_theme(self):
        """A splash screen whose QML and logo have the same blue: the logo's goes to the
        accent with theme, to its closest hue with single; a white spinner going to the
        accent beside the blue text gets a note."""
        import json
        import shutil
        import tempfile
        from PIL import Image, ImageDraw
        from test_regression import make_splash
        from catppuccinizer.cli import main
        tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, tmp, True)
        make_splash(tmp / "s")
        im = Image.new("RGB", (200, 100), (0, 0, 0))
        ImageDraw.Draw(im).ellipse([10, 10, 90, 90], fill=(0x3d, 0xae, 0xe9))
        ImageDraw.Draw(im).rectangle([110, 20, 190, 80], fill=(0xda, 0x44, 0x53))
        im.save(tmp / "s/contents/splash/images/logo.png")

        def report(rule):
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
                main(["ksplash", str(tmp / "s"), "--colours", "--json", "--accent-rule", rule])
            items = json.loads(out.getvalue())
            return {Path(e["source"]).name: e for e in items}

        theme = report("theme")
        logo = {c["name"]: c["target"] for c in theme["logo.png"]["colours"]}
        self.assertEqual(logo, {"blue": "accent", "red": "red"})
        self.assertIn("both go to the accent", theme["spin.gif"]["note"])
        single = report("single")
        self.assertEqual({c["name"]: c["target"] for c in single["logo.png"]["colours"]}["blue"], "sapphire")
        text = next(e for e in single.values() if e["method"] == "text")
        self.assertNotIn("accent", [c["target"] for c in text["colours"]])
        self.assertNotIn("both go", single["spin.gif"]["note"] or "")
