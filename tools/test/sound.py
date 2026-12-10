"""How loud a CNCR_WAV recording was, half a second at a time.

    python3 -I tools/test/sound.py FILE.wav [--min-seconds S]

Prints a line a half second: the time, the RMS level in dBFS (-inf for
digital silence) and a bar. Exits 1 if fewer than S seconds (default 1) were
louder than -50 dBFS, so a test can fail on a silent run.
"""
import array
import math
import sys
import wave


def main(argv):
    if not argv:
        raise SystemExit(__doc__)
    path = argv[0]
    need = float(argv[argv.index('--min-seconds') + 1]) if '--min-seconds' in argv else 1.0
    with wave.open(path, 'rb') as w:
        if w.getsampwidth() != 2:
            raise SystemExit(f'{path}: {8 * w.getsampwidth()}-bit, not 16')
        rate, ch = w.getframerate(), w.getnchannels()
        pcm = array.array('h', w.readframes(w.getnframes()))
    if sys.byteorder != 'little':
        pcm.byteswap()
    step = rate // 2 * ch
    loud = 0.0
    for at in range(0, len(pcm), step):
        block = pcm[at:at + step]
        if not block:
            break
        rms = math.sqrt(sum(s * s for s in block) / len(block))
        db = 20 * math.log10(rms / 32768) if rms else float('-inf')
        if db > -50:
            loud += len(block) / ch / rate
        bar = '#' * max(0, int((db + 60) / 2)) if db > -60 else ''
        print(f'{at / ch / rate:7.1f} s  {db:7.1f} dBFS  {bar}')
    total = len(pcm) / ch / rate
    print(f'{total:.1f} s recorded, {loud:.1f} s of it louder than -50 dBFS')
    if loud < need:
        raise SystemExit(f'FAIL: under {need} s of sound')


if __name__ == '__main__':
    main(sys.argv[1:])
