# Command & Conquer: Renegade — Static Recompilation: Plan

A static recompilation of Westwood's **Command & Conquer: Renegade** (2002), patch **1.037**, from its shipping Win32 binaries to native C on [pcrecomp](https://github.com/sp00nznet/pcrecomp)'s `runtime/win32hle`. It targets **macOS** (Metal) first, then **Linux** and the Steam Deck (Vulkan). The project follows [stl-recomp](https://github.com/cpressland/stl-recomp) and [jpog-recomp](https://github.com/cpressland/jpog-recomp) in shape: game files to a game folder in Python, a lift, a CMake host, and a launcher app that builds the game on the player's machine. Nothing from the game goes in this repository, and nothing generated from it.

Each phase has its own issue, linked below, and the tracking issue is [#1](https://github.com/cpressland/cncr-recomp/issues/1). This file is kept in step with them.

## 1. What we have (first survey, 2026-12-10)

The Steam release (app `2229890`, depot `2229891`, build `17427416`): 1.5 GB, 313 files, fetched with `steamcmd +@sSteamCmdForcePlatformType windows`.

| File | Size | MD5 | What |
|---|---|---|---|
| `Game.exe` | 4,818,992 | `c809d32212e3c2cc60b5d879139b8a07` | **The game.** 1.037 (FileVersion `1, 37, 0, 1`), MSVC 6, base `0x00400000`, **no relocations**, one TLS slot. `.text` is 3.8 MB. **No copy protection**: plain sections and normal entropy, and it doesn't import `steam_api.dll` |
| `Renegade.exe` | 4,303,312 | `ea4bec69…` | The Steam launcher (2025). A `.bind` section shows it is wrapped in SteamStub. **Not needed**: we start `Game.exe` directly |
| `Game.dat` | 8,557,128 | `4694cb50…` | EA's 1.038 (Feb 2025): what Steam's launcher actually runs (`Renegade.lcf`: `RUN=game.dat`). It adds the Steam Workshop and won't start without the Steam client. **Not targeted**: 1.037 needs no Steam, and it's what a patched retail disc gives too (see [RECON.md](RECON.md)) |
| `Scripts.dll` | 2,281,536 | `59d71c74…` | Mission and object scripts, rebuilt by EA in Feb 2025 (MSVC 6, imports only KERNEL32, has relocs) |
| `BandTest.dll` | 106,561 | `caae7527…` | Bandwidth test for multiplayer (2025, WS2_32) |
| `Mss32.dll` | 350,208 | `a60933a3…` | Miles Sound System 6.1c, plus `Mssfast.m3d`, `Mssa3d.m3d`, `Mssds3dh.m3d`, `Msseax*.m3d` and `Mp3dec.asi` |
| `binkw32.dll` | 305,715 | `c6deff3c…` | Bink 1.2a. The 14 movies in `Data/Movies` are all `BIKi` |
| `Internet/WOLAPI.dll`, `WOLBrowser.dll` | | | Westwood Online (COM; the service is long dead) |
| `WWConfig.exe`, `LevelEditor/`, `RenegadeFDS/`, `_CommonRedist/`, `RedistInstallers/` | | | Not needed for play. The FDS (dedicated server) might come later |

What `Game.exe` imports: KERNEL32 (178), USER32 (48), GDI32, ADVAPI32 (registry), ole32 (3), WINMM, AVIFIL32, WSOCK32 (27), SHELL32, VERSION, IMM32, `mss32.dll` (78 functions), `binkw32.dll` (8) and `BandTest.dll` (1). It links the C runtime statically, so we don't need an `msvcrt.c`. **Direct3D 8 and DirectInput 8 are loaded at runtime** (`LoadLibrary("d3d8.dll")` → `Direct3DCreate8`, `DINPUT8.DLL`), so the host answers them through the module table, as jpog-recomp does.

The data is `Data/always.dat` (578 MB), `Always2.dat` and `always.dbs`, plus 27 `.mix` files (`MIX1`) holding the campaign maps (M00–M13), the multiplayer maps and Skirmish00.

### EA's GPL source release

In February 2025 EA published the Renegade source under GPLv3 ([electronicarts/CnC_Renegade](https://github.com/electronicarts/CnC_Renegade)), without the assets and without the third-party middleware (Miles, Bink, GameSpy and others). That release changes this project in two ways:
- **As a reference** (assumed in this plan): WW3D2's `DX8Wrapper`, the file system, the Miles wrapper (`WWAudio`) and the network code are all readable. We get names, struct layouts and the exact D3D8 calls the engine makes. That turns debugging a lifted binary from archaeology into lookup.
- **As an alternative**, we could have ported the source. [#2](https://github.com/cpressland/cncr-recomp/issues/2) decided against it: we recompile, as with tpw, stl and jpog, and send anything pcrecomp lacks upstream as a PR.

## 2. Architecture

```
Steam install (user's own)  ──tools/install──▶  game/ (only the files we need, MD5-checked)
Game.exe + DLLs  ──tools/gen (pcrecomp lifter)──▶  work/gen/*.c  ──CMake──▶  cncr (native host)
src/host: loader, shims, D3D8 (from jpog: d3d8.c, dxso.c, ff.c, d3d_metal.m, d3d_vulkan.c),
          DirectInput 8, Miles (lifted) on winmm, Bink on ffmpeg (pcrecomp bink.c), sockets
app/: Swift launcher + Sparkle (macOS), Flatpak / AppImage (Linux)
```

Module bases (`tools/gen/modules.py`): `Game.exe` stays at `0x00400000`. Each DLL moves to its own megabyte from `0x01000000` (`Scripts.dll`, `BandTest.dll`, `Mss32.dll` and its `.m3d`/`.asi` providers), using jpog's `rebase.py`.

## 3. Phases

Rough estimates; jpog's D3D8 stack should save most of the renderer phase.

- [x] [#2](https://github.com/cpressland/cncr-recomp/issues/2) Decision: static recomp vs source port (**static recomp**)
- [x] [#3](https://github.com/cpressland/cncr-recomp/issues/3) Phase 0: scaffold (a day)
- [x] [#4](https://github.com/cpressland/cncr-recomp/issues/4) Phase 1: Steam install to game folder (1–2 days)
- [ ] [#5](https://github.com/cpressland/cncr-recomp/issues/5) Phase 2: catalog and lift (1 week)
- [ ] [#6](https://github.com/cpressland/cncr-recomp/issues/6) Phase 3: boot to a black window (1–2 weeks)
- [ ] [#7](https://github.com/cpressland/cncr-recomp/issues/7) Phase 4: Direct3D 8 on Metal and Vulkan (2–4 weeks; most of it is jpog's)
- [ ] [#8](https://github.com/cpressland/cncr-recomp/issues/8) Phase 5: sound, movies, input (1–2 weeks, alongside 4)
- [ ] [#9](https://github.com/cpressland/cncr-recomp/issues/9) Phase 6: the single-player campaign, end to end (2–3 weeks)
- [ ] [#10](https://github.com/cpressland/cncr-recomp/issues/10) Phase 7: multiplayer: LAN and direct IP (later)
- [ ] [#11](https://github.com/cpressland/cncr-recomp/issues/11) Phase 8: the app: macOS, Linux Flatpak/AppImage, Steam Deck (about a week)
- [ ] [#12](https://github.com/cpressland/cncr-recomp/issues/12) Phase 9: remaster and polish (open-ended)
- [ ] [#13](https://github.com/cpressland/cncr-recomp/issues/13) Later: install from a retail disc image

## 4. Risks

- **Miles 6.1c playback.** pcrecomp's `mss.c` covers only the file, memory and RIB helpers; none of the 78 playback and 3D functions Renegade calls are there. The plan is to **lift `Mss32.dll` and its software providers** (`Mssfast.m3d`, `Mp3dec.asi`) and answer only `waveOut*`, falling back to a host Miles if that proves hard.
- **First-person input.** Renegade is an FPS, so mouse-look needs relative or raw mouse through DirectInput 8, which matters far more than it did for the sim games.
- **Size.** About 3.8 MB of `.text`, likely 6–8 million lines of C, with build time to match. We may split the generated code into more translation units.
- **C++ exceptions and RTTI** (MSVC 6 `__CxxFrameHandler`). These go through pcrecomp's `eh32.c`, as in stl.
- **Timing.** The physics and netcode tick off `timeGetTime` and `QueryPerformanceCounter`, so the frame pacing has to stay faithful.
- **Getting the game files.** Players use their own Steam copy, through the Steam client or steamcmd ([#11](https://github.com/cpressland/cncr-recomp/issues/11)). A retail disc image comes later ([#13](https://github.com/cpressland/cncr-recomp/issues/13)).
