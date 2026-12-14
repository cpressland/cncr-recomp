/*
 * settings.c - the host's own settings, on F10 and in User/cncr.ini.
 *
 * F10 opens a menu over the picture (win32hle's hle_screen_menu, the game
 * has no input while it is open):
 *
 *   Field of view   on foot, across a 4:3 view: the game's 70 degrees, or
 *                   80 to 110. Every gameplay camera (CCameraClass::Apply,
 *                   on foot, third person, each vehicle's) widens by the
 *                   same ratio, so a tank's 85 stays wider than walking's
 *                   70; zoomed views (a scope, binoculars) and cutscenes
 *                   keep the game's. On a wide display hor+ (widescreen.c)
 *                   adds to the sides as before.
 *   Frame rate      60 a second, as the presenter paces a game by default,
 *                   or the display's refresh (HLE_MAX_FPS=0): 120 on a
 *                   ProMotion Mac, 144 or more on a fast monitor. The game's
 *                   simulation runs on the time between frames (Combat's
 *                   TimeManager, in milliseconds), so it moves the same at
 *                   either; this one is read as the game starts, so a
 *                   change shows from the next start.
 *   Widescreen      hor+ on a wide display, or the 4:3 view stretched
 *                   (--no-widescreen); the 3D view changes at once.
 *   Full screen     as F11.
 *
 * What is chosen is written to User/cncr.ini (beside registry.txt) and read
 * at the next start; a command-line option wins over it for that run.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <SDL2/SDL.h>

#include "win32hle.h"
#include "cncr.h"

int cncr_fov;                       /* degrees on foot at 4:3; 0: the game's (70) */
int cncr_max_fps = -1;              /* 60, or 0: the display's refresh; -1: not set */
static int g_given;                 /* CNCR_SET_*: set on the command line, not from the file */
static char g_path[1024];
static int g_fps_started = -1;      /* what this run paces at */

#define GAME_FOV 70

/* ---- the file: "key=value" lines ---- */
static void save(void) {
    if (!g_path[0]) return;
    FILE *f = fopen(g_path, "w");
    if (!f) { fprintf(stderr, "[cncr] cannot write %s\n", g_path); return; }
    fprintf(f, "# cncr's own settings (F10 in the game); the game's are in registry.txt\n");
    fprintf(f, "fov=%d\n", cncr_fov);
    fprintf(f, "max_fps=%d\n", cncr_max_fps < 0 ? 60 : cncr_max_fps);
    fprintf(f, "widescreen=%d\n", cncr_widescreen);
    fclose(f);
}

void cncr_settings_load(const char *user_dir, int given) {
    g_given = given;
    snprintf(g_path, sizeof g_path, "%s/cncr.ini", user_dir);
    FILE *f = fopen(g_path, "r");
    char line[256];
    while (f && fgets(line, sizeof line, f)) {
        int v;
        if (sscanf(line, "fov=%d", &v) == 1 && !(given & CNCR_SET_FOV)) cncr_fov = v;
        else if (sscanf(line, "max_fps=%d", &v) == 1 && !(given & CNCR_SET_FPS)) cncr_max_fps = v;
        else if (sscanf(line, "widescreen=%d", &v) == 1 && !(given & CNCR_SET_WIDE)) cncr_widescreen = v != 0;
    }
    if (f) fclose(f);
    if (cncr_fov && (cncr_fov < 50 || cncr_fov > 130)) cncr_fov = 0;
    if (cncr_max_fps < 0) cncr_max_fps = 60;
    /* The presenter reads HLE_MAX_FPS at its first flip; one in the
     * environment is the player's own and stays. */
    if (!getenv("HLE_MAX_FPS")) {
        char v[16];
        snprintf(v, sizeof v, "%d", cncr_max_fps);
        setenv("HLE_MAX_FPS", v, 1);
    }
    g_fps_started = atoi(getenv("HLE_MAX_FPS"));
    char rate[32];
    snprintf(rate, sizeof rate, g_fps_started ? "%d a second" : "the display's", g_fps_started);
    fprintf(stderr, "[cncr] field of view %d on foot, frame rate %s, %s (F10 to change)\n",
            cncr_fov ? cncr_fov : GAME_FOV, rate, cncr_widescreen ? "hor+" : "4:3 stretched");
}

/* ---- the field of view: CCameraClass::Apply's Set_View_Plane ---- */
static int g_gameplay_camera;
void cncr_fov_camera(int on) { g_gameplay_camera = on; }

/* The half-width (tan of half the horizontal) a gameplay camera asks for,
 * widened to the setting. Its own FOV over 65 degrees (on foot 70, third
 * person 75, a vehicle 85) is widened by the whole ratio, under 40 (a
 * scope) not at all, and between by part, so zooming in moves smoothly. */
double cncr_fov_widen(double half_w, float hfov) {
    if (!g_gameplay_camera || !cncr_fov || cncr_fov == GAME_FOV) return half_w;
    const double d2r = 3.14159265358979 / 180.0;
    double k = tan(cncr_fov * 0.5 * d2r) / tan(GAME_FOV * 0.5 * d2r);
    double t = (hfov / d2r - 40.0) / 25.0;
    t = t < 0 ? 0 : t > 1 ? 1 : t;
    half_w *= 1.0 + (k - 1.0) * t;
    double most = tan(150.0 * 0.5 * d2r);              /* never past 150 degrees at 4:3 */
    return half_w > most ? most : half_w;
}

/* ---- the menu ---- */
enum { ID_FOV = 100, ID_FPS60 = 200, ID_FPSDISPLAY, ID_WIDE = 300, ID_FULL = 400 };
static const int k_fovs[] = { GAME_FOV, 80, 90, 100, 110 };
#define NFOV (int)(sizeof k_fovs / sizeof k_fovs[0])
static hle_menu_item_t g_fov_items[NFOV], g_fps_items[2], g_items[5];
static char g_fov_label[NFOV][48], g_fps_label[2][64];

static void chosen(int id) {
    if (id >= ID_FOV && id < ID_FOV + NFOV) {
        int v = k_fovs[id - ID_FOV];
        cncr_fov = v == GAME_FOV ? 0 : v;
        fprintf(stderr, "[cncr] field of view %d\n", v);
    } else if (id == ID_FPS60 || id == ID_FPSDISPLAY) {
        cncr_max_fps = id == ID_FPS60 ? 60 : 0;
        fprintf(stderr, "[cncr] frame rate %s from the next start\n", cncr_max_fps ? "60 a second" : "the display's");
    } else if (id == ID_WIDE) {
        cncr_widescreen = !cncr_widescreen;
        fprintf(stderr, "[cncr] widescreen %s\n", cncr_widescreen ? "hor+" : "off: the 4:3 view stretched");
    } else if (id == ID_FULL) {
        int full = 0;
        hle_screen_settings(NULL, &full);
        hle_screen_fullscreen(!full);
        return;
    }
    save();
}

static void open_menu(void) {
    int cur = cncr_fov ? cncr_fov : GAME_FOV;
    for (int i = 0; i < NFOV; i++) {
        snprintf(g_fov_label[i], sizeof g_fov_label[i], k_fovs[i] == GAME_FOV ? "%d\xC2\xB0 (the game's)" : "%d\xC2\xB0", k_fovs[i]);
        g_fov_items[i] = (hle_menu_item_t){ g_fov_label[i], NULL, ID_FOV + i, k_fovs[i] == cur, NULL, 0 };
    }
    int fps = cncr_max_fps < 0 ? 60 : cncr_max_fps;
    snprintf(g_fps_label[0], sizeof g_fps_label[0], "60 a second%s", g_fps_started == 60 && fps != 60 ? " (now)" : "");
    snprintf(g_fps_label[1], sizeof g_fps_label[1], "The display's refresh%s", g_fps_started == 0 && fps != 0 ? " (now)" : "");
    g_fps_items[0] = (hle_menu_item_t){ g_fps_label[0], NULL, ID_FPS60, fps == 60, NULL, 0 };
    g_fps_items[1] = (hle_menu_item_t){ g_fps_label[1], NULL, ID_FPSDISPLAY, fps == 0, NULL, 0 };
    int full = 0;
    hle_screen_settings(NULL, &full);
    int n = 0;
    g_items[n++] = (hle_menu_item_t){ "Field of view", NULL, 0, 0, g_fov_items, NFOV };
    g_items[n++] = (hle_menu_item_t){ fps != g_fps_started ? "Frame rate (from the next start)" : "Frame rate", NULL, 0, 0, g_fps_items, 2 };
    g_items[n++] = (hle_menu_item_t){ "Widescreen view", NULL, ID_WIDE, cncr_widescreen, NULL, 0 };
    g_items[n++] = (hle_menu_item_t){ NULL, NULL, 0, 0, NULL, 0 };
    g_items[n++] = (hle_menu_item_t){ "Full screen", "F11", ID_FULL, full, NULL, 0 };
    hle_screen_menu(g_items, n, chosen);
}

static int key(int sc, int down) {
    if (sc != SDL_SCANCODE_F10) return 0;
    if (down && !hle_screen_menu_open()) open_menu();
    return 1;                                           /* F10 is never the game's */
}

void cncr_settings_start(void) {
    if (!cncr_headless) hle_screen_key_hook = key;
}
