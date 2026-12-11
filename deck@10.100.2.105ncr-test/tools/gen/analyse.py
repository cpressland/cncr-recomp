"""The lift's inputs for every module: headers and imports, C++ classes, the
function catalog, code reached only through data.

    .venv/bin/python -I tools/gen/analyse.py GAME WORK [module ...]

For each module of tools/gen/modules.py (all, or those named), in parallel:

    WORK/<module>/<file>             the module as lifted (rebased if it moves)
    WORK/<module>/pe_analysis.json   pcrecomp pe/pe_analyze.py
    WORK/<module>/rtti.json, rtti_seeds.json    pcrecomp cpp/rtti.py
    WORK/<module>/functions.json     pcrecomp disasm/disasm32.py
    WORK/<module>/run_seeds.json     tools/gen/data_code_ptrs.py, then imm_code_ptrs.py
    WORK/<module>/*.log              what each said

PCRECOMP names the toolkit (default: work/pcrecomp, then ../pcrecomp beside
this repository). From jpog-recomp's.
"""
import concurrent.futures
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)

import pefile  # noqa: E402

from modules import MODULES  # noqa: E402
from rebase import rebase  # noqa: E402


def pcrecomp():
    """The pcrecomp checkout: PCRECOMP, else work/pcrecomp, else ../pcrecomp."""
    if os.environ.get('PCRECOMP'):
        return os.environ['PCRECOMP']
    for d in (os.path.join(REPO, 'work', 'pcrecomp'), os.path.join(os.path.dirname(REPO), 'pcrecomp')):
        if os.path.isdir(os.path.join(d, 'tools', 'lift')):
            return d
    raise SystemExit('no pcrecomp: clone app/pcrecomp.lock\'s commit into work/pcrecomp, or set PCRECOMP')


def analyse(game, work, module):
    name, file, base, size, stamp = module
    out = os.path.join(work, name)
    os.makedirs(out, exist_ok=True)
    src = os.path.join(game, file)
    pe = pefile.PE(src, fast_load=True)
    if (pe.OPTIONAL_HEADER.SizeOfImage, pe.FILE_HEADER.TimeDateStamp) != (size, stamp):
        raise SystemExit(f'{src}: not the build this project lifts (tools/gen/modules.py)')
    img = os.path.join(out, os.path.basename(file))
    if pe.OPTIONAL_HEADER.ImageBase != base:
        rebase(src, base, img)
    else:
        shutil.copyfile(src, img)
    t, py = os.path.join(pcrecomp(), 'tools'), sys.executable
    steps = (
        ('pe', [py, os.path.join(t, 'pe', 'pe_analyze.py'), img, '--json', os.path.join(out, 'pe_analysis.json')]),
        ('rtti', [py, os.path.join(t, 'cpp', 'rtti.py'), img, '-o', os.path.join(out, 'rtti.json'),
                  '--seeds', os.path.join(out, 'rtti_seeds.json')]),
        ('disasm', [py, os.path.join(t, 'disasm', 'disasm32.py'), img, '-o', os.path.join(out, 'functions.json'),
                    '--seed-functions', os.path.join(out, 'rtti_seeds.json')]),
        ('data', [py, '-I', os.path.join(HERE, 'data_code_ptrs.py'), img, os.path.join(out, 'functions.json'),
                  os.path.join(out, 'run_seeds.json')]),
        ('imm', [py, '-I', os.path.join(HERE, 'imm_code_ptrs.py'), img, os.path.join(out, 'functions.json'),
                 os.path.join(out, 'run_seeds.json')]),
    )
    start = time.time()
    for step, cmd in steps:
        with open(os.path.join(out, step + '.log'), 'w') as log:
            if subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT).returncode:
                raise SystemExit(f'{name}: {step} failed (see {out}/{step}.log)')
    return f'{name}: {time.time() - start:.0f} s'


def main():
    if len(sys.argv) < 3:
        raise SystemExit(__doc__)
    game, work, want = sys.argv[1], sys.argv[2], set(sys.argv[3:])
    mods = [m for m in MODULES if not want or m[0] in want]
    if want - {m[0] for m in mods}:
        raise SystemExit(f'no module {", ".join(sorted(want - {m[0] for m in mods}))} (tools/gen/modules.py)')
    with concurrent.futures.ProcessPoolExecutor(min(len(mods), os.cpu_count() or 4)) as ex:
        for line in ex.map(analyse, [game] * len(mods), [work] * len(mods), mods):
            print(line, flush=True)


if __name__ == '__main__':
    main()
