"""Game.exe starts and its main loop keeps going; or it reaches a level.

Runs the host headless for N frames (default 3000) and passes if it exits 0
having shown them all, and the last frame (saved with --shot) isn't blank.
--tutorial skips the intros, clicks Single Player, then Tutorial, with
scripted input (CNCR_AUTO), and checks the last frame in the level (default
6000 frames: the level is in by about 4500). --sound records what the run
played (CNCR_WAV) and also needs 5 s of it louder than -50 dBFS
(tools/test/sound.py); it goes into the tutorial, since a plain boot,
unpaced, is over in a few seconds. --quit clicks Quit, then Yes, and passes if the game
ends itself, exit 0, before FRAMES (default 6000) would stop it. --pad goes
into the tutorial and plays it with a virtual controller (CNCR_VPAD): walk
with the left stick, look with the right, fire with RT; the run must reach
its last frame (a stick held once stalled the game's message loop). Needs
the game folder and a built host, so it runs here, not in CI. The game runs
from a scratch folder that links GAME, so what it writes (its settings, the
registry, saves) goes to a scratch User/, never the player's.

    python3 -I tools/test/boot.py build-macos/cncr GAME [FRAMES] [--tutorial] [--sound] [--quit] [--pad]
"""
import os
import struct
import subprocess
import sys
import tempfile
import time

# From the main menu at 800x600 (--size: the game keeps the last mode it
# ran in, and the clicks are where 800x600 puts the buttons), the pointer
# starting at the top left: the
# game draws its own, moved by DirectInput's relative counts, at twice them.
TUTORIAL = '1500:move:150:78,1600:click,3000:move:-20:-4,3100:click'
QUIT = '1500:move:175:237,1600:click,2400:move:-17:-75,2500:click'      # Quit, then the dialog's Yes
PAD = TUTORIAL + ',7300:1'                                              # ...and draw the pistol
VPAD = '6000 ly -1\n7000 ly 0\n7600 rt 1\n7700 rt 0\n7720 rx 0.8\n7820 rx 0\n'   # walk, fire, look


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
    tutorial, sound, quit_, pad = '--tutorial' in argv, '--sound' in argv, '--quit' in argv, '--pad' in argv
    argv = [a for a in argv if a not in ('--tutorial', '--sound', '--quit', '--pad')]
    host, game = os.path.abspath(argv[0]), argv[1]
    tutorial = tutorial or pad or sound    # a plain boot is over in a few seconds: too little to hear
    frames = int(argv[2]) if len(argv) > 2 else 8000 if pad else 6000 if tutorial or quit_ else 3000
    env = dict(os.environ)
    if tutorial or quit_:
        env['CNCR_AUTO'] = QUIT if quit_ else PAD if pad else TUTORIAL
    with tempfile.TemporaryDirectory() as t:
        shot, wav = os.path.join(t, 'last.bmp'), os.path.join(t, 'sound.wav')
        if sound:
            env['CNCR_WAV'] = wav
        if pad:
            env['CNCR_VPAD'] = os.path.join(t, 'vpad.txt')
            with open(env['CNCR_VPAD'], 'w') as f:
                f.write(VPAD)
        start = time.time()
        # A folder of links to GAME's files, not a link to GAME: the host
        # takes the game folder's real path and writes to its ../User.
        linked = os.path.join(t, 'root', 'game')
        os.makedirs(linked)
        for name in os.listdir(game):
            os.symlink(os.path.join(os.path.abspath(game), name), os.path.join(linked, name))
        r = subprocess.run([host, '--game', linked, '--run', '--headless', '--windowed', '--size', '800x600',
                            '--frames', str(frames),
                            '--shot', shot] + (['--skip-intro'] if tutorial or quit_ else []),
                           capture_output=True, text=True, timeout=900, env=env)
        took = time.time() - start
        log = r.stdout + r.stderr
        done = f'[game] {frames} frames; exiting 0' in log
        if quit_:
            if r.returncode == 0 and not done and 'ExitProcess(0)' in log:
                print(f'ok: quit from the menu, exit 0, in {took:.1f} s')
                return
            print(log[-3000:])
            raise SystemExit(f'FAIL: exit {r.returncode}, {"ran out its frames" if done else "did not end by ExitProcess(0)"}')
        if r.returncode != 0 or not done:
            print(log[-3000:])
            raise SystemExit(f'FAIL: exit {r.returncode}, {"all" if done else "not all"} {frames} frames shown')
        lit, total = bmp_lit(shot)
        heard = ''
        if sound:
            s = subprocess.run([sys.executable, '-I', os.path.join(os.path.dirname(__file__), 'sound.py'), wav,
                                '--min-seconds', '5'], capture_output=True, text=True)
            if s.returncode:
                print(s.stdout[-2000:])
                raise SystemExit(f'FAIL: {s.stderr.strip() or "too little sound"}')
            heard = ', ' + s.stdout.strip().splitlines()[-1]
    if lit < total // 100:
        raise SystemExit(f'FAIL: the last frame is blank ({lit} of {total} pixels lit)')
    print(f'ok: {frames} frames in {took:.1f} s, the last {100 * lit // total}% lit{heard}')


if __name__ == '__main__':
    main(sys.argv[1:])
