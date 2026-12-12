"""Options, declared once: the command line (argparse) and the GUI are built from them.

An Option holds what argparse needs (flags, type, choices, default, nargs…) and
what a front-end needs to show it:

- label: the name a front-end shows (the GUI: "Keep lightness" for --keep-lum);
  by default the dest, spaced and capitalised;
- help: one line; explain: a longer text (the GUI's "?" panel); image: an
  illustration, a file of catppuccinizer/assets/ ("options-method.jpg") or an
  absolute path (a target from another package): see image_file();
- scope: "common" (every target, declared here), "method" / "method:<name>"
  (the recolouring methods, declared in core.recolor and core.lutgen) or
  "target" (declared by the target);
- stage: the stage it belongs to (STAGES): "analyse" lists or detects and writes
  no output, "preview" / "build" write into the output folder, "install",
  "apply", "test" and "restore" touch the system, "configure" holds the system
  settings (core.settings). The option that runs a system step is made with
  step() (dest = stage = the step's name);
- sudo: None or "run" (the command must run as root);
- when: when the option matters, {key: allowed values}. A key is another
  option's dest ({"method": ["lutgen"]}) or "analysis.<fact>", a fact from the
  analysis of the sources (see analysis()); a fact not known yet (nothing
  analysed) does not hide the option, and an option taking several values
  matches when one of them is allowed. Options of scope "method:<name>" get
  {"method": [<name>]} by default;
- needs: options of which one must be given for this one to have an effect
  (Limine's --style: ["wallpaper"]); the command line notes it, the GUI
  disables the option and says why;
- unless: options it cannot go with: the command line refuses both, the GUI
  disables the other one;
- empty: what leaving the option empty does, when it is worth saying (Limine
  without --wallpaper: only the menu colours change), shown by the GUI;
- source: what the target works on (positional arguments by default), shown
  first by the GUI; accept: what a path is ("image", "images" = image files or
  folders, "dir", "file");
- range: (low, high), checked after parsing ("--keep-lum must be between 0 and 1");
- choice_help: for a choice option, {choice: (short, sentence)}: a few words the
  GUI writes on the choice's button ("flat art") and the sentence it shows once the
  choice is made (what it is for);
- level: how prominent the GUI makes it (LEVELS): "essential" always shown (the
  source, flavour, accent, method, the steps and the system settings), "tune"
  shown when it counts for the current choices (the settings of the method
  chosen), "advanced" folded under Advanced (the analysis options, the system
  steps' own options: --esp, --conf). By default from scope and stage (see
  _level()); given for the cases apart (--auto-fit, -m: advanced);
- gui: False keeps it out of the GUI forms (--colours: the GUI shows that list
  by itself; --list repeats its system locations and other sources);
- action: an argparse Action class, for an option that does its work while the
  command line is parsed (--list, like --version).
"""
import argparse
from pathlib import Path

from .naming import suffix_type
from .palette import GRAY_CHROMA

ACCENT_RULES = ("theme", "dominant", "single")      # --accent-rule (core.mapping.choose_accent)

ASSETS = Path(__file__).resolve().parent.parent / "assets"     # catppuccinizer/assets
STAGES = ("analyse", "preview", "build", "install", "apply", "test", "restore", "configure")
SYSTEM_STAGES = ("install", "apply", "test", "restore", "configure")
STEPS = SYSTEM_STAGES                  # Target methods, each with its option (step())
SCOPES = ("common", "method", "target")          # + "method:<name>"
SUDO = (None, "run")
ACCEPT = (None, "image", "images", "dir", "file")
LEVELS = ("essential", "tune", "advanced")
KINDS = ("bool", "optional", "choice", "multichoice", "int", "float", "path", "text",
         "flavor", "accent", "map", "colour")


class Option:
    """One option or positional argument. Flags as for argparse.add_argument:
    Option("-f", "--flavor", ...) or Option("images", nargs="+", ...)."""

    def __init__(self, *flags, **kw):
        self._given = kw                       # for replace()
        self._init(*flags, **kw)

    def _init(self, *flags, help, label=None, dest=None, type=None, choices=None, default=None,
              nargs=None, metavar=None, const=None, switch=False, extend=False,
              required=None, kind=None, range=None, accept=None, source=None, group=None,
              explain=None, image=None, scope="target", stage="build", sudo=None,
              when=None, needs=None, unless=None, empty=None, gui=True, action=None, level=None,
              choice_help=None):
        if not flags:
            raise ValueError("an option needs at least one flag or a name")
        self.flags = tuple(flags)
        self.positional = not flags[0].startswith("-")
        long = next((f for f in flags if f.startswith("--")), flags[-1])
        self.dest = dest or (flags[0] if self.positional else long.lstrip("-").replace("-", "_"))
        self.help, self.explain, self.image = help, explain, image
        self.label = label or self.dest.replace("_", " ").capitalize()
        self.type, self.choices, self.default = type, choices, default
        self.nargs, self.const, self.switch, self.extend = nargs, const, switch, extend
        self.range = tuple(range) if range else None
        self.metavar = metavar or (f"{self.range[0]}..{self.range[1]}" if self.range else None)
        self.required = required
        self.accept, self.group, self.scope, self.stage, self.sudo = accept, group, scope, stage, sudo
        self.source = self.positional if source is None else source
        self.gui, self.action = gui, action
        self.needs, self.unless = list(needs or []) or None, list(unless or []) or None
        self.empty = empty
        if when is None and scope.startswith("method:"):
            when = {"method": [scope.partition(":")[2]]}
        self.when = {k: list(v) if isinstance(v, (list, tuple)) else [v]
                     for k, v in (when or {}).items()} or None
        self.kind = kind or self._kind()
        if level is not None and level not in LEVELS:
            raise ValueError(f"{self.dest}: level {level!r}, expected one of {', '.join(LEVELS)}")
        self.level = level or self._level()
        self.choice_help = {c: list(choice_help[c]) for c in (choices or []) if c in (choice_help or {})} or None

    def __repr__(self):
        return f"Option({', '.join(map(repr, self.flags))})"

    def replace(self, **changes):
        """A copy with some fields changed (lut: --method with only the LUT methods)."""
        return Option(*self.flags, **{**self._given, **changes})

    def _kind(self):
        if self.switch:
            return "bool"
        if self.nargs == "?" and not self.positional and self.const is not None:
            return "optional"                  # --test [SECONDS]: a switch with an optional value
        if self.choices:
            return "multichoice" if self.multiple else "choice"
        if self.type in (int, float):
            return self.type.__name__
        if self.type is Path or self.accept or self.positional:
            return "path"
        return "text"

    def _level(self):
        """The level by default: the settings of one method are tuned; what the system
        steps and the analysis take besides is advanced; the rest is essential."""
        if self.source or self.scope in ("common", "method") or is_step(self):
            return "essential"
        if self.scope.startswith("method:"):
            return "tune"
        if self.stage in ("analyse", "install", "apply", "test", "restore"):
            return "advanced"
        return "essential"

    @property
    def multiple(self):
        return self.nargs in ("+", "*")

    @property
    def is_required(self):
        if self.positional:
            return self.nargs not in ("?", "*")
        return bool(self.required)

    def shown(self, values, analysis=None):
        """Whether the option matters for these option values {dest: value} (defaults
        included) and analysis facts (see when)."""
        return condition_met(self.when, values, analysis)

    # ------------------------------------------------------------ argparse
    def argparse_kwargs(self):
        kw = {"help": self.help.replace("%", "%%")}
        if self.switch:
            kw["action"] = "store_true"
        else:
            if self.extend:
                kw["action"] = "extend"
            for name in ("type", "choices", "nargs", "metavar", "const", "default"):
                if getattr(self, name) is not None:
                    kw[name] = getattr(self, name)
        if not self.positional:
            kw["dest"] = self.dest
            if self.required is not None:
                kw["required"] = self.required
        if self.action:
            kw["action"] = self.action
        return kw

    # ----------------------------------------------------------------- GUI
    def schema(self):
        """What the GUI needs, as JSON."""
        return {
            "dest": self.dest, "label": self.label, "flags": [] if self.positional else list(self.flags),
            "kind": self.kind, "positional": self.positional, "nargs": self.nargs,
            "multiple": self.multiple, "required": self.is_required,
            "choices": _plain(list(self.choices)) if self.choices else None,
            "default": _plain(False if self.switch else self.default), "const": _plain(self.const),
            "metavar": self.metavar, "help": self.help, "explain": self.explain,
            "image": self.image, "range": list(self.range) if self.range else None,
            "group": self.group, "when": self.when, "needs": self.needs, "unless": self.unless,
            "empty": self.empty,
            "scope": self.scope, "stage": self.stage, "level": self.level, "choice_help": self.choice_help,
            "sudo": self.sudo, "accept": self.accept,
            "role": ("source" if self.source else "step" if is_step(self)
                     else "preview" if self.stage == "preview"
                     else "common" if self.scope == "common" else "option"),
        }


def _plain(v):
    if isinstance(v, Path):
        return str(v)
    if isinstance(v, (list, tuple)):
        return [_plain(x) for x in v]
    return v if v is None or isinstance(v, (str, int, float, bool)) else str(v)


def condition_met(when, values, analysis=None):
    """`when` ({key: allowed values}) against option values and analysis facts."""
    for key, allowed in (when or {}).items():
        if key.startswith("analysis."):
            value = (analysis or {}).get(key.partition(".")[2])
            if value is None:                  # not analysed yet: shown
                continue
        else:
            value = values.get(key)
        if isinstance(value, (list, tuple)):   # several values (--format hald cube): any
            if not any(v in allowed for v in value):
                return False
        elif value not in allowed:
            return False
    return True


RECOLOURING = ("keys", "lut", "lut-accent", "lutgen")      # core.recolor's methods


def analysis(report):
    """Facts `when` can use, from a `--colours` report (core.mapping.colour_report
    entries): remappable = some colour can be changed with -m; methods = the
    recolouring methods used (what auto chose for each image), None when no image is
    recoloured with one (a menu of fixed colours, an SVG); accent_choice =
    --accent-rule changes something (core.mapping.accent_choice)."""
    from .mapping import accent_choice
    methods = sorted({e["method"] for e in report if e["method"] in RECOLOURING})
    return {"remappable": any(e["remap"] and e["colours"] for e in report),
            "methods": methods or None, "accent_choice": accent_choice(report)}


# ----------------------------------------------------------------- parsers
def add_to(parser, options):
    """Add the options to an argparse parser (argument groups by `group`)."""
    groups, seen = {}, set()
    for o in options:
        if o.dest in seen:
            raise ValueError(f"option {o.dest} declared twice")
        seen.add(o.dest)
        where = parser
        if o.group:
            where = groups.get(o.group) or groups.setdefault(o.group, parser.add_argument_group(o.group))
        where.add_argument(*o.flags, **o.argparse_kwargs())
    return parser


def given(value, default):
    """Whether an option was given a value of its own (not left at its default)."""
    return value not in (None, False, "", []) and value != default


def active(o, values, options):
    """Whether the option o counts with these values {dest: value} (o and options:
    Option.schema() dicts): its `when` met, one of its `needs` given, none of its
    `unless` given. The GUI leaves the others out of the command."""
    by = {x["dest"]: x for x in options}
    current = {d: x["default"] for d, x in by.items()} | {k: v for k, v in values.items() if v is not None}
    def on(d):
        return d in by and given(values.get(d), by[d]["default"])
    return (condition_met(o["when"], current) and not any(on(d) for d in o["unless"] or [])
            and (not o["needs"] or any(on(d) for d in o["needs"])))


def check(args, options):
    """Checks argparse cannot do: ranges; unless (refused); needs (a note)."""
    by = {o.dest: o for o in options}
    def on(d):
        return d in by and given(getattr(args, d, None), by[d].default)
    for o in options:
        v = getattr(args, o.dest, None)
        if o.range and isinstance(v, (int, float)) and not o.range[0] <= v <= o.range[1]:
            raise SystemExit(f"{o.flags[-1]} must be between {o.range[0]} and {o.range[1]}")
        if not on(o.dest):
            continue
        for d in o.unless or []:
            if on(d):
                raise SystemExit(f"use either {o.flags[-1]} or {by[d].flags[-1]}")
        if o.needs and not any(on(d) for d in o.needs):
            print(f"note: {o.flags[-1]} has no effect without "
                  + " or ".join(by[d].flags[-1] for d in o.needs if d in by))


def defaults(options, **values):
    """A namespace with the defaults of the options (and the given values), as
    parsing an empty command line would give: for scripts using the core directly."""
    a = add_to(argparse.ArgumentParser(add_help=False),
               [o for o in options if not o.positional]).parse_args([])
    for k, v in values.items():
        setattr(a, k, v)
    return a


def image_file(image):
    """The file of an option's illustration: an absolute path as it is, else a file
    of catppuccinizer/assets/."""
    p = Path(image)
    return p if p.is_absolute() else ASSETS / p


# what each system step does, for every target (a target adds its specifics with
# step(..., explain=...))
STEP_EXPLAIN = {
    "install": "Copies the result where the system looks for it, without selecting it: what "
               "is in use stays in use. What it installs is recorded, so that Restore can "
               "remove it.",
    "apply": "Installs, then selects or configures the result. A configuration file it edits "
             "is backed up first, and the setting it replaces is recorded, so that Restore "
             "can bring it back.",
    "test": "Shows the result without rebooting or logging out, then gives control back.",
    "restore": "Undoes Apply and Install with what they recorded: the previous setting comes "
               "back and what was installed is removed. Nothing is built.",
    "configure": "Writes the system settings given (how the result is shown), apart from the "
                 "theme: nothing is built. A configuration file it edits is backed up first; "
                 "the value 'default' undoes a setting (what the file had before comes back).",
}


def step(name, help, sudo=None, explain=None, **kw):
    """The option that runs a system step of a target (--install, --apply, --test,
    --restore): its dest and stage are the step's name; explain: what this target's
    step does, after the common text (STEP_EXPLAIN). kw: e.g. --test [SECONDS]."""
    if name not in STEPS:
        raise ValueError(f"unknown step {name}")
    kw = {"switch": True, **kw} if "nargs" not in kw else kw
    text = STEP_EXPLAIN[name] + (" " + explain if explain else "")
    return Option(f"--{name}", help=help, label=name.capitalize(), stage=name, sudo=sudo,
                  explain=text, **kw)


def is_step(o):
    return o.dest in STEPS and o.stage == o.dest


# ---------------------------------------------------------- common options
COMMON = [
    Option("-f", "--flavor", label="Flavour", nargs="+", default=["mocha"], metavar="FLAVOR", kind="flavor",
           scope="common", image="options-flavors.jpg",
           help="one or more flavors, or 'all' (default: mocha)",
           explain="Latte is the light flavour; Frappé, Macchiato and Mocha are darker and "
                   "softer, in that order. Each flavour gives its own result, named after it "
                   "(catppuccin-mocha-…); 'all' picks the four."),
    Option("-a", "--accent", label="Accent", nargs="+", metavar="ACCENT", kind="accent", scope="common",
           help="accent(s) for colours mapped to 'accent', or 'all' (default: mauve); "
                "PART=ACCENT for one part of the result (its parts: --colours)",
           explain="Catppuccin has 14 accents (mauve, peach, blue…). A colour mapped to "
                   "'accent' takes the one you pick: the main colour of a monochrome design, "
                   "a menu highlight, a progress bar. Each accent gives its own result. What "
                   "uses no accent (a photo recoloured with a LUT) is written once per "
                   "flavour, without the accent in its name, and a note says the accent was "
                   "ignored. A result is made of parts (Limine: the menu and the wallpaper; "
                   "Plymouth: each group of images and the progress bar): PART=ACCENT gives one "
                   "its own accent, e.g. -a mauve wallpaper=peach."),
    Option("--accent-rule", label="Accent rule", choices=list(ACCENT_RULES), default="theme",
           scope="common", when={"analysis.accent_choice": [True]}, level="tune",
           help="which source colour goes to the accent: theme (default), dominant or single",
           choice_help={
               "theme": ("each its own, one theme", "In an image, a colour alone goes to the "
                         "accent; in a text (QML, SVG, theme.txt), the most used saturated colour. "
                         "In a theme that has both, an image colour the same as that text colour "
                         "goes to the accent too."),
               "dominant": ("main colour", "The most present saturated colour goes to the "
                            "accent, in an image of several colours too: the accent then "
                            "changes its main colour."),
               "single": ("only if alone", "Only a colour alone goes to the accent: with "
                          "several saturated colours, in a text too, each goes to its closest "
                          "Catppuccin hue and the accent changes nothing.")},
           explain="Each source colour goes to the closest Catppuccin colour; one of them, at "
                   "most, goes to the accent you choose (-a) instead. This says which. The "
                   "others are not changed by it, and -m still changes any of them. Shown "
                   "only when the choice changes something for these sources."),
    Option("-m", "--map", label="Colour remapping", nargs="+", extend=True, default=[], metavar="NAME=TARGET", kind="map",
           scope="common", when={"analysis.remappable": [True]}, level="advanced",
           help="override the colour mapping: white=mauve, ui.white=text, '#ffad03=peach'",
           explain="Each source colour is sent to a Catppuccin colour automatically: grays to "
                   "the neutral ramp (base to text, by lightness), saturated colours to the "
                   "closest accent hue, the main one to 'accent'. NAME=TARGET changes one: "
                   "NAME is a name from the colour list (white, blue-3), with its group for "
                   "a theme that has several (ui.white), or a '#rrggbb' value; TARGET is a "
                   "Catppuccin colour (text, surface1, peach…) or 'accent'. Only the keys "
                   "method has source colours: a LUT has nothing to remap."),
    Option("--gray-chroma", label="Gray threshold", type=float, default=GRAY_CHROMA, range=(0, 0.1),
           scope="common", when={"analysis.remappable": [True]}, level="tune",
           help="a colour less colourful than this (Oklab chroma) is a gray, sent to the neutral "
                f"ramp; 0 = only the grays of HSV saturation under 0.25 (default: {GRAY_CHROMA:g})",
           explain="Themes draw backgrounds, shadows and emblems in slightly bluish grays "
                   "(slates such as #313244 or #1b2030), colourful enough by their HSV "
                   "saturation to go to the closest hue, blue. Under this Oklab chroma they "
                   "are grays: they go to the neutral ramp (base … text) like the others. "
                   "Raise it to send more of these tinted grays to the neutrals, lower it "
                   "(0 at least) to keep their hue. Only the keys method and the colours "
                   "written in text files have source colours: a LUT has none."),
    Option("--preview", label="Preview image", switch=True, scope="common", stage="preview",
           help="only render one before/after image per source, for the first flavour and "
                "accent, into <out>/previews/",
           explain="Instead of the result, one image to get an idea of it, with the original "
                   "on the left and the recoloured version on the right, in <out>/previews/. "
                   "Only the first flavour and the first accent are rendered: change them to "
                   "compare."),
    Option("-o", "--out", label="Output folder", type=Path, accept="dir", scope="common", help="output folder"),
    Option("-s", "--suffix", label="Name suffix", default="", type=suffix_type, metavar="SUFFIX", scope="common",
           help="extra word at the end of the output names (lowercase letters, digits and '-')"),
]

# for the targets whose result moves (Plymouth, ksplash): declared here, added by them
PREVIEW_ANIMATION = Option(
    "--preview-animation", label="Preview animation", switch=True, stage="preview",
    unless=["preview"],
    help="only render the main animation, for the first flavour and accent, as an animated "
         "WebP into <out>/previews/",
    explain="Instead of the result, its main animation recoloured, as an animated WebP in "
            "<out>/previews/ that a browser (or the GUI) plays: nothing is installed and no "
            "sudo is needed. Only the first flavour and the first accent are rendered.")


def previewing(a):
    """Whether a preview is asked for (--preview, --preview-animation): only the first
    flavour and accent are rendered, and no system step runs."""
    return bool(getattr(a, "preview", False) or getattr(a, "preview_animation", False))


# added to the targets that have system steps
DRY_RUN = Option("--dry-run", label="Dry run", switch=True, scope="common", stage="install",
                 explain="Nothing is copied, written or removed, no command is run: each "
                         "change is listed instead ('would copy …'). The system is still "
                         "read (the theme in use, limine.conf), so a step that needs root "
                         "still runs with sudo.",
                 help="with a system step (--install, --apply…): build as usual, then "
                      "only list the files the steps would copy, change or remove and the "
                      "commands they would run (reading the system may still need sudo)")

class ListSources(argparse.Action):
    """--list: print the target's system locations and other sources (core.sources)
    and exit, during parsing, so that a required source argument is not asked for."""
    def __init__(self, option_strings, dest, **kw):
        kw.pop("nargs", None)
        super().__init__(option_strings, dest, nargs=0, default=False, **kw)

    def __call__(self, parser, namespace, values, option_string=None):
        from .sources import format_sources
        t = namespace.target
        print(format_sources(t.locations() if t.has_locations else [], t.other_sources))
        parser.exit()


# added to the targets that define locations() or links (core.target.Target)
LIST = Option("--list", switch=True, action=ListSources, scope="common", stage="analyse", gui=False,
              help="list what this computer has (installed themes, wallpapers…, '*' = in use) "
                   "and the web pages to download more from, then exit")

# added to the targets that define colours() (core.target.Target.colours)
COLOURS = Option("--colours", switch=True, scope="common", stage="analyse", gui=False,
                 help="only list the colours -m can remap (name, source colour, current target, "
                      "share) and exit; nothing is written")

# added to the targets that define outputs() (core.target.Target.outputs)
NAMES = Option("--names", switch=True, scope="common", stage="analyse", gui=False,
               help="only list the files and folders the build would write (those that "
                    "exist would be replaced) and exit; nothing is written")

# added with --colours or --names
JSON = Option("--json", switch=True, scope="common", stage="analyse", gui=False,
              help="with --colours or --names: print JSON")
