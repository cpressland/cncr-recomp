"""Tests of the tools that need no game files: Steam's KeyValues, MIX1.

    .venv/bin/python -I tools/test/test_tools.py
"""
import os
import struct
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'tools', 'install'))
sys.path.insert(0, os.path.join(REPO, 'tools', 'mix'))

import mix  # noqa: E402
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


if __name__ == '__main__':
    unittest.main()
