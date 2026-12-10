"""Phase 3's check: Game.exe starts and its main loop keeps going.

Runs the host headless for N frames (default 3000) and passes if it exits 0
having shown them all, and the last frame (saved with --shot) isn't blank.
Needs the game folder and a built host, so it runs here, not in CI.

    python3 -I tools/test/boot.py build-macos/cncr GAME [FRAMES]
"""
import os
import struct
import subprocess
import sys
import tempfile
import time


def bmp_lit(path):
    """How many of a 24-bit BMP's pixels are other than black."""
    with open(path, 'rb') as f:
        data = f.read()
    off, w, h, bpp = struct.unpack_from('<I', data, 10)[0], *struct.unpack_from('<iiH', data, 18)[:2], \
        struct.unpack_from('<H', data, 28)[0]
    if bpp != 24:
        raise SystemExit(f'{path}: {bpp}-bit, not 24')
    row = (w * 3 + 3) & ~3
    lit = 0
    for y in range(abs(h)):
        line = data[off + y * row:off + y * row + w * 3]
        lit += sum(1 for x in range(0, len(line), 3) if line[x] | line[x + 1] | line[x + 2] > 8)
    return lit, w * abs(h)


def main(argv):
    if len(argv) < 2:
        raise SystemExit(__doc__)
    host, game = os.path.abspath(argv[0]), argv[1]
    frames = int(argv[2]) if len(argv) > 2 else 3000
    with tempfile.TemporaryDirectory() as t:
        shot = os.path.join(t, 'last.bmp')
        start = time.time()
        r = subprocess.run([host, '--game', game, '--run', '--headless', '--windowed', '--frames', str(frames),
                            '--shot', shot], capture_output=True, text=True, timeout=600)
        took = time.time() - start
        log = r.stdout + r.stderr
        done = f'[game] {frames} frames; exiting 0' in log
        if r.returncode != 0 or not done:
            print(log[-3000:])
            raise SystemExit(f'FAIL: exit {r.returncode}, {"all" if done else "not all"} {frames} frames shown')
        lit, total = bmp_lit(shot)
    if lit < total // 100:
        raise SystemExit(f'FAIL: the last frame is blank ({lit} of {total} pixels lit)')
    print(f'ok: {frames} frames in {took:.1f} s, the last {100 * lit // total}% lit')


if __name__ == '__main__':
    main(sys.argv[1:])
