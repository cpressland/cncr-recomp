"""From the player's Steam copy of Renegade to the game's folder, in one go.

    .venv/bin/python -I tools/install/install.py                   # Steam's own install, found
    .venv/bin/python -I tools/install/install.py --steam DIR       # an install folder
    .venv/bin/python -I tools/install/install.py --steamcmd NAME   # fetch it first, as Steam user NAME

Into one folder (by default where the app will look: the Mac's Application
Support, or $XDG_DATA_HOME on Linux):

    game/            the files play needs (tools/install/manifest.py), each
                     checked against the build's manifest
    install.json     what each part was made from

The Steam install is only read, never changed: the game writes its saves
and settings into its own folder, so it gets a copy. On a Mac the copy is an
APFS clone where the two folders share a volume (`cp -c`), which takes no
space and no time; elsewhere it is a plain copy.

`--steamcmd NAME` runs Valve's steamcmd with the player's own account (it
asks for the password and the Steam Guard code itself) to fetch the Windows
build into `--steamcmd-dir` first. Nothing else downloads anything.

Run again, it redoes only what is out of date: the game folder is redone
when the build's manifest changes (a new build, or a file added to the
selection) or the folder is gone. --status says what a run would redo, as
JSON. The analysis, the lift and the compile join these steps in later
phases (docs/PLAN.md).

Progress goes to stdout as plain lines; `@step i n title`, `@progress
fraction` and `@error text` lines are for a front end to show (stl-recomp's
convention).
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import steam  # noqa: E402

if sys.platform == 'darwin':
    DEFAULT_DEST = os.path.expanduser('~/Library/Application Support/CnC Renegade')
else:
    DEFAULT_DEST = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'),
                                'cnc-renegade')
DEFAULT_STEAMCMD_DIR = os.path.expanduser('~/Games/CnCRenegade')

# Bumped when what the game folder step does changes, so every install redoes it.
GAME_VERSION = 1


def say(*a):
    print(*a, flush=True)


class Failure(Exception):
    pass


def clone(src, dst):
    """Copy one file: an APFS clone where it can be, else a copy."""
    if sys.platform == 'darwin':
        if subprocess.run(['cp', '-c', src, dst], capture_output=True).returncode == 0:
            return
    shutil.copyfile(src, dst)


class Install:
    def __init__(self, a):
        self.a = a
        self.dest = os.path.abspath(a.dest)
        self.game = os.path.join(self.dest, 'game')
        self.state_path = os.path.join(self.dest, 'install.json')
        try:
            with open(self.state_path) as f:
                self.state = json.load(f)
        except (OSError, ValueError):
            self.state = {}

    # ---- the source -----------------------------------------------------
    def source(self):
        """The Steam install to read: --steam, else the one Steam has."""
        if self.a.steam:
            info = steam.describe(self.a.steam)
            if not info:
                raise Failure(f'{self.a.steam}: no Game.exe there: not an install of Renegade')
            return info
        found = steam.find()
        if not found:
            raise Failure('no Steam install of Renegade found: give its folder with --steam DIR '
                          '(README.md: Getting the game)')
        if len(found) > 1:
            say('Steam has more than one install; using the first:', *[f['path'] for f in found])
        return found[0]

    def steamcmd(self):
        exe = shutil.which('steamcmd') or shutil.which('steamcmd.sh')
        if not exe:
            raise Failure('no steamcmd on PATH (README.md: Getting the game)')
        out = os.path.abspath(self.a.steamcmd_dir)
        say(f'@step 0 2 Downloading Renegade with steamcmd, as {self.a.steamcmd}')
        r = subprocess.run([exe, '+@sSteamCmdForcePlatformType', 'windows', '+force_install_dir', out,
                            '+login', self.a.steamcmd, '+app_update', str(steam.APPID), 'validate', '+quit'])
        if r.returncode != 0 or not steam.describe(out):
            raise Failure(f'steamcmd did not install Renegade into {out} (exit {r.returncode})')
        self.a.steam = out

    def build_manifest(self, info):
        m = manifest.load(info['buildid']) if info['buildid'] else None
        if m is None:
            raise Failure(f'{info["path"]}: Steam build {info["buildid"] or "unknown"}; this project knows '
                          f'build {", ".join(manifest.builds())}. Update the game in Steam (or with '
                          f'steamcmd ... validate), or, if Steam has moved on, see tools/install/manifest.py')
        return m

    # ---- the steps -------------------------------------------------------
    def keys(self, m):
        """What each step is made from: a step whose key changed is redone."""
        h = hashlib.sha1(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16]
        return {'game': f'{GAME_VERSION}:{m["buildid"]}:{h}'}

    def stale(self, keys):
        done = self.state.get('steps', {})
        out = []
        if done.get('game') != keys['game'] or not os.path.exists(os.path.join(self.game, 'Game.exe')):
            out.append('game')
        return out

    def save_state(self):
        os.makedirs(self.dest, exist_ok=True)
        tmp = self.state_path + '.tmp'
        with open(tmp, 'w') as f:
            json.dump(self.state, f, indent=1, sort_keys=True)
        os.replace(tmp, self.state_path)

    def check(self, src, m):
        """Every file the build has, in src, with its size and MD5."""
        files = m['files']
        total = sum(size for size, _ in files.values())
        done, bad = 0, []

        def progress(n):
            nonlocal done
            done += n
            say(f'@progress {done / total:.3f}')
        for rel, (size, want) in files.items():
            path = os.path.join(src, *rel.split('/'))
            if not os.path.isfile(path):
                bad.append(f'{rel}: missing')
            elif os.path.getsize(path) != size:
                bad.append(f'{rel}: {os.path.getsize(path)} bytes, not {size}')
                done += size
            elif manifest.md5(path, progress) != want:
                bad.append(f'{rel}: not the file this build has')
        if bad:
            raise Failure(f'{src} is not a whole install of build {m["buildid"]} '
                          f'(have Steam verify it):\n  ' + '\n  '.join(bad[:20]))

    def game_folder(self, src, m):
        """game/ from src: the manifest's files, and nothing else."""
        new = self.game + '.new'
        shutil.rmtree(new, ignore_errors=True)
        files = m['files']
        total, done = sum(size for size, _ in files.values()), 0
        for rel, (size, _) in sorted(files.items()):
            dst = os.path.join(new, *rel.split('/'))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            clone(os.path.join(src, *rel.split('/')), dst)
            done += size
            say(f'@progress {done / total:.3f}')
        # What the player made in the old folder (saves, settings) moves
        # across: every file there the manifest doesn't name.
        kept = 0
        if os.path.isdir(self.game):
            for dirpath, _, fns in os.walk(self.game):
                for fn in fns:
                    old = os.path.join(dirpath, fn)
                    rel = os.path.relpath(old, self.game).replace(os.sep, '/')
                    if rel not in files:
                        dst = os.path.join(new, *rel.split('/'))
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        os.replace(old, dst)
                        kept += 1
            shutil.rmtree(self.game)
        os.replace(new, self.game)
        return kept

    # ---- the commands ----------------------------------------------------
    def status(self):
        info = self.source()
        m = self.build_manifest(info)
        keys = self.keys(m)
        print(json.dumps({'dest': self.dest, 'steam': info['path'], 'buildid': info['buildid'],
                          'stale': self.stale(keys)}, indent=1))

    def go(self):
        if self.a.steamcmd:
            self.steamcmd()
        info = self.source()
        m = self.build_manifest(info)
        keys = self.keys(m)
        todo = ['game'] if self.a.force else self.stale(keys)
        if not todo:
            say(f'{self.game}: up to date (build {m["buildid"]}); nothing to do')
            return
        t = time.time()
        say(f'@step 1 2 Checking the Steam install: {info["path"]}')
        self.check(info['path'], m)
        say(f'@step 2 2 Making the game folder: {self.game}')
        kept = self.game_folder(info['path'], m)
        self.state.setdefault('steps', {})['game'] = keys['game']
        self.state['steam'] = {'path': info['path'], 'buildid': info['buildid']}
        self.save_state()
        say(f'{self.game}: {len(m["files"])} files of build {m["buildid"]}'
            + (f', {kept} of the player\'s own kept' if kept else '') + f', {time.time() - t:.0f} s')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--steam', metavar='DIR', help='the Steam install folder (default: the one Steam has)')
    ap.add_argument('--steamcmd', metavar='NAME', help='first fetch the game with steamcmd as Steam user NAME')
    ap.add_argument('--steamcmd-dir', default=DEFAULT_STEAMCMD_DIR,
                    help='where steamcmd installs it (default: %(default)s)')
    ap.add_argument('--dest', default=DEFAULT_DEST, help='where it goes (default: %(default)s)')
    ap.add_argument('--force', action='store_true', help='redo every step')
    ap.add_argument('--status', action='store_true', help='print what a run would redo, as JSON')
    a = ap.parse_args()
    if a.steam and a.steamcmd:
        ap.error('--steam or --steamcmd, not both')
    try:
        if a.status:
            Install(a).status()
        else:
            Install(a).go()
    except Failure as e:
        say(f'@error {str(e).splitlines()[0]}')
        print(e, file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
