/*
 * widescreen.c - a wide display shows more to the sides (hor+), not less
 * above and below, nor the 4:3 picture stretched.
 *
 * Renegade was made for 4:3. WW3D's CameraClass::Set_View_Plane(hfov, vfov)
 * (0x00555110, thiscall, ret 8) makes a camera's view plane, and the game
 * calls it two ways that come out wrong on a wide display:
 *   - vfov -1, "from the aspect ratio": the combat camera. The ratio is the
 *     camera's own, 4:3 from its constructor, whatever the screen, so a wide
 *     screen stretches the 4:3 picture across it.
 *   - hfov 45 degrees, vfov 45 * h / w for a rectangle as wide as it is tall
 *     or wider (0x004F82D0: the menu backdrops, the main menu's bars and
 *     logo among them). For a rectangle the shape of the screen, a wide
 *     screen keeps 45 degrees across and cuts the height: the main menu's
 *     foot and its logo go off the screen.
 * This replaces the function (run_lift.py's HOOK_FUNCTIONS): on a display
 * wider than 4:3, those two keep the vertical view they have at 4:3 and
 * widen the horizontal to the display. The plane is what the game's frustum
 * culls with too, so what comes into view at the sides is drawn. Any other
 * call, or a 4:3 display, is the function as it was: the same plane, the
 * same aspect ratio stored.
 *
 * The camera: ViewPlane Min (x, y) at +0x9C, Max at +0xA4, AspectRatio at
 * +0xAC, FrustumValid at +0xC0 (from the function's own code).
 */
#include <math.h>
#include <stdio.h>
#include <string.h>

#include "win32hle.h"
#include "cncr.h"

int cncr_widescreen = 1;

static float getf(uint32_t va) { float f; memcpy(&f, hle_ptr(va), 4); return f; }
static void putf(uint32_t va, float f) { memcpy(hle_ptr(va), &f, 4); }

void cncr_set_view_plane(void) {
    uint32_t cam = g_ecx;
    float hfov = getf(g_esp + 4), vfov = getf(g_esp + 8);
    double w = tan(hfov * 0.5), h;
    double screen = cncr_device_h > 0 ? (double)cncr_device_w / cncr_device_h : 4.0 / 3.0;
    int wide = cncr_widescreen && screen > 4.0 / 3.0 + 0.01;
    if (vfov == -1.0f) {
        w = cncr_fov_widen(w, hfov);                        /* F10's field of view: gameplay only */
        float aspect = getf(cam + 0xAC);
        h = w / aspect;
        if (wide && fabsf(aspect - 4.0f / 3.0f) < 0.001f) h = w * 0.75, w = h * screen;   /* the aspect stays 4:3 */
    } else {
        h = tan(vfov * 0.5);
        /* 0x004F82D0's, for the screen the game sees: the device's, or the menus' 4:3 */
        float sw = getf(0x008305C8) - getf(0x008305C0), sh = getf(0x008305CC) - getf(0x008305C4);
        double derived = sw > 0 ? hfov * (double)sh / sw : -1;
        if (wide && fabs(vfov - derived) < 0.001 * hfov) h = tan(hfov * 0.75 * 0.5), w = h * screen;
        putf(cam + 0xAC, (float)(w / h));
    }
    putf(cam + 0x9C, (float)-w), putf(cam + 0xA0, (float)-h);
    putf(cam + 0xA4, (float)w), putf(cam + 0xA8, (float)h);
    MEM8(cam + 0xC0) = 0;                                   /* FrustumValid */
    g_esp += 4 + 8;                                         /* thiscall, two arguments */
}

/*
 * Menus at a fixed 4:3 size, gameplay at the display's.
 *
 * Every 2D layout in the game reads one rectangle, Render2DClass::
 * ScreenResolution (0x008305C0: Left, Top, Right, Bottom), set from the
 * device by Render2DClass::Set_Screen_Resolution (0x00532900, cdecl). The
 * dialogs (WWUI) centre themselves in it and scale their 640x480 layouts to
 * it, the cursor is clamped to it, and each 2D renderer maps it to the
 * device with Set_Coordinate_Range. Render2DClass::Render (0x00534FC0)
 * then draws to a viewport over the whole device.
 *
 * So the menus get a virtual 4:3 screen: the rectangle the game sees is
 * (0, 0, 4/3 h, h) for a virtual height h (the device's over a whole
 * number, about 600 or more), and Render2DClass::Render's viewport is the
 * largest 4:3 in the middle of the device. On a wide display the menus sit
 * in the middle at their own shape over the 3D backdrop (whose camera,
 * above, keeps its 4:3 view in the middle too); on a tall one they are
 * scaled up whole.
 *
 * The HUD stays at the device's size: its corners are the display's, and
 * its name tags and target boxes are 3D points projected to the screen.
 * run_lift.py's PATCHES call cncr_ui_full(1) and (0) around HUDClass::Init,
 * Think and Render (with the screen fade drawn after it) and RadarManager::
 * Init, so in those the rectangle is the device's and Render2DClass::Render
 * draws to all of it.
 */
static float g_dev[4], g_virt[4];
static int g_virt_on, g_full_depth;
int cncr_ui_scale;                                   /* --ui-scale: 0, about 600 lines */

static void put_rect(const float *r) { for (int i = 0; i < 4; i++) putf(0x008305C0 + 4 * i, r[i]); }

void cncr_set_screen_resolution(void) {
    uint32_t p = A32(0);
    for (int i = 0; i < 4; i++) g_dev[i] = getf(p + 4 * i);
    float w = g_dev[2] - g_dev[0], h = g_dev[3] - g_dev[1];
    int n = cncr_ui_scale > 0 ? cncr_ui_scale : (int)(h / 600.0f);
    if (n < 1) n = 1;
    float vh = floorf(h / n), vw = floorf(vh * 4.0f / 3.0f + 0.5f);
    /* a virtual screen only where it differs: a 4:3 device at its own size is the game's own */
    g_virt_on = h > 0 && (n > 1 || fabsf(w - vw) > 1.0f);
    g_virt[0] = 0, g_virt[1] = 0, g_virt[2] = vw, g_virt[3] = vh;
    put_rect(g_virt_on && g_full_depth == 0 ? g_virt : g_dev);
    if (cncr_verbose)
        fprintf(stderr, "[cncr] screen %.0fx%.0f, menus %s%.0fx%.0f\n", w, h,
                g_virt_on ? "virtual " : "", g_virt_on ? vw : w, g_virt_on ? vh : h);
    g_esp += 4;                                      /* cdecl */
}

void cncr_ui_full(int on) {
    if (on ? g_full_depth++ == 0 : --g_full_depth == 0)
        if (g_virt_on) put_rect(on ? g_dev : g_virt);
    if (g_full_depth < 0) g_full_depth = 0;
}

/* Render2DClass::Render's D3DVIEWPORT8 (X, Y, Width, Height, MinZ, MaxZ),
 * filled for the whole device: outside the HUD, the 4:3 in its middle. */
void cncr_ui_viewport(uint32_t vp) {
    if (!g_virt_on || g_full_depth) return;
    uint32_t w = MEM32(vp + 8), h = MEM32(vp + 12);
    uint32_t w43 = (h * 4 + 1) / 3, h43 = (w * 3 + 2) / 4;
    if (w43 < w) MEM32(vp) += (w - w43) / 2, MEM32(vp + 8) = w43;
    else if (h43 < h) MEM32(vp + 4) += (h - h43) / 2, MEM32(vp + 12) = h43;
}

/* The reticle, a quad 0.1 x 0.133 in clip space (64x64 at 640x480): round
 * at 4:3 only. On a wider device the quad's width is narrowed to keep it
 * round. r is the RectClass (Left, Top, Right, Bottom) it is drawn with. */
void cncr_reticle(uint32_t r) {
    if (cncr_device_h <= 0 || !cncr_widescreen) return;
    double k = (4.0 / 3.0) / ((double)cncr_device_w / cncr_device_h);
    if (k > 0.99) return;
    float l = getf(r), rr = getf(r + 8), c = (l + rr) * 0.5f, hw = (rr - l) * 0.5f * (float)k;
    putf(r, c - hw), putf(r + 8, c + hw);
}
