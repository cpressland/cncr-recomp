"""Tests of the tools that need no game files: Steam's KeyValues, MIX1, the
pcrecomp lock, the manifests, and the lift's own tools on made-up DLLs
(fixtures.py).

    .venv/bin/python -I tools/test/test_tools.py
"""
import json
import os
import struct
import sys
import tempfile
import unittest

import pefile

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'tools', 'install'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'mix'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'gen'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'test'))

import data_code_ptrs  # noqa: E402
import fixtures  # noqa: E402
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
