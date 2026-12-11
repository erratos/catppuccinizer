"""Output names, the same for every target:

    catppuccin-<flavour>-<source>[-<accent>][-<suffix>]

- source: what was recoloured (image file name, theme, splash screen, "limine",
  "lut"…), reduced to lowercase letters, digits and "-" (what Plymouth accepts
  in a theme name, and safe everywhere else);
- accent: only when the output uses it (None otherwise), so one output per
  flavour when the accent has no effect;
- suffix: --suffix, same characters as the source.
"""
import argparse
import re
import unicodedata
from pathlib import Path

SAFE = re.compile(r"[a-z0-9-]+")


def slug(text, default="x"):
    """'Été 2024.png' -> 'ete-2024-png': lowercase ASCII letters, digits and '-'."""
    ascii_text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", ascii_text.lower()).strip("-") or default


def output_name(flavor, source, accent=None, suffix=""):
    """catppuccin-<flavour>-<source>[-<accent>][-<suffix>] (no extension)."""
    return "-".join(x for x in ("catppuccin", flavor, slug(source), accent, suffix) if x)


def source_names(files):
    """The <source> of each of several files (paths, without the same file twice),
    each one different: its name without the extension, unless another file has
    the same; then with its extension (a.png, a.jpg -> a-png, a-jpg), else with
    as many of its folders as it takes (x/a.png, y/a.png -> x-a, y-a); a number
    when even that cannot tell them apart. -> {path: name}, in files' order."""
    files = list(files)
    depth, ext = dict.fromkeys(files, 0), dict.fromkeys(files, False)
    deepest = max((len(f.parent.parts) for f in files), default=0)

    def name(f):
        folders = f.parent.parts[len(f.parent.parts) - depth[f]:] if depth[f] else ()
        return slug("-".join([*folders, f.stem, *([f.suffix.lstrip(".")] if ext[f] else [])]))

    for _ in range(deepest + 2):
        groups = {}
        for f in files:
            groups.setdefault(name(f), []).append(f)
        clashes = [g for g in groups.values() if len(g) > 1]
        if not clashes:
            return {f: name(f) for f in files}
        for g in clashes:
            if not all(ext[f] for f in g) and len({f.suffix.lower() for f in g}) > 1:
                ext.update(dict.fromkeys(g, True))
            elif len({f.parent for f in g}) > 1:      # folders tell them apart
                depth.update({f: min(depth[f] + 1, len(f.parent.parts)) for f in g})
    # what slug() makes the same (A/a.png, a/a.png): numbered, past the names in use
    base = {f: name(f) for f in files}
    used, names = set(base.values()), {}
    for f in files:
        n, k = base[f], 1
        while n in names.values() or (k > 1 and n in used):
            k += 1
            n = f"{base[f]}-{k}"
        names[f] = n
    return names


def suffix_type(value):
    """argparse type of --suffix (core.options.COMMON)."""
    if value and not SAFE.fullmatch(value):
        raise argparse.ArgumentTypeError("use lowercase letters, digits and '-'")
    return value



# a theme / package name that goes into a system path (/usr/share/plymouth/themes/<name>)
# or a system command: no "/", no "..", no leading "-" or "."
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+-]{0,127}")


def check_name(name, what="name"):
    """name itself if it is safe in a system path or command, else SystemExit."""
    if not isinstance(name, str) or not NAME.fullmatch(name) or ".." in name:
        raise SystemExit(f"Invalid {what}: {name!r} (letters, digits, '.', '_', '+', '-'; "
                         "no '/' or '..')")
    return name


# ------------------------------------------------------------ planned outputs
# Target.outputs(): what a build would write, before writing anything (--names, the GUI)
def planned(path, folder=False):
    """One output a build would write: {"path", "name", "folder", "exists"}; exists:
    already there, so the build would replace it."""
    path = Path(path)
    return {"path": str(path), "name": path.name, "folder": folder, "exists": path.exists()}


def dedupe(items):
    """planned() entries in order, each path once (several accents sharing a file)."""
    seen = set()
    return [it for it in items if not (it["path"] in seen or seen.add(it["path"]))]


def format_planned(items):
    """The text of --names: one path per line, '(replaced)' after those that exist."""
    if not items:
        return "Nothing would be written."
    lines = [f"  {it['path']}{'/' if it['folder'] else ''}{'  (exists: replaced)' if it['exists'] else ''}"
             for it in items]
    n = sum(it["exists"] for it in items)
    return "\n".join(lines + ([f"{n} of {len(items)} already exist and would be replaced."] if n else []))
