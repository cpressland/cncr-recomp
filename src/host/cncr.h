/* cncr.h - what the host's files share. */
#pragma once
#include <stdint.h>
#include "win32hle.h"
#include "pe_loader.h"
#include "recomp_target.h"

#define CNCR_MAX_MODULES 16

typedef struct {
    const char *file;        /* its name: Scripts.dll */
    const char *path;        /* where in the game folder */
    pe_image    img;
    int         is_exe;
    int         on_demand;   /* loaded with LoadLibrary (Scripts.dll, Miles' providers) */
    int         refs;        /* ...how many loads it has not freed */
    int         state;       /* 0 not attached, 1 attaching, 2 attached */
    int         missing;     /* imports from a module of the game this build has not lifted */
} cncr_module;

extern cncr_module g_cncr_mod[CNCR_MAX_MODULES];
extern int g_cncr_nmod, g_cncr_stubs, cncr_verbose;
extern int cncr_headless;                /* no window, no sound device */

/* loader.c: map and bind every module, and attach them as Windows would */
int  cncr_load(const char *game);
int  cncr_attach(cncr_module *m);
int  cncr_attach_dlls(void);
cncr_module *cncr_module_named(const char *dll);
cncr_module *cncr_module_at(uint32_t base);
cncr_module *cncr_exe(void);
uint32_t cncr_export(const char *dll, const char *name);
uint32_t cncr_export_of(const cncr_module *m, const char *name, uint32_t ordinal);
uint32_t cncr_load_library(const char *name);   /* a lifted module the game loads: its base, or 0 */
int  cncr_free_library(uint32_t base);          /* 1 if base was one */

void cncr_setjmp3(void);                        /* setjmp.c */
void cncr_longjmp(void);
void cncr_cpuid(void);                          /* cpu.c */

/* game.c: run Game.exe */
int  cncr_run_game(int frames);
void cncr_clock_start(void);                     /* CNCR_CLOCK=FPS: clocks that run on frames */
void cncr_game_on_present(void);                /* each Present: the frame count, --frames */
extern int cncr_frames;
extern int cncr_fps;
extern const char *cncr_shot;

/* pad.c: a game controller as the game's keyboard and mouse (CNCR_VPAD for tests) */
void cncr_pad_start(void);

/* audio.c: CNCR_WAV, the game's sound written to a file */
void cncr_audio_capture(void);

/* registry.c: what the installer and WWConfig would have written */
void cncr_seed_registry(int windowed, int width, int height);
void cncr_clear_init_flag(void);
void cncr_display_override(int windowed, int width, int height);   /* --windowed, --size */
void cncr_skip_intro(void);                 /* --skip-intro */            /* after the player's registry is loaded */

/* d3d8.c */
void cncr_d3d8_summary(void);                   /* the Direct3D 8 calls made, at exit */
int  cncr_d3d8_shot(const char *path);          /* the back buffer as a BMP */
void cncr_d3d8_size(uint32_t *w, uint32_t *h);  /* the back buffer's size */
int  cncr_d3d8_is_backbuffer(void);             /* drawing to the back buffer */
void cncr_write_bmp(const char *path, const uint8_t *bgra, uint32_t w, uint32_t h);

extern const win32hle_shim cncr_d3d8_shims[];   /* d3d8.c */
extern const win32hle_shim cncr_shims[];        /* shims.c */

/* d3d8.c: the device's size, as last made or reset (0 before) */
extern int cncr_device_w, cncr_device_h;
/* widescreen.c: off with --no-widescreen */
extern int cncr_widescreen;
extern int cncr_ui_scale;                /* --ui-scale: menus at the height over N */

/* settings.c: F10's menu and User/cncr.ini */
#define CNCR_SET_FOV  1                  /* given on the command line: the file's is not used */
#define CNCR_SET_FPS  2
#define CNCR_SET_WIDE 4
extern int cncr_fov;                     /* degrees on foot at 4:3; 0: the game's 70 */
extern int cncr_max_fps;                 /* 60, or 0: the display's refresh */
void   cncr_settings_load(const char *user_dir, int given);
void   cncr_settings_start(void);        /* F10, once the window is open */
double cncr_fov_widen(double half_w, float hfov);
