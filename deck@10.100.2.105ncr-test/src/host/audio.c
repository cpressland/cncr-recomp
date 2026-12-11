/*
 * audio.c - CNCR_WAV=FILE: everything the game played, as a WAV.
 *
 * win32hle's mixer hands each block it sends to the device to
 * hle_audio_tap (from its audio thread); this writes them to FILE, 16-bit
 * stereo at the device's rate, and fixes the header's sizes at exit
 * (hle_exit's hle_on_exit, which runs where atexit's handlers don't). A
 * headless run (SDL's dummy driver, which still mixes in real time) can so
 * be listened to afterwards, or measured (tools/test/sound.py).
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "win32hle.h"
#include "cncr.h"

static FILE *g_wav;
static uint32_t g_bytes, g_rate = 44100;

static void put32(uint8_t *p, uint32_t v) { memcpy(p, &v, 4); }
static void put16(uint8_t *p, uint16_t v) { memcpy(p, &v, 2); }

static void header(void) {
    uint8_t h[44] = { 'R', 'I', 'F', 'F', 0, 0, 0, 0, 'W', 'A', 'V', 'E', 'f', 'm', 't', ' ' };
    put32(h + 4, 36 + g_bytes);
    put32(h + 16, 16), put16(h + 20, 1), put16(h + 22, 2);          /* PCM, stereo */
    put32(h + 24, g_rate), put32(h + 28, g_rate * 4), put16(h + 32, 4), put16(h + 34, 16);
    memcpy(h + 36, "data", 4), put32(h + 40, g_bytes);
    fseek(g_wav, 0, SEEK_SET);
    fwrite(h, 1, sizeof h, g_wav);
}

static void tap(const int16_t *stereo, int frames, int rate) {
    if (!g_wav) return;
    g_rate = (uint32_t)rate;
    fwrite(stereo, 4, (size_t)frames, g_wav);                       /* the host is little-endian */
    g_bytes += (uint32_t)frames * 4;
}

static void finish(void) {
    if (!g_wav) return;
    hle_audio_tap = NULL;
    header();
    fclose(g_wav);
    g_wav = NULL;
    fprintf(stderr, "[audio] %.1f s of sound written\n", g_bytes / (4.0 * g_rate));
}

static void (*g_prev_on_exit)(int);
static void on_exit_hook(int code) {
    finish();
    if (g_prev_on_exit) g_prev_on_exit(code);
}

void cncr_audio_capture(void) {
    const char *path = getenv("CNCR_WAV");
    if (!path || !*path) return;
    if (!(g_wav = fopen(path, "wb"))) { fprintf(stderr, "[audio] cannot write %s\n", path); return; }
    header();                                                       /* sizes fixed at exit */
    atexit(finish);                                                 /* a plain return from main */
    g_prev_on_exit = hle_on_exit, hle_on_exit = on_exit_hook;      /* hle_exit */
    hle_audio_tap = tap;
}
