"""Each campaign mission loads and runs, headless, with no fault, and draws
what it drew before.

    .venv/bin/python -I tools/test/campaign.py HOST GAME [MISSION ...] [--frames N] [--shots DIR]
                                               [--refs DIR [--update-refs]] [--verbose]

MISSION is a map's name without .mix (M13, the prologue, and M01-M11; the
game has no M12), all of them by default. For each, the game is run from a
scratch folder that links every file of GAME, plus one of its own:
Data/campaign.ini, the game's (from always.dat) with its [Campaign] list cut
to that one level. The game reads a loose file in Data before its archives,
so New Campaign on the Single Player menu starts the mission asked for.
Scripted input (CNCR_AUTO) clicks there; then the mission runs for N frames
(default 3000; 250 with --refs, just after the level appears) past the point
it was asked for, and passes if the run ends by --frames with exit 0 and the
last frame isn't blank. Nothing in GAME is changed.

The game's clocks run on frames (CNCR_CLOCK=30), so a run is the same each
time up to the sound, which plays in real time (a few cutscene and alarm
light frames apart, later in a level). --refs DIR compares the main menu
(MENU.bmp) and each mission's last frame with DIR's: a frame passes if no
more than 1% of its pixels differ by more than 24 of 255 in a channel (6% in
M07 and 4% in M11, whose lights and smoke drift with the sound's time).
Dropping ten of a frame's draws (CNCR_DRAWSKIP) fails it. A mission unlike
its reference is run once more, and passes if that run matches: a flash of
lightning can catch one run, and a fault in the drawing fails both. A
missing reference is written; --update-refs writes them all. References are
made from the game's own pictures, so they stay out of the repository
(work/refs, say).
"""
import os
import shutil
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
MENU_FRAME = 1400       # the main menu, still, before the first click
DIFF_LIMIT = 24         # a pixel differs if a channel is more than this apart
DIFF_SHARE = 1.0        # ...and a frame fails if more than this % of them do,
DIFF_SHARE_OF = {'M07': 6.0, 'M11': 4.0}   # or this: light and smoke that keep the sound's time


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


def bmp_rows(path):
    with open(path, 'rb') as f:
        data = f.read()
    off, w, h = struct.unpack_from('<I', data, 10)[0], *struct.unpack_from('<ii', data, 18)
    step = struct.unpack_from('<H', data, 28)[0] // 8
    row = (w * step + 3) & ~3
    return w, abs(h), step, [data[off + y * row:off + y * row + w * step] for y in range(abs(h))]


def bmp_diff(a, b):
    """The share (%) of pixels a channel of which differs by more than DIFF_LIMIT."""
    wa, ha, sa, ra = bmp_rows(a)
    wb, hb, sb, rb = bmp_rows(b)
    if (wa, ha) != (wb, hb):
        return 100.0
    big = 0
    for la, lb in zip(ra, rb):
        if la == lb:
            continue
        for x in range(wa):
            i, j = x * sa, x * sb
            if abs(la[i] - lb[j]) > DIFF_LIMIT or abs(la[i + 1] - lb[j + 1]) > DIFF_LIMIT or \
                    abs(la[i + 2] - lb[j + 2]) > DIFF_LIMIT:
                big += 1
    return 100.0 * big / (wa * ha)


def against_ref(shot, refs, name, update):
    """(fails, how far) for shot against refs/name.bmp, written if missing or update."""
    ref = os.path.join(refs, f'{name}.bmp')
    if update or not os.path.exists(ref):
        shutil.copyfile(shot, ref)
        return False, f'{name} written'
    d = bmp_diff(shot, ref)
    return d > DIFF_SHARE_OF.get(name, DIFF_SHARE), f'{name} {d:.1f}% unlike'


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


def run(host, game, mission, frames, shots, extra=(), refs=None, update=False, menu=False):
    ini = one_level(campaign_ini(game), mission)
    with tempfile.TemporaryDirectory() as t:
        g = os.path.join(t, 'game')
        os.mkdir(g)
        scratch_game(game, g, ini)
        shot = os.path.join(shots, f'{mission}.bmp') if shots else os.path.join(t, 'last.bmp')
        auto = START.format(new=NEW, diff=DIFF)
        menu_shot = os.path.join(t, 'menu.bmp')
        if menu:
            auto = f'{MENU_FRAME}:shot:{menu_shot},' + auto
        env = dict(os.environ, CNCR_AUTO=auto)
        env.setdefault('CNCR_CLOCK', '30')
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
        seen = ''
        if refs:
            checks = ([against_ref(menu_shot, refs, 'MENU', update)] if menu else []) + \
                [against_ref(shot, refs, mission, update)]
            seen = ', ' + ', '.join(w for _, w in checks)
            if any(bad for bad, _ in checks):
                return False, f'against the references in {refs}' + seen
        return True, f'{total} frames in {took:.0f} s, the last {100 * lit // px}% lit' + seen


def main(argv):
    frames, shots, refs = None, None, None
    update = '--update-refs' in argv
    argv = [a for a in argv if a != '--update-refs']
    if '--refs' in argv:
        i = argv.index('--refs')
        refs = os.path.abspath(argv[i + 1])
        os.makedirs(refs, exist_ok=True)
        del argv[i:i + 2]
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
    if frames is None:
        frames = 250 if refs else 3000
    host, game = os.path.abspath(argv[0]), os.path.abspath(argv[1])
    missions = [m.upper() for m in argv[2:]] or MISSIONS
    failed = []
    for m in missions:
        ok, what = run(host, game, m, frames, shots, extra, refs, update, menu=refs is not None and m == missions[0])
        if not ok and refs and what.startswith('against'):
            # Once more: a flash of lightning or a light in step with the
            # sound can catch one run; a fault in the drawing fails both.
            ok, again = run(host, game, m, frames, shots, extra, refs, False, menu=m == missions[0])
            what = (again + ', the second run' if ok else what + '; again: ' + again.split(', ', 1)[1])
        print(f'{m}: {"ok" if ok else "FAIL"}: {what}', flush=True)
        if not ok:
            failed.append(m)
    if failed:
        raise SystemExit(f'FAIL: {", ".join(failed)}')
    print(f'ok: {len(missions)} missions')


if __name__ == '__main__':
    main(sys.argv[1:])
