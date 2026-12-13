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
 * The loading screen's text is placed by campaign.ini in 640x480, scaled to
 * the screen (x * Right / 640, y * Bottom / 480), over a backdrop that is a
 * 4:3 model in the middle of a wide screen. run_lift.py's PATCHES call
 * cncr_wide_x on each x, and cncr_wide_w on each wrapping width, as the game
 * stores them: on a wide screen they are put into the backdrop's 4:3.
 *
 * The camera: ViewPlane Min (x, y) at +0x9C, Max at +0xA4, AspectRatio at
 * +0xAC, FrustumValid at +0xC0 (from the function's own code).
 */
#include <math.h>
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
        float aspect = getf(cam + 0xAC);
        h = w / aspect;
        if (wide && fabsf(aspect - 4.0f / 3.0f) < 0.001f) h = w * 0.75, w = h * screen;   /* the aspect stays 4:3 */
    } else {
        h = tan(vfov * 0.5);
        double derived = hfov * (double)cncr_device_h / cncr_device_w;      /* 0x004F82D0's, for the screen */
        if (wide && fabs(vfov - derived) < 0.001 * hfov) h = tan(hfov * 0.75 * 0.5), w = h * screen;
        putf(cam + 0xAC, (float)(w / h));
    }
    putf(cam + 0x9C, (float)-w), putf(cam + 0xA0, (float)-h);
    putf(cam + 0xA4, (float)w), putf(cam + 0xA8, (float)h);
    MEM8(cam + 0xC0) = 0;                                   /* FrustumValid */
    g_esp += 4 + 8;                                         /* thiscall, two arguments */
}

/* Render2DClass::ScreenResolution (Right, Bottom): what the loading screen
 * scaled to. The 4:3 in its middle: its width, and how far in it starts. */
static int wide_43(double *k, double *off) {
    float right = getf(0x008305C8), bottom = getf(0x008305CC);
    if (!cncr_widescreen || bottom <= 0 || right <= bottom * 4.0f / 3.0f + 1.0f) return 0;
    double w43 = bottom * 4.0 / 3.0;
    *k = w43 / right, *off = (right - w43) * 0.5;
    return 1;
}
void cncr_wide_x(uint32_t va) {
    double k, off;
    if (wide_43(&k, &off)) putf(va, (float)(getf(va) * k + off));
}
void cncr_wide_w(uint32_t va) {
    double k, off;
    if (wide_43(&k, &off)) putf(va, (float)(getf(va) * k));
}
