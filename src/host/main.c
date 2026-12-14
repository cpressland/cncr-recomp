/*
 * Command & Conquer: Renegade - the native host, for macOS and Linux.
 *
 * The lifted C of the game's modules (run_lift.py) on pcrecomp's
 * runtime/win32hle: each is mapped and bound to the others (loader.c), and
 * every other import is win32hle's or this host's (shims.c, d3d8.c). The
 * guest's memory is one 4 GB block of the host's; the game folder is drive
 * C:, and what the game writes (saves, settings, its registry) goes to User/
 * beside it, leaving the installed game as it was.
 *
 * In the shape of jpog-recomp's main.c.
 */
#define _GNU_SOURCE
#include <limits.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#include "win32hle.h"
#include "host.h"
#include "cncr.h"

int cncr_verbose;
int cncr_headless;

/* A function the lift left as a stub (run_lift.py writes none, today). */
void recomp_not_lifted(uint32_t va) { hle_fatal("sub_%08X was not lifted", va); }

static void report(const char *why) {
    fprintf(stderr, "\n=== %s ===\n  in lifted sub_%08X, last import %s, frame %d\n", why, g_cur_func,
            g_cur_import ? g_cur_import : "(none)", cncr_frames);
    fprintf(stderr, "  eax=%08X ecx=%08X edx=%08X ebx=%08X esp=%08X ebp=%08X esi=%08X edi=%08X\n",
            g_eax, g_ecx, g_edx, g_ebx, g_esp, g_ebp, g_esi, g_edi);
    fprintf(stderr, "last indirect calls (newest first):\n");
    for (int i = 1; i <= 24 && i <= (int)g_icall_trace_idx; i++) {
        uint32_t k = (g_icall_trace_idx - i) & (ICALL_TRACE_SIZE - 1);
        const char *nm = hle_name(g_icall_trace[k]);
        fprintf(stderr, "  0x%08X  from 0x%08X  %s\n", g_icall_trace[k], g_icall_from[k], nm ? nm : "");
    }
}
static void on_fault(int sig, siginfo_t *si, void *uc) {
    static volatile int once;
    (void)uc;
    if (__sync_lock_test_and_set(&once, 1)) _exit(3);
    char why[96];
    uintptr_t a = (uintptr_t)si->si_addr, base = (uintptr_t)g_mem_base;
    if (a >= base && a - base < 0x100000000ull)
        snprintf(why, sizeof why, "fault: signal %d at guest 0x%08X", sig, (uint32_t)(a - base));
    else
        snprintf(why, sizeof why, "fault: signal %d, host address %p", sig, si->si_addr);
    report(why);
    _exit(3);
}

/* What the game writes goes into User/ beside the game folder: the files
 * (hle_set_overlay) and the registry (User/registry.txt). */
static void setup_user_dir(const char *game, int given) {
    static char dir[PATH_MAX + 32], reg[PATH_MAX + 64];
    snprintf(dir, sizeof dir, "%s/../User", game);
    mkdir(dir, 0755);
    hle_set_overlay(game, dir);
    snprintf(reg, sizeof reg, "%s/registry.txt", dir);
    hle_reg_load(reg);
    cncr_settings_load(dir, given);
}

static void usage(void) {
    printf("usage: cncr [--game DIR] [--run [--frames N [--shot FILE.bmp]]] [--windowed | --fullscreen] [--size WxH | --scale N] [--headless] [--verbose] [--trace]\n"
           "  --game DIR    the game folder (default: game)\n"
           "  --run         run the game (Game.exe)\n"
           "  --frames N    end the run, exit 0, after N frames shown\n"
           "  --shot FILE   ...and save the last of them as a BMP\n"
           "  --windowed    in a window (the game's RenderDeviceWindowed), not full screen\n"
           "  --fullscreen  full screen, the game's device too (without either: what the game saved last)\n"
           "  --size WxH    the display mode the game starts in (default 800x600, WWConfig's; then what it saved)\n"
           "  --ui-scale N  menus at the display's height over N, in 4:3 (default: about 600 lines high)\n"
           "  --no-widescreen  a wide display as the game made it: the 4:3 view stretched\n"
           "  --fov N       field of view on foot, degrees across at 4:3 (the game's: 70; F10 in the game)\n"
           "  --max-fps N   frames a second at most (default 60; 0: the display's refresh; F10 in the game)\n"
           "  --scale N     the display's size over N, scaled up to fill it: menus and text N times larger\n"
           "  --skip-intro  no intro movies, and Escape ends a movie (the game's own options)\n"
           "  --headless    no window, and sound to no device (for tests)\n"
           "  --fps N       at most N frames a second (a headless run is otherwise unpaced)\n"
           "CNCR_WAV=FILE  everything the game plays, written to FILE as a WAV\n"
           "  --verbose     each module and stub as it is bound, the Direct3D 8 calls at exit\n"
           "  --trace       every import call, as it is made\n"
           "Without --run: map and bind the modules, and say what is missing.\n");
}

__attribute__((visibility("default"))) int cncr_main(int argc, char **argv) {
    const char *game = "game";
    int run = 0, frames = 0, windowed = 0, fullscreen = 0, width = 800, height = 600, skip_intro = 0, size_given = 0, scale = 0, given = 0;
    setvbuf(stderr, NULL, _IONBF, 0);
    for (int i = 1; i < argc; i++) {
        if (!strcmp(argv[i], "--game") && i + 1 < argc) game = argv[++i];
        else if (!strcmp(argv[i], "--run")) run = 1;
        else if (!strcmp(argv[i], "--frames") && i + 1 < argc) frames = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--windowed")) windowed = 1, fullscreen = 0;
        else if (!strcmp(argv[i], "--fullscreen")) fullscreen = 1, windowed = 0;
        else if (!strcmp(argv[i], "--skip-intro")) skip_intro = 1;
        else if (!strcmp(argv[i], "--fps") && i + 1 < argc) cncr_fps = atoi(argv[++i]);
        else if (!strcmp(argv[i], "--shot") && i + 1 < argc) {
            static char path[PATH_MAX * 2];  /* absolute: the host goes to the game folder */
            const char *s = argv[++i];
            if (s[0] != '/' && getcwd(path, sizeof path)) snprintf(path + strlen(path), sizeof path - strlen(path), "/%s", s);
            else snprintf(path, sizeof path, "%s", s);
            cncr_shot = path;
        }
        else if (!strcmp(argv[i], "--size") && i + 1 < argc) {
            size_given = 1;
            if (sscanf(argv[++i], "%dx%d", &width, &height) != 2 || width < 320 || height < 200) {
                fprintf(stderr, "--size wants WxH, such as 1024x768\n");
                return 1;
            }
        }
        else if (!strcmp(argv[i], "--scale") && i + 1 < argc) {
            scale = atoi(argv[++i]);
            if (scale < 1 || scale > 8) { fprintf(stderr, "--scale wants 1 to 8\n"); return 1; }
        }
        else if (!strcmp(argv[i], "--ui-scale") && i + 1 < argc) {
            cncr_ui_scale = atoi(argv[++i]);
            if (cncr_ui_scale < 1 || cncr_ui_scale > 8) { fprintf(stderr, "--ui-scale wants 1 to 8\n"); return 1; }
        }
        else if (!strcmp(argv[i], "--no-widescreen")) cncr_widescreen = 0, given |= CNCR_SET_WIDE;
        else if (!strcmp(argv[i], "--fov") && i + 1 < argc) {
            cncr_fov = atoi(argv[++i]), given |= CNCR_SET_FOV;
            if (cncr_fov < 50 || cncr_fov > 130) { fprintf(stderr, "--fov wants 50 to 130 degrees (the game's is 70)\n"); return 1; }
            if (cncr_fov == 70) cncr_fov = 0;
        }
        else if (!strcmp(argv[i], "--max-fps") && i + 1 < argc) {
            cncr_max_fps = atoi(argv[++i]), given |= CNCR_SET_FPS;
            if (cncr_max_fps < 0) { fprintf(stderr, "--max-fps wants N, or 0 for the display's refresh\n"); return 1; }
            char v[16]; snprintf(v, sizeof v, "%d", cncr_max_fps); setenv("HLE_MAX_FPS", v, 1);
        }
        else if (!strcmp(argv[i], "--headless")) cncr_headless = 1;
        else if (!strcmp(argv[i], "--verbose")) cncr_verbose = 1;
        else if (!strcmp(argv[i], "--trace")) win32hle_trace = 1;
        else { usage(); return strcmp(argv[i], "--help") != 0; }
    }
    char full[PATH_MAX];
    if (!realpath(game, full)) { fprintf(stderr, "no game folder at %s\n", game); return 1; }
    {   /* faults report on their own stack: a guest stack overflow is one */
        static uint8_t alt[1 << 16];
        stack_t ss = { .ss_sp = alt, .ss_size = sizeof alt };
        sigaltstack(&ss, NULL);
        struct sigaction sa;
        memset(&sa, 0, sizeof sa);
        sa.sa_sigaction = on_fault;
        sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
        int sigs[] = { SIGSEGV, SIGBUS, SIGFPE, SIGILL };
        for (int i = 0; i < 4; i++) sigaction(sigs[i], &sa, NULL);
    }
    /* Headless is silent too: SDL's dummy driver, which still mixes in real
     * time (CNCR_WAV can record it), rather than the speakers. */
    if (cncr_headless) setenv("SDL_AUDIODRIVER", "dummy", 1);
    cncr_audio_capture();
    cncr_clock_start();                      /* CNCR_CLOCK: before the runtime's clocks */
    win32hle_register(cncr_shims);           /* first: the game's own answers win */
    win32hle_register(cncr_d3d8_shims);
    win32hle_register(win32hle_eh32);
    recomp_host_init();
    hle_set_drive('C', full);
    hle_set_command_line("\"C:\\Game.exe\"");
    /* The modules, before anything allocates: the heap is placed above them. */
    if (cncr_load(full) != 0) return 1;
    printf(CNCR_TITLE " recomp host: %u lifted functions, %d modules, %d imports not implemented yet%s\n",
           recomp_dispatch_count, g_cncr_nmod, g_cncr_stubs, g_cncr_stubs && !cncr_verbose ? " (--verbose lists them)" : "");
    if (!run) return 0;
    fflush(stdout);
    if (chdir(full) != 0) { fprintf(stderr, "cannot enter %s\n", full); return 1; }
    cncr_seed_registry(windowed, width, height);
    setup_user_dir(full, given);             /* the player's registry, over the seed; cncr.ini */
    cncr_clear_init_flag();
    if (skip_intro) cncr_skip_intro();
    int bad = cncr_attach_dlls();
    if (bad) { fprintf(stderr, "%d modules would not attach\n", bad); return 1; }
    if (hle_screen_open(CNCR_TITLE, !windowed, cncr_headless) != 0) return 1;
    /* --scale N: the game drawn at the display's size over N (the window
     * scales it up to fill the display), since its menus and text are laid
     * out in pixels and come out small on a large display. widescreen.c
     * makes a wide one show more to the sides; with --no-widescreen the
     * game is drawn at 4:3, as it was made, and letterboxed. Read once the
     * window is open, on its display. */
    int dw, dh;
    if (scale && !size_given && hle_screen_desktop(&dw, &dh)) {
        height = dh / scale, width = cncr_widescreen ? dw / scale : height * 4 / 3, size_given = 1;
        if (width > dw / scale) width = dw / scale, height = width * 3 / 4;   /* a display narrower than 4:3 */
        width &= ~1, height &= ~1;
        if (width < 640 || height < 480) width = 640, height = 480;
        fprintf(stderr, "[cncr] --scale %d: %dx%d on a %dx%d display\n", scale, width, height, dw, dh);
    }
    cncr_display_override(windowed ? 1 : fullscreen ? 0 : -1, size_given ? width : 0, size_given ? height : 0);
    cncr_pad_start();
    cncr_settings_start();
    hle_exit(cncr_run_game(frames));
    return 0;
}
