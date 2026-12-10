/*
 * registry.c - what Renegade's installer and WWConfig, its settings program,
 * would have left in the registry (docs/RECON.md, "Starting the game").
 *
 * The game reads its display mode from HKLM\Software\Westwood\Renegade\Render
 * at start-up and won't start without it. RenderDeviceName has to be the
 * name our Direct3D 8 gives its one adapter (d3d8.c GetAdapterIdentifier),
 * or the game finds no such device. Debug\GameInitInProgress is set while
 * the game starts and cleared once it's up; left set (a run that faulted on
 * the way), the next start would run wwconfig.exe, so it is cleared here.
 *
 * main.c seeds these, then loads the player's registry file over them (what
 * the game wrote last time, its own settings among it), so the player's
 * win, then clears the start-up flag (cncr_clear_init_flag).
 */
#include <stdint.h>
#include <stdio.h>

#include "win32hle.h"
#include "cncr.h"

#define HKLM 0x80000002u
#define KEY "Software\\Westwood\\Renegade"
#define ADAPTER "NVIDIA GeForce4 Ti 4600"      /* d3d8.c: GetAdapterIdentifier's Description */

void cncr_seed_registry(int windowed, int width, int height) {
    hle_reg_set_string(HKLM, KEY "\\Render", "RenderDeviceName", ADAPTER);
    hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceWidth", (uint32_t)width);
    hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceHeight", (uint32_t)height);
    hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceDepth", 32);
    hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceWindowed", windowed ? 1u : 0u);
    hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceTextureDepth", 32);
    if (cncr_verbose)
        fprintf(stderr, "[registry] Render: %s, %dx%d, 32-bit, %s\n", ADAPTER, width, height,
                windowed ? "windowed" : "full screen");
}

/* --skip-intro: the game's own options (Options\SkipAllIntroMovies, which
 * its console sets, and IntroMovieSkipAllowed, which lets Escape end one). */
void cncr_skip_intro(void) {
    hle_reg_set_dword(HKLM, KEY "\\Options", "SkipAllIntroMovies", 1);
    hle_reg_set_dword(HKLM, KEY "\\Options", "IntroMovieSkipAllowed", 1);
}

/* What the command line asked for (--windowed, --size), over the player's
 * saved display mode: the game writes it back each run, so a mode given once
 * stays until another is given. -1 or 0: leave it as saved. */
void cncr_display_override(int windowed, int width, int height) {
    if (windowed >= 0) hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceWindowed", (uint32_t)windowed);
    if (width > 0 && height > 0) {
        hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceWidth", (uint32_t)width);
        hle_reg_set_dword(HKLM, KEY "\\Render", "RenderDeviceHeight", (uint32_t)height);
    }
}

void cncr_clear_init_flag(void) {
    hle_reg_set_dword(HKLM, KEY "\\Debug", "GameInitInProgress", 0);
}
