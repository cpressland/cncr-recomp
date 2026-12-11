/*
 * shims.c - Win32 answers the game's modules need that win32hle hasn't got,
 * or answers differently. Registered before win32hle's, so these win. The
 * first part is jpog-recomp's.
 *
 * Most are "there is none": no IME, no AVI writer, no console, no MIDI or
 * CD audio, a user with no privileges to change. Each answers the way
 * Windows does when the thing is missing, so the game takes the path it
 * would on a machine without it.
 */
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "win32hle.h"
#include "cncr.h"

static recomp_func_t hle_own(const win32hle_shim *t, const char *name) {   /* win32hle's own, under ours */
    for (; t->name; t++) if (!strcmp(t->name, name)) return t->fn;
    hle_fatal("win32hle has no %s", name);
    return NULL;
}

/* ---- modules: Scripts.dll and Miles' providers are lifted (loader.c) ---- */
static void k_LoadLibraryA(void) {
    uint32_t lifted = cncr_load_library(A32(0) ? ASTR(0) : NULL);
    if (lifted) RET(lifted, 1);
    hle_own(win32hle_module, "LoadLibraryA")();
}
static void k_GetProcAddress(void) {                     /* (module, name or ordinal) */
    cncr_module *m = cncr_module_at(A32(0));
    if (m) {
        uint32_t n = A32(1), va = n < 0x10000u ? cncr_export_of(m, NULL, n) : cncr_export_of(m, ASTR(1), 0);
        if (!va) hle_set_last_error(127);                /* ERROR_PROC_NOT_FOUND */
        RET(va, 2);
    }
    hle_own(win32hle_module, "GetProcAddress")();
}
static void k_FreeLibrary(void) {
    if (cncr_free_library(A32(0))) RET(1, 1);
    hle_own(win32hle_module, "FreeLibrary")();
}
static void k_DisableThreadLibraryCalls(void) { RET(1, 1); }

/* ---- W calls on the A ones: a string argument narrowed into scratch ---- */
static uint32_t narrow_n(uint32_t w, int32_t n) {      /* n < 0: to its NUL */
    if (w < 0x10000u) return w;                          /* NULL, or a resource's number */
    if (n < 0) { n = 0; while (MEM16(w + 2 * (uint32_t)n)) n++; }
    uint32_t a = hle_scratch((uint32_t)n + 1);
    for (int32_t i = 0; i < n; i++) { uint16_t c = MEM16(w + 2 * (uint32_t)i); MEM8(a + (uint32_t)i) = (uint8_t)(c < 256 ? c : '?'); }
    MEM8(a + (uint32_t)n) = 0;
    return a;
}
static void as_a(const char *name, int nargs, unsigned strings, int count_arg) {
    uint32_t args[10], mark = hle_scratch_mark();
    for (int i = 0; i < nargs; i++)
        args[i] = strings & (1u << i) ? narrow_n(A32(i), count_arg >= 0 ? (int32_t)A32(count_arg) : -1) : A32(i);
    uint32_t r = hle_call_guest(hle_resolve(name), nargs, args);
    hle_scratch_release(mark);
    RET(r, nargs);
}
static void k_CreateFileW(void)            { as_a("CreateFileA", 7, 1, -1); }
static void k_FindResourceW(void)          { as_a("FindResourceA", 3, 6, -1); }
static void u_DrawTextW(void)              { as_a("DrawTextA", 5, 2, 2); }       /* (dc, text, n, rect, format) */
static void g_GetTextExtentPoint32W(void)  { as_a("GetTextExtentPoint32A", 4, 2, 2); }
static void g_ExtTextOutW(void) {          /* (dc, x, y, options, rect, text, n, dx): drawn as TextOut */
    uint32_t mark = hle_scratch_mark();
    uint32_t args[5] = { A32(0), A32(1), A32(2), narrow_n(A32(5), (int32_t)A32(6)), A32(6) };
    uint32_t r = A32(6) ? hle_call_guest(hle_resolve("TextOutA"), 5, args) : 1;
    hle_scratch_release(mark);
    RET(r, 8);
}
static void k_FindResourceExA(void) {      /* (module, type, name, language): FindResourceA's order differs */
    uint32_t args[3] = { A32(0), A32(2), A32(1) };
    RET(hle_call_guest(hle_resolve("FindResourceA"), 3, args), 4);
}

/* ---- the registry's W calls: nothing stored through them yet ---- */
/* ponytail: RegSetValueExW keeps nothing and RegQueryValueExW finds nothing.
 * Store them under the narrowed name if the game turns out to read back
 * what it writes this way. */
static void a_RegQueryValueExW(void)  { RET(2, 6); }               /* ERROR_FILE_NOT_FOUND */
static void a_RegSetValueExW(void)    { RET(0, 6); }
static void a_RegEnumValueA(void)     { RET(259, 8); }             /* ERROR_NO_MORE_ITEMS */

/* ---- threads and the process ---- */
/* A thread is the host's, and shares the machine lock: it can't be stopped
 * from outside. Both fail, as they can on Windows. */
static void k_SuspendThread(void)      { RET(0xFFFFFFFFu, 1); }
static void k_TerminateThread(void)    { RET(0, 2); }
static void k_GetPriorityClass(void)   { RET(0x20, 1); }           /* NORMAL_PRIORITY_CLASS */
static void k_GetProcessTimes(void) {  /* (process, &creation, &exit, &kernel, &user): all zero */
    for (int i = 1; i <= 4; i++) if (A32(i)) MEM32(A32(i)) = 0, MEM32(A32(i) + 4) = 0;
    RET(1, 5);
}
static void k_IsDBCSLeadByte(void)     { RET(0, 1); }              /* a single-byte code page */
/* (path, file, extension, size, out, &file part): file found in one of path's
 * folders (; between them), relative ones under the current directory; with
 * no path, the current directory alone. Renegade checks it was started in
 * its own folder by finding data\always.dat this way. */
static void k_SearchPathA(void) {
    char cwd[260] = "", want[600], host[1024];
    uint32_t size = A32(3), out = A32(4), part = A32(5);
    const char *dirs = A32(0) ? ASTR(0) : "", *file = A32(1) ? ASTR(1) : "", *ext = A32(2) ? ASTR(2) : "";
    uint32_t mark = hle_scratch_mark(), c = hle_scratch(sizeof cwd);
    hle_call_guest(hle_resolve("GetCurrentDirectoryA"), 2, (uint32_t[]){ sizeof cwd, c });
    snprintf(cwd, sizeof cwd, "%s", (const char *)hle_ptr(c));
    hle_scratch_release(mark);
    const char *dot = strrchr(file, '.');
    int add_ext = *ext && !(dot && !strpbrk(dot, "\\/"));
    for (const char *d = *dirs ? dirs : "."; ; ) {
        const char *end = strchr(d, ';');
        int n = end ? (int)(end - d) : (int)strlen(d);
        if (file[0] == '\\' || (file[0] && file[1] == ':'))
            snprintf(want, sizeof want, "%s%s", file, add_ext ? ext : "");
        else if (n >= 2 && d[1] == ':')
            snprintf(want, sizeof want, "%.*s\\%s%s", n, d, file, add_ext ? ext : "");
        else if (n == 1 && d[0] == '.')
            snprintf(want, sizeof want, "%s\\%s%s", cwd, file, add_ext ? ext : "");
        else
            snprintf(want, sizeof want, "%s\\%.*s\\%s%s", cwd, n, d, file, add_ext ? ext : "");
        for (char *q = want; *q; q++) if (*q == '/') *q = '\\';
        if (hle_host_path(want, host, sizeof host)) {
            uint32_t len = (uint32_t)strlen(want);
            if (len + 1 > size) RET(len + 1, 6);                   /* too small: the size wanted */
            memcpy(hle_ptr(out), want, len + 1);
            if (part) { const char *bs = strrchr(want, '\\'); MEM32(part) = out + (uint32_t)(bs ? bs + 1 - want : 0); }
            RET(len, 6);
        }
        if (!end) break;
        d = end + 1;
    }
    hle_set_last_error(2);                                         /* ERROR_FILE_NOT_FOUND */
    RET(0, 6);
}
static void k_GetProfileStringA(void) {  /* (section, key, default, out, size): win.ini has nothing */
    uint32_t out = A32(3), size = A32(4), n = 0;
    const char *d = A32(2) ? ASTR(2) : "";
    if (out && size) {
        while (d[n] && n + 1 < size) { MEM8(out + n) = (uint8_t)d[n]; n++; }
        MEM8(out + n) = 0;
    }
    RET(n, 5);
}

/* ---- the console: the dedicated server's; the game has none ---- */
static void k_SetConsoleTitleA(void)          { RET(1, 1); }
static void k_SetConsoleTextAttribute(void)   { RET(0, 2); }
static void k_FillConsoleOutputAttribute(void){ RET(0, 5); }
static void k_FillConsoleOutputCharacterA(void){ RET(0, 5); }
static void k_SetConsoleScreenBufferSize(void){ RET(0, 2); }
static void k_GetConsoleScreenBufferInfo(void){ RET(0, 2); }
static void k_SetConsoleCursorPosition(void)  { RET(0, 2); }

/* ---- user32 and gdi32 ---- */
static void u_GetKeyboardLayout(void)  { RET(0x04090409u, 1); }    /* US English */
static void u_GetKeyboardLayoutList(void) {                       /* (n, list) */
    if (A32(0) && A32(1)) MEM32(A32(1)) = 0x04090409u;
    RET(1, 2);
}
static void u_GetWindowThreadProcessId(void) {                    /* (window, &process) */
    if (A32(1)) MEM32(A32(1)) = 1;
    RET(1, 2);
}
static void u_SystemParametersInfoA(void) {                       /* (action, uParam, pvParam, flags) */
    uint32_t action = A32(0), p = A32(2);
    if (action == 0x30 && p) {                                     /* SPI_GETWORKAREA: the whole screen */
        uint32_t w = hle_call_guest(hle_resolve("GetSystemMetrics"), 1, (uint32_t[]){ 0 });
        uint32_t h = hle_call_guest(hle_resolve("GetSystemMetrics"), 1, (uint32_t[]){ 1 });
        MEM32(p) = 0, MEM32(p + 4) = 0, MEM32(p + 8) = w, MEM32(p + 12) = h;
    } else if (p && (action == 0x10 || action == 0x0A || action == 0x5F)) {
        MEM32(p) = 0;                                              /* screen saver, sticky/filter keys: off */
    }
    RET(1, 4);
}
static void g_SetDeviceGammaRamp(void) { RET(1, 2); }              /* taken, and not shown (Phase 9) */

/* ---- IMM32: no input method ---- */
static void i_ImmCreateContext(void)        { RET(0, 0); }
static void i_ImmDestroyContext(void)       { RET(1, 1); }
static void i_ImmGetOpenStatus(void)        { RET(0, 1); }
static void i_ImmGetProperty(void)          { RET(0, 2); }
static void i_ImmGetCompositionStringW(void){ RET(0, 4); }
static void i_ImmGetCandidateListW(void)    { RET(0, 4); }
static void i_ImmGetDescriptionA(void)      { RET(0, 3); }
static void i_ImmGetDescriptionW(void)      { RET(0, 3); }
static void i_ImmGetGuideLineA(void)        { RET(0, 4); }
static void i_ImmGetGuideLineW(void)        { RET(0, 4); }
static void i_ImmGetCompositionFontA(void)  { RET(0, 2); }

/* ---- AVIFIL32: the movie capture can't open a file ---- */
static void v_AVIFileInit(void)         { RETV(0); }
static void v_AVIFileExit(void)         { RETV(0); }
static void v_AVIFileOpenA(void)        { if (A32(0)) MEM32(A32(0)) = 0; RET(0x80044067u, 4); }   /* AVIERR_FILEOPEN */
static void v_AVIFileRelease(void)      { RET(0, 1); }
static void v_AVIFileCreateStreamA(void){ if (A32(1)) MEM32(A32(1)) = 0; RET(0x80044067u, 3); }
static void v_AVIStreamRelease(void)    { RET(0, 1); }
static void v_AVIStreamSetFormat(void)  { RET(0x80044067u, 4); }
static void v_AVIStreamWrite(void)      { RET(0x80044067u, 8); }

/* ---- WINMM's MIDI, aux and MCI, which Miles imports: no such devices ---- */
#define MMSYSERR_NODRIVER 6u
static void w_midiOutOpen(void)        { if (A32(0)) MEM32(A32(0)) = 0; RET(MMSYSERR_NODRIVER, 5); }
static void w_midiOutClose(void)       { RET(MMSYSERR_NODRIVER, 1); }
static void w_midiOutReset(void)       { RET(MMSYSERR_NODRIVER, 1); }
static void w_midiOutShortMsg(void)    { RET(MMSYSERR_NODRIVER, 2); }
static void w_midiOutLongMsg(void)     { RET(MMSYSERR_NODRIVER, 3); }
static void w_midiOutPrepareHeader(void)  { RET(MMSYSERR_NODRIVER, 3); }
static void w_midiOutUnprepareHeader(void){ RET(MMSYSERR_NODRIVER, 3); }
static void w_auxGetNumDevs(void)      { RET(0, 0); }
static void w_auxGetDevCapsA(void)     { RET(MMSYSERR_NODRIVER, 3); }
static void w_auxGetVolume(void)       { RET(MMSYSERR_NODRIVER, 2); }
static void w_auxSetVolume(void)       { RET(MMSYSERR_NODRIVER, 2); }
static void w_mciSendCommandA(void)    { RET(275, 4); }            /* MCIERR_DEVICE_NOT_INSTALLED */

/* ---- WSOCK32: the two calls win32hle hasn't got ---- */
static void s_WSAFDIsSet(void) {       /* (socket, fd_set *): u_int count, then the sockets */
    uint32_t sock = A32(0), set = A32(1), n = set ? MEM32(set) : 0, in = 0;
    for (uint32_t i = 0; i < n && i < 64 && !in; i++) in = MEM32(set + 4 + 4 * i) == sock;
    RET(in, 2);
}
/* ponytail: shutdown does nothing; closesocket, which follows it, closes. */
static void s_shutdown(void)           { RET(0, 2); }

const win32hle_shim cncr_shims[] = {
    { "LoadLibraryA", k_LoadLibraryA }, { "GetProcAddress", k_GetProcAddress }, { "FreeLibrary", k_FreeLibrary },
    { "DisableThreadLibraryCalls", k_DisableThreadLibraryCalls },
    { "CreateFileW", k_CreateFileW }, { "FindResourceW", k_FindResourceW }, { "FindResourceExA", k_FindResourceExA },
    { "DrawTextW", u_DrawTextW }, { "GetTextExtentPoint32W", g_GetTextExtentPoint32W }, { "ExtTextOutW", g_ExtTextOutW },
    { "RegQueryValueExW", a_RegQueryValueExW }, { "RegSetValueExW", a_RegSetValueExW }, { "RegEnumValueA", a_RegEnumValueA },
    { "SuspendThread", k_SuspendThread }, { "TerminateThread", k_TerminateThread },
    { "GetPriorityClass", k_GetPriorityClass }, { "GetProcessTimes", k_GetProcessTimes },
    { "IsDBCSLeadByte", k_IsDBCSLeadByte }, { "SearchPathA", k_SearchPathA }, { "GetProfileStringA", k_GetProfileStringA },
    { "SetConsoleTitleA", k_SetConsoleTitleA }, { "SetConsoleTextAttribute", k_SetConsoleTextAttribute },
    { "FillConsoleOutputAttribute", k_FillConsoleOutputAttribute },
    { "FillConsoleOutputCharacterA", k_FillConsoleOutputCharacterA },
    { "SetConsoleScreenBufferSize", k_SetConsoleScreenBufferSize },
    { "GetConsoleScreenBufferInfo", k_GetConsoleScreenBufferInfo },
    { "SetConsoleCursorPosition", k_SetConsoleCursorPosition },
    { "GetKeyboardLayout", u_GetKeyboardLayout }, { "GetKeyboardLayoutList", u_GetKeyboardLayoutList },
    { "GetWindowThreadProcessId", u_GetWindowThreadProcessId }, { "SystemParametersInfoA", u_SystemParametersInfoA },
    { "SetDeviceGammaRamp", g_SetDeviceGammaRamp },
    { "ImmCreateContext", i_ImmCreateContext }, { "ImmDestroyContext", i_ImmDestroyContext },
    { "ImmGetOpenStatus", i_ImmGetOpenStatus }, { "ImmGetProperty", i_ImmGetProperty },
    { "ImmGetCompositionStringW", i_ImmGetCompositionStringW }, { "ImmGetCandidateListW", i_ImmGetCandidateListW },
    { "ImmGetDescriptionA", i_ImmGetDescriptionA }, { "ImmGetDescriptionW", i_ImmGetDescriptionW },
    { "ImmGetGuideLineA", i_ImmGetGuideLineA }, { "ImmGetGuideLineW", i_ImmGetGuideLineW },
    { "ImmGetCompositionFontA", i_ImmGetCompositionFontA },
    { "AVIFileInit", v_AVIFileInit }, { "AVIFileExit", v_AVIFileExit }, { "AVIFileOpenA", v_AVIFileOpenA },
    { "AVIFileRelease", v_AVIFileRelease }, { "AVIFileCreateStreamA", v_AVIFileCreateStreamA },
    { "AVIStreamRelease", v_AVIStreamRelease }, { "AVIStreamSetFormat", v_AVIStreamSetFormat },
    { "AVIStreamWrite", v_AVIStreamWrite },
    { "midiOutOpen", w_midiOutOpen }, { "midiOutClose", w_midiOutClose }, { "midiOutReset", w_midiOutReset },
    { "midiOutShortMsg", w_midiOutShortMsg }, { "midiOutLongMsg", w_midiOutLongMsg },
    { "midiOutPrepareHeader", w_midiOutPrepareHeader }, { "midiOutUnprepareHeader", w_midiOutUnprepareHeader },
    { "auxGetNumDevs", w_auxGetNumDevs }, { "auxGetDevCapsA", w_auxGetDevCapsA },
    { "auxGetVolume", w_auxGetVolume }, { "auxSetVolume", w_auxSetVolume },
    { "mciSendCommandA", w_mciSendCommandA },
    { "__WSAFDIsSet", s_WSAFDIsSet }, { "wsock32.dll#151", s_WSAFDIsSet },
    { "shutdown", s_shutdown }, { "wsock32.dll#22", s_shutdown },
    { NULL, NULL }
};
