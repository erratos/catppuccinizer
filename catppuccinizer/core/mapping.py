"""Colour mappings: --map overrides and automatic mapping of plain colour lists
(QML/SVG/CSS colours) onto the Catppuccin palette."""
import colorsys
import re
from collections import Counter

import numpy as np

from .detect import UI_GROUP
from .formats import collect_text_colours
from .palette import (AUTO_HUE_TARGETS, GRAY_CHROMA, TARGETS, colour_name, hex2rgb, hue_dist, hue_of,
                      is_gray, oklab_to_srgb, rgb, rgb2hex, saturated, srgb_to_oklab)

# neutral roles from background to foreground
RAMP = ["base", "surface0", "surface1", "surface2", "overlay0", "overlay1", "overlay2",
        "subtext0", "subtext1", "text"]


def apply_maps(cfg, maps, strict=True):
    """Apply NAME=TARGET overrides; unknown names fail when strict, else are skipped."""
    groups = cfg["groups"]
    for m in maps:
        if "=" not in m:
            raise SystemExit(f"--map expects NAME=TARGET, got '{m}'")
        k, t = (s.strip() for s in m.split("=", 1))
        if t not in TARGETS:
            raise SystemExit(f"--map {m}: unknown target '{t}' (choose from: {', '.join(TARGETS)})")
        gname, _, k2 = k.rpartition(".") if "." in k and k.split(".")[0] in groups else ("", "", k)
        scope = {gname: groups[gname]} if gname else groups
        hit = False
        for grp in scope.values():
            if k2 in grp["colors"]:
                grp["colors"][k2]["target"], hit = t, True
            elif re.fullmatch(r"#?[0-9a-fA-F]{6}", k2):
                hx = "#" + k2.lstrip("#").lower()
                for c in grp["colors"].values():
                    if c["source"] == hx:
                        c["target"], hit = t, True
        if not hit and re.fullmatch(r"#?[0-9a-fA-F]{6}", k2):
            hx = "#" + k2.lstrip("#").lower()      # new source colour in the first group
            next(iter(scope.values()))["colors"][hx] = {"source": hx, "target": t}
            hit = True
        if not hit and not strict:
            continue
        if not hit:
            # the names as --colours lists them: with their group only when there are several
            have = sorted({f"{g}.{n}" if len(groups) > 1 else n
                           for g, grp in groups.items() for n in grp["colors"]})
            raise SystemExit(f"--map {m}: no colour named '{k}' "
                             f"(have: {', '.join(have)}; or use a #rrggbb source)")


def map_colour_counts(counts, gray_chroma=GRAY_CHROMA):
    """{hex: count} -> {name: {source, target, count}}.

    Grays go to the neutral ramp by lightness (very dark -> base, near white ->
    text), the most used saturated colour becomes the accent, the other
    saturated colours the closest Catppuccin hue. gray_chroma: a colour of a lower
    Oklab chroma is a gray too, however saturated in HSV (core.palette.is_gray)."""
    colors, saturated = {}, []
    for hx, n in Counter(counts).most_common():
        c = hex2rgb(hx)
        h, s, v = colorsys.rgb_to_hsv(*(c / 255))
        name, i = colour_name(h * 360, s, v), 2
        base_name = name
        while name in colors:
            name, i = f"{base_name}-{i}", i + 1
        entry = {"source": hx, "count": n, "target": colour_target(hx, gray_chroma)}
        if entry["target"] not in RAMP:
            saturated.append(name)
        colors[name] = entry
    if saturated:
        colors[saturated[0]]["target"] = "accent"
    return colors


def colour_target(hx, gray_chroma=GRAY_CHROMA):
    """The target of a '#rrggbb' colour taken alone (map_colour_counts' rule, but the
    accent): a gray to the neutral ramp by its lightness (very dark, <= 0.2 Oklab
    lightness -> base, near white, >= 0.95 -> text), another colour to the closest
    Catppuccin hue. gray_chroma: see map_colour_counts."""
    c = hex2rgb(hx)
    if is_gray(c, gray_chroma):
        L = float(np.clip((srgb_to_oklab(c)[0] - 0.2) / 0.75, 0, 1))
        return RAMP[int(round(L * (len(RAMP) - 1)))]
    return nearest_hue(hx)


class RuleLookup(dict):
    """{#src: #new} of written colours (core.formats.recolour_text) by colour_target,
    each worked out when first asked for: the colours of an icon theme, without a table
    of them all. targets: {#src: target, or (target, shade)} that win (the folder's
    colours to the accent, with their shade: text_lookup; -m)."""

    def __init__(self, flavor, accent, gray_chroma=GRAY_CHROMA, targets=None):
        super().__init__()
        self.flavor, self.accent, self.gray_chroma = flavor, accent, gray_chroma
        self.targets = targets or {}

    def __missing__(self, hx):
        t = self.targets.get(hx) or colour_target(hx, self.gray_chroma)
        t, shade = t if isinstance(t, tuple) else (t, 0)
        rgb_ = resolve_target(self.flavor, self.accent, t)
        if t == "accent" and shade:
            rgb_ = shaded(rgb_, shade)
        self[hx] = rgb2hex(rgb_)
        return self[hx]

    def get(self, hx, default=None):
        return self[hx]


# --accent-rule (core.options): which source colour goes to the accent
SAME_COLOUR = 0.05      # Oklab distance under which two source colours are the same one


def nearest_hue(hx):
    """The Catppuccin hue closest to a '#rrggbb' colour's."""
    ref = {t: hue_of(rgb("mocha", t)) for t in AUTO_HUE_TARGETS}
    hue = hue_of(hex2rgb(hx))
    return min(ref, key=lambda t: hue_dist(hue, ref[t]))


def lightness(hx):
    """Oklab lightness (0..1) of a '#rrggbb' colour."""
    return float(srgb_to_oklab(hex2rgb(hx))[0])


def shaded(c, shade):
    """An RGB colour made lighter (shade > 0) or darker by an Oklab lightness offset."""
    lab = srgb_to_oklab(np.asarray(c, np.float32))
    lab[0] = np.clip(lab[0] + shade, 0, 1)
    return oklab_to_srgb(lab)


def same_colour(a, b):
    """Whether two '#rrggbb' colours are the same one (SAME_COLOUR)."""
    return float(np.linalg.norm(srgb_to_oklab(hex2rgb(a)) - srgb_to_oklab(hex2rgb(b)))) < SAME_COLOUR


def choose_accent(colors, rule, kind, like=(), gray_chroma=GRAY_CHROMA):
    """Which colour of colors goes to the accent, by --accent-rule. colors is mapped
    already by its kind's own rule: "text" (map_colour_counts) sends its most used
    saturated colour, "image" (core.detect.auto_targets: the colours of an image
    found by keys) a colour alone; "icons" is the table of an icon theme (mapped as
    a text). rule:
    - theme: that rule, and in an image a colour the same as one of like (the text
      colours of the theme that go to the accent) goes to it too; in an icon theme,
      the colours of like (those of its folder icon), exactly, instead of the most
      used one (an icon theme has thousands of colours: other folder variants and
      app colours lie close to them), each one a shade of it: lighter or darker
      than the accent as it is than the most used of them (its "shade", an Oklab
      lightness offset), so the parts of a folder and its emblem stay apart;
    - dominant: the most present saturated colour, in an image of several too;
    - single: only a colour alone in an image, or the only saturated colour of a
      text (with several, each goes to its closest hue).
    like may also be a table {#source: target} (the colours of an icon theme, after
    -m): an image colour the same as one of it takes its target, whatever the rule;
    or a function #source -> target, that every colour takes (an icon theme without
    a table).
    Before -m, which comes after and wins."""
    rule = rule or "theme"
    table, like = (like, ()) if isinstance(like, dict) or callable(like) else (None, like)
    if kind == "icons":
        if rule == "theme":
            for c in colors.values():
                if c["target"] == "accent":
                    c["target"] = nearest_hue(c["source"])
            folder = [c for c in colors.values() if c["source"] in like]
            if folder:
                main = lightness(max(folder, key=lambda c: c.get("count", 0))["source"])
                for c in folder:
                    c["target"], c["shade"] = "accent", round(lightness(c["source"]) - main, 3)
            return
        kind = "text"
    if rule == "theme":
        if kind == "image" and like:
            for c in colors.values():
                if any(same_colour(c["source"], x) for x in like):
                    c["target"] = "accent"
    else:
        sat = sorted((c for c in colors.values() if saturated(c["source"], gray_chroma)),
                     key=lambda c: -c.get("share", c.get("count", 0)))
        if rule == "dominant" and kind == "image" and len(colors) > 1 and sat:
            sat[0]["target"] = "accent"
        elif rule == "single" and kind == "text" and len(sat) > 1:
            for c in sat:
                if c["target"] == "accent":
                    c["target"] = nearest_hue(c["source"])
    if callable(table):
        for c in colors.values():
            c["target"] = table(c["source"])
    elif table:
        take_table(colors, table)


def take_table(colors, table):
    """Each colour the same as one of table ({#source: target}) takes its target."""
    sources = list(table)
    lab = srgb_to_oklab(np.array([hex2rgb(s) for s in sources]))
    for c in colors.values():
        d = np.linalg.norm(lab - srgb_to_oklab(hex2rgb(c["source"])), axis=1)
        if d.min() < SAME_COLOUR:
            c["target"] = table[sources[int(d.argmin())]]


# Plasma's colour-scheme style of an SVG (core.formats, syntax "svg"): the role of
# each class, as the Catppuccin colour schemes of Plasma give it
CLASS_ROLES = {"Text": "text", "ViewText": "text", "ButtonText": "text",
               "Background": "base", "ViewBackground": "base", "ButtonBackground": "surface0",
               "Highlight": "accent", "Accent": "accent", "ViewFocus": "accent", "ViewHover": "accent",
               "ButtonFocus": "accent", "ButtonHover": "accent",
               "PositiveText": "green", "NeutralText": "yellow", "NegativeText": "red"}


def scheme_lookup(flavor, accent):
    """{class: #new} of Plasma's colour-scheme style for a flavour and an accent (None:
    the accent is not used, its classes keep their colour)."""
    return {c: rgb2hex(resolve_target(flavor, accent, role)) for c, role in CLASS_ROLES.items()
            if accent or role != "accent"}


def style_accent(classes):
    """Whether some of these classes of Plasma's colour-scheme style go to the accent."""
    return any(CLASS_ROLES.get(c) == "accent" for c in classes)


def accent_choice(report):
    """Whether --accent-rule changes anything for these sources (a `--colours`
    report): an image with several colours, one of them saturated, or a text with
    several saturated colours. Images in a LUT method have none to choose from."""
    for e in report:
        cs = e.get("colours") or []
        sat = sum(saturated(c["source"]) for c in cs)
        if e["method"] == "keys" and len(cs) > 1 and sat and e.get("group") != UI_GROUP:
            return True
        if e["method"] in ("text", "vector") and sat > 1:
            return True
    return False


def uses_accent(colors):
    return any(c["target"] == "accent" for c in colors.values())


NO_ACCENT = "as no colour is mapped to accent (map one with -m NAME=accent)"


def note_accent_ignored(a, reason=NO_ACCENT, indent="  "):
    """Tell the user that the accent they passed with -a has no effect, and why
    (silent when -a was not given: the default accent is nobody's request)."""
    if getattr(a, "accent_given", False):
        print(f"{indent}note: accent ignored {reason}")


def resolve_target(flavor, accent, target):
    """Catppuccin RGB of a target name ("accent" -> the chosen accent)."""
    return rgb(flavor, accent if target == "accent" else target)


def text_colours(files, maps, strict=True, group="text", syntax=None, rule="theme",
                 gray_chroma=GRAY_CHROMA):
    """The colours written in text files (QML, SVG, theme files: core.formats), mapped
    to Catppuccin roles (map_colour_counts, then choose_accent by rule), after -m.
    group: its name for -m GROUP.NAME; syntax: how they are written (None: from
    each file's extension); gray_chroma: core.palette.is_gray."""
    colors = map_colour_counts(collect_text_colours(files, syntax), gray_chroma)
    choose_accent(colors, rule, "text", gray_chroma=gray_chroma)
    cfg = {"groups": {group: {"colors": colors}}}
    apply_maps(cfg, maps, strict=strict)
    return cfg["groups"][group]["colors"]


def text_lookup(colors, flavor, accent):
    """{#source: #new} of text colours for a flavour and an accent
    (core.formats.recolour_text); a colour going to the accent with a shade
    (choose_accent: the parts of an icon theme's folder) lighter or darker."""
    def new(c):
        rgb_ = resolve_target(flavor, accent, c["target"])
        if c["target"] == "accent" and c.get("shade"):
            rgb_ = shaded(rgb_, c["shade"])
        return rgb2hex(rgb_)
    return {c["source"]: new(c) for c in colors.values()}


# ------------------------------------------------- --colours (list, write nothing)
def colour_report(source, method, colors=None, group=None, background=None, note=None,
                  prefix=False, part=None, accent=None):
    """One entry of `--colours`: the colours of a source (or of one of its image
    groups) that -m can remap, under the names -m accepts. colors=None: nothing
    to remap (note says why). prefix: names are "group.name" (several groups).
    part: the part of the result it belongs to (core.parts: -a PART=ACCENT);
    accent: whether it uses the accent (default: a colour goes to accent)."""
    total = sum(c.get("count", 0) for c in (colors or {}).values())
    entries = []
    for n, c in (colors or {}).items():
        share = c.get("share")
        if share is None and total:
            share = round(c.get("count", 0) / total, 3)
        entries.append({"name": f"{group}.{n}" if prefix and group else n,
                        "source": c["source"], "target": c["target"], "share": share})
    if accent is None:
        accent = uses_accent(colors or {})
    return {"source": str(source), "group": group, "method": method,
            "remap": colors is not None, "background": background, "note": note,
            "part": part, "accent": bool(accent), "colours": entries}


def background_of(grp):
    """'transparent' or the '#rrggbb' background of a detected group."""
    return "transparent" if grp.get("transparent") else grp.get("background")


def format_colour_report(items):
    """Text of `--colours`."""
    lines = []
    for it in items:
        head = it["source"] + (f" / {it['group']}" if it["group"] else "") + f": {it['method']}"
        if it["background"]:
            head += f", background {it['background']}"
        if not it["remap"]:
            head += f" (no remap: {it['note']})" if it["note"] else " (no remap)"
        elif it["note"]:
            head += f" ({it['note']})"
        tags = [*([f"part {it['part']}"] if it.get("part") and it["part"] != it["group"] else []),
                *(["uses the accent"] if it.get("accent") else [])]
        if tags:
            head += f"  [{', '.join(tags)}]"
        lines.append(head)
        width = max((len(c["name"]) for c in it["colours"]), default=0)
        for c in it["colours"]:
            share = f"  ({c['share'] * 100:.0f}%)" if c["share"] is not None else ""
            lines.append(f"    {c['name']:{width}s}  {c['source']} -> {c['target']}{share}")
    return "\n".join(lines)


def print_colours(colors, indent="    ", show_share=True):
    for n, c in colors.items():
        extra = ""
        if show_share and "share" in c:
            extra = f"  ({c['share'] * 100:.0f}%)"
        elif "count" in c:
            extra = f"  (x{c['count']})"
        print(f"{indent}{n:10s} {c['source']} -> {c['target']}{extra}")
