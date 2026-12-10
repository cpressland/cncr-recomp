"""The modules lifted, where each is mapped, and which build of each.

Bases are fixed (a lifted module's code names its own addresses) and must
not overlap. Game.exe keeps its own: it has no relocations, and occupies
0x00400000 to 0x0091B000. Every other module moves (tools/gen/rebase.py) to
a slot of its own from 0x01000000, above the game's image and below
0x10000000, where win32hle puts the guest's heap, so the host can map every
module before the first allocation:

- Scripts.dll and BandTest.dll both want 0x10000000 (the heap's place);
- Miles (Mss32.dll, 0x21100000) and the two of its providers the game uses,
  Mssfast.m3d (software 3D) and Mp3dec.asi (MP3), want their own high bases.
  The hardware providers (Mssds3dh, Mssa3d, Msseax, Msseax2) are not
  lifted: the host tells Miles they are not there (docs/PLAN.md, Phase 5).

Scripts.dll is loaded by the game with LoadLibrary as a level starts, and
Miles loads its providers itself as it starts: ON_DEMAND. binkw32.dll is
not lifted; the host answers its calls (pcrecomp's bink.c on ffmpeg).

    .venv/bin/python -I tools/gen/modules.py            # the table, checked on its own
    .venv/bin/python -I tools/gen/modules.py GAME       # and against a game folder
"""
import os
import sys

# name, file in the game folder (/ between folders), base, SizeOfImage,
# PE timestamp of the build supported (Steam build 17427416)
MODULES = (
    # The game: Westwood's 1.037, MSVC 6, C runtime linked in
    ('game',     'Game.exe',     0x00400000, 0x0051B000, 0x39363931),
    # Mission and object scripts, as EA rebuilt them for Steam (Feb 2025)
    ('scripts',  'Scripts.dll',  0x01000000, 0x00235000, 0x67B4CEF3),
    # The multiplayer bandwidth test (Feb 2025)
    ('bandtest', 'BandTest.dll', 0x01300000, 0x0001B000, 0x67B4CBAC),
    # RAD's Miles Sound System 6.1c and its software providers (Dec 2001)
    ('mss32',    'Mss32.dll',    0x01400000, 0x0005F000, 0x3C1B965C),
    ('mssfast',  'Mssfast.m3d',  0x01500000, 0x00016000, 0x3C1B9719),
    ('mp3dec',   'Mp3dec.asi',   0x01600000, 0x0002A000, 0x3C1B97A9),
)

# Modules loaded with LoadLibrary rather than at the start.
ON_DEMAND = {'scripts', 'mssfast', 'mp3dec'}

LOWEST, HEAP = 0x00400000, 0x10000000


def by_name(name):
    for m in MODULES:
        if m[0] == name:
            return m
    raise KeyError(name)


def check(game=None):
    """No two modules overlap, each fits below the heap, and (given a game
    folder) each file there is the build this table describes."""
    spans = sorted((base, base + size, name) for name, _, base, size, _ in MODULES)
    for (_, a1, an), (b0, _, bn) in zip(spans, spans[1:]):
        if a1 > b0:
            raise SystemExit(f'{an} overlaps {bn}')
    if spans[0][0] < LOWEST or spans[-1][1] > HEAP:
        raise SystemExit(f'outside 0x{LOWEST:08X}..0x{HEAP:08X}')
    if game:
        import pefile
        for name, file, _, size, stamp in MODULES:
            pe = pefile.PE(os.path.join(game, file), fast_load=True)
            got = (pe.OPTIONAL_HEADER.SizeOfImage, pe.FILE_HEADER.TimeDateStamp)
            if got != (size, stamp):
                raise SystemExit(f'{file}: size 0x{got[0]:X}, stamp 0x{got[1]:08X}; '
                                 f'this project lifts size 0x{size:X}, stamp 0x{stamp:08X}')
    print(f'{len(MODULES)} modules, no overlaps, 0x{spans[0][0]:08X}..0x{spans[-1][1]:08X}'
          + (f', all as in {game}' if game else ''))


if __name__ == '__main__':
    check(sys.argv[1] if len(sys.argv) > 1 else None)
