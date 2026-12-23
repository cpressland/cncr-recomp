"""Tests of the tools that need no game files: Steam's KeyValues, MIX1, the
pcrecomp lock, the manifests, the installer, and the lift's own tools on made-up DLLs
(fixtures.py).

    .venv/bin/python -I tools/test/test_tools.py
"""
import contextlib
import hashlib
import io
import json
import os
import shutil
import struct
import sys
import tempfile
import unittest
from unittest import mock

import pefile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'tools', 'install'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'mix'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'gen'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'test'))

import data_code_ptrs  # noqa: E402
import fixtures  # noqa: E402
import install  # noqa: E402
import manifest  # noqa: E402
import mix  # noqa: E402
import rebase  # noqa: E402
import steam  # noqa: E402

LIBRARYFOLDERS = r'''
"libraryfolders"
{
	"0"
	{
		"path"		"/home/deck/.local/share/Steam"
		"apps"
		{
			"2229890"		"1478590646"
		}
	}
	// a comment
	"1"
	{
		"path"		"/run/media/mmcblk0p1"
	}
}
'''

ACF = '''"AppState"
{
	"appid"		"2229890"
	"name"		"Command & Conquer™: Renegade"
	"installdir"		"Command & Conquer Renegade"
	"buildid"		"17427416"
	"UserConfig" { "language" "english" }
}
'''


def make_mix(path, files):
    """A MIX1 archive of {name: bytes}, laid out as W3D writes one."""
    body, entries, at = b'', [], 12
    for name, data in files.items():
        pad = (8 - (at + len(body)) % 8) % 8
        body += b'\0' * pad
        entries.append((hash(name) & 0xFFFFFFFF, at + len(body), len(data), name))
        body += data
    at_entries = 12 + len(body)
    table = struct.pack('<I', len(entries)) + b''.join(struct.pack('<III', c, o, n) for c, o, n, _ in entries)
    names = struct.pack('<I', len(entries)) + b''.join(
        bytes([len(nm) + 1]) + nm.encode() + b'\0' for *_, nm in entries)
    with open(path, 'wb') as f:
        f.write(b'MIX1' + struct.pack('<II', at_entries, at_entries + len(table)) + body + table + names)


class Vdf(unittest.TestCase):
    def test_libraryfolders(self):
        d = steam.parse_vdf(LIBRARYFOLDERS)['libraryfolders']
        self.assertEqual(d['0']['path'], '/home/deck/.local/share/Steam')
        self.assertEqual(d['0']['apps']['2229890'], '1478590646')
        self.assertEqual(d['1']['path'], '/run/media/mmcblk0p1')

    def test_acf(self):
        d = steam.parse_vdf(ACF)['AppState']
        self.assertEqual(d['installdir'], 'Command & Conquer Renegade')
        self.assertEqual(d['buildid'], '17427416')
        self.assertEqual(d['UserConfig'], {'language': 'english'})

    def test_describe_steamcmd_folder(self):
        with tempfile.TemporaryDirectory() as t:
            os.makedirs(os.path.join(t, 'steamapps'))
            open(os.path.join(t, 'Game.exe'), 'wb').close()
            with open(os.path.join(t, 'steamapps', f'appmanifest_{steam.APPID}.acf'), 'w') as f:
                f.write(ACF)
            self.assertEqual(steam.describe(t), {'path': t, 'buildid': '17427416'})
            self.assertIsNone(steam.describe(os.path.join(t, 'steamapps')))


class Installer(unittest.TestCase):
    """tools/install/install.py up to the build, on a made-up game of three files."""

    FILES = {'Game.exe': b'MZ the game', 'Data/always.dat': b'x' * 5000, 'Data/a b.mix': b''}

    def setUp(self):
        self.top = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.top)
        self.steam = os.path.join(self.top, 'steam')
        self.dest = os.path.join(self.top, 'dest')
        for rel, data in self.FILES.items():
            self.write(self.steam, rel, data)
        known = {'buildid': '7', 'files': {r: [len(d), hashlib.md5(d).hexdigest()] for r, d in self.FILES.items()}}
        self.patches = [mock.patch.object(manifest, 'load', lambda b: known if b == '7' else None),
                        mock.patch.object(manifest, 'builds', lambda: ['7']),
                        mock.patch.object(steam, 'find', lambda: [])]
        for p in self.patches:
            p.start()
            self.addCleanup(p.stop)

    @staticmethod
    def write(top, rel, data):
        path = os.path.join(top, *rel.split('/'))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, 'wb') as f:
            f.write(data)

    def install(self, *args):
        """main() with these arguments: its exit code and output."""
        out = io.StringIO()
        with mock.patch.object(sys, 'argv', ['install.py', '--dest', self.dest, *args]), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            try:
                install.main()
                code = 0
            except SystemExit as e:
                code = e.code
        return code, out.getvalue()

    def test_game_folder(self):
        code, out = self.install('--game-only', '--steam', self.steam)
        self.assertEqual(code, 0, out)
        self.assertIn('@done', out)
        self.assertEqual(manifest.md5(os.path.join(self.dest, 'game', 'Data', 'always.dat')),
                         hashlib.md5(b'x' * 5000).hexdigest())
        # A second run, with no Steam copy there any more, has nothing to do.
        code, out = self.install('--game-only')
        self.assertEqual((code, '@step' in out), (0, False), out)
        # Made again, it keeps what the player's runs wrote in it.
        self.write(self.dest, 'game/Data/save1.sav', b'mine')
        code, out = self.install('--game-only', '--steam', self.steam, '--force')
        self.assertEqual(code, 0, out)
        self.assertTrue(os.path.exists(os.path.join(self.dest, 'game', 'Data', 'save1.sav')))

    def test_bad_copies(self):
        self.write(self.steam, 'Data/always.dat', b'y' * 5000)          # the right size, not the right file
        code, out = self.install('--game-only', '--steam', self.steam)
        self.assertEqual(code, 1)
        self.assertRegex(out, '(?m)^@error .*not a whole copy of build 7')
        self.assertFalse(os.path.exists(os.path.join(self.dest, 'game')))
        os.remove(os.path.join(self.steam, 'Data', 'always.dat'))       # a file gone: no build known
        self.assertRegex(self.install('--game-only', '--steam', self.steam)[1], '(?m)^@error .*build unknown')
        self.assertRegex(self.install('--game-only', '--steam', self.top)[1], '(?m)^@error .*no Game.exe')
        self.assertRegex(self.install('--game-only')[1], '(?m)^@error no Steam install')

    def test_status(self):
        """What the launchers read: one line of JSON, with Steam's copy or without."""
        pc = os.path.join(self.top, 'pcrecomp')
        os.makedirs(os.path.join(pc, 'runtime', 'win32hle'))

        def status():
            code, out = self.install('--status', '--pcrecomp', pc)
            self.assertEqual((code, out.count('\n')), (0, 1), out)
            return json.loads(out)
        s = status()
        self.assertEqual((s['ready'], s['needs_game'], s['steam'], s['stale']), (False, True, '', list(install.STEPS)))
        with mock.patch.object(steam, 'find', lambda: [{'path': self.steam, 'buildid': '7'}]):
            self.assertEqual(status()['steam'], self.steam)
        self.install('--game-only', '--steam', self.steam)
        s = status()
        self.assertEqual((s['needs_game'], s['stale']), (False, ['analysis', 'lift', 'host']))

    def test_export(self):
        """The sources the app carries hold what its installer needs."""
        pc, out = os.path.join(self.top, 'pcrecomp'), os.path.join(self.top, 'out')
        self.write(pc, 'runtime/win32hle/host.c', b'')
        self.assertEqual(self.install('--export-sources', out, '--pcrecomp', pc)[0], 0)
        for rel in ('cncr/CMakeLists.txt', 'cncr/run_lift.py', 'cncr/src/host/main.c', 'cncr/tools/gen/analyse.py',
                    'cncr/tools/install/install.py', 'cncr/tools/install/steam.py', 'pcrecomp/runtime/win32hle/host.c'):
            self.assertTrue(os.path.isfile(os.path.join(out, *rel.split('/'))), rel)
        self.assertTrue([f for f in os.listdir(os.path.join(out, 'cncr', 'tools', 'install')) if f.endswith('.json')])


class Mix(unittest.TestCase):
    def test_round_trip(self):
        files = {'readme.txt': b'hello', 'sub\\model.w3d': bytes(range(256)) * 3, 'empty.ini': b''}
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'a.mix')
            make_mix(p, files)
            m = mix.Mix(p)
            self.assertEqual({e[0]: m.read(e) for e in m.files}, files)
            self.assertEqual([e[0] for e in m.match('*.W3D')], ['sub\\model.w3d'])
            m.close()

    def test_not_mix(self):
        with tempfile.TemporaryDirectory() as t:
            p = os.path.join(t, 'b.mix')
            open(p, 'wb').write(b'MZ' + b'\0' * 20)
            with self.assertRaises(ValueError):
                mix.Mix(p)

    def test_unsafe_name(self):
        with self.assertRaises(ValueError):
            mix.safe_join('/tmp/out', '..\\..\\etc\\passwd')


# ---- what every recomp's repository has -------------------------------------

class Lock(unittest.TestCase):
    """app/pcrecomp.lock, read as the release and CI scripts read it."""

    def test_lock(self):
        with open(os.path.join(REPO, 'app', 'pcrecomp.lock')) as f:
            rows = [line.rstrip('\n') for line in f if not line.startswith('#') and line.strip()]
        self.assertEqual([r.split('=')[0] for r in rows], ['repository', 'ref'])
        self.assertRegex(rows[0], r'^repository=[\w.-]+/[\w.-]+$')
        self.assertRegex(rows[1], r'^ref=[0-9a-f]{40}$')        # a commit, never a branch: builds repeat


class Manifests(unittest.TestCase):
    """tools/install/manifest_*.json: what the installer copies and checks."""

    def test_manifests(self):
        self.assertTrue(manifest.builds())
        for build in manifest.builds():
            m = manifest.load(build)
            self.assertEqual(m['buildid'], build)
            self.assertLessEqual(set(manifest.TOP), set(m['files']))
            for rel, (size, md5) in m['files'].items():
                self.assertEqual(mix.safe_join('/x', rel.replace('/', '\\')), '/x/' + rel)
                self.assertGreaterEqual(size, 0)
                self.assertRegex(md5, '^[0-9a-f]{32}$')
        self.assertIsNone(manifest.load('no such build'))


BASE = 0x10000000


class Rebase(unittest.TestCase):
    def test_rebase(self):
        code = struct.pack('<I', BASE + 0x2004) + b'\x90' * 12 + struct.pack('<I', BASE + 0x1000)
        data = struct.pack('<II', 0x10002000, BASE + 0x1010)
        with tempfile.TemporaryDirectory() as t:
            a, b = os.path.join(t, 'a.dll'), os.path.join(t, 'out', 'b.dll')
            fixtures.make_pe(a, BASE, [('.text', code, fixtures.CODE), ('.data', data, fixtures.DATA)],
                             [0x1000, 0x1010, 0x2004])
            rebase.rebase(a, 0x01000000, b)
            pe = pefile.PE(b)
            self.assertEqual(pe.OPTIONAL_HEADER.ImageBase, 0x01000000)
            self.assertEqual(pe.get_dword_at_rva(0x1000), 0x01002004)
            self.assertEqual(pe.get_dword_at_rva(0x1010), 0x01001000)
            self.assertEqual(pe.get_dword_at_rva(0x2004), 0x01001010)
            self.assertEqual(pe.get_dword_at_rva(0x2000), 0x10002000)      # a number that only looks like one
            pe.close()
            rebase.rebase(a, BASE, b)                                      # where it already is: the same bytes
            with open(a, 'rb') as f, open(b, 'rb') as g:
                self.assertEqual(f.read(), g.read())

    def test_no_relocations(self):
        with tempfile.TemporaryDirectory() as t:
            a = os.path.join(t, 'a.dll')
            fixtures.make_pe(a, BASE, [('.text', b'\xc3' * 16, fixtures.CODE)])
            with self.assertRaises(SystemExit):
                rebase.rebase(a, 0x01000000, os.path.join(t, 'b.dll'))


class DataCodePtrs(unittest.TestCase):
    def seeds(self, code, data, known):
        with tempfile.TemporaryDirectory() as t:
            dll, cat, out = (os.path.join(t, n) for n in ('a.dll', 'f.json', 's.json'))
            fixtures.make_pe(dll, BASE, [('.text', code, fixtures.CODE), ('.data', data, fixtures.DATA)])
            with open(cat, 'w') as f:
                json.dump({'functions': [{'address': a, 'end': b} for a, b in known]}, f)
            data_code_ptrs.main(dll, cat, out)
            with open(out) as f:
                return {s['address'] for s in json.load(f)}

    def test_pointers_in_data(self):
        text = BASE + 0x1000
        code = bytearray(b'\x55' * 0x100)
        code[0x3F] = code[0x4F] = code[0x5F] = 0xC3                # 0x40, 0x50 and 0x60 follow a ret
        rows = [0, text + 0x40, 0, text + 0x48, 0, text + 0x10, 0]  # a function; mid-function; already known
        got = self.seeds(bytes(code), struct.pack(f'<{len(rows)}I', *rows), [(text + 0x10, text + 0x20)])
        self.assertEqual(got, {text + 0x40})

    def test_table_and_hotpatch(self):
        text = BASE + 0x1000
        code = bytearray(b'\x55' * 0x100)
        code[0x7B:0x82] = b'\xcc' * 5 + b'\x8b\xff'                # /hotpatch: int3 padding, mov edi, edi
        table = [text + 0x24, text + 0x31, text + 0x42]            # a vtable: three in a row need no alignment
        self.assertEqual(self.seeds(bytes(code), struct.pack('<4I', *table, 0), []), set(table) | {text + 0x80})


if __name__ == '__main__':
    unittest.main()
