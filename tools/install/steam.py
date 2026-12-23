"""Where Steam put Command & Conquer: Renegade, without asking Steam.

Steam keeps a list of its library folders in `steamapps/libraryfolders.vdf`
(Valve's KeyValues text), and in each library an `appmanifest_<appid>.acf`
naming the folder an app went into (`installdir`, under `steamapps/common`)
and the build it holds (`buildid`). steamcmd writes the same manifest into
its `force_install_dir`, under `steamapps/`.

    .venv/bin/python -I tools/install/steam.py           # every Renegade Steam has installed
    .venv/bin/python -I tools/install/steam.py DIR       # what DIR holds
"""
import os
import sys

APPID = 2229890
STEAMCMD_DIR = os.path.expanduser('~/Games/CnCRenegade')     # where README.md has steamcmd put it


def parse_vdf(text):
    """Valve's KeyValues text: nested {"key" "value"} and {"key" {...}}."""
    tokens, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif text.startswith('//', i):
            i = text.find('\n', i)
            i = n if i < 0 else i
        elif c in '{}':
            tokens.append(c)
            i += 1
        elif c == '"':
            j, out = i + 1, []
            while j < n and text[j] != '"':
                if text[j] == '\\' and j + 1 < n:
                    j += 1
                    out.append({'n': '\n', 't': '\t'}.get(text[j], text[j]))
                else:
                    out.append(text[j])
                j += 1
            tokens.append(('s', ''.join(out)))
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in '{}"':
                j += 1
            tokens.append(('s', text[i:j]))
            i = j

    def block(k):
        d = {}
        while k < len(tokens) and tokens[k] != '}':
            key = tokens[k][1]
            if tokens[k + 1] == '{':
                d[key], k = block(k + 2)
                k += 1
            else:
                d[key] = tokens[k + 1][1]
                k += 2
        return d, k
    return block(0)[0]


def steam_roots():
    """The Steam installs this machine may have: native, Flatpak, Snap."""
    home = os.path.expanduser('~')
    if sys.platform == 'darwin':
        roots = [os.path.join(home, 'Library', 'Application Support', 'Steam')]
    else:
        # In our own Flatpak XDG_DATA_HOME is the app's; HOST_XDG_DATA_HOME, the player's.
        data = os.environ.get('HOST_XDG_DATA_HOME') or os.environ.get('XDG_DATA_HOME') or ''
        roots = [os.path.join(data, 'Steam') if data else '', os.path.join(home, '.local', 'share', 'Steam'),
                 os.path.join(home, '.steam', 'steam'),
                 os.path.join(home, '.var', 'app', 'com.valvesoftware.Steam', '.local', 'share', 'Steam'),
                 os.path.join(home, 'snap', 'steam', 'common', '.local', 'share', 'Steam')]
    seen, out = set(), []
    for r in filter(None, roots):
        real = os.path.realpath(r)
        if os.path.isdir(os.path.join(real, 'steamapps')) and real not in seen:
            seen.add(real)
            out.append(real)
    return out


def libraries(root):
    """A Steam install's library folders, itself first."""
    libs = [root]
    vdf = os.path.join(root, 'steamapps', 'libraryfolders.vdf')
    if os.path.exists(vdf):
        with open(vdf, encoding='utf-8', errors='replace') as f:
            for v in parse_vdf(f.read()).get('libraryfolders', {}).values():
                path = v.get('path') if isinstance(v, dict) else v
                if path and os.path.isdir(path) and os.path.realpath(path) not in map(os.path.realpath, libs):
                    libs.append(path)
    return libs


def app_manifest(steamapps):
    """The app's manifest in a steamapps folder, parsed, or None."""
    acf = os.path.join(steamapps, f'appmanifest_{APPID}.acf')
    if not os.path.exists(acf):
        return None
    with open(acf, encoding='utf-8', errors='replace') as f:
        return parse_vdf(f.read()).get('AppState', {})


def describe(folder):
    """What a folder holds: {'path', 'buildid'} if it is an install of the
    game (a Steam library's, or a steamcmd force_install_dir), else None."""
    if not os.path.exists(os.path.join(folder, 'Game.exe')):
        return None
    state = app_manifest(os.path.join(folder, 'steamapps')) or {}
    if not state:                     # in a library: <lib>/steamapps/common/<installdir>
        parent = os.path.dirname(os.path.dirname(os.path.abspath(folder)))
        state = app_manifest(parent) or {}
    return {'path': folder, 'buildid': state.get('buildid')}


def find():
    """Every install of the game Steam on this machine knows of, then the
    folder steamcmd was told to use, if that has it."""
    found = []
    for root in steam_roots():
        for lib in libraries(root):
            state = app_manifest(os.path.join(lib, 'steamapps'))
            if state and state.get('installdir'):
                path = os.path.join(lib, 'steamapps', 'common', state['installdir'])
                if os.path.exists(os.path.join(path, 'Game.exe')):
                    found.append({'path': path, 'buildid': state.get('buildid')})
    own = describe(STEAMCMD_DIR)
    return found + [own] if own else found


if __name__ == '__main__':
    if len(sys.argv) > 1:
        print(describe(sys.argv[1]))
    else:
        for f in find():
            print(f)
