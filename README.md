# Command & Conquer: Renegade — Static Recompilation

A static recompilation of Westwood Studios' **Command & Conquer: Renegade**
(2002), patch **1.037**, from its shipping Win32 binaries to native C. It
targets **macOS** first, with a Metal renderer, then **Linux** (the Steam Deck
among them) with a Vulkan one. It's built on the
[pcrecomp](https://github.com/sp00nznet/pcrecomp) toolchain and its
`runtime/win32hle`, the same way as
[tpw-recomp](https://github.com/cpressland/tpw-recomp),
[stl-recomp](https://github.com/cpressland/stl-recomp) and
[jpog-recomp](https://github.com/cpressland/jpog-recomp).

**Status: playable, as an app for macOS and for Linux and the Steam Deck. Phases 1-5 and 8 of [the plan](docs/PLAN.md) are done; Phase 6 (playing it through) and Phase 9 (polish) are under way, and multiplayer is still to come.** All six
modules (`Game.exe` 1.037, `Scripts.dll`, `BandTest.dll`, and Miles with its
two software providers) lift to C with no errors, and the host runs them.
The game plays its intro movies, draws its menus, and loads and runs the
tutorial level on Direct3D 8 on Metal: the base, its people, the sky and the
HUD, with the view turned by the mouse. The keyboard and mouse play it
(walk, aim, fire), the sound is right (the menu's music, recorded from the
game, matches ffmpeg's own decoding of the same MP3), and it runs in a
window on the desktop at the display's rate, at 800x600 or larger. It
builds and runs on Linux too: on a Steam Deck (x86-64, its own AMD GPU, in
a container) and on arm64 with Mesa's software Vulkan. Quit on the
main menu (and Yes) ends it, exit 0. Quitting a level returns to the main
menu, and play goes on from there. Every campaign mission loads and runs
(`campaign.py`), and the campaign has been played for hours. Widescreen,
menus at 4:3, a controller and F10's field of view and frame rate are in.

## Install

You need your own Steam copy of the game ([below](#getting-the-game)): none of
it is in the app, which builds the game from your copy on your computer the
first time it runs, and only reads that copy.

**macOS** (Apple silicon, macOS 26 or later):

```
curl -fsSL https://github.com/cpressland/cncr-recomp/releases/latest/download/install.sh | sh
```

or the disk image from [the latest release](https://github.com/cpressland/cncr-recomp/releases/latest):
the app isn't notarized, so the first time, open it from System Settings →
Privacy & Security → **Open Anyway**. It asks for Apple's Command Line Tools
if the Mac hasn't them, takes about 10 minutes to build the game, and checks
for its own updates.

**Linux and the Steam Deck**, as a Flatpak:

```
flatpak install --user https://flatpak.cpressland.io/io.cpressland.CnCRenegade.flatpakref
```

or as an AppImage (`CnC-Renegade-x86_64.AppImage` or `-aarch64`) from
[the releases](https://github.com/cpressland/cncr-recomp/releases). On a Deck,
do that in Desktop Mode, build the game there, then add it to Steam (*Add a
Non-Steam Game*) to play it from Game Mode. The build takes about half an hour
on a Deck, and works in either mode.

It finds the copy that Steam installed (SD cards and the Flatpak Steam
included) or that steamcmd put in `~/Games/CnCRenegade`. For one anywhere
else, choose its folder: **Use Files I Already Have** on a Mac, **Choose
Folder** on Linux.

| | macOS | Linux |
|---|---|---|
| The game, its build, `User/` (saves, settings) | `~/Library/Application Support/CnC Renegade` | `~/.var/app/io.cpressland.CnCRenegade/data/cnc-renegade` (Flatpak), `~/.local/share/cnc-renegade` (AppImage) |
| Logs: `cncr.log`, `install.log` | `~/Library/Logs/CnC Renegade` | `logs/` in that folder |

## Getting the game

Nothing from the game is in this repository, and nothing generated from it.
You need your own copy of the Steam release (app
[2229890](https://store.steampowered.com/app/2229890/)). The game is
Windows-only on Steam, so the Windows build is what gets downloaded, by either
route.

### With the Steam client (Linux, Steam Deck, Windows)

On Linux and the Deck, open the game's **Properties → Compatibility** and tick
*Force the use of a specific Steam Play compatibility tool* (any Proton
version). Install it, then find its folder with **Manage → Browse local
files**. Proton is only there to make Steam download it: the game doesn't run
under Proton. The Mac Steam client won't install a Windows-only game, so on
a Mac use steamcmd.

### With steamcmd (macOS, Linux; no Steam client needed)

Install steamcmd (`brew install --cask steamcmd` on a Mac; your
distribution's `steamcmd` package, or Valve's tarball, on Linux), then sign in
with your own Steam account:

```
steamcmd +@sSteamCmdForcePlatformType windows +force_install_dir "$HOME/Games/CnCRenegade" +login YOUR_STEAM_NAME +app_update 2229890 validate +quit
```

The first time, it asks for your password and Steam Guard code. 1.5 GB
downloads to `~/Games/CnCRenegade`.

## Building it without the app

You need Python 3.10+ and [uv](https://docs.astral.sh/uv/), CMake, Ninja, a C
compiler, SDL2 and SDL2_ttf, ffmpeg for the movies (`brew install cmake ninja
sdl2 sdl2_ttf ffmpeg`), and pcrecomp at `app/pcrecomp.lock`'s commit, in
`work/pcrecomp` (or `PCRECOMP=DIR`):

```
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
git clone https://github.com/sp00nznet/pcrecomp work/pcrecomp
git -C work/pcrecomp checkout $(sed -n 's/^ref=//p' app/pcrecomp.lock)
.venv/bin/python -I tools/install/install.py --steam ~/Games/CnCRenegade
```

This is what the app runs. Leave out `--steam` to use the copy the Steam
client installed (it looks through Steam's library folders, the Flatpak and
Snap Steams included). Or use `--steamcmd YOUR_STEAM_NAME` to fetch the game
with steamcmd first, into `~/Games/CnCRenegade` (`--steamcmd-dir` for
elsewhere).

It checks all 57 files play needs (1.37 GB: `Game.exe`, the DLLs lifted with
it, the fonts, and `Data/`) against `tools/install/manifest_17427416.json`,
copies them into `game/` in the app's folder (`--dest` for elsewhere), then
analyses, lifts and compiles them into `build/` beside it. On a Mac the copy
is an APFS clone, so it takes seconds and no extra space. Your Steam install
is only read, never changed. Run it again and it redoes only what is out of
date; `--status` says what that is, and `--game-only` stops at `game/`.

`tools/mix/mix.py` lists and extracts the game's `MIX1` archives (`list`,
`extract`, `summary`), for looking into the data.

### From a retail disc

Installing from a disc image of the retail release (patched to 1.037) is
planned for once the Steam version is done
([#13](https://github.com/cpressland/cncr-recomp/issues/13)).

## The lift

The same steps by hand, for working on them, with `GAME` the game folder (`game/` above):

```
.venv/bin/python -I tools/gen/modules.py GAME            # the modules are the supported build
.venv/bin/python -I tools/gen/analyse.py GAME work/analysis
.venv/bin/python -I run_lift.py --work work/analysis --out work/gen
cmake -S . -B build-macos -G Ninja && cmake --build build-macos
```

The analysis takes about 2½ minutes, the lift about 2, and the compile about
5 on a 10-core Mac. `analyse.py` and
`run_lift.py` take module names to do only some of them, for example
`bandtest` alone (`run_lift.py --modules bandtest`, then
`cmake -DGEN_DIR=...`). Until there's a host (Phase 3), the build only
compiles the lifted C.

## Running it

After the build:

```
build-macos/cncr --game GAME --run --windowed
build-macos/cncr --game GAME --run --fullscreen
build-macos/cncr --game GAME --run --headless --windowed --frames 3000 --shot last.bmp
python3 -I tools/test/boot.py build-macos/cncr GAME
python3 -I tools/test/boot.py build-macos/cncr GAME --tutorial --sound
python3 -I tools/test/boot.py build-macos/cncr GAME --quit
python3 -I tools/test/boot.py build-macos/cncr GAME --pad
python3 -I tools/test/campaign.py build-macos/cncr GAME [M01 ...] [--frames N] [--shots DIR]
python3 -I tools/test/campaign.py build-macos/cncr GAME --refs work/refs
CNCR_WAV=sound.wav build-macos/cncr --game GAME --run --headless --frames 9000
python3 -I tools/test/sound.py sound.wav
```

`--fullscreen` and `--windowed` choose for the game's device too; with
neither, it keeps what it saved last. `--size WxH` picks the mode, and
`--scale N` picks the display's size over N, scaled up to fill it.

The menus are laid out at a virtual 4:3 size about 600 lines high (the
display's height over a whole number: 960x720 on a 1440-line display),
scaled up into the 4:3 in the middle of the screen, so they are the same
size and shape on any display, and the game itself draws at the display's
full size. `--ui-scale N` picks the menus' height as the display's over N.

On a display wider than 4:3 the game shows more to the sides (hor+), as a
widescreen game would: its camera and the menus' 3D backdrops keep their
4:3 view upwards and widen it across. The HUD sits in the screen's
corners as it always did, with the reticle kept round
(`src/host/widescreen.c`). `--no-widescreen` is the game as made for 4:3:
with `--scale`, drawn at 4:3 and letterboxed.

F10 opens the host's settings over the game (`src/host/settings.c`), kept
in `User/cncr.ini`:

| Setting | Does |
|---|---|
| Field of view | on foot, degrees across a 4:3 view: the game's 70, or 80 to 110. Third person and each vehicle widen by the same ratio; a scope's zoom and cutscenes keep the game's. Hor+ adds to the sides on a wide display as before. `--fov N` |
| Frame rate | 60 a second (the default), or the display's refresh: 120 on a ProMotion Mac, 144 or more on a fast monitor. The game moves by the time between frames, so it plays the same at either. From the next start. `--max-fps N` (0: the display's) |
| Widescreen view | hor+, or the 4:3 view stretched (`--no-widescreen`) |
| Full screen | as F11 |

A command-line option wins over the file for that run.

Saved games go to `User/Data/save` beside the game folder, and the Load
Game menu lists them from there.

`--skip-intro` sets the game's own options to skip the intro movies and
let Escape end one. `CNCR_AUTO` plays scripted input in a headless run, for
tests: `CNCR_AUTO="300:esc,600:click,900:shot:menu.bmp"`. A step is a key
pressed for two frames (a letter, a digit, `esc`, `enter`, `space`, `tab`,
`shift`, `ctrl`, the arrows), `hold:KEY` and `release:KEY`, `move:DX:DY`,
`at:X:Y`, `click`, `rclick`, `ldown`/`lup`/`rdown`/`rup`, `shot:PATH`, or,
for finding the game's state by what changes, `snap:PATH` (Game.exe's
`.data`), `dump:ADDR:LEN:PATH` (guest memory, hex), `poke:ADDR:VALUE` (a
dword set, for experiments), and `count:VTABLE:N` then `counts` (calls into
a vtable's first N slots, counted and printed).

For the renderer, `CNCR_TEXDUMP=DIR` writes each texture's top level as it
goes to the GPU (Metal only; a DDS file, its D3D format in the header), `CNCR_DRAWLOG=N`
logs every draw of frame N, and `CNCR_DRAWSKIP=A-B` leaves out draws A to B
of every frame, to find by bisection which draw puts a pixel there.

`campaign.py` starts each mission (M13, the prologue, then M01-M11) by New
Campaign, from a scratch folder of links to GAME whose `Data/campaign.ini`
lists only that level (the game reads a loose file in Data before its
archives), and passes if it runs N frames into the level. With `--refs DIR`
it also compares the main menu and each mission's first frames in the level
with references in DIR (written the first time, or with `--update-refs`), so
a change that breaks the drawing shows. Its runs set `CNCR_CLOCK=30`: the
game's clocks advance a thirtieth of a second a frame rather than with the
wall, so a run draws the same frames each time.
The game draws its own pointer, moved by DirectInput's relative counts at
twice their size, so `move` is what aims it. In the tutorial,
`6000:hold:w,7000:release:w` walks forward and `6100:1,6400:ldown,6700:lup`
draws the pistol and fires it (the tutorial starts with it put away).
A game controller (an Xbox or PlayStation pad, a Steam Deck's controls)
plays it as the game's own keyboard and mouse, since the game has no real
controller support of its own (`src/host/pad.c`):

| Control | Does |
|---|---|
| left stick | move (W A S D); pressed in, walk |
| right stick | look and aim; in a menu, the pointer; pressed in, first or third person |
| RT / LT | fire / second fire, scope (the mouse buttons; RT clicks in menus) |
| A / B | jump / crouch |
| X / Y | reload / use, open, get in |
| RB / LB | next / previous weapon |
| d-pad | up and down zoom; left the map; right turn around |
| Start / Back | the menu / the objectives |

`CNCR_VPAD=FILE` drives a virtual one for tests (lines of `FRAME control
value`).
`CNCR_WAV=FILE` writes everything the game plays to a WAV, and `--headless`
runs are silent (SDL's dummy audio driver, which still mixes in real time).
Without `--headless` it opens a window (F10 for the settings, F11 for
full screen, F12 for the scaling, Ctrl+Cmd to let go of the mouse, which
the game holds while it runs) paced to the display: 58 to 60 frames a
second in the tutorial on an M1 Pro, or up to the display's refresh with
`--max-fps 0`. `--fps N` paces a headless run to N frames a second.
`--size WxH` picks the display mode (800x600 by default, WWConfig's;
the game keeps the last mode it ran in, and `--size` and `--windowed` win
over it),
`--verbose` lists each module and stub and the Direct3D 8 calls made, and
`--trace` every import call. What the game writes (its settings, saves and
registry) goes to `User/` beside the game folder, which is left as it was.
[docs/d3d8-calls.md](docs/d3d8-calls.md) is what the game has asked of
Direct3D 8 so far.

`tools/gen/symbols.py` names functions from EA's GPL source
([electronicarts/CnC_Renegade](https://github.com/electronicarts/CnC_Renegade),
cloned into `work/CnC_Renegade`) by the strings they use, for reading traces.
The lift doesn't use them.

| Module | Base | What |
|---|---|---|
| `Game.exe` 1.037 | `0x00400000` (its own; no relocations) | The game: Westwood's W3D engine, MSVC 6, C runtime linked in |
| `Scripts.dll` | `0x01000000` (moved from `0x10000000`) | Mission and object scripts, loaded with `LoadLibrary` |
| `BandTest.dll` | `0x01300000` (moved from `0x10000000`) | Multiplayer bandwidth test |
| `Mss32.dll` | `0x01400000` (moved from `0x21100000`) | Miles Sound System 6.1c |
| `Mssfast.m3d`, `Mp3dec.asi` | `0x01500000`, `0x01600000` | Miles' software 3D and MP3 decoder, loaded by Miles |

## Tests

Two need no game files, and CI runs them on each pull request
(`.github/workflows/ci.yml`):

```
.venv/bin/python -I tools/test/test_tools.py       # the tools, on made-up inputs (fixtures.py)
PCRECOMP=../pcrecomp tools/test/host_build.sh      # the host, on a stand-in for the lifted code
```

`host_build.sh` is the real CMake build with no lifted functions: it shows
that the host and `app/pcrecomp.lock`'s pcrecomp compile, link and start
together, so run it when the lock moves.

The others need the game: `boot.py`, `campaign.py` and `sound.py` in
`tools/test/` (Running it, above).

Before a tag, on a computer with the game, one command builds this checkout
with the locked pcrecomp in `work/release-check` and tests it all: the two
above, then boots it, quits from the menu, plays the tutorial and runs every mission:

```
tools/test/release_check.sh GAME            # a Steam install, or game/
```

Each Monday `.github/workflows/pcrecomp-next.yml` runs the checks that need no
game on upstream pcrecomp's newest `main` (`tools/test/pcrecomp_next.sh`), so
a change there that does not fit shows before the lock moves.

## Linux

`tools/linux/Containerfile` is a Debian with what the build needs and Mesa's
software Vulkan (lavapipe), and `tools/linux/build.sh` builds the host there
from the lift in `work/gen` and runs it headless:

```
podman build -t cncr-linux -f tools/linux/Containerfile tools/linux
JOBS=8 GEN_OPT=-O2 tools/linux/build.sh GAME 3000
```

The compile wants memory: a Release build (no `-g`) at `-O2` with 8 jobs
fits in a 20 GB VM, and 2 GB ran out even at `-O1` with one. On a machine
with a GPU (`/dev/dri`) the script hands it to the container. On a Steam
Deck, where SteamOS has Podman but no compiler, the same two commands work
over SSH: `JOBS=4` fits its 14 GB, and the first build takes about 45
minutes. `WINDOW=1` runs it on the machine's own screen with sound (a Deck in
Desktop Mode: `DISPLAY=:0 XAUTHORITY=/run/user/1000/xauth_* WINDOW=1
tools/linux/build.sh GAME 2400`), full screen at `SIZE` (1280x800 by
default, a Deck's panel). A software
Vulkan device draws only when `CNCR_VULKAN_ANY` says it may (the script
sets it), so a machine with a GPU never falls back to one by accident.

## The app

`app/build-app.sh` makes `build-app/CnC Renegade.app`, and with
`CNCR_SNAPSHOT=DIR` the app draws its setup window in each state to PNGs.
`app/linux/build-flatpak.sh OUT` and `app/linux/build-appimage.sh OUT` make
the Linux ones, whose launcher does the same with `CNCR_LAUNCHER_SHOT=FILE.bmp`
and `CNCR_LAUNCHER_STATE`. Each carries the sources and tools that build the
game, and none of the game.

A release is a signed tag, `vX.Y.Z`, after `tools/test/release_check.sh`. CI
then builds and publishes the Mac app (`release.yml`), the AppImages
(`appimage.yml`) and the Flatpak (`flatpak.yml`, which hands it to
[cpressland/flatpak](https://github.com/cpressland/flatpak)). The Mac's
updates (Sparkle) are signed with the `SPARKLE_PRIVATE_KEY` secret, whose
public half is `app/sparkle-public-key.txt`; `app/publish.sh` puts files on
the release and marks it latest once the Mac's are there.

## Layout

| Path | What |
|---|---|
| `app/` | the Mac app (`Launcher/`, Swift), the Linux one (`linux/`: `launcher.c`, Flatpak, AppImage), and their build and release scripts |
| `tools/install/install.py` | a Steam install to the built game: `steam.py` finds it, `manifest.py` says what it holds |
| `tools/mix/mix.py` | the `MIX1` archives |
| `src/host/` | the host: `loader.c` maps and binds the modules, `shims.c` the Win32 calls win32hle lacks, `registry.c` what WWConfig would write, Direct3D 8 in `d3d8.c`, `ff.c`, `dxso.c`, `d3d_metal.m` and `d3d_vulkan.c` (from jpog-recomp) |
| `tools/test/` | `test_tools.py` and `host_build.sh` need no game files; `boot.py` runs the game, `campaign.py` each mission |
| `tools/gen/modules.py` | the modules, their bases and builds, with `check()` |
| `tools/gen/rebase.py` | moves a DLL to its base (from stl-recomp) |
| `tools/gen/analyse.py` | the lift's inputs: pcrecomp's PE analysis, RTTI and disassembly, plus `data_code_ptrs.py` |
| `tools/gen/symbols.py` | names for lifted functions, from EA's source |
| `tools/gen/imm_code_ptrs.py` | code reached only through an immediate: `atexit`'s destructors and the like |
| `tools/gen/data_code_ptrs.py` | code reached only through data (from tpw-recomp, by way of stl and jpog) |
| `run_lift.py` | the lift driver (from jpog-recomp) |
| `app/pcrecomp.lock` | the pcrecomp commit this builds with |
| `docs/PLAN.md`, `docs/RECON.md` | the plan and the survey |

## Licence

MIT, for this repository's own code. Command & Conquer: Renegade is
Electronic Arts' property. Miles and Bink are RAD Game Tools'.
