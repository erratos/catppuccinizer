"""GUI: forms built from the declared options, command lines, access control, a run,
the live preview."""
import base64
import io
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import uuid
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True

from catppuccinizer import gui  # noqa: E402
from catppuccinizer.gui import App, build_argv, make_handler  # noqa: E402


class Gui(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = App()
        cls.httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(cls.app))
        cls.app.port = cls.httpd.server_address[1]
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def call(self, path, body=None, token=True, host=None):
        req = urllib.request.Request(f"http://127.0.0.1:{self.app.port}{path}",
                                     data=None if body is None else json.dumps(body).encode())
        if token:
            req.add_header("X-Token", self.app.token)
        if host:
            req.add_header("Host", host)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def test_schema_covers_every_target(self):
        s = self.call("/api/schema")
        names = [t["name"] for t in s["targets"]]
        for name in ("plymouth", "image", "limine", "ksplash", "lut"):
            self.assertIn(name, names)
        image = next(t for t in s["targets"] if t["name"] == "image")
        kinds = {o["dest"]: o for o in image["options"]}
        self.assertEqual(kinds["images"]["role"], "source")
        self.assertEqual(kinds["method"]["kind"], "choice")
        self.assertEqual(kinds["keep_lum"]["range"], [0.0, 1.0])
        self.assertEqual(kinds["lutgen_algo"]["when"], {"method": ["lutgen"]})
        self.assertEqual(kinds["lutgen_radius"]["when"], {"method": ["lutgen"], "lutgen_algo": ["blur"]})
        self.assertEqual(kinds["map"]["when"], {"analysis.remappable": [True]})
        self.assertEqual([kinds[d]["level"] for d in ("images", "keep_lum", "auto_fit")],
                         ["essential", "tune", "advanced"])     # where the page puts them
        # the method card: a few words on each method's button, then what it is for
        self.assertEqual(list(kinds["method"]["choice_help"]), kinds["method"]["choices"])
        self.assertEqual(kinds["method"]["choice_help"]["keys"][0], "flat art")
        # every option has a place in the page (by its role) and a level ("Show all
        # settings" unfolds the advanced ones): nothing is left without one
        from catppuccinizer.core.options import LEVELS
        for t in s["targets"]:
            for o in t["options"]:
                self.assertIn(o["role"], {"source", "common", "option", "step", "preview"}, (t["name"], o["dest"]))
                self.assertIn(o["level"], LEVELS, (t["name"], o["dest"]))
        # the System tab says what the steps change; a target without steps, nothing
        touches = {t["name"]: t["touches"] for t in s["targets"]}
        self.assertIsNone(touches["image"])
        self.assertIn("limine.conf", touches["limine"])
        self.assertIn("/etc/default/grub", touches["grub"])          # TOML: its own key
        self.assertNotIn("colours", kinds)               # lists, does not run: not in the form
        self.assertTrue(image["has_colours"])
        self.assertIsNone(image["accent_also"])          # lut: the accents are dimmed
        limine = next(t for t in s["targets"] if t["name"] == "limine")
        self.assertTrue(limine["accent_also"])           # the menu still uses it
        lim = {o["dest"]: o for o in limine["options"]}
        self.assertEqual((lim["apply"]["sudo"], lim["apply"]["stage"]), ("run", "apply"))
        self.assertEqual(lim["wallpaper"]["role"], "source")
        self.assertEqual(lim["esp"]["accept"], "dir")
        self.assertEqual(s["no_accent_methods"], ["lut", "lutgen"])
        plymouth = next(t for t in s["targets"] if t["name"] == "plymouth")
        self.assertTrue(plymouth["has_locations"])
        self.assertEqual([(o["name"], o["home"]) for o in plymouth["online"]],     # browsed in the page
                         [("github-adi1090x-plymouth-themes", "https://github.com/adi1090x/plymouth-themes"),
                          ("gnome-look-108", "https://www.gnome-look.org/browse?cat=108")])
        ply = {o["dest"]: o for o in plymouth["options"]}
        self.assertEqual(ply["test"]["kind"], "optional")
        self.assertEqual((ply["install"]["sudo"], ply["install"]["role"]), ("run", "step"))
        self.assertEqual(ply["dry_run"]["role"], "common")
        self.assertNotIn("list", ply)          # the page's system locations and other sources do it
        self.assertNotIn("detect", ply)                         # --colours, for every target
        self.assertNotIn("bar", ply)                            # -a bar=ACCENT (core.parts)
        self.assertEqual((ply["preview"]["role"], ply["preview_animation"]["role"]),
                         ("preview", "preview"))                 # buttons next to Build
        self.assertEqual(kinds["preview"]["role"], "preview")
        self.assertEqual(kinds["preview_animation"]["role"], "preview")   # animated GIF / WebP
        lut = next(t for t in s["targets"] if t["name"] == "lut")
        self.assertEqual((lut["has_locations"], lut["links"], lut["online"]), (False, [], []))
        self.assertEqual([o["name"] for o in image["online"]], ["wallhaven", "kde-store-299"])  # in the page
        self.assertEqual({o["accept"] for o in image["online"]}, {"image"})
        self.assertEqual({t["name"] for t in s["targets"] if t["has_settings"]},   # System settings
                         {"limine", "plymouth", "ksplash", "grub"})
        self.assertTrue(all(t["tips"] for t in s["targets"] if t["has_settings"]))
        grub = next(t for t in s["targets"] if t["name"] == "grub")           # [[source.online]]
        self.assertEqual([(o["name"], o["accept"]) for o in grub["online"]], [("gnome-look-109", "dir")])
        self.assertNotIn("gnome-look.org", json.dumps(grub["links"]))         # no longer a mere link
        self.assertFalse(lut["has_colours"])
        self.assertEqual({o["dest"]: o for o in lut["options"]}["method"]["choices"], ["lut", "lutgen"])
        self.assertNotIn("boot_delay", [o["dest"] for o in plymouth["options"]])

    def test_command_line(self):
        opts = self.app.options["image"]
        argv = build_argv("image", {"images": ["a.png"], "flavor": ["latte", "mocha"],
                                    "method": "auto", "keep_lum": 0.7, "preview": True}, opts)
        # sources first, defaults left out, several flavours not swallowing the source
        self.assertEqual(argv, ["image", "a.png", "-f", "latte", "mocha", "--preview",
                                "--keep-lum", "0.7"])
        # an option whose `when` is not met is left out (--lutgen-radius without lutgen)
        argv = build_argv("image", {"images": ["a.png"], "lutgen_radius": 4}, opts)
        self.assertEqual(argv, ["image", "a.png"])
        argv = build_argv("image", {"images": ["a.png"], "method": "lutgen", "lutgen_radius": 4}, opts)
        self.assertEqual(argv, ["image", "a.png", "--method", "lutgen", "--lutgen-radius", "4"])
        argv = build_argv("plymouth", {"test": True}, self.app.options["plymouth"])
        self.assertEqual(argv, ["plymouth", "--test"])
        argv = build_argv("plymouth", {"test": 5}, self.app.options["plymouth"])
        self.assertEqual(argv, ["plymouth", "--test", "5"])

    def test_options_that_do_not_count_are_left_out(self):
        opts = self.app.options["limine"]
        self.assertEqual(build_argv("limine", {"style": "tiled", "keep_lum": 0.3}, opts), ["limine"])
        self.assertEqual(build_argv("limine", {"style": "tiled", "wallpaper": "current"}, opts),
                         ["limine", "--wallpaper", "current", "--style", "tiled"])
        lim = {o["dest"]: o for o in opts}
        self.assertEqual(lim["style"]["needs"], ["wallpaper"])
        self.assertIn("menu colours", lim["wallpaper"]["empty"])

    def test_errors_are_the_cli_ones(self):
        r = self.call("/api/command", {"target": "image", "values": {}})
        self.assertIn("required", r["error"])
        r = self.call("/api/command", {"target": "lut", "values": {"method": "keys"}})
        self.assertIn("invalid choice: 'keys'", r["error"])
        r = self.call("/api/command", {"target": "limine", "values": {"apply": True, "accent": ["all"]},
                                       "sudo": True})
        self.assertIn("single flavour and a single accent", r["error"])
        r = self.call("/api/command", {"target": "limine", "values": {"apply": True}, "sudo": True})
        self.assertIsNone(r["error"])                                       # mauve by default
        out = gui.gui_out(self.app.targets["limine"])
        self.assertEqual(r["command"], f"sudo catppuccinize limine -o {out} --apply")

    def test_colours_before_a_run(self):
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("RGB", (160, 90), (8, 14, 40))
            ImageDraw.Draw(im).ellipse([20, 10, 140, 80], outline=(60, 220, 255), width=3)
            im.save(Path(d) / "flat.png")
            values = {"images": [str(Path(d) / "flat.png")], "flavor": ["latte"],
                      "map": ["not-a-name=red"]}       # -m is left out: no error while typing
            r = self.call("/api/colours", {"target": "image", "values": values})
            self.assertIsNone(r.get("error"), r)
            self.assertEqual(r["items"][0]["method"], "keys")
            self.assertTrue(r["items"][0]["colours"])
            self.assertEqual(r["facts"], {"remappable": True, "methods": ["keys"], "accent_choice": False})
            self.assertNotIn("-m", r["command"])
            r = self.call("/api/colours", {"target": "image", "values": {**values, "method": "lut"}})
            self.assertEqual(r["facts"], {"remappable": False, "methods": ["lut"],     # the editor is hidden
                                          "accent_choice": False})
        self.assertIn("error", self.call("/api/colours", {"target": "lut", "values": {}}))
        self.assertIn("required", self.call("/api/colours", {"target": "image", "values": {}})["error"])

    def test_names_before_a_run(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            Image.new("RGB", (64, 36), (8, 14, 40)).save(d / "flat.png")
            (d / "out").mkdir()
            (d / "out/catppuccin-latte-flat.png").write_bytes(b"x")       # replaced
            r = self.call("/api/names", {"target": "image", "values": {
                "images": [str(d / "flat.png")], "out": str(d / "out"), "flavor": ["latte", "mocha"],
                "install": True}})                                       # steps left out
            self.assertNotIn("error", r)
            self.assertEqual(r["out"], str(d / "out"))
            self.assertEqual([(Path(it["path"]).name, it["exists"]) for it in r["items"]],
                             [("catppuccin-latte-flat.png", True), ("catppuccin-mocha-flat.png", False)])
            self.assertIn("--names --json", r["command"])
            self.assertEqual(sorted(p.name for p in (d / "out").iterdir()), ["catppuccin-latte-flat.png"])
        self.assertIn("error", self.call("/api/names", {"target": "nope"}))
        self.assertIn("required", self.call("/api/names", {"target": "image", "values": {}})["error"])
        self.assertTrue(next(t for t in self.call("/api/schema")["targets"] if t["name"] == "lut")["has_outputs"])

    def test_live_preview(self):
        """/api/live: the source recoloured in the server's process, on a reduced copy;
        the analysis of the full image is kept, so a slider only renders again."""
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            im = Image.new("RGB", (1600, 900), (8, 14, 40))
            ImageDraw.Draw(im).ellipse([200, 100, 1400, 800], outline=(60, 220, 255), width=24)
            im.save(d / "flat.png")
            Image.new("RGB", (64, 64), (200, 40, 40)).save(d / "b.jpg")
            (d / "c.svg").write_text("<svg/>")
            values = {"images": [str(d / "flat.png")], "accent": ["mauve"]}
            r = self.call("/api/live", {"target": "image", "values": values})
            self.assertNotIn("error", r)
            self.assertEqual((r["method"], r["flavor"], r["accent"], r["analysed"]), ("keys", "mocha", "mauve", True))
            self.assertEqual((r["width"], r["height"]), (512, 288))
            self.assertIsNone(r["accent_ignored"])
            png = base64.b64decode(r["image"].split(",", 1)[1])
            with Image.open(io.BytesIO(png)) as out:
                self.assertEqual(out.size, (512, 288))
                # its one colour goes to the accent: the ring is mauve
                ring = out.convert("RGB").getpixel((256, 288 * 100 // 900 + 2))
                self.assertLessEqual(max(abs(x - y) for x, y in zip(ring, (203, 166, 247))), 3, ring)
            # flavour, accent, -m (even a name being typed): rendered again, not analysed
            for extra in ({"flavor": ["latte"]}, {"accent": ["red"]}, {"map": ["no-such=red"]},
                          {"auto_fit": 0}, {"method": "lut", "chroma": 0.05, "dark_fade": 0}):
                r = self.call("/api/live", {"target": "image", "values": {**values, **extra}})
                self.assertFalse(r["analysed"], (extra, r))
            r = self.call("/api/live", {"target": "image", "values": {**values, "auto_fit": 0}})
            self.assertEqual(r["method"], "lut")              # auto decides again, from what it kept
            # an option of the analysis: analysed again, then kept too
            sep = {**values, "separation": 0.8}
            self.assertTrue(self.call("/api/live", {"target": "image", "values": sep})["analysed"])
            self.assertFalse(self.call("/api/live", {"target": "image", "values": sep})["analysed"])
            r = self.call("/api/live", {"target": "image", "values": {**values, "method": "lut", "keep_lum": 0.2}})
            self.assertEqual((r["method"], r["analysed"]), ("lut", False))
            self.assertIn("lut method", r["accent_ignored"])
            # a folder: its still images, one picked by the page (the first otherwise)
            folder = {"images": [str(d)]}
            r = self.call("/api/live", {"target": "image", "values": folder})
            self.assertEqual(r["images"], [str(d / "b.jpg"), str(d / "flat.png")])
            self.assertEqual(r["path"], str(d / "b.jpg"))
            r = self.call("/api/live", {"target": "image", "values": folder, "image": str(d / "flat.png")})
            self.assertEqual(r["path"], str(d / "flat.png"))
            r = self.call("/api/live", {"target": "image", "values": folder, "image": "/etc/passwd"})
            self.assertEqual(r["path"], str(d / "b.jpg"))        # not one of the source's images
            self.assertEqual(self.call("/api/live", {"target": "limine", "values": {
                "wallpaper": str(d / "b.jpg")}})["method"], "lut")
            for body in ({"target": "image", "values": {"images": [str(d / "c.svg")]}},
                         {"target": "image", "values": {"images": [str(d / "nope.png")]}},
                         {"target": "image", "values": {}},                 # required, as Build says
                         {"target": "image", "values": {**values, "keep_lum": 3}},
                         {"target": "plymouth", "values": {}}, {"target": "nope"}):
                with self.subTest(body=body):
                    self.assertTrue(self.call("/api/live", body).get("error"))

    def test_illustrations(self):
        """/api/asset serves the illustrations the options declare, nothing else."""
        url = f"http://127.0.0.1:{self.app.port}/api/asset?name="
        req = urllib.request.Request(url + "options-method.jpg", headers={"X-Token": self.app.token})
        with urllib.request.urlopen(req, timeout=30) as r:
            self.assertEqual(r.headers["Content-Type"], "image/jpeg")
            self.assertEqual(r.read()[:2], b"\xff\xd8")
        for name in ("../../pyproject.toml", "demo-glow.png", "options-nope.jpg", ""):
            with self.subTest(name=name), self.assertRaises(urllib.error.HTTPError) as e:
                urllib.request.urlopen(urllib.request.Request(
                    url + urllib.request.quote(name), headers={"X-Token": self.app.token}), timeout=30)
            self.assertEqual(e.exception.code, 404)
            e.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as e:              # no token
            urllib.request.urlopen(url + "options-method.jpg", timeout=30)
        self.assertEqual(e.exception.code, 403)
        e.exception.close()

    def test_access_control(self):
        with self.assertRaises(urllib.error.HTTPError) as e:
            self.call("/api/schema", token=False)
        self.assertEqual(e.exception.code, 403)
        with self.assertRaises(urllib.error.HTTPError) as e:     # DNS rebinding
            self.call("/api/schema", host=f"evil.example:{self.app.port}")
        self.assertEqual(e.exception.code, 403)

    def test_run_lists_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            im = Image.new("RGB", (160, 90), (8, 14, 40))
            ImageDraw.Draw(im).ellipse([20, 10, 140, 80], outline=(60, 220, 255), width=3)
            im.save(d / "flat.png")
            r = self.call("/api/run", {"target": "image", "values": {
                "images": [str(d / "flat.png")], "out": str(d / "out"), "preview": True,
                "accent": ["mauve"]}})                  # its one colour goes to the accent
            self.assertIsNone(r["error"])
            for _ in range(300):
                state = self.call(f"/api/job?id={r['job']}")
                if state["done"]:
                    break
                time.sleep(0.1)
            self.assertEqual(state["code"], 0, "\n".join(state["lines"]))
            names = [o["name"] for o in state["outputs"]]
            self.assertEqual(len(names), 1)
            self.assertGreater(state["outputs"][0]["version"], 0)   # new file, new thumbnail URL
            self.assertTrue(names[0].startswith("catppuccin-mocha-flat"), names)
            self.assertTrue(state["outputs"][0]["preview"])

    def test_outputs_of_a_build_into_an_existing_folder(self):
        """A second Build rewrites the files of a folder already there (Limine), which
        leaves the folder's own time unchanged: the folder still counts as written."""
        with tempfile.TemporaryDirectory() as d:
            out = Path(d)
            theme, other = out / "catppuccin-mocha-limine-mauve", out / "older"
            for f in (theme, other):
                f.mkdir()
                (f / "limine-theme.conf").write_text("x")
            past = time.time() - 600
            for f in (theme, theme / "limine-theme.conf", other, other / "limine-theme.conf"):
                os.utime(f, (past, past))
            started = time.time() - 1
            (theme / "limine-theme.conf").write_text("y")      # rewritten in place
            os.utime(theme, (past, past))
            self.assertEqual([o["name"] for o in gui.outputs(out, started)], [theme.name])


class Places(unittest.TestCase):
    """The file browser's places: the user's own folders, as xdg-user-dirs names them."""

    def test_user_dirs(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            for f in ("Bilder", "Pictures", "Downloads", ".config"):
                (home / f).mkdir()
            env = mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": ""})
            with env:
                labels = {p["label"]: p["path"] for p in gui.places()}
                self.assertEqual(labels["Pictures"], str(home / "Pictures"))     # no file: the usual names
                (home / ".config/user-dirs.dirs").write_text(
                    '# written by xdg-user-dirs-update\nXDG_PICTURES_DIR="$HOME/Bilder"\n'
                    'XDG_DOWNLOAD_DIR="$HOME/"\n')                               # "$HOME/": not set
                labels = {p["label"]: p["path"] for p in gui.places()}
            self.assertEqual(labels["Pictures"], str(home / "Bilder"))
            self.assertEqual(labels["Downloads"], str(home / "Downloads"))


class DefaultOut(unittest.TestCase):
    """With -o left empty, the GUI builds into catppuccinizer/<images, themes…> in the
    Pictures folder, and says so in the command; Restore and Configure get no -o."""

    def test_pictures_folder(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            (home / ".config").mkdir()
            (home / "Bilder").mkdir()
            (home / ".config/user-dirs.dirs").write_text('XDG_PICTURES_DIR="$HOME/Bilder"\n')
            with mock.patch.dict(os.environ, {"HOME": str(home), "XDG_CONFIG_HOME": ""}):
                app = App()
                r = app.command({"target": "image", "values": {"images": ["a.png"]}})
                self.assertEqual(r["argv"][-2:], ["-o", str(home / "Bilder/catppuccinizer/images")])
                self.assertEqual(r["out"], str(home / "Bilder/catppuccinizer/images"))
                r = app.command({"target": "image", "values": {"images": ["a.png"], "out": "/x"}})
                self.assertEqual(r["argv"][-2:], ["-o", "/x"])
                r = app.command({"target": "plymouth", "values": {"restore": True}})
                self.assertNotIn("-o", r["argv"])
                (home / ".config/user-dirs.dirs").unlink()
                (home / "Bilder").rmdir()                       # no Pictures folder: the home
                self.assertEqual(gui.gui_out(app.targets["grub"]), home / "catppuccinizer/themes")


class SudoSession(unittest.TestCase):
    """A run stays in the server's session, in a process group of its own: sudo keeps the
    password for one parent and one session (asked once for the dry run and the step),
    and Stop ends the whole run."""

    def test_runs_share_the_session(self):
        probe = "import os; print(os.getsid(0), os.getpgid(0), os.getpid())"
        with mock.patch.object(gui, "BOOT", probe), tempfile.TemporaryDirectory() as d:
            job = gui.Job([], d, False)
            for _ in range(100):
                if job.outputs is not None:
                    break
                time.sleep(0.05)
        sid, pgid, pid = map(int, job.lines[-1].split())
        self.assertEqual(sid, os.getsid(0))
        self.assertEqual(pgid, pid)


class Port(unittest.TestCase):
    """The same port at each start, so the page finds its saved settings again; a free
    one when it is taken."""

    def test_default_port_then_a_free_one(self):
        import socket
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            port = taken.getsockname()[1]
            with mock.patch.object(gui, "PORT", port):
                httpd, note = gui.listen(App(), None)
                httpd.server_close()
                self.assertNotEqual(httpd.server_address[1], port)
                self.assertIn(f"Port {port} is taken", note)
            with self.assertRaises(SystemExit):        # asked for: no other port instead
                gui.listen(App(), port)
        with mock.patch.object(gui, "PORT", port):     # free again: that one, no note
            httpd, note = gui.listen(App(), None)
            httpd.server_close()
            self.assertEqual((httpd.server_address[1], note), (port, None))


class Runs(unittest.TestCase):
    """One run at a time, a bounded list of runs, the caches tidied."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        env = mock.patch.dict(os.environ, {"CATPPUCCINIZER_CACHE": str(self.tmp / "cache")})
        env.start()
        self.addCleanup(env.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.app = gui.App()
        self.body = {"target": "lut", "values": {"out": str(self.tmp / "out")}}

    def test_one_run_at_a_time(self):
        """Two requests at once (two clicks): one run, the other refused, never two sudo."""
        class SlowJob:                        # a run that takes a while to start
            def __init__(self, argv, out, sudo):
                time.sleep(0.2)
                self.id, self.proc, self.code, self.outputs = uuid.uuid4().hex, True, None, None
        answers = []
        with mock.patch.object(gui, "Job", SlowJob):
            threads = [threading.Thread(target=lambda: answers.append(self.app.run(self.body)))
                       for _ in range(2)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(len(self.app.jobs), 1)
        self.assertEqual(sorted(a.get("error") or "" for a in answers), ["", "a run is already in progress"])

    def test_finished_runs_kept(self):
        class Done:
            def __init__(self, argv, out, sudo):
                self.id, self.proc, self.code, self.outputs = uuid.uuid4().hex, True, 0, []
        with mock.patch.object(gui, "Job", Done):
            ids = [self.app.run(self.body)["job"] for _ in range(gui.JOBS_KEPT + 5)]
        self.assertEqual(list(self.app.jobs), ids[-gui.JOBS_KEPT:])       # the most recent

    def test_uploads_removed(self):
        """A server's uploads go with it; those of a GUI that did not stop normally,
        at the next start once a day old (another GUI open now has its own)."""
        mine = self.app.upload("wall.png", b"x")
        base = gui.uploads_dir()
        old, recent = base / "old", base / "recent"
        for d in (old, recent):
            d.mkdir()
            (d / "a.png").write_bytes(b"x")
        os.utime(old, (time.time() - gui.UPLOADS_KEPT - 60,) * 2)
        gui.tidy_cache()
        self.assertEqual(sorted(p.name for p in base.iterdir()), sorted([mine.parent.name, "recent"]))
        self.app.tidy()
        self.assertFalse(mine.parent.exists())
        self.assertTrue(recent.exists())


if __name__ == "__main__":
    unittest.main()


class Archives(unittest.TestCase):
    """An archive chosen in the file browser: shown as one, and what it holds read
    by the server (/api/archive) and the live preview."""

    @classmethod
    def setUpClass(cls):
        cls.app = App()

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="catppuccinizer-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        env = mock.patch.dict(os.environ, {"CATPPUCCINIZER_CACHE": str(self.tmp / "cache")})
        env.start()
        self.addCleanup(env.stop)

    def zip(self, name, files):
        """self.tmp/name, a .zip of files: {name in the archive: bytes or a PIL image}."""
        import zipfile
        with zipfile.ZipFile(self.tmp / name, "w") as z:
            for n, data in files.items():
                if isinstance(data, Image.Image):
                    buf = io.BytesIO()
                    data.save(buf, "PNG")
                    data = buf.getvalue()
                z.writestr(n, data)
        return str(self.tmp / name)

    def test_listing(self):
        one = self.zip("one.zip", {"a/theme.txt": b"x"})
        (self.tmp / "grub-theme").mkdir()
        (self.tmp / "grub-theme/theme.txt").write_text("x")
        entries = {e["name"]: e for e in gui.listing(str(self.tmp), marker="theme.txt")["entries"]}
        self.assertTrue(entries["one.zip"]["archive"])
        self.assertTrue(entries["grub-theme"]["theme"])               # the target's marker
        self.assertFalse(gui.listing(str(self.tmp))["entries"][0]["theme"])    # without it
        self.assertTrue(Path(one).is_file())

    def test_what_it_holds(self):
        img = Image.new("RGB", (8, 8), (30, 30, 46))
        one = self.zip("one.zip", {"glow/glow.plymouth": b"x"})
        two = self.zip("two.zip", {"a/a.plymouth": b"x", "b/b.plymouth": b"x"})
        ask = lambda target, dest, path: self.app.archive({"target": target, "dest": dest, "path": path})  # noqa: E731
        self.assertEqual(ask("plymouth", "themes", one), {"paths": [one]})          # the archive itself
        r = ask("plymouth", "themes", two)
        self.assertEqual((r["count"], r["what"], Path(r["root"]).name), (2, "themes", "two"))
        self.assertIn("no theme", ask("ksplash", "theme", one)["error"])
        walls = self.zip("walls.zip", {"Pack/contents/images/1920x1080.png": img,
                                       "Pack/contents/images/3840x2160.png": img, "sky.png": img})
        self.assertEqual(ask("image", "images", walls), {"paths": [walls]})        # any number of images
        r = ask("wallpaper", "image", walls)                       # one image: the package's, and sky
        self.assertEqual((r["count"], r["what"]), (2, "images"))
        self.assertEqual(ask("wallpaper", "image", self.zip("p.zip", {"Pack/contents/images/1.png": img})),
                         {"paths": [str(self.tmp / "p.zip")]})
        for bad in ("relative.zip", str(self.tmp / "missing.zip"), "/proc/x.zip", str(self.tmp)):
            self.assertIn("not an archive", ask("plymouth", "themes", bad)["error"], bad)
        self.assertIn("unknown", ask("plymouth", "out", one)["error"])               # not a source
        (self.tmp / "bad.zip").write_bytes(b"no")
        self.assertIn("bad.zip", ask("plymouth", "themes", str(self.tmp / "bad.zip"))["error"])

    def test_live_images(self):
        img = Image.new("RGB", (8, 8), (30, 30, 46))
        walls = self.zip("walls.zip", {"Pack/contents/images/1920x1080.png": img,
                                       "Pack/contents/images/3840x2160.png": img, "sky.png": img})
        from types import SimpleNamespace
        found = gui.live_images(SimpleNamespace(images=[walls]), [{"dest": "images"}])
        self.assertEqual([Path(f).relative_to(self.tmp / "cache/archives").parts[1:] for f in found],
                         [("walls", "Pack", "contents", "images", "3840x2160.png"), ("walls", "sky.png")])
