"""Each campaign mission loads and runs, headless, with no fault.

    .venv/bin/python -I tools/test/campaign.py HOST GAME [MISSION ...] [--frames N] [--shots DIR] [--verbose]

MISSION is a map's name without .mix (M13, the prologue, and M01-M11; the
game has no M12), all of them by default. For each, the game is run from a
scratch folder that links every file of GAME, plus one of its own:
Data/campaign.ini, the game's (from always.dat) with its [Campaign] list cut
to that one level. The game reads a loose file in Data before its archives,
so New Campaign on the Single Player menu starts the mission asked for.
Scripted input (CNCR_AUTO) clicks there; then the mission runs for N frames
(default 3000) past the point it was asked for, and passes if the run ends
by --frames with exit 0 and the last frame isn't blank. Nothing in GAME is
changed.
"""
import os
import struct
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'mix'))
from mix import Mix  # noqa: E402

MISSIONS = ['M13'] + [f'M{n:02d}' for n in range(1, 12)]

# From the main menu at 800x600, the pointer starting at the top left
# (DirectInput counts, drawn at twice them; aim at a button's text, the
# only part of it that takes the mouse): Single Player, New Campaign, then
# Recruit, the first difficulty.
START = '1500:move:150:78,1600:click,{new},{diff}'
NEW = '3000:move:-21:36,3100:click'
DIFF = '4500:move:70:-42,4600:click'
LOAD_FRAME = 4600


def campaign_ini(game):
    """The game's own campaign.ini, from always.dat."""
    m = Mix(os.path.join(game, 'Data', 'always.dat'))
    try:
        e = m.match('campaign.ini')
        if not e:
            raise SystemExit('campaign.ini is not in always.dat')
        return m.read(e[0]).decode('latin-1')
    finally:
        m.close()


def one_level(ini, mission):
    """ini with its [Campaign] section only `Level MISSION.mix`, then Score."""
    out, skip = [], False
    for line in ini.splitlines():
        s = line.strip()
        if s.startswith('['):
            skip = s.lower() == '[campaign]'
            if skip:
                out += ['[Campaign]', f'0=Level {mission}.mix', '1=Score ', '']
                continue
        if not skip:
            out.append(line)
    return '\r\n'.join(out) + '\r\n'


def scratch_game(game, dest, ini):
    """dest: every file of game linked, Data a folder of links plus campaign.ini."""
    for name in os.listdir(game):
        if name.lower() != 'data':
            os.symlink(os.path.join(game, name), os.path.join(dest, name))
    data = os.path.join(dest, 'Data')
    os.mkdir(data)
    for name in os.listdir(os.path.join(game, 'Data')):
        if name.lower() != 'campaign.ini':
            os.symlink(os.path.join(game, 'Data', name), os.path.join(data, name))
    with open(os.path.join(data, 'campaign.ini'), 'w', newline='') as f:
        f.write(ini)


def bmp_lit(path):
    with open(path, 'rb') as f:
        data = f.read()
    off, w, h, bpp = struct.unpack_from('<I', data, 10)[0], *struct.unpack_from('<iiH', data, 18)[:2], \
        struct.unpack_from('<H', data, 28)[0]
    row = (w * bpp // 8 + 3) & ~3
    step = bpp // 8
    lit = 0
    for y in range(abs(h)):
        line = data[off + y * row:off + y * row + w * step]
        lit += sum(1 for x in range(0, len(line), step) if line[x] | line[x + 1] | line[x + 2] > 8)
    return lit, w * abs(h)


def run(host, game, mission, frames, shots, extra=()):
    ini = one_level(campaign_ini(game), mission)
    with tempfile.TemporaryDirectory() as t:
        g = os.path.join(t, 'game')
        os.mkdir(g)
        scratch_game(game, g, ini)
        shot = os.path.join(shots, f'{mission}.bmp') if shots else os.path.join(t, 'last.bmp')
        env = dict(os.environ, CNCR_AUTO=START.format(new=NEW, diff=DIFF))
        total = LOAD_FRAME + frames
        start = time.time()
        r = subprocess.run([host, '--game', g, '--run', '--headless', '--windowed', '--size', '800x600',
                            '--skip-intro', '--frames', str(total), '--shot', shot] + list(extra),
                           capture_output=True, text=True, timeout=1800, env=env)
        took = time.time() - start
        log = r.stdout + r.stderr
        if shots:
            with open(os.path.join(shots, f'{mission}.log'), 'w') as f:
                f.write(log)
        done = f'[game] {total} frames; exiting 0' in log
        if r.returncode != 0 or not done:
            tail = '\n'.join(log.splitlines()[-25:])
            return False, f'exit {r.returncode}, {"all" if done else "not all"} {total} frames shown\n{tail}'
        lit, px = bmp_lit(shot)
        if lit < px // 100:
            return False, f'the last frame is blank ({lit} of {px} pixels lit)'
        return True, f'{total} frames in {took:.0f} s, the last {100 * lit // px}% lit'


def main(argv):
    frames, shots = 3000, None
    if '--frames' in argv:
        i = argv.index('--frames')
        frames = int(argv[i + 1])
        del argv[i:i + 2]
    if '--shots' in argv:
        i = argv.index('--shots')
        shots = os.path.abspath(argv[i + 1])
        os.makedirs(shots, exist_ok=True)
        del argv[i:i + 2]
    extra = [a for a in argv if a == '--verbose']          # passed to the host
    argv = [a for a in argv if a != '--verbose']
    if len(argv) < 2:
        raise SystemExit(__doc__)
    host, game = os.path.abspath(argv[0]), os.path.abspath(argv[1])
    missions = [m.upper() for m in argv[2:]] or MISSIONS
    failed = []
    for m in missions:
        ok, what = run(host, game, m, frames, shots, extra)
        print(f'{m}: {"ok" if ok else "FAIL"}: {what}', flush=True)
        if not ok:
            failed.append(m)
    if failed:
        raise SystemExit(f'FAIL: {", ".join(failed)}')
    print(f'ok: {len(missions)} missions')


if __name__ == '__main__':
    main(sys.argv[1:])
