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

## Starting the game

EA's GPL source ([electronicarts/CnC_Renegade](https://github.com/electronicarts/CnC_Renegade),
`Code/`) answers what `Game.exe` expects from its launcher and installer.
These are names and behaviour only, read from the source; nothing in this
repository comes from it.

**The launcher.** Westwood's launcher (`Code/Launcher`) reads the `.lcf`
named after itself and runs the program its `RUN=` line names, from the
game's folder, passing its own arguments on. It may apply a patch first.
There is no handshake: no mutex, event or argument the game checks for. Steam's
`Renegade.lcf` says `RUN=game.dat`, which is why Steam runs 1.038. The host
starts `Game.exe` in the game folder itself, with whatever command line the
player gives.

**The command line** (`cUserOptions::Parse_Command_Line`, words split on
spaces). Mostly server and testing switches: `IP=` (override the local
address), `MULTI`, `REGMOD=` (a suffix on the registry key, so several
copies keep separate settings), `SLAVE`, `STARTSERVER=` and
`GAMESPYSERVER=` (dedicated server settings files), `NODX`. Play needs none
of them.

**One copy at a time.** `SingletonInstanceKeeperClass` refuses to start a
second copy while one is running. In the host there's only ever one.

**The registry**, under `HKLM\Software\Westwood\Renegade` (`REGMOD=` adds
to it). WWConfig, the settings program, writes these on Windows; the host
seeds them instead (Phase 3):

| Key | Values | Notes |
|---|---|---|
| `Render` | `RenderDeviceName`, `RenderDeviceWidth`, `RenderDeviceHeight`, `RenderDeviceDepth`, `RenderDeviceWindowed`, `RenderDeviceTextureDepth` | **Required.** At start-up the game loads its display mode from these and gives up if they're missing. WWConfig's defaults are 800x600, 16-bit, fullscreen, 16-bit textures, and the name of the first Direct3D adapter. The device name has to match what our D3D8 reports |
| `Options` | menu and console settings | written by the game itself |
| `Debug` | `GameInitInProgress`, `ApplicationCrashVersion`, `DisableLogCopying`, `DisableServerSysInfoCollecting` | `GameInitInProgress` is set while the game starts and cleared once it's up. If it's still set at the next start, the game runs `wwconfig.exe` to fix the graphics settings, so the host must clear it (or answer that `CreateProcess` with a failure) |
| `WOLSettings` | | Westwood Online, gone |
| `SOFTWARE\Westwood\WWAudio` | | Miles settings (`WWAudio`) |

## Inside the archives

`tools/mix/mix.py summary GAME/Data`: 30 `MIX1` archives (`always.dat`,
`Always2.dat`, `always.dbs` and the 27 `.mix`) holding 18,800 files:
10,218 `.wav`, 3,991 `.w3d` (models), 3,459 `.dds`, 431 `.tga`, 426 `.txt`,
98 `.wlt`, 47 `.mp3` (music), and the levels' `.ldd`, `.lsd` and `.dep`. No
vertex or pixel shader files: whatever shaders there are, `Game.exe` holds
them.

`C&C_Glacier_Flying.mix` carries a `scripts.dll` of its own
(2,088,960 bytes, PE timestamp `0x3DC1D3A2`, November 2002, MD5
`9ca4e9bd7696fc0f09dbc56e9488af1d`), an older build than the one beside
`Game.exe`. Whether the game ever loads it (it would have to copy it out of
the archive first) is a question for Phase 3. If it does, it's one more
module to lift.

## What play doesn't need

`Renegade.exe`, `Game.dat`, `steam_api.dll`, `steam_appid.txt`,
`installScript.vdf`, `WWConfig.exe` (the settings program: it writes the
registry, which the host seeds instead), `LevelEditor/`, `RenegadeFDS/` (the
dedicated server; perhaps later), `Modding Support/`, `Manuals/`, `HTML/`,
`_CommonRedist/`, `RedistInstallers/`, `Internet/`.

## The lift

`tools/gen/analyse.py` over all six modules takes 2½ minutes (Game.exe
alone is 146 s), then `run_lift.py` takes 1¾ minutes:

| Module | Functions lifted | Errors | No terminator | EH frames with catches | setjmp sites |
|---|---|---|---|---|---|
| `game` | 31,526 | 0 | 187 | 26 (all with landing pads) | 3 |
| `scripts` | 15,990 | 0 | 69 | 10 | 0 |
| `bandtest` | 695 | 0 | 41 | 6 | 0 |
| `mss32` | 1,966 | 0 | 42 | 7 | 2 |
| `mssfast` | 558 | 0 | 23 | 2 | 0 |
| `mp3dec` | 634 | 0 | 22 | 2 | 0 |

That's 51,369 functions in 8,240,533 lines of C, across 187 files. It all
compiles (`cncr_gen`, `-O2`) in 4 min 40 s on a 10-core Apple silicon Mac,
with no function needing to be built unoptimised and no compiler process over
1.6 GB.

**Coverage.** The disassembler covers 87.9% of Game.exe's code and
89.8–96.8% of the rest. Game.exe has RTTI for only 21 classes (W3D was built
without it, so these are mostly the C++ runtime's own exception classes).
Instead, the disassembler's data scan found 15,884 functions reached only
through pointers: vtables, callbacks and the static constructor table.
`data_code_ptrs.py` adds 72 more.

**setjmp.** Game.exe and Miles each link MSVC 6's `_setjmp3` in, found by its
bytes: Game.exe's at `0x007CBFE4` (3 callers), Miles' at `0x0142FCB8` at its
lifted base (2). `run_lift.py`'s `SETJMP_FUNCTIONS` names them, and each call
gets a landing pad.

**VC6's `_EH_prolog`.** 44 of Game.exe's functions install their C++
exception frame with `mov eax, handler; call _EH_prolog` (at `0x00791474`),
which pcrecomp's `eh32.py` didn't recognise. One of those functions has a
catch block (`sub_00789D3B`, the STL string's grow-and-copy), so it got no
landing pad. pcrecomp now recognises the form on the branch
[`eh32-vc6-eh-prolog`](https://github.com/cpressland/pcrecomp/tree/eh32-vc6-eh-prolog),
proposed upstream as [sp00nznet/pcrecomp#268](https://github.com/sp00nznet/pcrecomp/pull/268), and every catch has its pad.

**Names.** `tools/gen/symbols.py` matches each function's string literals
against EA's source. It names 511 of Game.exe's functions (143 on two or
more strings), 665 of Scripts.dll's and 2 of BandTest.dll's. Methods defined
inside a class body are named without their class. The names are a work
file (`work/analysis/<module>/symbols.json`), for traces and debugging only.


## The first boot

`Game.exe` runs on the host (`src/host`): it starts, finds its display
mode in the registry, opens a Direct3D 8 device on Metal, starts Miles,
and plays both intro movies through its own main loop. 40,000 frames
(43 s, headless) ran with no fault. What it took to get there, in order:

- **Static TLS.** `Game.exe` has 8 bytes of `__declspec(thread)` data, read
  through fs:[0x2C] on the way to the front end (`sub_005D9B10`), and win32hle
  gave threads no TLS block. pcrecomp branch `win32hle-static-tls`:
  `hle_set_static_tls`, which the loader calls with the module's TLS
  directory.
- **C++ exceptions.** The C runtime is linked in, so `_CxxThrowException` is
  the game's own (`0x0079208A`, found by the `0xE06D7363` record it copies).
  It's hooked to win32hle's `hle_eh_throw` (`run_lift.py` `HOOK_FUNCTIONS`),
  from pcrecomp branch `win32hle-eh32`, which is jpog-recomp's and
  stl-recomp's win32hle eh32 work.
- **setjmp and longjmp**, linked into `Game.exe` and Miles, are hooked to
  the host's (`src/host/setjmp.c`).
- **The working folder.** The game checks it was started in its own folder
  by finding `data\always.dat` with `SearchPathA`, which win32hle hasn't got
  (`src/host/shims.c`).
- **A destructor only `atexit` knew of** (`0x006A2220`), registered with
  `push offset dtor; call _atexit` from a static constructor. Neither the
  disassembler nor `data_code_ptrs.py` sees such a function.
  `tools/gen/imm_code_ptrs.py` seeds code addresses found as immediates.
- **`LoadLibraryA("D3D8.DLL")`.** The game loads Direct3D 8 and DirectInput 8
  by name, and win32hle didn't count either as a system module. pcrecomp
  branch `win32hle-system-d3d8`.
- **SetThreadName.** Miles names its mixer thread with exception
  `0x406D1388`, which win32hle's `RaiseException` stopped on. pcrecomp branch
  `win32hle-setthreadname`.
- **`hle_screen_flip`**, which jpog's Metal Direct3D presents through, is
  only on `cpressland/pcrecomp` (stl-recomp's branch). pcrecomp branch
  `win32hle-screen-flip`.
- **Winsock.** `BandTest.dll` imports WS2_32 by ordinal, and those are
  WSOCK32's. `Game.exe` needs `__WSAFDIsSet` and `shutdown`, which win32hle
  lacks.

Each went upstream as its own pull request (sp00nznet/pcrecomp#275-#282),
and all were squashed onto pcrecomp's main on 2026-12-17. `app/pcrecomp.lock`
names upstream main again, with nothing of this project's pending.

Upstream's main brought sp00nznet/pcrecomp#286 too: disasm32's data scan
skips the PE loader tables (resources, relocations, imports), whose UTF-16
dialog text and RVAs it had read as addresses: Game.exe's catalog went from
31446 functions to 31159, the ones gone mostly starts invented in the
middle of real functions. Our own
`tools/gen/data_code_ptrs.py` read the same bytes and put some back as
run seeds (0x006D03F0 and nine more, mid-instruction), so it skips the
resource directory now as well: Game.exe's seeds went from 73 to 48 (25
from the resources, such as 0x0050004D, "MP" in UTF-16, gone), the one new
one (0x00727450) a real function start.

## The front end

With `--skip-intro` (the game's own `Options\SkipAllIntroMovies` and
`IntroMovieSkipAllowed`, which its console sets; without them the movies
can't be skipped) the game goes straight to its main menu, and draws it
whole. Two things stood in the way:

- **Miles' mixer** called routines the lift hadn't got: `Mss32.dll`'s
  hand-written `MSSMIXER` section keeps a table of 128 entry points in the
  middle of its code (`0x0143DDEA`), which the disassembler read as
  instructions. `tools/gen/imm_code_ptrs.py` now also takes a run of 16 or
  more dwords in a code section, all pointing into that section, as such a
  table, and seeds the targets no catalogued function covers: 70 in Miles.
- **The menus had no words.** W3D renders its fonts a glyph at a time with
  `ExtTextOutW` into a 24-bit DIB section and reads the pixels back, and
  win32hle's GDI couldn't draw into a 24-bit bitmap. pcrecomp branch
  `win32hle-gdi-24bpp`.

## Into a level

The front end and the tutorial needed nothing new from the host: with
scripted mouse input (`CNCR_AUTO`) a click on Single Player, then Tutorial,
loads `M00_Tutorial.mix` and runs the level with its HUD, and the mouse
turns the view. The game's pointer is its own, drawn by the game and moved
by DirectInput 8's relative counts (at twice their size), not the system's.
40,000 frames, 7½ minutes headless, ran with no fault.
`tools/test/boot.py --tutorial` checks it. [d3d8-calls.md](d3d8-calls.md)
has what the level asks of Direct3D 8.

## Playing: the keyboard and the mouse

Walking, aiming and firing need nothing new of the host: the game reads the
keyboard and the mouse through DirectInput 8, which win32hle's `dinput.c`
answers from the same input state the window messages make. In the
tutorial, holding W walks the player up to the wall below Logan, `1` draws
the Automatic Pistol (the weapon bar opens along the top), and the left
button fires it: a casing ejects and the clip goes from 12 to 11. The
bindings are the game's own (`default_input.cfg` in `always.dat`):
`FireWeaponPrimary_Primary=Left_Mouse_Button`, `MoveForward_Primary=W_Key`
and the rest. `CNCR_AUTO` gained held keys and buttons for this.

## Sound

Miles, lifted, mixes the game's sound and hands it to win32hle's
DirectSound. To hear a headless run, pcrecomp branch `win32hle-audio-tap`
gives a host every block the mixer sends out (`hle_audio_tap`), and
`src/host/audio.c` writes them to a WAV when `CNCR_WAV` names one.
`--headless` now uses SDL's dummy audio driver, which still mixes in real
time; before, headless runs played through the speakers.

- **The intro movies** (Bink, through ffmpeg) have sound all the way through.
- **The briefings between missions** (`R_L01.bik` and on, campaign.ini's
  `Movie` steps) play with their sound, drawn 4:3 in the middle of a wide
  screen (`BINKMovie` draws through `Render2DClass`, so the menus' virtual
  4:3 covers it). Before that they were stretched across it.
- **Speech.** M09's opening, recorded (`CNCR_WAV`, paced at 30 frames a
  second so the real-time mixer keeps up) and cross-correlated with each of
  the level's 70 dialogue files from always.dat (decoded by ffmpeg, 11 kHz
  mono): three lines stand out, in order and apart, `dsgn0025` at 9.7 s
  (0.59), `dsgn0030` at 15.1 s (0.46) and `dsgn0002` at 18.1 s (0.58), over
  the music; the best of the rest is 0.16.
- **The menu music** is `menu.mp3`, decoded by the lifted `Mp3dec.asi` and
  mixed by Miles. The recording, cross-correlated with ffmpeg's decoding of
  the same file, peaks at 0.96 to 1.00 at normal speed (0.29 to 0.43 at 0.9x
  and 1.1x). So the samples and the rate are both right.
- **The tutorial** (Logan, ambience, the pistol) has sound throughout, and
  the level's load is the one silent second.

`tools/test/sound.py` measures a recording half a second at a time, and
`tools/test/boot.py --sound` needs 5 seconds of sound in its run.

## In a window

Without `--headless` the game opens a window (win32hle's screen: Cocoa,
Metal, the picture scaled sharply to 1280x960 for 800x600) and paces to the
display: 58 to 60 frames a second at the menu and in the tutorial on an M1
Pro, against 88 unpaced headless in the level, so there's headroom. The
mouse is held in the picture while the game runs, as relative movement
(Ctrl+Cmd lets it go).

`--size 1280x960` renders at 1280x960 (the menu lays out larger; its fonts
keep their pixel size, as the original's do). The game saves its display
mode to its registry each run, and the player's registry (`User/`) loads
over the seeded defaults, so `--size` and `--windowed` are applied after it
(`cncr_display_override`): before, a saved 800x600 won over `--size`.

## Quitting

Quit on the main menu asks "Are you sure you want to Quit to Desktop?"; Yes
ends the game through its own shutdown, every static destructor run, to
`ExitProcess(0)`: exit 0, 4 s from start to end headless, with no fault.
Nothing needed changing. `tools/test/boot.py --quit` checks it.

Quitting from inside a level works as far as the menu: Escape opens the
EVA Data Link, its Quit asks "Are you sure you wish to quit the game?", and
Yes unloads the level and returns to the main menu (for single player
that's all `Display_End_Game_Menu` does), and that menu works: Options
opens it. [#23](https://github.com/cpressland/cncr-recomp/issues/23) took
it for dead, but the script was at fault, not the game. A menu entry takes
the mouse only inside its title's text (`MenuEntryCtrlClass`'s `Rect`,
Exit's is 350..375 across), not the whole bar drawn behind it, and the
script's pointer stopped at (348, 462), two pixels short of "Exit". On
the button-down, with no control under the pointer, `Update_Mouse_State`
drops the focus (`Set_Focus (NULL)`) and nothing is clicked.

What found it, for next time: `CNCR_AUTO`'s `count:VTABLE:N` routes the
first N slots of a vtable through counting shims, and `counts` prints and
clears them. On the fresh menu a click reached the entry's
`On_LButton_Down`/`Up`; on the returned one it reached only
`On_Kill_Focus`, so the control under the pointer was the question, and
`snap` found the cursor (`DirectInput::CursorPos`, three floats; copies at
0x0082FE80 and 0x0085DF78) outside every control's rect. `--fps N` holds a
headless run to N frames a second, as a window is held to the display, so
a headless run's timing is like a real one's.

## Linux

The same lift builds and runs on Linux, arm64, in a Podman VM (8 CPUs,
20 GB) with no GPU: `tools/linux/Containerfile` (Debian trixie) and
`tools/linux/build.sh`. Direct3D 8 draws through `d3d_vulkan.c` on Mesa's
llvmpipe (Vulkan 1.4).

- The main menu, 1,500 frames headless: about 205 a second, and the same
  frame as on the Mac.
- The tutorial with scripted input: the level, the HUD, the pistol drawn and
  fired, at about 60 frames a second in software. The same frame as on the
  Mac again.

Two things were in the way. **shaderc**: the Vulkan backend opened
`libshaderc_shared.so.1`, shaderc's own name and the Flatpak runtime's,
and Debian and Ubuntu package it as `libshaderc.so.1`. It now tries both.
**A software device**: lavapipe is used only when `CNCR_VULKAN_ANY` is set,
which `build.sh` does. Without either, the game says DirectX 8 is required,
as it does with no Direct3D. And the compile wants memory: 2 GB ran out even
at `-O1` with one job, since debug information is most of it; a Release
build at `-O2` with 8 jobs fits in 20 GB.


## The Steam Deck

On a Steam Deck (SteamOS 3.9, x86-64, 8 threads, 14 GB), in the same
container (`tools/linux/build.sh` hands it `/dev/dri`), Direct3D 8 draws on
the Deck's own GPU through Mesa's RADV: `AMD Custom GPU 0405 (RADV
VANGOGH)`, Vulkan 1.4. SteamOS has Podman and no compiler, so the build runs
in the container there too: about 45 minutes with 4 jobs at `-O2`.

- The main menu, 1,500 frames headless: about 375 a second, the same frame
  as on the Mac.
- The tutorial with scripted input: the level, the HUD, the pistol drawn and
  fired, at about 78 to 80 frames a second unpaced, so above the Deck's
  60 Hz screen.

On the Deck's screen too, in Desktop Mode (KDE Plasma on Wayland, the game
on its Xwayland): `WINDOW=1 tools/linux/build.sh` hands the container the X
socket, its cookie and PipeWire's PulseAudio socket. Full screen at 1280x800,
the panel's own size, paced to it at 60.0 frames a second, both intro movies
with their sound, and a clean exit. The movies were stretched from 4:3 to the
panel's 16:10, as the original would; since the menus' virtual 4:3 (below,
Widescreen) they are drawn in the 4:3 in the middle.

## A game controller

Renegade has no real controller support (`default_input.cfg`: "Joysticks
are not supported"; `Combat/directinput.cpp` reads one DirectInput joystick
as four directions and a few buttons, with no analogue look). So
`src/host/pad.c` turns SDL's GameController into the keys and mouse the
game's default bindings already answer, once a game frame, as tpw-recomp's
pad.c does: the left stick W A S D, the right stick the mouse on a curve,
the triggers the mouse buttons, the buttons the game's keys. In the
tutorial, with a virtual controller (`CNCR_VPAD`), the left stick walks the
player to the wall, the right stick turns the view, and RT fires the pistol;
`tools/test/boot.py --pad` checks it.

Two things learnt doing so:

- **Once a frame, not once a pump.** win32hle pumps the screen at every
  `PeekMessageA`, and the game's message loop peeks until the queue is
  empty. Input made at every pump (a stick held over, so the mouse moving
  every time) kept the queue from ever emptying: the game stalled at the
  first held stick.
- **A Steam Deck's controls**, for a program Steam didn't start, are Steam's
  virtual Xbox 360 pad (`28de:11ff`, "Steam Virtual Gamepad"), which SDL hides
  unless `SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD` is set. pad.c sets
  it (at default priority, so a player's own setting wins), and
  `tools/linux/build.sh` hands the container the pads this user can open. On
  the Deck the game then finds "Steam Virtual Gamepad".

Played by hand on the Deck's own screen (Desktop Mode, the menus and the
tutorial): the sticks, triggers and buttons all do what the table says. The
trackpads move the pointer too: that's Steam's desktop controller layout,
which keeps running beside a program Steam didn't start.

Not tried yet: Game Mode (gamescope), where Steam's layout for the game
would replace the desktop one, and the Flatpak. A windowed run
on a Deck whose screen is asleep waits for it to wake: presentation is paced
by the display.

## The campaign

`tools/test/campaign.py` starts each mission by the menus (Single Player,
Campaign, Recruit) from a scratch game folder whose `Data/campaign.ini` has
the game's own file with `[Campaign]` cut to `0=Level MXX.mix`, `1=Score`.
Renegade has no command line for a map, and `CampaignManager::Continue`
walks that list, so this is the way in with nothing patched. The game
reads a loose file in Data before its archives.

First run (2026-12-13, pcrecomp 84f4581, macOS, Metal), 6,000 frames into
each: M13 (the prologue: its opening cinematic), M01–M11 all load, show
the HUD and run with no fault, 26–49 s each headless.

M11's first view has floating squares of grey noise and striped panels that
looked like broken textures ([#31](https://github.com/cpressland/cncr-recomp/issues/31)).
They are the art: bisecting the frame's draws (`CNCR_DRAWSKIP`) found them
in 14 draws with the game's one A1R5G5B5 texture, scrolled by a texture
transform, and that texture (`CNCR_TEXDUMP`) is `atr_scrnstat_c.tga` from
always.dat to the byte: a monitor's static.

### Reference frames

`campaign.py --refs DIR` compares the main menu and each mission's frame
250 frames after the click (just into the level) with a reference. For that
a run has to draw the same frames each time, and with the wall clock it
didn't: two runs of M01 differed in 5% of their pixels. `CNCR_CLOCK=FPS`
(`src/host/game.c`) answers `timeGetTime`, `GetTickCount` and
`QueryPerformanceCounter` from a clock that moves 1/FPS of a second each
Present, and a microsecond each read on the game's own thread (so a wait for
the clock to move ends; reads from Miles' and the timers' threads, as many
as the host schedules, don't move it). Then M01 matches to the pixel. What
is left is the sound: Miles mixes in real time, and a cutscene's pace, an
alarm light's phase or an enemy's choice follow it, so later in a level runs
part (M11's player killed in one run at 6,000 frames, not the other). Just
into the level, ten missions match within 0.2% of their pixels and M07 and
M11 within 4%; M03 now and then catches a flash of lightning. So a frame
passes within 1% (M07 6%, M11 4%), a mission that doesn't is run once more,
and dropping ten draws of a frame (`CNCR_DRAWSKIP=60-70`) fails M01 and M09
both times.

## Widescreen

Renegade was made for 4:3, and a wider mode goes wrong three ways:
- **The 3D view is stretched.** WW3D's `CameraClass::Set_View_Plane(hfov, vfov)` (0x00555110) with
  vfov −1 takes the height from the camera's aspect ratio, 4:3 from its
  constructor whatever the screen.
- **The main menu loses its foot and logo.** Its bars and logo are a 3D
  backdrop, and 0x004F82D0 gives its camera 45° across and 45° × h/w up,
  so a wide screen cuts the height.
- **Loading-screen text misses its art.** campaign.ini places it in
  640×480, scaled by x × Right/640, while the art is a 4:3 model in the
  middle (fixed by the menus' virtual 4:3, below).

`src/host/widescreen.c` replaces 0x00555110 (HOOK_FUNCTIONS). On a display
wider than 4:3 those two kinds of call keep their 4:3 vertical view and
widen the horizontal (hor+); any other call, such as a camera fitted to a
dialog control's own rectangle, is unchanged. The frustum the game culls
with is the same plane, so nothing pops at the edges.

Checked at 1720×720, headless and on a 3440×1440 display:
- the main menu whole;
- M01's loading screen with every line on its panel;
- the tutorial in proportion, with Logan's name tag over him.

### Menus at a virtual 4:3

The WWUI dialogs lay themselves out in `Render2DClass::ScreenResolution`
(0x008305C0), scaling their 640x480 layouts to it, and clamp the cursor
to it; each 2D renderer maps it to the device with `Set_Coordinate_Range`,
and `Render2DClass::Render` (0x00534FC0) draws to a viewport over the whole
device. Laid out to a wide screen they spread past their 4:3 art (Single
Player's Back, the main menu's entries off their bars, the pause menu).

`widescreen.c` hooks `Render2DClass::Set_Screen_Resolution` (0x00532900)
so the game sees a virtual 4:3 screen (the device's height over a whole
number, about 600 lines or more), and a patch in `Render2DClass::Render`
(0x00535549) moves its viewport to the largest 4:3 in the device's middle.
So every menu, the loading screens and the in-game dialogs are drawn as at
4:3, scaled up; the hor+ backdrop camera's middle is the same 4:3.

The HUD stays at the device's size: its corners and its name tags and
target boxes (3D points projected to the screen) are the display's. Patches
set the device's rectangle around the calls of `HUDClass::Init`, `Think`
and `Render` (with `ScreenFadeManager::Render`, so fades and the cinematic
letterbox cover the screen), `RadarManager::Init`'s `Set_Coordinate_Range`,
and `MultiHUDClass::Think` and `Render` (names over players, skirmish).

The reticle is a quad 0.1 x 0.133 in clip space, round only at 4:3; the
quads for it and its hit marker (0x006AE553, 0x006AE61F) are narrowed by
(4/3) / the device's aspect.

Sources: EA's released source (`work/CnC_Renegade`, GPL) names these;
`wwui/dialogbase.cpp`, `wwui/screencursor.cpp`, `ww3d2/render2d.cpp`,
`Combat/combat.cpp`, `Combat/hud.cpp`.

## Field of view and frame rate (F10)

Every combat camera's view comes from CCameraClass (Combat/ccamera.cpp),
which calls CameraClass::Set_View_Plane(hfov, -1) from three places:
CCameraClass::Apply, `Set_View_Plane(profile.FOV)` at 0x006DD77A, for play;
and two copies of Use_Host_Model's, at 0x006DCE2E and 0x006DD062, for
cutscenes (a host model's CAMERA bone, 75 degrees unless cinematic sniping).
The constructor's 90 degrees (0x006DBC68) is replaced before it is seen.
The FOVs are the profiles' in cameras.ini (always.dat): First_Person 70,
Default and Normal 75, most vehicles 85, the Mammoth 89, Sniper 4 (a scope
zooms between its own and that by Set_Zoom).

settings.c's field of view is a ratio on the half-width, tan(F/2) /
tan(35 degrees), applied in widescreen.c's Set_View_Plane only while
Apply's call is in progress (PATCHES at 0x006DD778 and 0x006DD77A set and
clear the flag). A camera asking for 65 degrees or more takes the whole
ratio, 40 or less none, so a scope's zoom is the game's and zooming in
moves smoothly; cutscenes, never in Apply, keep their framing. Checked in
the tutorial at 70 and 100: more of the base in view, the reticle and the
name tags still on the target.

The frame rate: the game has no limiter of its own (mainloop.cpp sleeps
only as a dedicated server) and moves by the time between frames
(TimeManager::Update_Frame_Time, in whole milliseconds, a frame counted as
a fifth of a second at most: SLOWEST_FPS 5), so a faster frame rate is the same game.
win32hle's presenter paces flips to near 60 a second by default
(HLE_MAX_FPS, read once at the first flip); settings.c sets it from
cncr.ini before then, 60 or 0 for the display's refresh. Past the
refresh it would draw frames no one sees, and the millisecond clock makes
frames of a few milliseconds uneven, so the display's refresh is the most.
