"""One raster picture (a still image, or an animated GIF / WebP) recoloured with the
methods of core.recolor, for every flavour and accent asked for: what the image
target does with each picture, and the wallpaper targets with theirs.

- outputs(): what build() would write (core.naming.planned entries);
- build(): writes it, and returns [(flavour, accent or None, file)];
- the result is named output_name(flavour, <source>, accent, --suffix): <source>
  is the picture's name, also its part for -a NAME=ACCENT (core.parts);
- --preview: before | after as PNG into <out>/previews/ (an animation: its middle
  frame); --preview-animation: an animation's every frame, before | after, as an
  animated WebP (a still picture is left out);
- an animation is analysed as a whole and keeps its format, durations and loop.
"""
from . import recolor
from .formats import anim_frames, anim_info, is_animated, lossless_webp, save_animation
from .mapping import note_accent_ignored
from .naming import output_name, planned
from .options import previewing
from .palette import FLAVOR_TITLES
from .parts import accent_sets


def sets_of(a, src, uses):
    """core.parts.accent_sets of one picture, by its name (its accent, when it uses one)."""
    return accent_sets(a, [src] if uses else [])


def outputs(path, src, a):
    """The files build() would write for the picture path named src."""
    animated = is_animated(path)
    if a.preview_animation and not animated:
        return []
    method, grp = recolor.plan(path, a, verbose=False)
    uses = recolor.accent_ignored_reason(method, grp) is None
    ext = (".webp" if a.preview_animation else ".png" if a.preview
           else path.suffix.lower() if animated else recolor.output_suffix(method, path))
    folder = a.out / "previews" if previewing(a) else a.out
    return [planned(folder / f"{output_name(flv, src, name, a.suffix)}{ext}")
            for flv in a.flavor for _, name in sets_of(a, src, uses)]


def build(path, src, a):
    """Recolour the picture path named src into a.out (its previews with --preview /
    --preview-animation); -> [(flavour, accent or None, written file)]."""
    animated = is_animated(path)
    if a.preview_animation and not animated:
        print(f"{path.name}: a still image, left out of --preview-animation")
        return []
    method, grp = recolor.plan(path, a)
    ignored = recolor.accent_ignored_reason(method, grp)
    if ignored:
        note_accent_ignored(a, ignored)
    frames = anim_info(path) if animated else None
    written = []
    for flv in a.flavor:
        for _, acc in sets_of(a, src, not ignored):
            name = output_name(flv, src, acc, a.suffix)
            if previewing(a):
                (a.out / "previews").mkdir(parents=True, exist_ok=True)
            if a.preview_animation:
                dst = a.out / "previews" / f"{name}.webp"
                preview_moving(path, frames, method, grp, flv, acc, a, dst)
            elif a.preview:
                # an animation: its middle frame
                still = next(anim_frames(path, {frames[0] // 2})) if animated else path
                im = recolor.render(still, method, grp, flv, acc, a)
                dst = a.out / "previews" / f"{name}.png"
                recolor.side_by_side(still, im, dst, grp if method == "keys" else None)
            elif animated:
                dst = a.out / f"{name}{path.suffix.lower()}"
                write_animation(path, frames, method, grp, flv, acc, a, dst)
            else:
                im = recolor.render(path, method, grp, flv, acc, a)
                dst = recolor.save_image(im, a.out / name, method, path)
            print(f"  -> {dst}  (Catppuccin {FLAVOR_TITLES[flv]}{' ' + acc if acc else ''})")
            written.append((flv, acc, dst))
    return written


def write_animation(path, frames, method, grp, flavor, accent, a, dst):
    """Every frame recoloured, saved in the source's format with its durations and
    loop (frames: core.formats.anim_info)."""
    n, durations, loop = frames
    if n > 100:
        print(f"  recolouring {n} frames of {path.name}…", flush=True)
    save_animation(recolor.render_frames(path, method, grp, flavor, accent, a,
                                         quantize=dst.suffix == ".gif"),
                   n, dst, durations, loop, lossless=lossless_webp(path))


def preview_moving(path, frames, method, grp, flavor, accent, a, dst):
    """--preview-animation: before | after of every frame, as an animated WebP."""
    n, durations, _ = frames
    if n > 100:
        print(f"  recolouring {n} frames of {path.name}…", flush=True)
    after = recolor.render_frames(path, method, grp, flavor, accent, a)
    pairs = ((recolor.on_black(b), recolor.on_black(r)) for b, r in zip(anim_frames(path), after))
    recolor.preview_animation(pairs, n, dst, durations)
