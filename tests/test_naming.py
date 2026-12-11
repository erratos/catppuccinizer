"""Every target names its outputs catppuccin-<flavour>-<source>[-<accent>][-<suffix>]."""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.dont_write_bytecode = True

from catppuccinizer.cli import parse  # noqa: E402
from catppuccinizer.cli import main  # noqa: E402
from catppuccinizer.core.naming import output_name, slug, source_names  # noqa: E402


class Naming(unittest.TestCase):
    def test_output_name(self):
        self.assertEqual(output_name("mocha", "rings_2"), "catppuccin-mocha-rings-2")
        self.assertEqual(output_name("mocha", "My Wall.png", "peach", "v2"),
                         "catppuccin-mocha-my-wall-png-peach-v2")
        self.assertEqual(output_name("latte", "wall", None, ""), "catppuccin-latte-wall")

    def test_slug(self):
        self.assertEqual(slug("Été 2024 (final)"), "ete-2024-final")
        self.assertEqual(slug("***", "splash"), "splash")

    def test_source_names(self):
        """Several files: each name different, the plain one when it is alone."""
        names = lambda *files: list(source_names(map(Path, files)).values())  # noqa: E731
        self.assertEqual(names("/w/a.png", "/w/b.jpg"), ["a", "b"])
        self.assertEqual(names("/w/a.png", "/w/a.jpg"), ["a-png", "a-jpg"])
        self.assertEqual(names("/w/x/a.png", "/w/y/a.png"), ["x-a", "y-a"])
        self.assertEqual(names("/w/x/a.png", "/w/y/a.png", "/w/y/a.jpg"),
                         ["x-a-png", "y-a-png", "a-jpg"])
        self.assertEqual(names("/w/Été.png", "/w/ete.png"), ["ete", "ete-2"])
        self.assertEqual(names("/w/a.png", "/w/a.jpg", "/w/a-jpg.png"),
                         ["a-png", "a-jpg", "a-jpg-png"])
        # a KDE wallpaper package's image: named after the package, its folders above it
        self.assertEqual(names("/w/Next/contents/images/3840x2160.png", "/w/b.png"), ["next", "b"])
        self.assertEqual(names("/u/Next/contents/images/1.png", "/s/Next/contents/images/2.png"),
                         ["u-next", "s-next"])

    def test_image_names_never_clash(self):
        """Two images of one name: two results, -a NAME=ACCENT for one of them; the
        same file given twice: once."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for sub, ext in (("x", "png"), ("x", "jpg"), ("y", "png")):
                (d / sub).mkdir(exist_ok=True)
                Image.new("RGB", (40, 30), (8, 14, 40)).save(d / sub / f"a.{ext}")
            with contextlib.redirect_stdout(io.StringIO()):
                main(["image", str(d / "x"), str(d / "y"), str(d / "x/a.png"), "-a", "mauve",
                      "x-a-png=peach", "--method", "keys", "-o", str(d / "out")])
            self.assertEqual(sorted(f.name for f in (d / "out").iterdir()),
                             ["catppuccin-mocha-a-jpg-mauve.png", "catppuccin-mocha-x-a-png-peach.png",
                              "catppuccin-mocha-y-a-png-mauve.png"])

    def test_suffix_everywhere(self):
        for target in ("image x.png", "plymouth glow", "limine", "ksplash", "lut"):
            self.assertEqual(parse([*target.split(), "-s", "v2"]).suffix, "v2")

    def test_default_accent(self):
        """mauve when -a is not given: one result per flavour; 'all': the 14."""
        for target in ("image x.png", "plymouth glow", "limine", "ksplash", "grub x"):
            self.assertEqual(parse(target.split()).accent, ["mauve"], target)
        a = parse(["image", "x.png", "-a", "all"])
        self.assertEqual((len(a.accent), a.accent[:2]), (14, ["mauve", "rosewater"]))
        self.assertEqual(parse(["image", "x.png", "-a", "all", "--preview"]).preview_of,
                         ("mocha", "mauve"))                 # not rosewater
        self.assertEqual(parse(["image", "x.png", "-a", "red", "peach"]).accent, ["red", "peach"])
        self.assertEqual(parse(["lut"]).accent, [])

    def test_suffix_characters(self):
        with self.assertRaises(SystemExit):
            parse(["lut", "-s", "Not OK"])


if __name__ == "__main__":
    unittest.main()
