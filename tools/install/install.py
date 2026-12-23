"""From the player's Steam copy of Renegade to the built game, in one go.

    .venv/bin/python -I tools/install/install.py                   # Steam's own install, found
    .venv/bin/python -I tools/install/install.py --steam DIR       # an install folder
    .venv/bin/python -I tools/install/install.py --steamcmd NAME   # fetch it first, as Steam user NAME

Into one folder (by default where the app will look: the Mac's Application
Support, or $XDG_DATA_HOME on Linux):

    game/            the files play needs (tools/install/manifest.py), each
                     checked against the build's manifest
    build/src/       the sources built: this repository's and pcrecomp's
    build/analysis/  the headers, C++ classes and function catalogs
    build/gen/       the lifted C (run_lift.py)
    build/host/      cncr and libcncr (.dylib, .so), which the app loads
    install.json     what each part was made from

The Steam install is only read, never changed, and only the first time: the
game writes its saves and settings beside its own folder, so it gets a copy.
On a Mac the copy is an APFS clone where the two folders share a volume
(`cp -c`), which takes no space and no time; elsewhere it is a plain copy.

`--steamcmd NAME` runs Valve's steamcmd with the player's own account (it
asks for the password and the Steam Guard code itself) to fetch the Windows
build into `--steamcmd-dir` first. Nothing else downloads anything.

Run again, it redoes only what is out of date: each part's key is a hash of
what it is made from, so a new version that changes only the host compiles
only the host. --status says what a run would redo, as JSON. The app passes
its own --sdl-frameworks and --ffmpeg; without them SDL and ffmpeg come from
pkg-config. CNCR_JOBS: how many compilers at once.

Progress goes to stdout as plain lines; `@step i n title`, `@progress
fraction`, `@error text` and `@done` lines are for a front end to show
(stl-recomp's convention).
"""
import argparse
import filecmp
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import manifest  # noqa: E402
import steam  # noqa: E402

if sys.platform == 'darwin':
    DEFAULT_DEST = os.path.expanduser('~/Library/Application Support/CnC Renegade')
    LIBRARY = 'libcncr.dylib'
else:
    DEFAULT_DEST = os.path.join(os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share'),
                                'cnc-renegade')
    LIBRARY = 'libcncr.so'

# Bumped when what the game folder step does changes, so every install redoes it.
GAME_VERSION = 1
SPACE_NEEDED = 6 << 30       # the game folder, analysis, lifted C and build at peak

# What the build needs of each tree: what the app carries, and what is staged.
SOURCES = {'cncr': ('CMakeLists.txt', 'run_lift.py', 'src/host', 'tools/gen', 'tools/install'),
           'pcrecomp': ('runtime', 'tools', 'LICENSE')}
SDL_FRAMEWORKS = ('SDL2.framework', 'SDL2_ttf.framework')
STEPS = ('game', 'analysis', 'lift', 'host')


def say(*a):
    print(*a, flush=True)


class Failed(Exception):
    pass


def clone(src, dst):
    """Copy one file: an APFS clone where it can be, else a copy."""
    if sys.platform == 'darwin':
        if subprocess.run(['cp', '-c', src, dst], capture_output=True).returncode == 0:
            return
    shutil.copyfile(src, dst)


def _files(top):
    """Every file under a folder (or the file itself), less Python's caches."""
    if os.path.isfile(top):
        return [top]
    return sorted(os.path.join(d, n) for d, ds, ns in os.walk(top) for n in ns
                  if '__pycache__' not in d.split(os.sep) and not n.endswith('.pyc') and n != '.DS_Store')


def tree_hash(*paths):
    """A hash of source files: what a step's output depends on."""
    h = hashlib.sha1()
    for top in paths:
        if not os.path.exists(top):
            continue
        for p in _files(top):
            h.update(os.path.relpath(p, os.path.dirname(top)).encode())
            with open(p, 'rb') as f:
                h.update(f.read().replace(b'\r\n', b'\n'))
    return h.hexdigest()[:16]


def sync(src, rels, dst):
    """Make dst/<rel> match src/<rel>: a file is written only when its bytes
    differ, so its time says when it last changed, whatever the source's says.
    Returns the count of changed files."""
    changed = 0
    for rel in rels:
        s, d = os.path.join(src, rel), os.path.join(dst, rel)
        want = {os.path.relpath(p, s) if os.path.isdir(s) else '' for p in _files(s)} if os.path.exists(s) else set()
        if os.path.isdir(d):
            for p in _files(d):
                if os.path.relpath(p, d) not in want:
                    os.remove(p)
                    changed += 1
        for r in sorted(want):
            sp, dp = os.path.join(s, r) if r else s, os.path.join(d, r) if r else d
            if os.path.isfile(dp) and filecmp.cmp(sp, dp, shallow=False):
                continue
            os.makedirs(os.path.dirname(dp), exist_ok=True)
            shutil.copyfile(sp, dp)
            shutil.copymode(sp, dp)
            changed += 1
    return changed


def find_pcrecomp(given):
    for p in (given, os.environ.get('PCRECOMP'), os.path.join(REPO, 'pcrecomp'),
              os.path.join(REPO, 'work', 'pcrecomp'),
              os.path.join(os.path.dirname(REPO), 'pcrecomp')):
        if p and os.path.isdir(os.path.join(p, 'runtime', 'win32hle')):
            return os.path.abspath(p)
    raise Failed('no pcrecomp found: give --pcrecomp, or clone it beside this repository (README)')


def memory():
    """The computer's memory and how much of it is free to use, in bytes."""
    try:
        total = free = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
    except (ValueError, OSError):
        return 0, 0
    try:
        with open('/proc/meminfo') as f:
            free = next(int(line.split()[1]) << 10 for line in f if line.startswith('MemAvailable:'))
    except (OSError, StopIteration, ValueError):
        pass
    return total, free


def build_jobs():
    """How many compilers at once: one a core, fewer where the largest lifted
    files would run the computer out of memory (a Steam Deck has 14 GB, and
    Steam and the desktop have some of it)."""
    own = os.environ.get('CNCR_JOBS', '')
    if own.isdigit() and int(own) > 0:
        return int(own)
    cpus = os.cpu_count() or 1
    total, free = memory()
    if not total:
        return cpus
    if sys.platform == 'darwin':
        return max(1, min(cpus, total // (2 << 30)))
    return max(1, min(cpus, total // (3 << 30), free // (5 << 29)))


def find_tools():
    """CMake and Ninja: $CNCR_CMAKE (the AppImage's), this Python's own
    packages (the app's), then the PATH."""
    cm = os.environ.get('CNCR_CMAKE')
    if not (cm and os.access(cm, os.X_OK)):
        try:
            import cmake
            cm = os.path.join(cmake.CMAKE_BIN_DIR, 'cmake')
        except ImportError:
            cm = shutil.which('cmake')
    nj = os.path.join(os.path.dirname(sys.executable), 'ninja')
    if not os.access(nj, os.X_OK):
        nj = shutil.which('ninja')
    return cm, nj



class Install:
    def __init__(self, a):
        self.a = a
        self.dest = os.path.abspath(a.dest)
        self.pcrecomp = None if a.game_only else find_pcrecomp(a.pcrecomp)
        self.game = os.path.join(self.dest, 'game')
        self.build = os.path.join(self.dest, 'build')
        self.src = os.path.join(self.build, 'src')
        self.cncr_src = os.path.join(self.src, 'cncr')
        self.pc_src = os.path.join(self.src, 'pcrecomp')
        self.sdl = os.path.join(self.src, 'Frameworks') if a.sdl_frameworks else None
        self.ffmpeg = os.path.join(self.src, 'ffmpeg') if a.ffmpeg else None
        self.analysis = os.path.join(self.build, 'analysis')
        self.gen = os.path.join(self.build, 'gen')
        self.host = os.path.join(self.build, 'host')
        self.env = dict(os.environ, PCRECOMP=self.pc_src)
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
                raise Failed(f'{self.a.steam}: no Game.exe there: not an install of Renegade')
            return info
        found = steam.find()
        if not found:
            raise Failed('no Steam install of Renegade found: give its folder with --steam DIR '
                          '(README.md: Getting the game)')
        if len(found) > 1:
            say('Steam has more than one install; using the first:', *[f['path'] for f in found])
        return found[0]

    def steamcmd(self):
        exe = shutil.which('steamcmd') or shutil.which('steamcmd.sh')
        if not exe:
            raise Failed('no steamcmd on PATH (README.md: Getting the game)')
        out = os.path.abspath(self.a.steamcmd_dir)
        say(f'downloading Renegade with steamcmd, as {self.a.steamcmd}...')
        r = subprocess.run([exe, '+@sSteamCmdForcePlatformType', 'windows', '+force_install_dir', out,
                            '+login', self.a.steamcmd, '+app_update', str(steam.APPID), 'validate', '+quit'])
        if r.returncode != 0 or not steam.describe(out):
            raise Failed(f'steamcmd did not install Renegade into {out} (exit {r.returncode})')
        self.a.steam = out

    def build_manifest(self, info):
        """The manifest of the build in a folder: by the build Steam says it
        is, else (a folder copied without Steam's own files, or a build that
        changed nothing of these) the one whose files are all there, by size.
        Their contents are checked before the copy."""
        m = manifest.load(info['buildid']) if info['buildid'] else None
        for b in () if m else manifest.builds():
            known = manifest.load(b)
            if all(os.path.isfile(p) and os.path.getsize(p) == size for p, size in
                   ((os.path.join(info['path'], *rel.split('/')), s) for rel, (s, _) in known['files'].items())):
                m = known
        if m is None:
            raise Failed(f'{info["path"]}: Steam build {info["buildid"] or "unknown"}; this project knows '
                         f'build {", ".join(manifest.builds())}. Have Steam verify the game\'s files, or, if '
                         f'Steam has a newer build, look for a new version of this')
        return m

    # ---- the keys: what each part was made from -------------------------
    @staticmethod
    def game_key(m):
        h = hashlib.sha1(json.dumps(m, sort_keys=True).encode()).hexdigest()[:16]
        return f'{GAME_VERSION}:{m["buildid"]}:{h}'

    def have_game(self):
        """The manifest of the build game/ was made from, or None."""
        if not os.path.exists(os.path.join(self.game, 'Game.exe')):
            return None
        done = self.state.get('steps', {}).get('game', '')
        m = manifest.load(done.split(':')[1]) if done.count(':') == 2 else None
        return m if m and self.game_key(m) == done else None

    def keys(self, m):
        """From the sources given (the repository's, or the app's), not the staged copy."""
        game = self.game_key(m)
        if self.a.game_only:
            return dict.fromkeys(STEPS, game)
        tools = os.path.join(self.pcrecomp, 'tools')
        analysis = tree_hash(os.path.join(tools, 'pe'), os.path.join(tools, 'cpp'),
                             os.path.join(tools, 'disasm'), os.path.join(REPO, 'tools', 'gen'))
        lift = tree_hash(os.path.join(tools, 'lift'), os.path.join(REPO, 'run_lift.py'))
        host = tree_hash(os.path.join(REPO, 'CMakeLists.txt'), os.path.join(REPO, 'src', 'host'),
                         os.path.join(self.pcrecomp, 'runtime'),
                         *(os.path.join(self.a.sdl_frameworks, f) for f in SDL_FRAMEWORKS if self.a.sdl_frameworks),
                         *(p for p in (self.a.ffmpeg,) if p))
        return {'game': game,
                'analysis': f'{game}/{analysis}',
                'lift': f'{game}/{analysis}/{lift}',
                'host': f'{game}/{analysis}/{lift}/{host}'}

    def stale(self, keys):
        """The parts out of date, in order: one stale part makes all after it so."""
        done = dict(self.state.get('steps', {}))
        if not os.path.exists(os.path.join(self.game, 'Game.exe')):
            done.pop('game', None)
        if not os.path.exists(os.path.join(self.host, LIBRARY)):
            done.pop('host', None)
        out = []
        for k in STEPS:
            if out or done.get(k) != keys[k]:
                out.append(k)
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
            raise Failed(f'{src} is not a whole copy of build {m["buildid"]}: have Steam '
                         "verify the game's files, then try again\n  " + '\n  '.join(bad[:20]))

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

    # ---- the build -------------------------------------------------------
    def run(self, *cmd):
        """A step's command; its output is shown as it comes."""
        say('$ ' + ' '.join(os.path.basename(c) if i == 0 else c for i, c in enumerate(cmd)))
        p = subprocess.run(cmd, cwd=self.cncr_src, env=self.env)
        if p.returncode:
            raise Failed(f'{os.path.basename(cmd[0])} {cmd[1] if len(cmd) > 1 else ""} failed ({p.returncode})')

    def py(self, script, *args):
        self.run(sys.executable, '-I', script, *args)

    def tools(self):
        """The toolchain and the space, before the long steps."""
        missing = [m for m in ('pefile', 'capstone')
                   if subprocess.run([sys.executable, '-I', '-c', f'import {m}'], capture_output=True).returncode]
        if missing:
            raise Failed(f'this Python lacks {", ".join(missing)} (README: Building it without the app)')
        if sys.platform == 'darwin':
            if subprocess.run(['xcrun', '--find', 'clang'], capture_output=True).returncode:
                raise Failed("no C compiler: install Xcode's command line tools (xcode-select --install)")
        elif not (os.environ.get('CC') or shutil.which('cc') or shutil.which('clang') or shutil.which('gcc')):
            raise Failed('no C compiler: install clang (or gcc), e.g. the build-essential package')
        self.cmake, self.ninja = find_tools()
        if not self.cmake or not self.ninja:
            raise Failed('no cmake or ninja (README: Building it without the app)')
        if self.a.sdl_frameworks:
            for f in SDL_FRAMEWORKS:
                if not os.path.isdir(os.path.join(self.a.sdl_frameworks, f)):
                    raise Failed(f'no {f} in {self.a.sdl_frameworks}')
        elif subprocess.run(['pkg-config', '--exists', 'sdl2', 'SDL2_ttf']).returncode:
            raise Failed('pkg-config cannot find sdl2 and SDL2_ttf (README: Building it without the app)')
        os.makedirs(self.dest, exist_ok=True)
        free = shutil.disk_usage(self.dest).free
        if free < SPACE_NEEDED and not os.path.isdir(self.host):
            raise Failed(f'{free >> 20} MB free at {self.dest}; it needs about {SPACE_NEEDED >> 30} GB')

    def stage(self):
        """The sources, and bundled libraries, copied to where the build always finds them."""
        n = sync(REPO, SOURCES['cncr'], self.cncr_src) + sync(self.pcrecomp, SOURCES['pcrecomp'], self.pc_src)
        for f in SDL_FRAMEWORKS if self.sdl else ():
            src, dst = os.path.join(self.a.sdl_frameworks, f), os.path.join(self.sdl, f)
            if not os.path.isdir(dst) or tree_hash(src) != tree_hash(dst):
                shutil.rmtree(dst, ignore_errors=True)
                shutil.copytree(src, dst, symlinks=True)
                n += 1
        if self.ffmpeg:
            n += sync(self.a.ffmpeg, ('include', 'lib'), self.ffmpeg)
        say(f'{n} source files changed')

    def copy_game(self):
        info, m = self.found
        say(f'checking {info["path"]}...')
        self.check(info['path'], m)
        say('copying the game...')
        kept = self.game_folder(info['path'], m)
        self.state['steam'] = {'path': info['path'], 'buildid': m['buildid']}
        say(f'{len(m["files"])} files of build {m["buildid"]}'
            + (f', {kept} of the player\'s own kept' if kept else ''))

    def analyse(self):
        """The headers and imports, C++ classes, function catalogs, code in data."""
        shutil.rmtree(self.analysis, ignore_errors=True)
        os.makedirs(self.analysis)
        say('cataloguing the six modules (a few minutes)...')
        self.py(os.path.join(self.cncr_src, 'tools', 'gen', 'analyse.py'), self.game, self.analysis)

    def lift(self):
        shutil.rmtree(self.gen, ignore_errors=True)
        os.makedirs(self.gen)
        self.py(os.path.join(self.cncr_src, 'run_lift.py'), '--work', self.analysis, '--out', self.gen)

    def compile(self):
        sdl = self.sdl or subprocess.run(['pkg-config', '--cflags', '--libs', 'sdl2', 'SDL2_ttf'],
                                         capture_output=True, text=True).stdout.strip()
        # -O1 on a Linux computer of 20 GB or less: -O2 takes more memory a file.
        gen_opt = '-O1' if sys.platform != 'darwin' and memory()[0] <= (20 << 30) else '-O2'
        config = [self.cncr_src, self.pc_src, sdl, self.ffmpeg or '', self.cmake, gen_opt]
        if self.state.get('host_config') != config:
            shutil.rmtree(self.host, ignore_errors=True)
        if not os.path.exists(os.path.join(self.host, 'build.ninja')):
            # Release: debug information for a lifted file is most of what compiling it takes.
            self.run(self.cmake, '-S', self.cncr_src, '-B', self.host, '-G', 'Ninja',
                     f'-DCMAKE_MAKE_PROGRAM={self.ninja}', '-DCMAKE_BUILD_TYPE=Release',
                     f'-DPCRECOMP={self.pc_src}', f'-DGEN_DIR={self.gen}', f'-DGEN_OPT={gen_opt}',
                     f'-DCNCR_SDL_FRAMEWORKS={self.sdl or ""}', f'-DCNCR_FFMPEG={self.ffmpeg or ""}')
            self.state['host_config'] = config
            self.save_state()
        jobs = build_jobs()
        say(f'compiling, {jobs} files at once (the first time takes a while)...')
        self.run(self.cmake, '--build', self.host, '-j', str(jobs))

    # ---- the commands ----------------------------------------------------
    def wanted(self):
        """The manifest to build from: --steam's or --steamcmd's build if
        given, else the one game/ holds, else what Steam has. Sets `found`
        where that means reading a Steam install."""
        have = self.have_game()
        self.found = None
        if have and not self.a.steam and not self.a.force:
            return have
        info = self.source()
        m = self.build_manifest(info)
        self.found = info, m
        return m

    def status(self):
        """One line of JSON. needs_game: a build wants a Steam install, and
        `steam` is the one it would read ("" if none was found)."""
        have = self.have_game()
        try:
            steam_path = self.source()['path']
        except Failed:
            steam_path = ''
        stale = self.stale(self.keys(have)) if have else list(STEPS)
        print(json.dumps({'ready': not stale, 'stale': stale, 'needs_game': not have, 'steam': steam_path,
                          'dest': self.dest}, ensure_ascii=False))

    def go(self):
        if self.a.steamcmd:
            self.steamcmd()
        m = self.wanted()
        keys = self.keys(m)
        if self.a.force:
            self.state = {}
        stale = self.stale(keys)
        if self.a.game_only:
            stale = [k for k in stale if k == 'game']
        steps = [('Checking the tools', self.tools, None),
                 ('Copying the sources', self.stage, None),
                 ('Copying the game from Steam', self.copy_game, 'game'),
                 ('Analysing the game', self.analyse, 'analysis'),
                 ('Translating the game to C', self.lift, 'lift'),
                 ('Compiling', self.compile, 'host')]
        todo = [s for s in steps if s[2] in stale or (s[2] is None and not self.a.game_only)]
        for i, (title, fn, key) in enumerate(todo, 1):
            say(f'@step {i} {len(todo)} {title}')
            say(f'==> [{i}/{len(todo)}] {title}')
            t = time.time()
            done = self.state.setdefault('steps', {})
            if key:
                done.pop(key, None)              # half-made until it finishes
                self.save_state()
            fn()
            if key:
                done[key] = keys[key]
                self.save_state()
            say(f'    {title.lower()}: {time.time() - t:.0f} s')
        say('@done')
        if self.a.game_only:
            say(f'{self.game}: build {m["buildid"]}')
            return
        say('done. Play with CnC Renegade.app, or from a terminal:' if sys.platform == 'darwin'
            else 'done. Play from a terminal:')
        say(f'  "{os.path.join(self.host, "cncr")}" --game "{self.game}" --run')


def export(out, pcrecomp):
    """The sources the app carries: SOURCES of this repository and pcrecomp."""
    pc_out = os.path.join(out, 'pcrecomp')
    n = sync(REPO, SOURCES['cncr'], os.path.join(out, 'cncr')) + \
        sync(find_pcrecomp(pcrecomp), SOURCES['pcrecomp'], pc_out)
    say(f'{n} files to {out}')


def main():
    if os.environ.get('CNCR_PGROUP'):
        os.setpgrp()       # the app stops the whole build (compilers too) through the group
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--steam', metavar='DIR', help='the Steam install folder (default: the one Steam has)')
    ap.add_argument('--steamcmd', metavar='NAME', help='first fetch the game with steamcmd as Steam user NAME')
    ap.add_argument('--steamcmd-dir', default=steam.STEAMCMD_DIR,
                    help='where steamcmd installs it (default: %(default)s)')
    ap.add_argument('--dest', default=DEFAULT_DEST, help='where it goes (default: %(default)s)')
    ap.add_argument('--force', action='store_true', help='redo every step')
    ap.add_argument('--status', action='store_true', help='print what a run would redo, as JSON')
    ap.add_argument('--game-only', action='store_true', help='make the game folder, and build nothing')
    ap.add_argument('--pcrecomp', help='the pcrecomp checkout (default: ./pcrecomp, work/pcrecomp, ../pcrecomp)')
    ap.add_argument('--sdl-frameworks', help='a folder with SDL2.framework and SDL2_ttf.framework '
                    '(default: SDL from pkg-config)')
    ap.add_argument('--ffmpeg', help='a static ffmpeg folder (include/ and lib/) for the movies')
    ap.add_argument('--export-sources', metavar='DIR', help='copy the sources the build needs to DIR, and stop')
    a = ap.parse_args()
    for attr in ('sdl_frameworks', 'ffmpeg'):
        if getattr(a, attr):
            setattr(a, attr, os.path.abspath(getattr(a, attr)))
    if a.steam and a.steamcmd:
        ap.error('--steam or --steamcmd, not both')
    try:
        if a.export_sources:
            export(a.export_sources, a.pcrecomp)
        elif a.status:
            Install(a).status()
        else:
            Install(a).go()
    except Failed as e:
        say(f'@error {str(e).splitlines()[0]}')
        print(e, file=sys.stderr)
        sys.exit(1)


if __name__ == '__main__':
    main()
