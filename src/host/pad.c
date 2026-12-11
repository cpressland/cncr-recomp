/*
 * pad.c - a game controller as Renegade's keyboard and mouse.
 *
 * The game has no real controller support (its default_input.cfg says so:
 * one DirectInput joystick, read as four directions and some buttons, and
 * no analogue look). So SDL's GameController (an Xbox pad, a PlayStation
 * pad, a Steam Deck's controls; Xbox names below) is read each frame (the
 * screen's poll hook) and becomes the keys and mouse the game's own default
 * bindings already answer, through win32hle's input path, as tpw-recomp's
 * pad.c does for Theme Park World (once a game frame: see poll):
 *
 *   left stick         move: W A S D
 *   left stick in      walk, while held: Shift
 *   right stick        look and aim: the mouse, on a curve (fine near the
 *                      middle, fast at the edge); in a menu, the pointer
 *   right stick in     first or third person: F
 *   RT / LT            fire / second fire, the scope: the left and right
 *                      mouse buttons (RT clicks in a menu)
 *   A / B              jump: Space / crouch: C
 *   X / Y              reload: R / use, open, get in: E
 *   RB / LB            next / previous weapon: Enter / '
 *   d-pad up / down    zoom in / out: the wheel
 *   d-pad left         the map: M
 *   d-pad right        turn around: X
 *   Start              the menu: Escape
 *   Back               the objectives: Tab
 *
 * The first controller found is used, and a later one is found as it's
 * plugged in. On a Steam Deck that's Steam's virtual Xbox 360 pad.
 *
 * CNCR_VPAD=FILE: a virtual controller (SDL's), driven by FILE, for tests
 * without one: lines "FRAME control value", the frame counted as --frames
 * counts; control a b x y back guide start ls rs lb rb up down left right
 * (value 0 or 1) or lx ly rx ry lt rt (value -1..1, triggers 0..1). From
 * stl-recomp's and tpw-recomp's STL_VPAD and TPW_VPAD, by frame here
 * rather than by second so a test lines up with CNCR_AUTO.
 */
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <SDL2/SDL.h>

#include "win32hle.h"
#include "cncr.h"

#define DEAD      0.20     /* of a stick's travel: nothing inside it */
#define MOVE_AT   0.35     /* the left stick past this is a key held */
#define LOOK_FAST 22.0     /* mouse counts a frame, the right stick full over */
#define TRIGGER   0.30     /* a trigger past this is a button held */

static SDL_GameController *g_pad;
static int g_on;

/* ---- the virtual controller (CNCR_VPAD) ---- */
typedef struct { int frame; char what[8]; double v; } vev_t;
static vev_t *g_vev;
static int g_nvev, g_ivev;
static SDL_Joystick *g_vjoy;

static void vpad_open(const char *path) {
    FILE *f = fopen(path, "r");
    if (!f) { fprintf(stderr, "[pad] CNCR_VPAD: cannot read %s\n", path); return; }
    char line[128];
    while (fgets(line, sizeof line, f)) {
        vev_t e;
        if (sscanf(line, "%d %7s %lf", &e.frame, e.what, &e.v) != 3) continue;
        g_vev = (vev_t *)realloc(g_vev, sizeof *g_vev * (size_t)(g_nvev + 1));
        g_vev[g_nvev++] = e;
    }
    fclose(f);
    int i = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, SDL_CONTROLLER_AXIS_MAX,
                                      SDL_CONTROLLER_BUTTON_MAX, 0);
    g_vjoy = i >= 0 ? SDL_JoystickOpen(i) : NULL;
    fprintf(stderr, "[pad] CNCR_VPAD: a virtual controller, %d events from %s%s\n", g_nvev, path,
            g_vjoy ? "" : " (SDL refused it)");
}

static void vpad_step(void) {
    static const char *const bn[SDL_CONTROLLER_BUTTON_MAX] = { "a", "b", "x", "y", "back", "guide", "start", "ls",
        "rs", "lb", "rb", "up", "down", "left", "right" };
    static const char *const an[SDL_CONTROLLER_AXIS_MAX] = { "lx", "ly", "rx", "ry", "lt", "rt" };
    for (; g_vjoy && g_ivev < g_nvev && g_vev[g_ivev].frame <= cncr_frames; g_ivev++) {
        const vev_t *e = &g_vev[g_ivev];
        for (int b = 0; b < SDL_CONTROLLER_BUTTON_MAX; b++)
            if (bn[b] && !strcmp(e->what, bn[b])) SDL_JoystickSetVirtualButton(g_vjoy, b, e->v != 0);
        for (int a = 0; a < SDL_CONTROLLER_AXIS_MAX; a++)
            if (!strcmp(e->what, an[a])) {
                double v = e->v < -1 ? -1 : e->v > 1 ? 1 : e->v;
                /* a trigger is 0..32767 in SDL; a stick -32768..32767 */
                SDL_JoystickSetVirtualAxis(g_vjoy, a, (Sint16)(a >= SDL_CONTROLLER_AXIS_TRIGGERLEFT
                                                               ? v * 32767 : v < 0 ? v * 32768 : v * 32767));
            }
    }
}

/* ---- what the game is told ---- */
static void key(int down, uint32_t vk, uint32_t scan) { hle_input_key(down, vk, scan); }

static void button(uint32_t msg) {
    int x, y;
    hle_input_position(&x, &y);
    hle_input_mouse(msg, x, y);
}

/* A control as a key: pressed as it goes down, let go as it comes up. */
typedef struct { int held; } edge_t;
static void as_key(edge_t *e, int now, uint32_t vk, uint32_t scan) {
    if (now != e->held) key(now, vk, scan), e->held = now;
}
static void as_button(edge_t *e, int now, uint32_t down, uint32_t up) {
    if (now != e->held) button(now ? down : up), e->held = now;
}

static double axis(SDL_GameControllerAxis a) {
    double v = SDL_GameControllerGetAxis(g_pad, a) / 32767.0;
    return v < -1 ? -1 : v > 1 ? 1 : v;
}

/* The right stick's push, past the dead zone, on a curve: a third of the
 * way out moves the view a little, all the way out LOOK_FAST a frame. */
static double look(double v) {
    double m = fabs(v);
    if (m < DEAD) return 0;
    m = (m - DEAD) / (1 - DEAD);
    return (v < 0 ? -1 : 1) * m * m * LOOK_FAST;
}

static void find(void) {
    if (g_pad && !SDL_GameControllerGetAttached(g_pad)) {
        fprintf(stderr, "[pad] %s gone\n", SDL_GameControllerName(g_pad) ? SDL_GameControllerName(g_pad) : "the controller");
        SDL_GameControllerClose(g_pad);
        g_pad = NULL;
    }
    for (int i = 0; !g_pad && i < SDL_NumJoysticks(); i++) {
        if (!SDL_IsGameController(i) || !(g_pad = SDL_GameControllerOpen(i))) continue;
        fprintf(stderr, "[pad] %s\n", SDL_GameControllerName(g_pad) ? SDL_GameControllerName(g_pad) : "a controller");
    }
}

static void poll(void) {
    static edge_t w, a, s, d, walk, view, fire, fire2, jump, crouch, reload, use, next, prev, zin, zout, map,
                  turn, menu, objectives;
    static double rem_x, rem_y;                 /* the look's fractions of a count, kept */
    static uint32_t last_scan;
    static int last_frame = -1;
    if (!g_on) return;
    /* Once a frame. The pump runs at every PeekMessage, and the game's
     * message loop peeks until the queue is empty: input made at every
     * pump (a stick held over, the mouse moving each time) would keep it
     * from ever emptying, and the game would never get to its next frame. */
    if (cncr_frames == last_frame) return;
    last_frame = cncr_frames;
    SDL_GameControllerUpdate();
    vpad_step();
    uint32_t now = SDL_GetTicks();
    if (!g_pad || now - last_scan > 1000) find(), last_scan = now;
    if (!g_pad) return;
    double lx = axis(SDL_CONTROLLER_AXIS_LEFTX), ly = axis(SDL_CONTROLLER_AXIS_LEFTY);
    as_key(&w, ly < -MOVE_AT, 'W', 0x11);
    as_key(&s, ly > MOVE_AT, 'S', 0x1F);
    as_key(&a, lx < -MOVE_AT, 'A', 0x1E);
    as_key(&d, lx > MOVE_AT, 'D', 0x20);
    rem_x += look(axis(SDL_CONTROLLER_AXIS_RIGHTX));
    rem_y += look(axis(SDL_CONTROLLER_AXIS_RIGHTY));
    int dx = (int)rem_x, dy = (int)rem_y;
    rem_x -= dx, rem_y -= dy;
    if (dx || dy) hle_input_motion(dx, dy);
    as_button(&fire, axis(SDL_CONTROLLER_AXIS_TRIGGERRIGHT) > TRIGGER, 0x0201u, 0x0202u);   /* WM_L/RBUTTONDOWN, UP */
    as_button(&fire2, axis(SDL_CONTROLLER_AXIS_TRIGGERLEFT) > TRIGGER, 0x0204u, 0x0205u);
#define B(b) SDL_GameControllerGetButton(g_pad, SDL_CONTROLLER_BUTTON_##b)
    as_key(&walk, B(LEFTSTICK), 0x10, 0x2A);             /* Shift */
    as_key(&view, B(RIGHTSTICK), 'F', 0x21);
    as_key(&jump, B(A), 0x20, 0x39);                     /* Space */
    as_key(&crouch, B(B), 'C', 0x2E);
    as_key(&reload, B(X), 'R', 0x13);
    as_key(&use, B(Y), 'E', 0x12);
    as_key(&next, B(RIGHTSHOULDER), 0x0D, 0x1C);         /* Enter */
    as_key(&prev, B(LEFTSHOULDER), 0xDE, 0x28);          /* ' */
    as_key(&map, B(DPAD_LEFT), 'M', 0x32);
    as_key(&turn, B(DPAD_RIGHT), 'X', 0x2D);
    as_key(&menu, B(START), 0x1B, 0x01);                 /* Escape */
    as_key(&objectives, B(BACK), 0x09, 0x0F);            /* Tab */
    int up = B(DPAD_UP), down = B(DPAD_DOWN);
#undef B
    if (up && !zin.held) hle_input_wheel(120);           /* a notch a press */
    if (down && !zout.held) hle_input_wheel(-120);
    zin.held = up, zout.held = down;
}

void cncr_pad_start(void) {
    /* A Steam Deck's controls reach a program Steam didn't start as Steam's
     * virtual Xbox 360 pad (28de:11ff), which SDL hides unless told: so tell
     * it, unless the player has said otherwise. Under Steam it's the pad the
     * game is meant to have anyway. */
    SDL_SetHintWithPriority("SDL_GAMECONTROLLER_ALLOW_STEAM_VIRTUAL_GAMEPAD", "1", SDL_HINT_DEFAULT);
    if (SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) != 0) {
        fprintf(stderr, "[pad] no game controllers: %s\n", SDL_GetError());
        return;
    }
    const char *v = getenv("CNCR_VPAD");
    if (v && *v) vpad_open(v);
    g_on = 1;
    hle_screen_poll_hook = poll;
    find();
}
