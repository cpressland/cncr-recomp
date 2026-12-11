/*
 * game.c - run Game.exe: its own C runtime start-up (the CRT is linked in,
 * so the entry point is MSVC 6's WinMainCRTStartup), which reaches WinMain.
 *
 * cncr_game_on_present counts the frames the game shows (d3d8.c calls it
 * from Present), and --frames N ends the run after N of them, exit 0: the
 * Phase 3 check that the main loop keeps going. CNCR_AUTO plays scripted
 * input at given frames, for headless tests (below).
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "win32hle.h"
#include "cncr.h"

/* Scripted input for headless tests (CNCR_AUTO): comma-separated
 * FRAME:STEP, where STEP is
 *   KEY                 pressed for two frames (a letter, a digit, or esc,
 *                       enter, space, tab, shift, ctrl, up, down, left, right)
 *   hold:KEY            held down, until
 *   release:KEY         let go
 *   move:DX:DY          the mouse moved by DX, DY counts (DirectInput's)
 *   at:X:Y              the pointer to (X, Y) on the screen (a window message)
 *   click | rclick      a mouse button pressed for two frames
 *   ldown | lup | rdown | rup   a mouse button held or let go
 *   shot:PATH           the frame, as a BMP
 *   dump:ADDR:LEN:PATH  LEN bytes of guest memory at ADDR (both hex)
 *   poke:ADDR:VALUE     a dword of guest memory set (both hex), for experiments
 *   snap:PATH           Game.exe's .data (0x007F4000, 0xAE000 bytes), for
 *                       finding the game's state by what changes
 * From jpog-recomp's JPOG_AUTO. */
typedef struct {
    int frame;
    char op[16];
    int a, b;
    char path[256];
} auto_step_t;
static auto_step_t g_auto[128];
static int g_nauto;
static int g_auto_init;

/* A key by name: its virtual-key code and DirectInput scan code. */
static int key_named(const char *n, uint32_t *vk, uint32_t *sc) {
    static const struct { const char *name; uint32_t vk, sc; } named[] = {
        { "esc", 0x1B, 0x01 }, { "enter", 0x0D, 0x1C }, { "space", 0x20, 0x39 }, { "tab", 0x09, 0x0F },
        { "shift", 0x10, 0x2A }, { "ctrl", 0x11, 0x1D }, { "up", 0x26, 0xC8 }, { "down", 0x28, 0xD0 },
        { "left", 0x25, 0xCB }, { "right", 0x27, 0xCD }, { "backspace", 0x08, 0x0E },
    };
    static const uint8_t letters[26] = { 0x1E, 0x30, 0x2E, 0x20, 0x12, 0x21, 0x22, 0x23, 0x17, 0x24, 0x25, 0x26, 0x32,
                                         0x31, 0x18, 0x19, 0x10, 0x13, 0x1F, 0x14, 0x16, 0x2F, 0x11, 0x2D, 0x15, 0x2C };
    for (size_t i = 0; i < sizeof named / sizeof *named; i++)
        if (!strcmp(n, named[i].name)) { *vk = named[i].vk, *sc = named[i].sc; return 1; }
    if (n[0] && !n[1] && n[0] >= 'a' && n[0] <= 'z') { *vk = (uint32_t)(n[0] - 'a' + 'A'), *sc = letters[n[0] - 'a']; return 1; }
    if (n[0] && !n[1] && n[0] >= '0' && n[0] <= '9') { *vk = (uint32_t)n[0], *sc = n[0] == '0' ? 0x0B : (uint32_t)(n[0] - '1' + 2); return 1; }
    return 0;
}

static void auto_parse(void) {
    g_auto_init = 1;
    const char *env = getenv("CNCR_AUTO");
    if (!env || !*env) return;
    static char buf[8192];
    snprintf(buf, sizeof buf, "%s", env);
    for (char *tok = strtok(buf, ","); tok && g_nauto < (int)(sizeof g_auto / sizeof *g_auto); tok = strtok(NULL, ",")) {
        auto_step_t *s = &g_auto[g_nauto];
        memset(s, 0, sizeof *s);
        char *c1 = strchr(tok, ':');
        if (!c1) continue;
        *c1++ = 0;
        s->frame = atoi(tok);
        char *c2 = strchr(c1, ':');
        if (c2) *c2++ = 0;
        snprintf(s->op, sizeof s->op, "%s", c1);
        if ((!strcmp(s->op, "move") || !strcmp(s->op, "at")) && c2) sscanf(c2, "%d:%d", &s->a, &s->b);
        else if (!strcmp(s->op, "poke") && c2) {                        /* poke:ADDR:VALUE (hex) */
            unsigned addr = 0, value = 0;
            if (sscanf(c2, "%x:%x", &addr, &value) == 2) s->a = (int)addr, s->b = (int)value;
        }
        else if (!strcmp(s->op, "dump") && c2) {                        /* dump:ADDR:LEN:PATH */
            unsigned addr = 0, len = 0;
            int used = 0;
            if (sscanf(c2, "%x:%x:%n", &addr, &len, &used) == 2) s->a = (int)addr, s->b = (int)len,
                snprintf(s->path, sizeof s->path, "%s", c2 + used);
        }
        else if (c2) snprintf(s->path, sizeof s->path, "%s", c2);      /* shot's path, hold's and release's key */
        g_nauto++;
    }
}

static void mouse_button(uint32_t msg) {
    int x, y;
    hle_input_position(&x, &y);
    hle_input_mouse(msg, x, y);
}

static void auto_tick(int f) {
    if (!g_auto_init) auto_parse();
    for (int i = 0; i < g_nauto; i++) {
        auto_step_t *s = &g_auto[i];
        uint32_t vk, sc;
        if (f != s->frame && f != s->frame + 2) continue;
        int now = f == s->frame;
        if (!strcmp(s->op, "hold") || !strcmp(s->op, "release")) {
            if (now && key_named(s->path, &vk, &sc)) hle_input_key(!strcmp(s->op, "hold"), vk, sc);
        } else if (key_named(s->op, &vk, &sc)) {
            hle_input_key(now, vk, sc);
        } else if (!strcmp(s->op, "at")) {
            if (now) hle_input_mouse(0x0200u /* WM_MOUSEMOVE */, s->a, s->b);
        } else if (!strcmp(s->op, "move")) {
            if (now) hle_input_motion(s->a, s->b);
        } else if (!strcmp(s->op, "click")) {
            mouse_button(now ? 0x0201u : 0x0202u);                   /* WM_LBUTTONDOWN, UP */
        } else if (!strcmp(s->op, "rclick")) {
            mouse_button(now ? 0x0204u : 0x0205u);                   /* WM_RBUTTONDOWN, UP */
        } else if (now && (!strcmp(s->op, "ldown") || !strcmp(s->op, "lup") ||
                           !strcmp(s->op, "rdown") || !strcmp(s->op, "rup"))) {
            mouse_button(s->op[0] == 'l' ? (s->op[1] == 'd' ? 0x0201u : 0x0202u) : (s->op[1] == 'd' ? 0x0204u : 0x0205u));
        } else if (now && !strcmp(s->op, "snap")) {         /* Game.exe's data, as it is now */
            FILE *o = fopen(s->path, "wb");
            if (o) fwrite(hle_ptr(0x007F4000u), 1, 0x000AE000u, o), fclose(o);
            fprintf(stderr, "[game] snap frame %d -> %s\n", f, s->path);
        } else if (now && !strcmp(s->op, "poke")) {         /* a dword of guest memory set, for experiments */
            fprintf(stderr, "[game] poke frame %d: 0x%08X = 0x%08X (was 0x%08X)\n", f, (uint32_t)s->a, (uint32_t)s->b,
                    MEM32((uint32_t)s->a));
            MEM32((uint32_t)s->a) = (uint32_t)s->b;
        } else if (now && !strcmp(s->op, "dump")) {         /* guest memory, LEN bytes at ADDR (hex) */
            FILE *o = fopen(s->path, "wb");
            if (o) fwrite(hle_ptr((uint32_t)s->a), 1, (size_t)(uint32_t)s->b, o), fclose(o);
            fprintf(stderr, "[game] dump frame %d: 0x%08X, 0x%X bytes -> %s\n", f, (uint32_t)s->a, (uint32_t)s->b, s->path);
        } else if (now && !strcmp(s->op, "shot")) {
            cncr_d3d8_shot(s->path);
            fprintf(stderr, "[game] shot frame %d -> %s\n", f, s->path);
        } else if (now) {
            fprintf(stderr, "[game] CNCR_AUTO: no step %s\n", s->op);
        }
    }
}

int cncr_frames;
int cncr_fps;                                   /* --fps: headless frames a second, at most (0: as fast as it goes) */
static int max_frames;
const char *cncr_shot;                          /* --shot: the last frame, as a BMP */

/* --fps N: hold a headless run to N frames a second, as a window is held to
 * the display's, so the game's own timing sees what it would on a screen. */
static void pace(void) {
    static struct timespec next;
    if (cncr_fps <= 0) return;
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    long step = 1000000000L / cncr_fps;
    if (!next.tv_sec) next = now;
    next.tv_nsec += step;
    while (next.tv_nsec >= 1000000000L) next.tv_nsec -= 1000000000L, next.tv_sec++;
    long ahead = (next.tv_sec - now.tv_sec) * 1000000000L + (next.tv_nsec - now.tv_nsec);
    if (ahead > 0) { struct timespec d = { ahead / 1000000000L, ahead % 1000000000L }; nanosleep(&d, NULL); }
    else if (ahead < -step * 4) next = now;                  /* fell behind (a load): don't race to catch up */
}

void cncr_game_on_present(void) {
    pace();
    cncr_frames++;
    auto_tick(cncr_frames);
    if (cncr_verbose && (cncr_frames == 1 || cncr_frames % 300 == 0)) {     /* and how fast, since the last */
        static struct timespec last;
        struct timespec now;
        clock_gettime(CLOCK_MONOTONIC, &now);
        double dt = (now.tv_sec - last.tv_sec) + (now.tv_nsec - last.tv_nsec) / 1e9;
        if (cncr_frames > 1) fprintf(stderr, "[game] frame %d, %.1f a second\n", cncr_frames, 300 / dt);
        else fprintf(stderr, "[game] frame 1\n");
        last = now;
    }
    if (max_frames > 0 && cncr_frames >= max_frames) {
        fprintf(stderr, "[game] %d frames; exiting 0\n", cncr_frames);
        if (cncr_shot) fprintf(stderr, "[game] %s %s\n", cncr_d3d8_shot(cncr_shot) ? "wrote" : "could not write", cncr_shot);
        if (cncr_verbose) cncr_d3d8_summary();
        hle_exit(0);
    }
}

int cncr_run_game(int frames) {
    cncr_module *exe = cncr_exe();
    if (!exe || !exe->img.entry) { fprintf(stderr, "[game] no Game.exe entry point\n"); return 1; }
    max_frames = frames;
    fprintf(stderr, "[game] entering Game.exe at 0x%08X\n", exe->img.entry);
    uint32_t rc = hle_call_guest(exe->img.entry, 0, NULL);
    fprintf(stderr, "[game] Game.exe returned %u after %d frames\n", rc, cncr_frames);
    if (cncr_verbose) cncr_d3d8_summary();
    return (int)rc;
}
