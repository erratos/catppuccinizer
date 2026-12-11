# Graphical interface

[← Back to the README](../README.md) · [Getting started](getting-started.md)

Everything the command line does, in a page of your browser: pick a target,
its source and options, see the equivalent command, run it, and look at the
results.

```bash
catppuccinize gui            # opens the page in your browser
catppuccinize-gui            # same thing, for a desktop launcher
```

The page is served by catppuccinizer itself on `127.0.0.1` (nothing leaves your
computer, no extra dependency). Stop it with Ctrl+C; it also stops by itself
ten minutes after the page is closed. The page keeps your choices (target,
colours, options, output folder) in the browser, which files them by address:
the GUI therefore uses the same port each time, 7377. When that port is taken
(a second GUI open), it takes a free one and says so; the page then starts
without your choices. `--port N` picks the port (`0`: any free one),
`--no-browser` only prints the address.

## Using it

The header holds the target tabs (`image`, `plymouth`, `limine`, `ksplash`,
`icons`, `lut`, `grub`, and your [TOML targets](architecture.md#declarative-targets-toml))
and the **Show all settings** switch. Under the tabs, one sentence says what
the target does, from what it can do (previews, steps, settings): *Recolour a
Plymouth theme: preview the result here, build it into a folder, then install
it (asks for your password)*.

The left column holds what is made, in numbered cards; the right column runs
it: the live preview, the *Run* card (the buttons) and the *Output* card (the
log and the results). Targets that change the system split the left column in
two tabs, **Theme** and **System** ([below](#the-system-tab)).

The page guides you: each numbered card says on its right whether it is ready
(✓, *✓ default* for a source left to its default) or what it lacks (*choose
images*), and the top of the *Run* card says what can be done next: *Next:
choose images*, *Next: Preview image or Build*, then *Built. Ready to install:
System tab* once Build has run (until the form changes).

### The cards

1. **Source**, from three places, a button each (or type a path):
   - *System locations…*: what this computer has, in sections, with what the
     system uses now marked *in use*; a section that cannot be read (an ESP
     only root can read) says why, the others are still there;
   - *Browse files…* / *Browse folders…*: any file or folder (your Pictures and
     Downloads folders are in its places), or an archive (`.zip`, `.tar.*`,
     marked *archive*) as it was downloaded: it is unpacked once into
     `~/.cache/catppuccinizer/archives/`. An archive of one theme (or one
     image) fills the field as it is; one holding several opens the browser
     where it is unpacked, to choose there. Images can also be dropped on the
     page;
   - *Other sources…*: more on the web. Some sources are browsed right in the
     panel (*online sources*: Wallhaven, Gnome-look, the KDE Store,
     adi1090x's release), one tab each: search, pages of thumbnails, and a
     click downloads the file into `~/.cache/catppuccinizer/downloads/`,
     unpacks an archive and fills the field (one or more for a source that
     takes several). An item with several files (variants) first lists them;
     an archive holding several themes lists them too. The others are web pages, opened in your browser:
     download there, then choose what you downloaded (an archive as it is)
     with *Browse…*.

   What each target offers:
   - images: the wallpapers installed in `/usr/share/wallpapers`,
     `/usr/share/backgrounds` and `~/.local/share/wallpapers` (a KDE wallpaper
     package: its largest image); other sources: Wallhaven (in the panel,
     safe for work images only), the KDE Store wallpapers (in the panel, its
     images, and its wallpaper packages: their largest image), Unsplash;
   - Plymouth: left empty, the theme in use is recoloured. The installed themes;
     other sources: [adi1090x/plymouth-themes](plymouth.md#getting-themes) (80
     animations, in the panel without thumbnails: its previews are animated
     GIFs of a few MB, shown on its page) and the Gnome-look Plymouth themes (in
     the panel);
   - KDE splash: the splash screens installed for you and for the system;
     other sources: the KDE Store splash screens (in the panel);
   - Limine: the wallpaper is optional: left empty, only the menu colours
     change and the current wallpaper is kept (the card says so). The
     wallpaper set in `limine.conf` (*in use*: choose it to recolour it) and the
     installed wallpapers; when only root can read the ESP, *Current Limine
     wallpaper* (`--wallpaper current`) is read when the command runs, with
     sudo. Other sources: as for images;
   - GRUB: the installed themes; other sources: the Gnome-look GRUB themes (in
     the panel) and Gorgeous GRUB.
2. **Colours**: click a flavour and an accent (by default Mocha and mauve,
   marked with a dashed border: one result). *All four* and *All 14* pick
   them all; *several* (or Ctrl/Shift+click) lets a click add or remove one.
   Each flavour and accent gives its own result: the line under the accents
   says how many Build will write (*14 accents × 2 flavours = 28 results*) and
   which one the previews show (mauve when it is among them). *Default* brings
   the default back. The page itself takes the colours you choose. Both are
   kept when you switch targets. When the chosen method cannot use the accent
   (`lut`, `lutgen`), the accents are dimmed and the hint says why (`lut-accent`
   gives it to each image's main colour); with
   `auto` it depends on each image, so the output notes it after the run
   (*the accent was ignored* next to *Done*).
3. **Method**: one button per method, with a few words on it (*flat art*,
   *photos*, *photos + accent*…); under them, what the chosen one is for and
   its own settings only (`--separation` for `keys`; `--keep-lum`,
   `--smooth`, `--chroma`, `--dark-fade` for `lut` and `lut-accent`; the
   `--lutgen-*` ones for `lutgen`, each algorithm's own knobs once it is
   chosen). With `auto`, its `keys` and `lut` settings are in two blocks:
   once the source is analysed, the one auto chose is open and marked
   (*auto chose lut for this image*), the other folded with what auto chose.
   The rarely changed ones (`--auto-fit`, the algorithms' knobs) are under
   *Advanced*, open by itself when one is set. A setting of another method
   is left out of the page (unless *Show all settings*) and of the command.
   Plymouth has no method to choose: only `--separation`. For Limine, the
   card is greyed until a wallpaper is chosen, with **Choose wallpaper…**.
4. **Options**: the other options of the target, with their help.

**?** next to an option opens a longer explanation and, for the colour
options, a comparison picture (click it to enlarge); the flavours, the
accents, the method, the remapping and the system steps have one too. An
option that has no effect with the current choices is greyed, and the reason
is written under it: `--hald-level` / `--cube-size` need their format; for
Limine, `--style` needs a wallpaper.

### Run

- **Live preview**: as soon as an image is chosen (`image`, Limine's
  wallpaper), the top of the right column shows it recoloured, updated as you
  change the flavour, the accent, the method, the sliders or `-m`. Drag across
  it to compare: the original on the left of the line, the result on its
  right. A folder or several images: the list under it picks the one shown.
  The line under it says the method used (with `auto`, what it chose), the
  first flavour and accent (as *Preview image*), whether the accent is
  ignored, and how long the update took ([how it works](#live-preview)). It
  shows the picture being recoloured, not a whole theme: for Limine, the
  wallpaper without the menu (*Preview image* draws the menu); for themes and
  splash screens, the previews below.
- **Preview image** renders one before/after image (`--preview`), **Preview
  animation** the main animation of a Plymouth theme or splash screen, or the
  animated GIF / WebP among the images (`--preview-animation`, played in the
  page), both for the first flavour and
  accent ([previews](colours.md#previews)); **Build** writes the result into
  the output folder, without sudo and without installing anything.
- **Output folder**: the line under the buttons says where Build writes. Its
  **Change…** link unfolds the folder and `--suffix`, the word added to the
  output names (open by itself when one of them is set). Left empty, the
  folder is `catppuccinizer/images` (`luts`, `themes`) in your Pictures folder
  (`XDG_PICTURES_DIR` of `user-dirs.dirs`: `~/Pictures`, `~/Images`…; the
  home without one), and the command says so with `-o`: the command line
  alone writes into the current folder (`./images`), which for a GUI started
  from a launcher would be the home.
- **Greyed buttons**: Preview, Build and the system steps are greyed when
  their command would fail, and the command line's own message is written
  under them (Build's under the command), one line per reason: *Install,
  Apply, Test: … need a single flavour and a single accent*. A known reason
  comes with the button that fixes it: **Use red only** (the first of the
  accents chosen), **System locations…** when the source is missing,
  **Clear** the other one when two options exclude each other.
- **Equivalent command**, folded under the buttons, shows the exact
  `catppuccinize …` line the page runs. Pointing at a button, with the mouse
  or the keyboard, shows its own command and where it writes, without moving
  anything on the page; each button's tooltip ends with its command too. Copy
  it to script the same thing later. Under it, the error the command line
  would give when something is missing, and the files and folders **Build**
  would write, listed as you change the options (`catppuccinize … --names`);
  those already there are marked *replaced*.

### Show all settings

The switch in the header unfolds everything: every option of the target is on
screen, the ones that do not count now greyed with the reason (the other
methods' settings, *Only with --method lutgen*; the remapping when nothing can
be remapped), both tabs' cards one after the other, the *Advanced* groups, the
source colours and the equivalent command. The page remembers it, like your
choices.

### Live preview

The live image is rendered by the GUI server itself, without starting
`catppuccinize`, on a copy of the image reduced to 512 pixels: what you see is
the build's recolouring, at a smaller size. The analysis of an image (its
source colours, which method `auto` picks) is done once on the full image, as
the build does it, and kept while the GUI runs; moving a slider then only
renders the small copy again, in 2 to 60 ms (measured on 4K pictures); so
does *Auto: keys tolerance*, which only decides again from what was found. An
option that changes the analysis (*Colour separation*, the method) analyses
the full image again the first time a value is used: about 0.3 s for a 5
megapixel picture, 0.2 to 0.5 s for a 4K one. While the server works, the
image is dimmed; from 150 ms a spinner shows over it, saying *Analysing the
image…* from 300 ms, and it stays until the last change is shown. The page
waits 120 ms after the last change before asking, and sends one request at
a time.

### Parts and remapping a colour

As soon as a source is chosen (at once for a target whose source may stay
empty: the KDE splash by default, the Plymouth theme in use, Limine's menu),
the *Colours* card sums up the analysis in one line under the accent: the parts, how many source colours were found (and
added by `-m`), how many go to the accent (*2 parts: vector, images · 13
colours found, 2 to the accent*). When nothing uses the accent (keys with no
colour mapped to it, `lut`), the line says so with what would change that:
**Map a colour to the accent…** (a `-m` row aimed at the accent, its name to
type) or **Use lut-accent**. **Edit** unfolds the details below, the parts and
the `-m` editor; they are open by themselves once a `-m` or an accent per part
is given.

The details list the **parts** of the result and their **source colours**,
before any run. Each
[part](colours.md#parts-an-accent-each) (Limine's menu and wallpaper, each
Plymouth image group and its progress bar…) says what changes it (flavour,
accent, method, `-m`) and has its own accent choice: *as above* follows the
*Accent* picker, another one becomes `-a PART=ACCENT`. A part with nothing
mapped to the accent says so. Under it: each image (or image group), the method
it will get, then each colour -m can change, with its name, what it goes to and
its share. It is `catppuccinize … --colours` ([Colours and mapping](colours.md#manual-mapping)),
run again when the source or an option that changes the analysis (`--method`…)
changes; *Analyse again* reruns it (e.g. after editing the files).

Click a colour: a row is added to *Colour remapping (-m)*, where you choose its
new target; the list then shows the new target. *Colour separation*
(`--separation`) changes the list as it moves: raise it when a part of the
image is missing from it ([Separating colours](colours.md#separating-colours)).

A colour the analysis missed can be picked in a preview: open one (click it
under *Results*) and click a colour of the **original** image, on the left. It
is added as a `#rrggbb` row, a source colour of its own once you choose its
target, and the list shows it in each image, marked **added** (the analysis
itself runs without `-m`). A name applies to every image or part that has a
colour of that name (only Plymouth's groups take a prefix, `ui.white`): with
several images the editor says so. The preview's third panel, for pictures recoloured with `keys`, shows
the colour each pixel is attached to. A name the analysis did not
find is underlined in red (a `#rrggbb` source colour is always accepted). When
nothing can be remapped (`--method lut`, a LUT has no source colours), the
editor is hidden (greyed with *Show all settings*) and the list says why.

### The System tab

Targets that can change the system (Plymouth, Limine, KDE splash, GRUB) have
two tabs above their cards: **Theme** (source, colours, method, options: what
is made) and **System** (what changes the computer). The System tab is marked
**sudo** when its steps ask for your password (Plymouth, Limine, GRUB) or
**session** when they only change your own settings (KDE splash), with a green
dot when Install or Apply can run with the current choices. In it:

- **System steps**: what they change (`Target.touches`: *the boot partition
  (<ESP>/catppuccin/) and limine.conf*), then one button per step:
  **Install**, **Apply** (installs first), **Test**, **Restore** ([what each
  one does](architecture.md#steps)), and *Dry run*. Each button builds, then
  runs its step; *Restore* only undoes. A step that takes a value has its
  field next to its button (Plymouth's **Test**: how many seconds, 10 by
  default).
- **System settings** (below).
- **Advanced**: the steps' own options (`--esp`, `--conf`), folded.

The right column keeps *Preview* and *Build*, with a link to the System tab.

- **Confirmation**: *Install*, *Apply*, *Restore* and *Configure* first run
  with `--dry-run`, then show in a window what they would copy, change or
  remove and the commands they would run; the step runs only once confirmed
  there (*Cancel* changes nothing). *Test* and the previews run at once.
- **Dry run**: ticked, the step only lists the files it would copy, change or
  remove and the commands it would run; nothing is changed, and nothing is
  asked. A step marked **sudo** still asks for the password: it may have to
  read the system (the ESP).
- A button marked **sudo** runs the command with sudo: the password is asked by
  a graphical prompt (`ksshaskpass`, `ssh-askpass`…, through `SUDO_ASKPASS`).
  Without one, copy its command (hover the button) and run it in a terminal.
  sudo keeps the password for a few minutes for the runs the GUI starts (5 by
  default, sudoers' `timestamp_timeout`): the dry run before a step and the
  step itself ask for it once. Another program is still asked; started from
  a terminal, that terminal is not (as after a `sudo` typed there).
- **with sudo**, next to *Build*: runs *Preview* and *Build*, and the analysis
  of the source colours, with sudo, to read files only root can read (Limine's
  wallpaper on an ESP only root can read). What they write is handed back to
  you.

### System settings

Targets with display settings (Limine, Plymouth, KDE splash, GRUB) have a
**System settings** card in their System tab, apart from the theme: each setting with its value
now (read from the system; Limine's needs root to read the ESP, the card says
so), a field or buttons to change it (left empty: kept), and **↺ default** to
undo it. **Configure** (with sudo when the System tab is marked so) writes only the
settings given, builds nothing, and follows *Dry run*; the values shown are
read again afterwards. *Tips* lists the target's advice. Build and the other
steps never carry these settings.

## Security

The server only listens on `127.0.0.1` and runs as your user: started with
sudo, it refuses (it would serve root's files); the steps that need root ask
for the password themselves. It refuses any request:

- without the random token of the address;
- whose `Host` is not the local address (DNS rebinding);
- sent by another site's page: an `Origin` that is not the GUI's, or a
  `Sec-Fetch-Site` other than `same-origin` / `none` (CSRF).

What the page can reach:

| Request | Allowed |
|---|---|
| files and thumbnails | images only (by extension), readable by you, not in `/proc`, `/sys`, `/dev`, `/run`, up to 200 MB; a link is judged by the file it points to |
| open (`xdg-open`) | folders, images and plain text outputs (`.conf`, `.txt`, `.json`, `.cube`), never a script or a `.desktop` file |
| folder listing | any folder you can read (the file browser) |
| upload | images up to 200 MB, in `~/.cache/catppuccinizer/gui-uploads/<random>/` (only for you, `700`), the name reduced to letters, digits, `.`, `_`, `-`; removed when the server stops (those of a server that did not stop normally, at the next start once a day old) |
| run | one at a time, even for two clicks at once (never two `sudo`); the output of the 20 most recent is kept while the server runs |
| run, command, colours, live | a known target and its declared options only; values are text, numbers or on/off, without control characters, and never start with `-` (no value can pass for an option) |
| live preview | one of the still images of the target's image source, under the rules of files above; rendered in the server's process, nothing written |

Non-HTML answers forbid scripts (an SVG opened on its own cannot read the
token), and requests are limited in size (1 MB of JSON).

The page itself reaches nothing outside the server: the web pages of the
other sources are plain `https://` links (a target cannot declare another
kind), opened in a new tab, without the page's address (`noopener`,
`noreferrer`: the token stays here). The online sources are reached by the
server, only when the panel asks:

| Online sources | Rule |
|---|---|
| hosts | `https://` only, to the hosts the source declares (Wallhaven: `wallhaven.cc`, `w.wallhaven.cc`, `th.wallhaven.cc`; Gnome-look and the KDE Store: their API host, `*.pling.com` and the storage host their downloads are sent to; a GitHub release: `api.github.com`, `github.com` and its release storage hosts), redirects included; 20 s per request |
| search | the source's API, its answer read as data (4 MB at most) |
| thumbnails | fetched by the server (4 MB at most), decoded and written again as JPEG: the page still loads images from the server only |
| downloads | an item the source lists, by its id (checked), up to 200 MB, written in full then renamed, only for you (`700` / `600`); checked against the digest the site gives (the stores' MD5, GitHub's SHA-256 of newer assets); a file already there is used again; a download that is not an image is removed; one not used for 30 days is removed when the GUI starts (it is downloaded again when chosen) |
| archives | (Gnome-look, the KDE Store, a GitHub release) `.zip` and `.tar.*` only, unpacked in a new folder: no absolute name or `..`, no link or device, 5000 files and 500 MB at most; the archive is then removed, and so is what holds no theme folder |

## For target authors

The forms are built from the options the target declares (`Target.options()`,
see [Architecture](architecture.md#options)), the same ones the command line
is built from, so a new target (or one added by an entry point) appears in the
GUI without GUI code:

- a positional argument, or an option with `source=True`, goes to the
  *Source* card; `accept` picks what the file browser offers (`image`,
  `images`, `dir`, `file`), and `image` / `images` sources accept dropped files
  and get the live preview (`core.recolor.plan()` and `render()` with the
  method options: a target whose images are recoloured otherwise should not
  declare its source this way);
- `choices` become buttons, a `range` a slider, `kind="colour"` a palette
  colour list;
- `level` says how prominent an option is: `essential`, `tune` (shown when it
  counts) or `advanced` (folded); by default from its scope and stage
  ([Architecture](architecture.md#options));
- `when`, `needs` and `unless` grey an option out while it has no effect, with
  the reason as its tooltip: `--lutgen-*` without `--method lutgen`, Limine's
  `--style` without a wallpaper (`needs`), two options that exclude each other
  (`unless`); such options are left out of the command; `empty` says what
  leaving a source empty does (Limine: only the menu colours change).
  A `when` on an analysis fact (`-m` only when something can be remapped)
  hides the option instead;
- `label` is the name shown for an option ("Keep lightness" for
  `--keep-lum`);
- a step option (`options.step()`) becomes a button, `sudo="run"` marks it
  **sudo** and runs it with sudo, an optional value (`nargs="?"`, `--test
  [SECONDS]`) a field next to it; options of the `install` / `apply` / `test` /
  `restore` stages go to the *System steps* group, the other ones of `analyse`
  to *Analyse*;
- `Target.outputs()` fills the list of what Build would write;
- `Target.colours()` fills the *Source colours* list and its `when`
  facts (`analysis.remappable`: the remap editor is shown only when something
  can be remapped; `analysis.methods`, the methods `auto` chose: the LUT
  settings are greyed when it chose `keys` everywhere);
- `explain` and `image` fill the **?** panel of an option (a step's text starts
  with what every target's step does);
- `gui=False` keeps an option out of the forms (`--colours`: the page shows
  that list by itself; `--list` repeats the system locations and other sources);
- `Target.locations()` fills *System locations…*, by sections, with thumbnails
  and what is *in use*; `Target.online` (browsed in the panel) and
  `Target.links` (web pages) fill *Other sources…* (see
  [Architecture](architecture.md#writing-a-target));
- `Target.accent_also` names what still uses the accent when `--method` is a
  LUT (Limine: the menu colours); without it, the accents are dimmed then;
- settings made with `core.settings.setting()` and the `configure` step fill
  the *System settings* card, with `Target.settings_now()` (the values now)
  and `Target.tips`.
