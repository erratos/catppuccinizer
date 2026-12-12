"""A theme folder recoloured as a whole: its text files (QML, SVG, theme files),
images and animations, each file in a part of the result (core.parts: -a PART=ACCENT).

    PARTS = [Part("text", "text", ("*.qml", "*.svg")), Part("animations", "animation"),
             Part("images", "image")]
    fold = analyse(root, PARTS, a)              # the colours of every file, after -m
    using, sets = results(a, fold, PARTS)       # the parts that use the accent
    done = {}
    for flv in a.flavor:
        for accents, name in sets:
            copy_folder(root, dst)              # what no part takes is copied as it is
            write(fold, flv, accents, a, lambda f: dst / f.relative_to(root), done)

A part's globs are matched against the path relative to the folder, without
case, '*' going across folders ('*.png': every PNG, 'images/*': everything under
images/). A file goes to the first part it matches whose kind fits it: a text
part takes any file, an image part still images (PNG, JPEG, WebP, BMP), an
animation part GIFs and animated WebPs. Links out of the folder are left out
(core.system.source_file), as copy_folder() leaves them out of the copy.
"""
import fnmatch
import gzip
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from . import recolor
from .detect import detect_group, detect_params
from .formats import (RASTER, SYNTAXES, anim_frames, anim_info, anim_sample, is_animated,
                      lossless_webp, recolour_text_file, save_animation, scheme_classes)
from .mapping import (NO_ACCENT, apply_maps, background_of, choose_accent, colour_report, print_colours,
                      RuleLookup, same_colour, scheme_lookup, style_accent, text_colours, text_lookup,
                      uses_accent)
from .options import Option
from .parts import accent_sets
from .palette import GRAY_CHROMA, hex2rgb
from .system import source_file

KINDS = ("text", "image", "animation")
# the option of a target with text parts and images (its --method): the text colours
# through the LUT of --method too
TEXT_LUT = Option("--text-lut", label="Text colours through the LUT", switch=True, scope="method",
                  when={"method": list(recolor.LUT_METHODS)},
                  help="with --method lut, lut-accent or lutgen: the colours written in the text "
                       "files (QML, SVG, theme files) go through that LUT too, instead of being "
                       "mapped (-m does not apply to them then)",
                  explain="By default the colours written in the text files are mapped to "
                          "Catppuccin colours one by one (-m works with them), whatever --method "
                          "does to the images. With this switch and a LUT method, they go "
                          "through the same colour table as the images: each hue stays near its "
                          "own, toned down; with lut-accent, the dominant hue of the text colours "
                          "takes the accent.")


@dataclass(frozen=True)
class Part:
    """What a part of the result takes from the folder."""
    name: str                  # -a NAME=ACCENT, -m NAME.COLOUR for a text part
    kind: str                  # KINDS
    files: tuple = ("*",)      # globs, relative to the folder
    label: str = None          # how --colours names a text part (default: its name)
    syntax: str = None         # text: how colours are written (core.formats.SYNTAXES);
                               # None: from each file's extension

    def __post_init__(self):
        if self.kind not in KINDS:
            raise ValueError(f"part {self.name}: unknown kind {self.kind!r}")
        if self.syntax is not None and self.syntax not in SYNTAXES:
            raise ValueError(f"part {self.name}: unknown colour syntax {self.syntax!r}")

    def takes(self, rel, f):
        """Whether this part takes the file f (rel: its path in the folder)."""
        if not any(fnmatch.fnmatchcase(rel.lower(), g.lower()) for g in self.files):
            return False
        if self.kind == "text":
            return True
        if f.suffix.lower() not in RASTER | {".gif"}:
            return False
        return is_animated(f) == (self.kind == "animation")


@dataclass
class Texts:
    """The text files of a part and their colours (after -m)."""
    label: str
    syntax: str
    files: list
    colors: dict
    style_accent: bool = False  # Plasma's colour-scheme style of an SVG of it has a class
                                # that goes to the accent (core.mapping.CLASS_ROLES)
    lut: str = None             # a LUT method (core.recolor.LUT_METHODS) instead of the table:
                                # every colour through it, Plasma's style too
    hue: float = None           # lut-accent: the hue that goes to the accent (Oklab degrees)
    rule: dict = None           # instead of a table (colors empty): {"gray_chroma", "targets"},
                                # each colour by its own rule (mapping.RuleLookup)

    def uses_accent(self):
        if self.lut:
            return self.lut == "lut-accent" and self.hue is not None
        if self.rule is not None:
            return self.style_accent or any(
                (t[0] if isinstance(t, tuple) else t) == "accent" for t in self.rule["targets"].values())
        return uses_accent(self.colors) or self.style_accent

    def recolouring(self, flavor, accent, a):
        """(lookup, syntax, scheme) for core.formats.recolour_text in one result."""
        if self.lut:
            cube = recolor.lut_for(self.lut, flavor, a, accent=accent, hue=self.hue)
            return recolor.LutLookup(cube, [c["source"] for c in self.colors.values()]), self.syntax, None
        scheme = scheme_lookup(flavor, accent)        # Plasma's style of an SVG, by role
        if self.rule is not None:
            return RuleLookup(flavor, accent, **self.rule), self.syntax, scheme
        return text_lookup(self.colors, flavor, accent), self.syntax, scheme


@dataclass
class Picture:
    """An image or an animation of the folder, analysed."""
    part: str
    method: str                # core.recolor's method, or "anim" (keys, frame by frame)
    grp: dict = None
    frames: tuple = None       # animation: (count, durations, loop)
    listed: bool = True        # False: its colours are another picture's (--colours skips it)
    clash: str = None          # a note: one of its colours and a different text colour both
                               # go to the accent (check that text over it still reads)

    @property
    def uses_accent(self):
        return not recolor.accent_ignored_reason("keys" if self.method == "anim" else self.method,
                                                 self.grp)

    def accent(self, accents):
        """Its accent among a result's {part: accent} (None when it uses none)."""
        return accents.get(self.part) if self.uses_accent else None


@dataclass
class Folder:
    root: Path
    texts: dict = field(default_factory=dict)       # part name -> Texts
    pictures: dict = field(default_factory=dict)    # path -> Picture, in folder order

    def animations(self):
        """The animations, longest first."""
        anims = [f for f, p in self.pictures.items() if p.method == "anim"]
        return sorted(anims, key=lambda f: -self.pictures[f].frames[0])


# ------------------------------------------------------------------ analysis
def analyse(root, parts, a, verbose=True):
    """The colours of every file of root that a part takes, after -m (printed when
    verbose)."""
    root = Path(root)
    fold = Folder(root)
    texts, pictures = {p.name: [] for p in parts if p.kind == "text"}, []
    for f in sorted(root.rglob("*")):
        if not source_file(f, root):
            continue                          # folders, links out of root, special files
        rel = f.relative_to(root).as_posix()
        part = next((p for p in parts if p.takes(rel, f)), None)
        if part is None:
            continue
        if part.kind == "text":
            texts[part.name].append(f)
        else:
            pictures.append((f, part.name))
    rule, gray = getattr(a, "accent_rule", "theme"), getattr(a, "gray_chroma", GRAY_CHROMA)
    lut = a.method if getattr(a, "text_lut", False) and getattr(a, "method", None) in recolor.LUT_METHODS else None
    for p in parts:
        if p.kind == "text":
            colors = text_colours(texts[p.name], a.map, strict=False, group=p.name, syntax=p.syntax,
                                  rule=rule, gray_chroma=gray)
            hue = None
            if lut == "lut-accent" and colors:
                cs = list(colors.values())
                hue = recolor.peak_hue([hex2rgb(c["source"]) for c in cs], [c.get("count", 1) for c in cs])
            fold.texts[p.name] = Texts(p.label or p.name, p.syntax, texts[p.name], colors,
                                       style_accent(scheme_classes(texts[p.name])), lut, hue)
            if verbose and colors:
                if lut:
                    print(f"  {p.label or p.name}: {len(colors)} colours, through the {lut} method"
                          + (f" (the hues around {hue:.0f}° to the accent)" if hue is not None else ""))
                else:
                    print(f"  {p.label or p.name} colours")
                    print_colours(colors)
    # the text colours that go to the accent (-m included): with --accent-rule theme,
    # the same colour in an image goes to it too (not with a LUT: none goes to it)
    like = [c["source"] for t in fold.texts.values() if not t.lut
            for c in t.colors.values() if c["target"] == "accent"]
    for f, part in pictures:
        fold.pictures[f] = pic = picture(f, part, a, f.relative_to(root), verbose, like)
        pic.clash = clash(pic, like)
        if verbose and pic.clash:
            print(f"    note: {pic.clash}")
    return fold


def clash(pic, like):
    """A note when a colour of the picture goes to the accent while a different text
    colour does too: they end up the same, and a text drawn over it may not read."""
    if not like or pic.grp is None or pic.method not in ("keys", "anim"):
        return None
    for c in pic.grp["colors"].values():
        if c["target"] == "accent" and not any(same_colour(c["source"], x) for x in like):
            return (f"{c['source']} and the text colour {like[0]} both go to the accent: check "
                    "that text over it still reads (--preview), or change one with -m")
    return None


def picture(f, part, a, name=None, verbose=True, like=()):
    """Analyse one image or animation of a part (name: how to print it; like: the
    text colours of the folder that go to the accent, or the colour table of an icon
    theme: mapping.choose_accent)."""
    if is_animated(f):
        n, durations, loop = anim_info(f)
        gray = getattr(a, "gray_chroma", GRAY_CHROMA)
        grp = detect_group(anim_sample(f, n), is_ui=False, params=detect_params(a.separation, gray))
        choose_accent(grp["colors"], getattr(a, "accent_rule", "theme"), "image", like, gray)
        apply_maps({"groups": {"image": grp}}, a.map, strict=False)
        pic, what = Picture(part, "anim", grp, (n, durations, loop)), f"{n} frames"
    else:
        a.strict_map = False                  # a name of -m may be in only some files
        method, grp = recolor.plan(f, a, verbose=False, like=like)
        pic, what = Picture(part, method, grp), method
    if verbose:
        print(f"  {name or f.name}: {what}")
        if pic.grp is not None and pic.method not in recolor.LUT_METHODS:
            print_colours(pic.grp["colors"], show_share=False)
    return pic


def results(a, fold, parts):
    """(the parts that use the accent, in parts' order; core.parts.accent_sets)."""
    used = {name for name, t in fold.texts.items() if t.uses_accent()}
    used |= {p.part for p in fold.pictures.values() if p.uses_accent}
    using = [p.name for p in parts if p.name in used]
    return using, accent_sets(a, using)


def ignored_reason(fold):
    """Why no part uses the accent (core.mapping.note_accent_ignored): the LUT method
    when every text with colours and every picture goes through one that leaves it
    out, else no colour mapped to the accent."""
    methods = [t.lut for t in fold.texts.values() if t.colors or t.style_accent]
    methods += [p.method for p in fold.pictures.values()]
    if methods and all(m in recolor.NO_ACCENT_METHODS for m in methods):
        return recolor.accent_ignored_reason(methods[0], None)
    return NO_ACCENT


def colours(fold, name=None):
    """--colours: each text part, then each picture (name(path): how to call it)."""
    name = name or (lambda f: f.relative_to(fold.root))
    out = [recolor.colour_report(t.label, t.lut, {"dominant": t.hue}, part=part) if t.lut
           else colour_report(t.label, "text", t.colors, part=part)
           for part, t in fold.texts.items() if t.colors]
    for f, p in fold.pictures.items():
        if not p.listed:
            continue
        if p.method == "anim":
            note = "; ".join(x for x in (f"animation, {p.frames[0]} frames", p.clash) if x)
            out.append(colour_report(name(f), "keys", p.grp["colors"], background=background_of(p.grp),
                                     note=note, part=p.part))
        else:
            out.append(recolor.colour_report(name(f), p.method, p.grp, note=p.clash, part=p.part))
    return out


# ------------------------------------------------------------------- writing
def write(fold, flavor, accents, a, out_of, done):
    """Recolour one result: the copied text files in place, the pictures over their
    copies. out_of(path): where a file of the folder is in the result. done: {(path,
    flavour, accent): output} across the results of a build: a picture that does not
    use the accent is rendered once per flavour and copied into the other results.
    Still images are rendered in parallel (core.recolor.run_jobs), animations frame
    by frame."""
    for part, t in fold.texts.items():
        lookup, syntax, scheme = t.recolouring(flavor, accents.get(part), a)
        unread = 0
        for f in t.files:
            try:
                recolour_text_file(out_of(f), lookup, syntax, scheme)
            except (UnicodeDecodeError, EOFError, gzip.BadGzipFile):
                unread += 1                 # not text (read first when there is a table)
        if unread:
            print(f"  note: {unread} {t.label} are not UTF-8 text: copied as they are")
    jobs = []
    for src, p in fold.pictures.items():
        out, acc = out_of(src), p.accent(accents)
        key = (src, flavor, acc)
        if key in done:
            shutil.copyfile(done[key], out)
            continue
        done[key] = out
        if p.method == "anim":
            n, durations, loop = p.frames
            if n > 100:
                print(f"  recolouring {n} frames of {src.name}…", flush=True)
            frames = recolor.recolor_frames(anim_frames(src), *recolor.keys_plan(p.grp, flavor, acc),
                                            quantize=out.suffix.lower() == ".gif", n=n)
            save_animation(frames, n, out, durations, loop, lossless=lossless_webp(src))
        else:
            jobs.append((src, out, p.method, p.grp, flavor, acc, a))
    recolor.run_jobs(jobs)


# ------------------------------------------------------------------ previews
def preview_still(fold, flavor, accents, a, dst, prefer=None):
    """--preview: before | after of one picture: prefer (a path of fold.pictures), else
    the middle frame of the longest animation, else the largest still image."""
    stills = [f for f, p in fold.pictures.items() if p.method != "anim"]
    anims = fold.animations()
    if prefer is None and not anims:
        if not stills:
            raise SystemExit("--preview: no image to show")
        prefer = max(stills, key=recolor.pixels)
    dst.parent.mkdir(parents=True, exist_ok=True)
    if prefer is not None:
        p = fold.pictures[prefer]
        im = recolor.render(prefer, p.method, p.grp, flavor, p.accent(accents), a)
        recolor.side_by_side(prefer, im, dst, p.grp if p.method == "keys" else None)
        return
    src = anims[0]
    p = fold.pictures[src]
    frame = next(anim_frames(src, {p.frames[0] // 2}))
    im = recolor.recolor_image(frame, *recolor.keys_plan(p.grp, flavor, p.accent(accents)),
                               quantize=False)
    recolor.side_by_side(frame, im, dst, p.grp)


def preview_moving(fold, flavor, accents, dst):
    """--preview-animation: the longest animation, before | after, as an animated WebP."""
    anims = fold.animations()
    if not anims:
        raise SystemExit("--preview-animation: no animated GIF or WebP")
    src = anims[0]
    p = fold.pictures[src]
    n, durations, _ = p.frames
    dst.parent.mkdir(parents=True, exist_ok=True)
    after = recolor.recolor_frames(anim_frames(src), *recolor.keys_plan(p.grp, flavor, p.accent(accents)),
                                   quantize=False, n=n)
    pairs = ((recolor.on_black(b), recolor.on_black(r)) for b, r in zip(anim_frames(src), after))
    print(f"  recolouring {n} frames of {src.name}…", flush=True)
    recolor.preview_animation(pairs, n, dst, durations)
