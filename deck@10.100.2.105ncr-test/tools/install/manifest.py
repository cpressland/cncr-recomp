"""The files the game folder holds, and the size and MD5 of each, per build.

What play needs of the Steam release (docs/RECON.md): the 1.037 game and
the modules lifted with it, its two fonts, and all of Data/. The rest
(Game.dat and the Steam launcher, the level editor, the dedicated server,
the redistributables, Westwood Online, the manuals) stays behind.

manifest_<buildid>.json lists, for each file, its path in the game folder
(/ between folders, as the Steam depot spells it), its size and its MD5. It
holds no game data, only what identifies it. To make one from an install of
a new build, after checking that build works:

    .venv/bin/python -I tools/install/manifest.py STEAM_DIR > tools/install/manifest_BUILDID.json
"""
import glob
import hashlib
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))

# Files at the top of the install, as named; and every file under these folders.
TOP = ('Game.exe', 'Scripts.dll', 'BandTest.dll', 'Mss32.dll', 'Mssfast.m3d', 'Mp3dec.asi',
       'ARI_____.TTF', '54251___.TTF')
TREES = ('Data',)


def md5(path, progress=None):
    h, done = hashlib.md5(), 0
    with open(path, 'rb') as f:
        while chunk := f.read(8 << 20):
            h.update(chunk)
            done += len(chunk)
            if progress:
                progress(len(chunk))
    return h.hexdigest()


def select(src):
    """The paths, relative to src, of the files the game folder takes."""
    rels = [t for t in TOP if os.path.isfile(os.path.join(src, t))]
    missing = sorted(set(TOP) - set(rels))
    if missing:
        raise SystemExit(f'{src}: no {", ".join(missing)}: not an install of the game')
    for tree in TREES:
        for dirpath, _, files in os.walk(os.path.join(src, tree)):
            for fn in files:
                rels.append(os.path.relpath(os.path.join(dirpath, fn), src).replace(os.sep, '/'))
    return sorted(rels, key=str.lower)


def load(buildid):
    """The manifest for a build: {'buildid', 'files': {rel: [size, md5]}}, or None."""
    path = os.path.join(HERE, f'manifest_{buildid}.json')
    if not os.path.exists(path):
        return None
    with open(path) as f:
        return json.load(f)


def builds():
    """The builds there are manifests for."""
    return sorted(os.path.basename(p)[9:-5] for p in glob.glob(os.path.join(HERE, 'manifest_*.json')))


def make(src, buildid):
    files = {rel: [os.path.getsize(os.path.join(src, rel)), md5(os.path.join(src, rel))] for rel in select(src)}
    return {'buildid': buildid, 'files': files}


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    sys.path.insert(0, HERE)
    import steam
    info = steam.describe(sys.argv[1])
    if not info or not info['buildid']:
        raise SystemExit(f'{sys.argv[1]}: no Steam app manifest says which build this is')
    json.dump(make(sys.argv[1], info['buildid']), sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write('\n')
