"""Where things live: cache, restore state, and sudo-aware file ownership."""
import os
import re
import shutil
import stat
import time
from pathlib import Path


def user_home():
    """The user's home, also under sudo (the invoking user's, not root's): the
    downloads stay the same whether a command runs with sudo or not."""
    if os.geteuid() == 0 and os.environ.get("SUDO_USER"):
        return Path(os.path.expanduser(f"~{os.environ['SUDO_USER']}"))
    return Path.home()


def cache_dir():
    """What can be made again (the GUI's uploads): $CATPPUCCINIZER_CACHE or ~/.cache/catppuccinizer."""
    base = os.environ.get("CATPPUCCINIZER_CACHE")
    if not base:
        base = Path(os.environ.get("XDG_CACHE_HOME", user_home() / ".cache")) / "catppuccinizer"
    return Path(base)


def prune(folder, age, now=None):
    """Remove what is in folder (a cache) and was not changed for age seconds: files
    and folders, a link itself, never what it points to."""
    now = time.time() if now is None else now
    try:
        entries = list(Path(folder).iterdir())
    except OSError:
        return
    for e in entries:
        try:
            if now - e.lstat().st_mtime < age:
                continue
            if e.is_dir() and not e.is_symlink():
                shutil.rmtree(e)
            else:
                e.unlink()
        except OSError:
            pass                      # in use, or not ours: left for next time


def config_dir():
    """The user's configuration (their TOML targets): $XDG_CONFIG_HOME/catppuccinizer, or
    ~/.config/catppuccinizer, the invoking user's under sudo."""
    base = os.environ.get("XDG_CONFIG_HOME")
    return Path(base if base else user_home() / ".config") / "catppuccinizer"


def user_dir(name, fallbacks=()):
    """A folder of the user's, as xdg-user-dirs names it (name: PICTURES, DOWNLOAD…), read
    from user-dirs.dirs (XDG_PICTURES_DIR="$HOME/Images"); else the first of fallbacks
    (relative to the home) that exists; else None. Only an existing folder."""
    home = user_home()
    conf = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / "user-dirs.dirs"
    try:
        for line in conf.read_text(errors="replace").splitlines():
            m = re.fullmatch(rf'\s*XDG_{name}_DIR="(\$HOME/[^"]*|/[^"]*)"\s*', line)
            if m:
                p = Path(m.group(1).replace("$HOME", str(home), 1))
                # "$HOME/" means "not set" (xdg-user-dirs disables a folder so)
                if p.is_dir() and p != home:
                    return p
    except OSError:
        pass
    return next((home / f for f in fallbacks if (home / f).is_dir()), None)


def state_file(target, system=False):
    """What restore needs to undo a target's install / apply: $CATPPUCCINIZER_STATE/<target>.json,
    else /var/lib/catppuccinizer/<target>.json for system-wide changes (made as root),
    or $XDG_STATE_HOME/catppuccinizer/<target>.json (~/.local/state) for the user's."""
    base = os.environ.get("CATPPUCCINIZER_STATE")
    if not base:
        base = (Path("/var/lib/catppuccinizer") if system else
                Path(os.environ.get("XDG_STATE_HOME", user_home() / ".local/state")) / "catppuccinizer")
    return Path(base) / f"{target}.json"


def give_back(*paths):
    """Under sudo, hand files we created back to the invoking user: only what root
    owns, never through a link (a link in the user's folders could point to a system
    file), never a file with other hard links."""
    if os.geteuid() != 0 or "SUDO_UID" not in os.environ:
        return
    uid, gid = int(os.environ["SUDO_UID"]), int(os.environ.get("SUDO_GID", os.environ["SUDO_UID"]))
    for root in paths:
        root = Path(root)
        if not root.is_dir() or root.is_symlink():
            continue
        for dirpath, dirnames, filenames in os.walk(root):     # does not enter linked folders
            for p in [Path(dirpath), *(Path(dirpath) / n for n in filenames)]:
                st = os.lstat(p)
                if (st.st_uid == 0 and not stat.S_ISLNK(st.st_mode)
                        and (stat.S_ISDIR(st.st_mode) or st.st_nlink == 1)):
                    os.chown(p, uid, gid, follow_symlinks=False)
