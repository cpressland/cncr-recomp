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

**Status: Phase 0 of [the plan](docs/PLAN.md), the scaffold.** The module
table, the analysis and the lift driver work: `BandTest.dll` lifts to C with
no errors, and the result compiles. Next is the game folder (Phase 1), then
`Game.exe` itself. There's nothing to play yet. [docs/RECON.md](docs/RECON.md)
has the survey, and [the issues](https://github.com/cpressland/cncr-recomp/issues)
track each phase.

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

### From a retail disc

Installing from a disc image of the retail release (patched to 1.037) is
planned for once the Steam version is done
([#13](https://github.com/cpressland/cncr-recomp/issues/13)).

## The lift

You need Python 3.10+ with [uv](https://docs.astral.sh/uv/), CMake, Ninja, a C
compiler, and pcrecomp at `app/pcrecomp.lock`'s commit, in `work/pcrecomp`
(or `PCRECOMP=DIR`):

```
uv venv .venv && uv pip install --python .venv/bin/python -r requirements.txt
git clone https://github.com/sp00nznet/pcrecomp work/pcrecomp
git -C work/pcrecomp checkout $(sed -n 's/^ref=//p' app/pcrecomp.lock)
```

Then, with `GAME` the Steam install folder:

```
.venv/bin/python -I tools/gen/modules.py GAME            # the modules are the supported build
.venv/bin/python -I tools/gen/analyse.py GAME work/analysis
.venv/bin/python -I run_lift.py --work work/analysis --out work/gen
cmake -S . -B build-macos -G Ninja && cmake --build build-macos
```

`analyse.py` and `run_lift.py` take module names to do only some of them, for
example `bandtest` alone (`run_lift.py --modules bandtest`, then
`cmake -DGEN_DIR=...`). Until there's a host (Phase 3), the build only
compiles the lifted C.

| Module | Base | What |
|---|---|---|
| `Game.exe` 1.037 | `0x00400000` (its own; no relocations) | The game: Westwood's W3D engine, MSVC 6, C runtime linked in |
| `Scripts.dll` | `0x01000000` (moved from `0x10000000`) | Mission and object scripts, loaded with `LoadLibrary` |
| `BandTest.dll` | `0x01300000` (moved from `0x10000000`) | Multiplayer bandwidth test |
| `Mss32.dll` | `0x01400000` (moved from `0x21100000`) | Miles Sound System 6.1c |
| `Mssfast.m3d`, `Mp3dec.asi` | `0x01500000`, `0x01600000` | Miles' software 3D and MP3 decoder, loaded by Miles |

## Layout

| Path | What |
|---|---|
| `tools/gen/modules.py` | the modules, their bases and builds, with `check()` |
| `tools/gen/rebase.py` | moves a DLL to its base (from stl-recomp) |
| `tools/gen/analyse.py` | the lift's inputs: pcrecomp's PE analysis, RTTI and disassembly, plus `data_code_ptrs.py` |
| `tools/gen/data_code_ptrs.py` | code reached only through data (from tpw-recomp, by way of stl and jpog) |
| `run_lift.py` | the lift driver (from jpog-recomp) |
| `app/pcrecomp.lock` | the pcrecomp commit this builds with |
| `docs/PLAN.md`, `docs/RECON.md` | the plan and the survey |

## Licence

MIT, for this repository's own code. Command & Conquer: Renegade is
Electronic Arts' property. Miles and Bink are RAD Game Tools'.
