"""File formats: colours written as text (QML, SVG/SVGZ, theme files) and animations
(GIF, WebP).

How a text file writes its colours (its syntax):
- qml: "#rgb" / "#rrggbb" / "#aarrggbb" strings, color: "white", Qt.rgba(r, g, b, a);
- svg: fill / stroke / stop-color… = #rrggbb (or #rrggbbaa, white, black, rgb(r, g, b),
  rgba(r, g, b, a), rgb(r g b / a), in numbers or percentages). Plasma's colour-scheme
  style (<style id="current-color-scheme">.ColorScheme-Text { color:#232629; }…, the
  KDE convention of icons: Plasma draws each class in its colour scheme's colour)
  is apart: its colours are not counted, and each class gets the colour of its role
  (recolour_text's scheme: {class: #new}, core.mapping.scheme_lookup; without a
  scheme, its colours go through the lookup as the others: a LUT);
- hex: "#rgb" / "#rrggbb" / "#rrggbbaa" strings, and "white"… after a key naming a
  colour (GRUB's theme.txt: item_color = "#cccccc", CSS-like files).
syntax_of() picks it from the extension (.qml, .svg / .svgz, else hex)."""
import gzip
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageSequence

from .palette import hex2rgb, rgb2hex

RASTER = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}
ANIMATED = {".gif", ".webp"}
NAMED = {"black": "#000000", "white": "#ffffff", "gray": "#808080", "grey": "#808080"}

# ---------------------------------------------------------------- text colours
# property names in lower case, as SVG writes them: without re.I, reading Papirus
# (66 000 SVG) takes 0.7 s instead of 10 s (the value is matched in any case)
SVG_RE = re.compile(r"((?:fill|stroke|stop-color|flood-color|lighting-color|color)\s*[:=]\s*[\"']?)"
                    r"(#[0-9a-fA-F]{8}|#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}\b|(?i:white|black))")
# rgb() / rgba(): what is inside is read by parse_rgb_function (CSS forms)
SVG_RGB_RE = re.compile(r"((?:fill|stroke|stop-color|flood-color|lighting-color|color)\s*[:=]\s*[\"']?)"
                        r"((?i:rgba?)\([^()]*\))")
NUMBER_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)%?")
QML_HEX_RE = re.compile(r"\"(#[0-9a-fA-F]{8}|#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})\"")
QML_NAMED_RE = re.compile(r"(\b(?:color|[a-zA-Z]*Color)\s*:\s*)\"(black|white|gray|grey)\"")
QML_RGBA_RE = re.compile(r"Qt\.rgba\(\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\)")
HEX_RE = re.compile(r"([\"'])(#[0-9a-fA-F]{8}|#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3})\1")
HEX_NAMED_RE = re.compile(r"(\b[\w-]*colou?r\s*[:=]\s*)([\"'])(black|white|gray|grey)\2", re.I)
# Plasma's colour-scheme style of an icon: replaced at load by KIconLoader with the
# colours of the Plasma colour scheme; its rules are ".ColorScheme-<Class> { color:… }"
PLASMA_STYLE_RE = re.compile(r"(<style\b[^>]*\bid\s*=\s*[\"']current-color-scheme[\"'][^>]*>)(.*?)(</style>)",
                             re.S | re.I)
STYLE_RULE_RE = re.compile(r"([^{}]*)\{([^{}]*)\}")
SCHEME_CLASS_RE = re.compile(r"\.ColorScheme-([A-Za-z]+)")
TEXT_SUFFIXES = {".qml", ".svg", ".svgz"}
SYNTAXES = ("qml", "svg", "hex")


def syntax_of(path):
    """How a text file writes its colours, from its extension."""
    ext = Path(path).suffix.lower()
    return "qml" if ext == ".qml" else "svg" if ext in (".svg", ".svgz") else "hex"


def parse_hex(h, qml):
    """'#rgb' / '#rrggbb' / '#aarrggbb' (QML) or '#rrggbbaa' (SVG, hex) -> (rgb hex, alpha hex)."""
    h = h.lstrip("#").lower()
    if len(h) == 3:
        return "#" + "".join(c * 2 for c in h), None
    if len(h) == 8:
        return ("#" + h[2:], h[:2]) if qml else ("#" + h[:6], h[6:])
    return "#" + h, None


def text_files(folder):
    for f in sorted(folder.rglob("*")):
        if f.suffix.lower() in TEXT_SUFFIXES and f.is_file():
            yield f


def read_text(f):
    return gzip.decompress(f.read_bytes()).decode() if f.suffix.lower() == ".svgz" else f.read_text()


def write_text(f, text):
    if f.suffix.lower() == ".svgz":
        f.write_bytes(gzip.compress(text.encode()))
    else:
        f.write_text(text)


def parse_rgb_function(fn):
    """'rgb(61, 174, 233)', 'rgba(24%, 68%, 91%, 0.5)', 'rgb(61 174 233 / 50%)' -> its
    colour as '#rrggbb', or None when it is not one (a variable, a missing value)."""
    inner = fn[fn.index("(") + 1:-1]
    head = inner.split("/")[0]
    tokens = NUMBER_RE.findall(head)
    rest = NUMBER_RE.sub("", head).replace(",", " ").strip()
    if len(tokens) not in (3, 4) or rest or (len(tokens) == 4 and "," not in head):
        return None
    values = [float(v[:-1]) * 2.55 if v.endswith("%") else float(v) for v in tokens[:3]]
    return rgb2hex([min(255.0, max(0.0, v)) for v in values])


def write_rgb_function(fn, new):
    """fn ('rgb(…)' as parse_rgb_function reads it) with its colour replaced by new
    ('#rrggbb'): the same form, numbers or percentages, the alpha kept."""
    values = iter(hex2rgb(new).tolist())

    def one(m):
        v = next(values)
        return f"{v / 2.55:.4g}%" if m.group().endswith("%") else str(round(v))
    return NUMBER_RE.sub(one, fn, count=3)


def style_classes(text):
    """The classes of Plasma's colour-scheme style of an SVG ({"Text", "Highlight"…})."""
    return {c for m in PLASMA_STYLE_RE.finditer(text) for c in SCHEME_CLASS_RE.findall(m.group(2))}


def recolour_style(body, scheme):
    """The rules of a colour-scheme style, each class's colours replaced by scheme's
    ({class: #new}; a class it does not name keeps them). Alpha is kept."""
    def rule(m):
        new = next((scheme[c] for c in SCHEME_CLASS_RE.findall(m.group(1)) if c in scheme), None)
        if new is None:
            return m.group()

        def hex_(v):
            alpha = None if v.group(2).lower() in NAMED else parse_hex(v.group(2), False)[1]
            return v.group(1) + new + (alpha or "")
        decl = SVG_RE.sub(hex_, m.group(2))
        decl = SVG_RGB_RE.sub(lambda v: v.group(1) + write_rgb_function(v.group(2), new)
                              if parse_rgb_function(v.group(2)) else v.group(), decl)
        return f"{m.group(1)}{{{decl}}}"
    return STYLE_RULE_RE.sub(rule, body)


def _rgba_hex(m):
    return rgb2hex([float(m.group(i)) * 255 for i in (1, 2, 3)])


def collect_text_colours(files, syntax=None):
    """Counter {#rrggbb: occurrences} over text files (syntax: of every file; None:
    syntax_of() each one)."""
    counts = Counter()
    for f in files:
        text, kind = read_text(f), syntax or syntax_of(f)
        if kind == "hex":
            for m in HEX_RE.finditer(text):
                counts[parse_hex(m.group(2), False)[0]] += 1
            for m in HEX_NAMED_RE.finditer(text):
                counts[NAMED[m.group(3).lower()]] += 1
        elif kind == "qml":
            for m in QML_HEX_RE.finditer(text):
                counts[parse_hex(m.group(1), True)[0]] += 1
            for m in QML_NAMED_RE.finditer(text):
                counts[NAMED[m.group(2).lower()]] += 1
            for m in QML_RGBA_RE.finditer(text):
                counts[_rgba_hex(m)] += 1
        else:
            if "current-color-scheme" in text:
                text = PLASMA_STYLE_RE.sub("", text)
            count_svg(text, counts)
    return counts


def count_svg(text, counts):
    """Add the colours of an SVG text to counts (a Counter)."""
    for m in SVG_RE.finditer(text):
        v = m.group(2).lower()
        counts[NAMED.get(v) or parse_hex(v, False)[0]] += 1
    for m in SVG_RGB_RE.finditer(text):
        if (hx := parse_rgb_function(m.group(2))):
            counts[hx] += 1


def scheme_classes(files):
    """The classes of Plasma's colour-scheme style over SVG files (others, and files
    that cannot be read, skipped)."""
    classes = set()
    for f in files:
        if syntax_of(f) != "svg":
            continue
        try:
            text = read_text(f)
        except (UnicodeDecodeError, OSError, EOFError):
            continue
        if "current-color-scheme" in text:
            classes |= style_classes(text)
    return classes


def collect_icon_colours(files):
    """(Counter {#rrggbb: occurrences}, the classes of Plasma's colour-scheme style)
    over SVG files (an icon theme), each file read once. A file that is not UTF-8 is
    left out (and copied as it is): third in the result."""
    counts, classes, unread = Counter(), set(), []
    for f in files:
        try:
            text = read_text(f)
        except (UnicodeDecodeError, OSError, EOFError, gzip.BadGzipFile):
            unread.append(f)
            continue
        if "current-color-scheme" in text:             # most icons have no such style
            classes |= style_classes(text)
            text = PLASMA_STYLE_RE.sub("", text)
        count_svg(text, counts)
    return counts, classes, unread


def recolour_text(text, syntax, lookup, scheme=None):
    """Replace the colours of a text written in syntax (SYNTAXES); lookup: {#src: #new};
    scheme: {class: #new} for Plasma's colour-scheme style of an SVG (None: its
    colours through lookup as the others). Alpha is kept."""
    if syntax not in SYNTAXES:
        raise ValueError(f"unknown colour syntax {syntax!r}")
    if syntax == "svg" and scheme is not None and "current-color-scheme" in text:
        pieces, last = [], 0
        for m in PLASMA_STYLE_RE.finditer(text):
            pieces += [recolour_text(text[last:m.start()], "svg", lookup),
                       m.group(1), recolour_style(m.group(2), scheme), m.group(3)]
            last = m.end()
        return "".join(pieces) + recolour_text(text[last:], "svg", lookup)
    qml = syntax == "qml"

    def sub_hex(h):
        rgbhex, alpha = parse_hex(h, qml)
        new = lookup.get(rgbhex, rgbhex).lstrip("#")
        if alpha is None:
            return "#" + new
        return "#" + (alpha + new if qml else new + alpha)

    if syntax == "hex":
        text = HEX_RE.sub(lambda m: f"{m.group(1)}{sub_hex(m.group(2))}{m.group(1)}", text)
        return HEX_NAMED_RE.sub(
            lambda m: f"{m.group(1)}{m.group(2)}{lookup[NAMED[m.group(3).lower()]]}{m.group(2)}", text)
    if qml:
        text = QML_HEX_RE.sub(lambda m: f'"{sub_hex(m.group(1))}"', text)
        text = QML_NAMED_RE.sub(lambda m: f'{m.group(1)}"{lookup[NAMED[m.group(2).lower()]]}"', text)

        def sub_rgba(m):
            new = hex2rgb(lookup.get(_rgba_hex(m), _rgba_hex(m))) / 255
            return f"Qt.rgba({new[0]:.3f}, {new[1]:.3f}, {new[2]:.3f}, {m.group(4)})"
        return QML_RGBA_RE.sub(sub_rgba, text)

    def sub_svg(m):
        v = m.group(2).lower()
        if v in NAMED:
            return m.group(1) + lookup[NAMED[v]]
        return m.group(1) + sub_hex(v)

    def sub_rgb(m):
        hx = parse_rgb_function(m.group(2))
        new = None if hx is None else lookup.get(hx)    # get: a lookup may work it out then
        if new is None:
            return m.group()
        return m.group(1) + write_rgb_function(m.group(2), new)
    return SVG_RGB_RE.sub(sub_rgb, SVG_RE.sub(sub_svg, text))


def recolour_text_file(f, lookup, syntax=None, scheme=None):
    write_text(f, recolour_text(read_text(f), syntax or syntax_of(f), lookup, scheme))


# ----------------------------------------------------------------- animations
def is_animated(path):
    """GIF, or a WebP with more than one frame."""
    ext = path.suffix.lower()
    if ext == ".gif":
        return True
    if ext not in ANIMATED:
        return False
    with Image.open(path) as im:
        return getattr(im, "n_frames", 1) > 1


def frame_count(path):
    """Frames of an image file, from its header (1 for a still image)."""
    with Image.open(path) as im:
        return getattr(im, "n_frames", 1)


def anim_info(path):
    """-> (frame count, durations in ms, loop)."""
    durations = []
    with Image.open(path) as im:
        for fr in ImageSequence.Iterator(im):
            fr.load()
            d = fr.info.get("duration", im.info.get("duration", 50))
            durations.append(50 if d is None else d)
        loop = im.info.get("loop", 0)
    return len(durations), durations, loop


def lossless_webp(path):
    """True for a WebP whose images are all stored without loss (VP8L), read from
    its chunks without decoding anything; False for a lossy one or another file."""
    kinds = set()
    with open(path, "rb") as f:
        if f.read(12)[8:] != b"WEBP":
            return False

        def chunks(end):
            while f.tell() + 8 <= end:
                tag, size = f.read(4), int.from_bytes(f.read(4), "little")
                start = f.tell()
                yield tag, start, size
                f.seek(start + size + (size & 1))

        f.seek(0, 2)
        end = f.tell()
        f.seek(12)
        for tag, start, size in chunks(end):
            if tag == b"ANMF":                    # a frame: 16 bytes, then its chunks
                f.seek(start + 16)
                kinds |= {t for t, _, _ in chunks(start + size) if t in (b"VP8 ", b"VP8L")}
                f.seek(start)
            elif tag in (b"VP8 ", b"VP8L"):
                kinds.add(tag)
    return kinds == {b"VP8L"}


def anim_frames(path, indices=None):
    """Composited RGBA frames, one at a time (only `indices` when given)."""
    with Image.open(path) as im:
        for k, fr in enumerate(ImageSequence.Iterator(im)):
            if indices is None or k in indices:
                yield fr.convert("RGBA")


def anim_sample(path, n_frames, n=24):
    """n evenly spaced frames of an animation (RGBA images), for colour detection."""
    idx = {int(i) for i in np.linspace(0, n_frames - 1, min(n, n_frames))}
    return list(anim_frames(path, idx))


class _LazyFrames:
    """Stands in for a multi-frame image in Pillow's animated WebP writer, which
    seeks through it frame by frame: each frame is produced only when needed."""
    def __init__(self, frames, n):
        self.n_frames, self._it, self._im, self._k = n, iter(frames), None, -1

    def seek(self, k):
        while self._k < k:
            self._im, self._k = next(self._it), self._k + 1

    def tell(self):
        return self._k

    def __getattr__(self, name):
        return getattr(self._im, name)


def save_animation(frames, n, out, durations, loop, lossless=False):
    """Save an iterable of n frames as GIF or animated WebP (by out's suffix).
    A WebP is lossless when asked (a source stored that way, lossless_webp: exact,
    and on recoloured frames as small and 4 times quicker to write than lossy),
    else lossy at quality 90 (method 2: twice as quick as 4, the default, for
    files ~10 % larger and no visible difference)."""
    if out.suffix.lower() == ".gif":
        save_gif(list(frames), out, durations, loop)
        return
    frames = iter(frames)
    first = next(frames).convert("RGBA")
    rest = _LazyFrames((f.convert("RGB") if f.mode == "P" else f for f in frames), n - 1)
    first.save(out, save_all=True, append_images=[rest] if n > 1 else [], duration=durations,
               loop=loop, **(dict(lossless=True, quality=0, method=0) if lossless
                              else dict(quality=90, method=2)))


def rgba_to_p(im):
    """RGBA frame -> palette image with a real transparent index (GIF keeps alpha)."""
    alpha = np.asarray(im.getchannel("A"))
    p = im.convert("RGB").quantize(255, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    idx = np.asarray(p).copy()
    idx[alpha < 128] = 255
    out = Image.fromarray(idx, "P")
    pal = p.getpalette()[:765]
    out.putpalette(pal + [0] * (768 - len(pal)))
    out.info["transparency"] = 255
    return out


def save_gif(images, out, durations, loop):
    ims = [rgba_to_p(im.convert("RGBA")) for im in images]
    ims[0].save(out, save_all=True, append_images=ims[1:], duration=durations,
                loop=loop, disposal=2, transparency=255, optimize=False)
