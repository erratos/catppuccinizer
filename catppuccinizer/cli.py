"""Command line: catppuccinize TARGET [options]. Targets are discovered (see core.target)."""
import argparse
import contextlib
import json
import os
import sys
from pathlib import Path

from PIL import Image

from . import __version__
from .core import options, settings
from .core.mapping import accent_choice, format_colour_report
from .core.naming import dedupe, format_planned
from .core.palette import ACCENTS, FLAVORS, TARGETS, expand
from .core.parts import split_accents
from .core.paths import give_back
from .core.system import System
from .core.target import discover

# the GUI's port, the same at each start: the page keeps its settings in localStorage,
# which the browser files by address, port included (outside the range Linux hands out
# at random)
GUI_PORT = 7377
GUI_PORT_HELP = f"port (default: {GUI_PORT}, or a free one when it is taken; 0: a free one)"


def build_parser(targets=None):
    """The parser of `catppuccinize`: one subcommand per target, built from its
    options (core.options), plus `gui`."""
    targets = discover() if targets is None else targets
    p = argparse.ArgumentParser(prog="catppuccinize",
                                description="Recolour boot themes, wallpapers and more with Catppuccin.")
    p.add_argument("--version", action="version", version=f"catppuccinizer {__version__}")
    sub = p.add_subparsers(dest="target_name", required=True, metavar="TARGET")
    epilog = (f"flavors: {', '.join(FLAVORS)}\naccents: {', '.join(ACCENTS)}\n"
              f"targets: {', '.join(TARGETS)}")
    for name, t in targets.items():
        sp = sub.add_parser(name, help=t.help, description=t.doc, epilog=epilog,
                            formatter_class=argparse.RawDescriptionHelpFormatter)
        options.add_to(sp, t.all_options())
        sp.set_defaults(target=t)
    if "gui" not in targets:
        g = sub.add_parser("gui", help="open the graphical interface in your browser",
                           description="Choose a target, its source and options in a web page "
                                       "served on this computer only (127.0.0.1).")
        g.add_argument("--port", type=int, help=GUI_PORT_HELP)
        g.add_argument("--no-browser", action="store_true", help="only print the address")
        g.set_defaults(target=None)
    return p


def parse(argv=None, parser=None):
    """Parsed and resolved arguments (flavours, accents, output folder), checked by the target."""
    p = parser or build_parser()
    a = p.parse_args(argv)
    t = a.target
    if t is None:                     # gui
        return a
    if t.root_refused and os.geteuid() == 0:
        raise SystemExit(t.root_refused)
    for o in options.COMMON:          # those the target leaves out (unused_common): their default
        if not hasattr(a, o.dest):
            setattr(a, o.dest, False if o.switch else o.default)
    a.accent_given = bool(a.accent)   # -a asked for: say so when it has no effect
    a.flavor = expand(a.flavor, FLAVORS, "flavor")
    plain, a.part_accents = split_accents(a.accent)       # PART=ACCENT: core.parts
    a.accent = expand(plain or list(t.default_accent), ACCENTS, "accent")
    # the default accent first when it is among them: what shows only one (the previews,
    # the GUI's live preview) shows mauve for -a all, not rosewater
    a.accent.sort(key=lambda x: x not in t.default_accent)
    a.out = a.out or Path.cwd() / t.default_out
    a.preview_of = None
    if options.previewing(a):         # one image to get an idea: the first flavour and accent
        if len(a.flavor) > 1 or len(a.accent) > 1:
            a.preview_of = (a.flavor[0], a.accent[0])
        a.flavor, a.accent = a.flavor[:1], a.accent[:1]
    if getattr(a, "json", False) and not (getattr(a, "colours", False) or getattr(a, "names", False)):
        raise SystemExit("--json only goes with --colours or --names")
    if getattr(a, "colours", False) and getattr(a, "names", False):
        raise SystemExit("use either --colours or --names")
    asked = [s for s in t.steps if getattr(a, s)]
    if getattr(a, "dry_run", False) and not asked:
        raise SystemExit("--dry-run goes with " + " / ".join(f"--{s}" for s in t.steps))
    if "restore" in asked and len(asked) > 1:
        raise SystemExit("--restore goes alone (it undoes --install / --apply)")
    if "configure" in asked and len(asked) > 1:
        raise SystemExit("--configure goes alone (the system settings, apart from the theme)")
    given = settings.given(a, t.all_options())
    if given and "configure" not in asked:
        flags = " ".join(o.flags[-1] for o in settings.setting_options(t.all_options()) if o.dest in given)
        raise SystemExit(f"{flags}: system settings, written with --configure")
    options.check(a, t.all_options())
    if "configure" not in asked:          # the theme's checks: the settings need no theme
        t.check(a)
    return a


def run(t, a):
    """build, then the system steps asked for, in order: --apply implies --install;
    --restore and --configure run alone, without building."""
    system = System(dry_run=getattr(a, "dry_run", False))
    dry = " (dry run: nothing is changed)" if system.dry_run else ""
    if getattr(a, "restore", False):
        print(f"restore{dry}")
        return t.restore(a, system)
    if getattr(a, "configure", False):
        if not settings.given(a, t.all_options()):       # nothing to change: what is set now
            return print(settings.format_settings(t.all_options(), t.settings_now(a), t.tips))
        print(f"configure{dry}")
        return t.configure(a, system)
    if a.preview_of:
        print("preview: the first flavour and accent only ({}, {})".format(*a.preview_of))
    built = t.build(a)
    # under sudo, what build wrote belongs to the invoking user
    give_back(a.out)
    if built is None or options.previewing(a):
        return
    asked = [s for s in t.steps if getattr(a, s) or (s == "install" and getattr(a, "apply", False))]
    for s in asked:
        print(f"{s}{dry}")
        getattr(t, s)(a, built, system)


def main(argv=None):
    sys.dont_write_bytecode = True       # no root-owned __pycache__ after a sudo run
    try:
        a = parse(argv)
        if a.target is None:
            from .gui import serve
            return serve(port=a.port, browser=not a.no_browser)
        if getattr(a, "colours", False):
            with contextlib.redirect_stdout(sys.stderr):    # notes, fetching: not the list
                items = a.target.colours(a)
            print(json.dumps(items, indent=2) if a.json else format_colour_report(items))
            if getattr(a, "accent_rule", "theme") != "theme" and not accent_choice(items):
                print(f"note: --accent-rule {a.accent_rule} changes nothing here: no image of "
                      "several colours, no text of several saturated colours", file=sys.stderr)
            return
        if getattr(a, "names", False):
            with contextlib.redirect_stdout(sys.stderr):
                items = dedupe(a.target.outputs(a))
            print(json.dumps(items, indent=2) if a.json else format_planned(items))
            return
        run(a.target, a)
    except KeyboardInterrupt:
        raise SystemExit("\ninterrupted")
    except Image.DecompressionBombError as e:       # not an OSError: Pillow's size limit
        if os.environ.get("CATPPUCCINIZER_DEBUG"):
            raise
        raise SystemExit(f"error: image too large to open safely: {e}")
    except OSError as e:
        # missing, unreadable or unwritable files are the user's to fix: a message,
        # not a traceback (CATPPUCCINIZER_DEBUG=1 shows it)
        if os.environ.get("CATPPUCCINIZER_DEBUG"):
            raise
        raise SystemExit(f"error: {e.strerror}: {e.filename}" if e.filename and e.strerror
                         else f"error: {e}")
