/*
 * game.c - run Game.exe: its own C runtime start-up (the CRT is linked in,
 * so the entry point is MSVC 6's WinMainCRTStartup), which reaches WinMain.
 *
 * cncr_game_on_present counts the frames the game shows (d3d8.c calls it
 * from Present), and --frames N ends the run after N of them, exit 0: the
 * Phase 3 check that the main loop keeps going. CNCR_AUTO plays scripted
 * input at given frames, for headless tests (jpog-recomp's JPOG_AUTO):
 * FRAME:esc|enter|space|up|down|left|right|tab, FRAME:move:DX:DY, FRAME:at:X:Y,
 * FRAME:click, FRAME:shot:PATH, comma-separated.
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "win32hle.h"
#include "cncr.h"

/* Optional scripted input for headless gameplay tests (CNCR_AUTO env var):
 * comma-separated steps: FRAME:esc | FRAME:enter | FRAME:space |
 * FRAME:move:DX:DY | FRAME:click | FRAME:shot:PATH */
typedef struct {
    int frame;
    char op[16];
    int a, b;
    char path[256];
} auto_step_t;
static auto_step_t g_auto[64];
static int g_nauto;
static int g_auto_init;

static void auto_parse(void) {
    g_auto_init = 1;
    const char *env = getenv("CNCR_AUTO");
    if (!env || !*env) return;
    char buf[2048];
    snprintf(buf, sizeof buf, "%s", env);
    for (char *tok = strtok(buf, ","); tok && g_nauto < 64; tok = strtok(NULL, ",")) {
        auto_step_t *s = &g_auto[g_nauto];
        memset(s, 0, sizeof *s);
        char *c1 = strchr(tok, ':');
        if (!c1) continue;
        *c1++ = 0;
        s->frame = atoi(tok);
        char *c2 = strchr(c1, ':');
        if (c2) *c2++ = 0;
        snprintf(s->op, sizeof s->op, "%s", c1);
        if ((!strcmp(s->op, "move") || !strcmp(s->op, "at")) && c2) {
            sscanf(c2, "%d:%d", &s->a, &s->b);
        } else if (!strcmp(s->op, "shot") && c2) {
            snprintf(s->path, sizeof s->path, "%s", c2);
        }
        g_nauto++;
    }
}

static void auto_tick(int f) {
    if (!g_auto_init) auto_parse();
    for (int i = 0; i < g_nauto; i++) {
        auto_step_t *s = &g_auto[i];
        if (!strcmp(s->op, "esc") || !strcmp(s->op, "enter") || !strcmp(s->op, "space") ||
            !strcmp(s->op, "right") || !strcmp(s->op, "left") || !strcmp(s->op, "up") ||
            !strcmp(s->op, "down") || !strcmp(s->op, "tab") || !strcmp(s->op, "b")) {
            uint32_t vk = 0, sc = 0;
            if (!strcmp(s->op, "esc"))        { vk = 0x1Bu; sc = 0x01u; }
            else if (!strcmp(s->op, "enter")) { vk = 0x0Du; sc = 0x1Cu; }
            else if (!strcmp(s->op, "space")) { vk = 0x20u; sc = 0x39u; }
            else if (!strcmp(s->op, "right")) { vk = 0x27u; sc = 0xCDu; }
            else if (!strcmp(s->op, "left"))  { vk = 0x25u; sc = 0xCBu; }
            else if (!strcmp(s->op, "up"))    { vk = 0x26u; sc = 0xC8u; }
            else if (!strcmp(s->op, "down"))  { vk = 0x28u; sc = 0xD0u; }
            else if (!strcmp(s->op, "tab"))   { vk = 0x09u; sc = 0x0Fu; }
            else if (!strcmp(s->op, "b"))     { vk = 0x42u; sc = 0x30u; }
            if (f == s->frame) hle_input_key(1, vk, sc);
            else if (f == s->frame + 2) hle_input_key(0, vk, sc);
        } else if (!strcmp(s->op, "at")) {      /* the pointer to (X, Y) on the screen */
            if (f == s->frame) hle_input_mouse(0x0200u /* WM_MOUSEMOVE */, s->a, s->b);
        } else if (!strcmp(s->op, "move")) {
            if (f == s->frame) hle_input_motion(s->a, s->b);
        } else if (!strcmp(s->op, "click")) {
            int x, y;
            hle_input_position(&x, &y);
            if (f == s->frame) hle_input_mouse(0x0201u /* WM_LBUTTONDOWN */, x, y);
            else if (f == s->frame + 2) hle_input_mouse(0x0202u /* WM_LBUTTONUP */, x, y);
        } else if (!strcmp(s->op, "shot")) {
            if (f == s->frame) {
                cncr_d3d8_shot(s->path);
                fprintf(stderr, "[game] shot frame %d -> %s\n", f, s->path);
            }
        }
    }
}

int cncr_frames;
static int max_frames;
const char *cncr_shot;                          /* --shot: the last frame, as a BMP */

void cncr_game_on_present(void) {
    cncr_frames++;
    auto_tick(cncr_frames);
    if (cncr_verbose && (cncr_frames == 1 || cncr_frames % 600 == 0))
        fprintf(stderr, "[game] frame %d\n", cncr_frames);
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
