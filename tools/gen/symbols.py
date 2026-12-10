"""Names for lifted functions, from EA's GPL source, by the strings they use.

EA published Renegade's source in 2025 (electronicarts/CnC_Renegade). The
shipping binaries weren't built from exactly that tree, and their symbols are
long gone, but most functions that use a string literal still use the same
one. So:

- in the binary, each catalogued function's strings are the NUL-terminated
  ASCII its instructions point at (an immediate or a displacement into
  the image's data);
- in the source, each function body's string literals, with C escapes
  resolved, preprocessor lines and comments skipped;
- a string found in exactly one binary function and exactly one source
  function is evidence that those two are the same. A function is named when
  all its evidence agrees, and its confidence is how much evidence there is.

The result is for reading traces and debugging, never for the lift: the
generated C doesn't depend on it, and nothing from the source is copied into
this repository, only the names.

    .venv/bin/python -I tools/gen/symbols.py work/analysis work/CnC_Renegade [module ...]
        -> work/analysis/<module>/symbols.json: {"0xVA": {"name", "file", "votes"}}

    .venv/bin/python -I tools/gen/symbols.py --lookup work/analysis game 0x00789D3B

The source is cloned where the second argument says (`git clone --depth 1
https://github.com/electronicarts/CnC_Renegade work/CnC_Renegade`).
"""
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

# Which source folders (under Code/) each module was built from. Game.exe is
# the Commando project and the engine libraries it links.
SOURCES = {
    'game': ('Commando', 'Combat', 'ww3d2', 'wwlib', 'wwphys', 'WWAudio', 'wwnet', 'wwui', 'WWMath',
             'wwsaveload', 'wwtranslatedb', 'wwbitpack', 'wwutil', 'WWOnline', 'BinkMovie', 'SControl',
             'wwdebug'),
    'scripts': ('Scripts',),
    'bandtest': ('BandTest',),
}

MIN_LEN = 4
KEYWORDS = {'if', 'while', 'for', 'switch', 'return', 'sizeof', 'catch', 'defined', '__declspec', 'WWASSERT',
            'WWDEBUG_SAY', 'TRACE', 'assert'}
ESCAPES = {'n': '\n', 't': '\t', 'r': '\r', '0': '\0', '\\': '\\', '"': '"', "'": "'", 'a': '\a',
           'b': '\b', 'f': '\f', 'v': '\v', '?': '?'}


# ---- the source --------------------------------------------------------------
def _unescape(body):
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == '\\' and i + 1 < len(body):
            n = body[i + 1]
            if n == 'x':
                m = re.match(r'[0-9a-fA-F]{1,2}', body[i + 2:])
                if m:
                    out.append(chr(int(m.group(0), 16)))
                    i += 2 + len(m.group(0))
                    continue
            elif n in '01234567' and re.match(r'[0-7]{2,3}', body[i + 1:]):
                m = re.match(r'[0-7]{1,3}', body[i + 1:])
                out.append(chr(int(m.group(0), 8) & 0xFF))
                i += 1 + len(m.group(0))
                continue
            out.append(ESCAPES.get(n, n))
            i += 2
            continue
        out.append(c)
        i += 1
    return ''.join(out)


def _tokens(text):
    """The text with comments, character literals and preprocessor lines
    blanked, and the string literals pulled out: (code, [(pos, string)])."""
    code, strings, i, n = [], [], 0, len(text)
    line_start = True
    while i < n:
        c = text[i]
        if line_start and c == '#':
            j = i
            while j < n and (text[j] != '\n' or text[j - 1] == '\\'):
                j += 1
            code.append(' ' * (j - i))
            i = j
            continue
        if c == '\n':
            line_start = True
            code.append(c)
            i += 1
            continue
        if not c.isspace():
            line_start = False
        if text.startswith('//', i):
            j = text.find('\n', i)
            j = n if j < 0 else j
            code.append(' ' * (j - i))
            i = j
        elif text.startswith('/*', i):
            j = text.find('*/', i + 2)
            j = n if j < 0 else j + 2
            code.append(re.sub(r'[^\n]', ' ', text[i:j]))
            i = j
        elif c in '"\'':
            j = i + 1
            while j < n and text[j] != c and text[j] != '\n':
                j += 2 if text[j] == '\\' else 1
            if c == '"':
                strings.append((i, _unescape(text[i + 1:j])))
            code.append(' ' * (j + 1 - i))
            i = j + 1
        else:
            code.append(c)
            i += 1
    return ''.join(code), strings


def _function_name(header):
    """The function a block's header defines, or None if it isn't one."""
    h = header.strip()
    if not h or re.match(r'^(namespace|extern|class|struct|union|enum|typedef)\b', h) or h.endswith('='):
        return None
    if ')' not in h:
        return None
    for m in re.finditer(r'((?:[A-Za-z_]\w*\s*::\s*)*~?[A-Za-z_]\w*|operator\s*[^\s(]+)\s*\(', h):
        name = re.sub(r'\s+', '', m.group(1))
        if name.split('::')[-1] not in KEYWORDS:
            return name
    return None


def source_functions(path):
    """{function name: set of strings} for one source file."""
    with open(path, encoding='latin-1') as f:
        code, strings = _tokens(f.read())
    funcs, stack, start, cur = {}, [], 0, None
    spans = []
    for i, c in enumerate(code):
        if c == '{':
            header = code[start:i]
            kind = 'block'
            if cur is None:
                name = _function_name(header)
                if name:
                    kind, cur = 'func', (name, i)
                elif re.match(r'^\s*(namespace|extern|class|struct|union)\b', header.split(';')[-1].split('}')[-1]):
                    kind = 'scope'
            stack.append(kind)
            start = i + 1
        elif c == '}':
            kind = stack.pop() if stack else 'block'
            if kind == 'func' and cur is not None:
                spans.append((cur[1], i, cur[0]))
                cur = None
            start = i + 1
        elif c == ';' and cur is None:
            start = i + 1
    k = 0
    spans.sort()
    for pos, s in sorted(strings):
        while k < len(spans) and spans[k][1] < pos:
            k += 1
        if k < len(spans) and spans[k][0] <= pos <= spans[k][1] and len(s) >= MIN_LEN:
            funcs.setdefault(spans[k][2], set()).add(s)
    return funcs


def source_index(root, folders):
    """{string: {(file, function)}} over the folders' .cpp and .c files."""
    index = collections.defaultdict(set)
    for folder in folders:
        top = os.path.join(root, 'Code', folder)
        for dirpath, _, files in os.walk(top):
            for fn in files:
                if fn.lower().endswith(('.cpp', '.c')):
                    path = os.path.join(dirpath, fn)
                    rel = os.path.relpath(path, os.path.join(root, 'Code'))
                    for name, strs in source_functions(path).items():
                        for s in strs:
                            index[s].add((rel, name))
    return index


# ---- the binary ---------------------------------------------------------------
def binary_strings(work, module):
    """{function VA: set of strings} for one module's catalogued functions."""
    import pefile
    from capstone import CS_ARCH_X86, CS_MODE_32, Cs
    from modules import by_name
    name, file, base, _, _ = by_name(module)
    pe = pefile.PE(os.path.join(work, module, os.path.basename(file)))
    img = pe.get_memory_mapped_image()
    data = [(base + s.VirtualAddress, base + s.VirtualAddress + s.Misc_VirtualSize) for s in pe.sections
            if not s.Characteristics & 0x20000000]

    def string_at(va):
        if not any(lo <= va < hi for lo, hi in data):
            return None
        off = va - base
        end = img.find(b'\0', off, off + 1024)
        if end - off < MIN_LEN:
            return None
        raw = img[off:end]
        if all(32 <= b < 127 or b in (9, 10, 13) for b in raw):
            return raw.decode('ascii')
        return None
    md = Cs(CS_ARCH_X86, CS_MODE_32)
    cat = json.load(open(os.path.join(work, module, 'functions.json')))['functions']
    out = {}
    for fn in cat:
        a, e = fn['address'], fn.get('end') or fn['address']
        if e <= a:
            continue
        strs = set()
        for ins in md.disasm(img[a - base:e - base], a):
            for m in re.finditer(r'0x[0-9a-f]{6,8}', ins.op_str):
                s = string_at(int(m.group(0), 16))
                if s:
                    strs.add(s)
        if strs:
            out[a] = strs
    return out


def name_module(work, src_root, module):
    index = source_index(src_root, SOURCES[module])
    funcs = binary_strings(work, module)
    owners = collections.defaultdict(set)
    for va, strs in funcs.items():
        for s in strs:
            owners[s].add(va)
    named = {}
    for va, strs in funcs.items():
        votes = collections.Counter()
        for s in strs:
            src = index.get(s)
            if src and len(src) == 1 and len(owners[s]) == 1:
                votes[next(iter(src))] += 1
        if len(votes) == 1:
            (rel, name), n = votes.most_common(1)[0]
            named['0x%08X' % va] = {'name': name, 'file': rel.replace(os.sep, '/'), 'votes': n}
    return named, len(funcs)


def main(argv):
    if argv[:1] == ['--lookup']:
        work, module, va = argv[1], argv[2], int(argv[3], 0)
        names = json.load(open(os.path.join(work, module, 'symbols.json')))
        print(names.get('0x%08X' % va, 'no name for 0x%08X' % va))
        return
    if len(argv) < 2:
        raise SystemExit(__doc__)
    work, src = argv[0], argv[1]
    if not os.path.isdir(os.path.join(src, 'Code')):
        raise SystemExit(f'{src}: no Code/ there: clone electronicarts/CnC_Renegade first')
    for module in argv[2:] or list(SOURCES):
        named, with_strings = name_module(work, src, module)
        with open(os.path.join(work, module, 'symbols.json'), 'w') as f:
            json.dump(named, f, indent=1, sort_keys=True)
        strong = sum(1 for v in named.values() if v['votes'] >= 2)
        print(f'{module}: {len(named)} named ({strong} on two or more strings) '
              f'of {with_strings} functions that use strings')


if __name__ == '__main__':
    main(sys.argv[1:])
