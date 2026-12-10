# Command & Conquer: Renegade — Recon

What is in the Steam release and what each part is for. These are survey notes
from 2026-12-10, kept as found. [PLAN.md](PLAN.md) has the plan they lead to.

## The release

Steam app `2229890` (*Command & Conquer™: Renegade*), depot `2229891`, build
`17427416`: 313 files, 1.5 GB, Windows only. It was fetched with
`steamcmd +@sSteamCmdForcePlatformType windows`.

## The executables: two games and a launcher

| File | Size | MD5 | Version | What |
|---|---|---|---|---|
| `Game.exe` | 4,818,992 | `c809d32212e3c2cc60b5d879139b8a07` | 1.037 (`1, 37, 0, 1`), Westwood, 2003 | **The one we lift.** The last Westwood patch, as a patched retail install has it |
| `Game.dat` | 8,557,128 | `4694cb507d6d745bf05f1007977123f6` | 1.038 (`1, 38, 0, 1`), EA, Feb 2025 | What Steam runs (`Renegade.lcf`: `RUN=game.dat`). It adds Steam Workshop, loads `.\steam_api.dll` itself, and won't start without the Steam client ("Failed to initialize Steam…") |
| `Renegade.exe` | 4,303,312 | `ea4bec69d3799f6f8e2bcc2309aaf35a` | launcher 1.4 | The Steam launcher, wrapped in SteamStub (a `.bind` section). It reads `Renegade.lcf` and starts `game.dat` |

**Why 1.037 and not 1.038.** `Game.exe` 1.037 has no copy protection and no
Steam dependency: plain MSVC 6 sections, normal entropy, and no
`steam_api.dll` anywhere. It is also the binary a retail disc gives once
patched to 1.037, so the disc route
([#13](https://github.com/cpressland/cncr-recomp/issues/13)) lands on the same
lift. 1.038 would mean answering the Steam API in the host and running with
no Steam client, which this project doesn't do. What 1.038 changed besides
Steam and the Workshop is unknown. Multiplayer compatibility between the two
is a question for Phase 7.

### Game.exe 1.037

- i386, MSVC 6 (linker 6.0), base `0x00400000`, SizeOfImage `0x51B000`,
  PE timestamp `0x39363931`. **No relocations**, so it stays at its base.
- Sections: `.text` 0x3CB6D4 (3.8 MB), `.rdata` 0x26BFD, `.data` 0xAD238
  (0x29000 on disk; the rest is BSS), `.tls` (one slot), `.rsrc` 0x77734.
- **The C runtime is linked in**: no `msvcrt.dll` import. The CRT's
  `_setjmp3`, `malloc`, `_initterm` and the rest are lifted with the game.
  `run_lift.py`'s `SETJMP_FUNCTIONS` needs their addresses (Phase 2).
- Imports, by DLL:

| DLL | Count | Notes |
|---|---|---|
| KERNEL32 | 178 | |
| USER32 | 48 | |
| GDI32 | 19 | |
| ADVAPI32 | 13 | the registry |
| IMM32 | 18 | IME, for chat |
| AVIFIL32 | 8 | AVI writing (screen capture?) |
| VERSION | 3 | |
| ole32 | 3 | `CoCreateInstance` for Westwood Online's COM objects |
| WINMM | 2 | |
| SHELL32 | 2 | |
| WSOCK32 | 27 | the netcode |
| `mss32.dll` | 78 | Miles: 2D samples, streams, 3D samples, listener, timers, filters |
| `binkw32.dll` | 8 | `BinkOpen`, `BinkDoFrame`, `BinkNextFrame`, `BinkWait`, `BinkCopyToBuffer`, `BinkClose`, `BinkSetSoundSystem`, `BinkOpenDirectSound` |
| `BandTest.dll` | 1 | `Detect_Bandwidth` |

- **Loaded at runtime** (strings, with `LoadLibraryA`/`GetProcAddress`):
  `d3d8.dll` (`Direct3DCreate8`), `DINPUT8.DLL`, `SCRIPTS.DLL`. The host
  answers the first two through its module table, as jpog-recomp does for
  D3D8.
- Registry: `Software\Westwood\Renegade` (and `\Debug`),
  `SOFTWARE\Westwood\WWAudio`, `Software\GameSpy\...`. Which values matter is
  for Phase 1.

## The DLLs

| File | Base | SizeOfImage | Stamp | MD5 | What |
|---|---|---|---|---|---|
| `Scripts.dll` | `0x10000000` | `0x235000` | `0x67B4CEF3` (Feb 2025) | `59d71c74d6d9f678b97e79c1089f13dd` | Mission and object scripts, rebuilt by EA for Steam. MSVC 6, only KERNEL32, 8 exports (`Create_Script`, `Destroy_Script`, `Get_Script_Count`, `Get_Script_Name`, …). The 1.037 game loads it with no complaint, so its interface is unchanged |
| `BandTest.dll` | `0x10000000` | `0x1B000` | `0x67B4CBAC` (Feb 2025) | `caae7527388142cc8e24d7f0a8ed2a4d` | Bandwidth test: one export, KERNEL32, ADVAPI32, WS2_32, WINMM |
| `Mss32.dll` | `0x21100000` | `0x5F000` | `0x3C1B965C` | `a60933a3e0b68d6deb0b5833398d4d6a` | Miles Sound System 6.1c: 352 exports, mixes on `waveOut` (WINMM, 35 imports) |
| `Mssfast.m3d` | `0x22600000` | `0x16000` | `0x3C1B9719` | `658967939e502a4f7bce3de4102f0129` | Miles' software 3D provider |
| `Mp3dec.asi` | `0x26F00000` | `0x2A000` | `0x3C1B97A9` | `d7f5a1c323f4e0897c2ca34be40faf83` | Miles' MP3 decoder |
| `Mssds3dh.m3d`, `Mssa3d.m3d`, `Msseax.m3d`, `Msseax2.m3d` | | | | | Hardware 3D providers (DirectSound3D, A3D, EAX). Not lifted |
| `binkw32.dll` | `0x30000000` | | | `c6deff3cacf529b3174ebe6fb9669544` | Bink 1.2a. Not lifted: pcrecomp's `bink.c` answers it on ffmpeg |
| `steam_api.dll` | | | | | Only 1.038 uses it |
| `Internet/WOLAPI.dll`, `WOLBrowser.dll` | | | | | Westwood Online (COM). The service is gone. Not lifted |

Miles loads its providers itself, by wildcard (`*.m3d`, `*.asi`, `*.flt`)
in its redist directory. The host lists only the two we lift.

**pcrecomp's `mss.c` covers none of Game.exe's 78 Miles imports.** It
answers the file, memory and RIB helpers a game's own audio DLL uses
(Civilization III), not the playback API. Hence the plan to lift Miles itself
(Phase 5).

## The data

| File | Size | MD5 | What |
|---|---|---|---|
| `Data/always.dat` | 578,539,390 | `da9cba00127ba8a2d0a9b7d0c9b39c94` | `MIX1`: the shared assets |
| `Data/Always2.dat` | 14,312,685 | `efe9dd9457c13ecba6cb9cd8c500399d` | `MIX1` |
| `Data/always.dbs` | 8,542,026 | `73699e33b129ea1b55f233ad8febcf01` | |
| `Data/*.mix` | 27 files | | `MIX1`: the campaign (`M00_Tutorial`, `M01`–`M11`, `M13`), the multiplayer maps (`C&C_*`), `Skirmish00` |
| `Data/Movies/*.BIK` | 14 files | | all `BIKi` (Bink 1): `EA_WW`, `R_Intro`, `R_Finale`, `R_L01`–`R_L11` |
| `Data/WWAudio.ini`, `stylemgr.ini`, `svrcfg_cnc.ini` | | | |
| `ARI_____.TTF`, `54251___.TTF` | | | the game's fonts |
| `00000409.016`, `00000409.256` | | | the Westwood launcher's language resources |

## What play doesn't need

`Renegade.exe`, `Game.dat`, `steam_api.dll`, `steam_appid.txt`,
`installScript.vdf`, `WWConfig.exe` (the settings program: it writes the
registry, which the host seeds instead), `LevelEditor/`, `RenegadeFDS/` (the
dedicated server; perhaps later), `Modding Support/`, `Manuals/`, `HTML/`,
`_CommonRedist/`, `RedistInstallers/`, `Internet/`.

## The lift, first look

`tools/gen/analyse.py` and `run_lift.py` on `BandTest.dll` alone: 694
functions catalogued, 695 lifted, **no errors**, 6 C++ EH frames all with
landing pads, 117,327 lines of C in 2 files. It compiles in 14 s
(`cmake --build`, cncr_gen only). Game.exe is Phase 2.
