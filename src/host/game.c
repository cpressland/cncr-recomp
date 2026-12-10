/*
 * game.c - run Game.exe: its own C runtime start-up (the CRT is linked in,
 * so the entry point is MSVC 6's WinMainCRTStartup), which reaches WinMain.
 *
 * cncr_game_on_present counts the frames the game shows (d3d8.c calls it
 * from Present), and --frames N ends the run after N of them, exit 0: the
 * Phase 3 check that the main loop keeps going.
 */
#include <stdint.h>
#include <stdio.h>

#include "win32hle.h"
#include "cncr.h"

int cncr_frames;
static int max_frames;
const char *cncr_shot;                          /* --shot: the last frame, as a BMP */

void cncr_game_on_present(void) {
    cncr_frames++;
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
