/* One native screen; this file is called only by the UI task. */
#include "../common/fw_addrs.h"
#include "interval.h"
#ifndef POMO_OPEN_ATOM
#error "POMO_OPEN_ATOM must be defined by the build script to match TCmd 0x2380"
#endif

#define WORD(p, n) (*(u32 *)((u8 *)(p) + (n)))
#define PTR(p, n) (*(void **)((u8 *)(p) + (n)))
#define STR 0x53747220u
#define BMAP 0x424D6170u
#define MENU 0x4D656E75u
#define TIME 0x74696D65u
#define SCREEN (((u32)(POMO_OPEN_ATOM) + 1u) * 4u + 2u)
#define LEAVE  (((u32)(POMO_OPEN_ATOM) + 2u) * 4u + 2u)
#define TOGGLE (((u32)(POMO_OPEN_ATOM) + 3u) * 4u + 2u)
#define RESET  (((u32)(POMO_OPEN_ATOM) + 4u) * 4u + 2u)

u32 pomo_ui_timer[10];
u32 pomo_ui_visible;
u32 pomo_ui_ready;
u32 pomo_ui_phase;
/* Native BMap resource: four 1.4.1 Clock digits (16x24, stride=4) plus colon
 * (3x24, stride=4), composed into 73x24 (stride=20) without scaling.
 * One owned buffer keeps all digits from the same RTC snapshot. */
struct {
    u32 top, left, height, width;
    unsigned short stride, depth;
    u32 flags, bytes;
    u8 pixels[24 * 20];
} pomo_ui_bitmap;

_Static_assert(sizeof(pomo_ui_bitmap) == 508, "1.4.1 73x24 BMap layout");

static void *renderer(void) { return FN(FW_A_000623FC, void *(*)(u32))(0x2500); }
static void stop(void) { FN(FW_A_000CC7F4, void (*)(void *))(pomo_ui_timer); }
#ifdef ENABLE_I18N
static const char *pomo_str(u32 id, const char *fallback) {
    const char *s = FN(FW_A_0006F6A0, const char *(*)(u32, u32))(STR, id);
    return (s && s[0]) ? s : fallback;
}
#endif
static int active(void *owner) {
    void *menu = owner ? PTR(owner, 0x24) : (void *)0;
    return menu && (WORD(menu, 0x1C) & 0xFFFFu) == 0x6141;
}

int pomo_property(void *owner, u32 tag, u32 key, void **out) {
    if (tag == BMAP && key == 0x6143) {
        State state;
        pomo_snapshot(&state, 1);
        u32 remaining = state.remaining > 1500 ? 1500 : state.remaining;
        u32 minutes = pomo_div60(remaining);
        u32 seconds = remaining - minutes * 60u;
        u32 m_tens = pomo_div10(minutes);
        u32 m_ones = minutes - m_tens * 10u;
        u32 s_tens = pomo_div10(seconds);
        u32 s_ones = seconds - s_tens * 10u;
        u32 keys[5] = {0x25BAu + m_tens, 0x25BAu + m_ones,
                       0x25B9u, 0x25BAu + s_tens, 0x25BAu + s_ones};
        const u8 *glyphs[5];
        for (u32 i = 0; i < 5; ++i) {
            const u8 *src = FN(FW_A_0006F6A0, const u8 *(*)(u32, u32))(BMAP, keys[i]);
            if (!src) { *out = (void *)0; return 0; }
            glyphs[i] = src + 28;
        }
        pomo_ui_bitmap.top = pomo_ui_bitmap.left = 0;
        pomo_ui_bitmap.height = 24;
        pomo_ui_bitmap.width = 73;
        pomo_ui_bitmap.stride = 20;
        pomo_ui_bitmap.depth = 2;
        pomo_ui_bitmap.flags = 0;
        pomo_ui_bitmap.bytes = sizeof(pomo_ui_bitmap.pixels);
        /* Exact 1.4.1 layout: digits at x=0,16,41,57 (16x24, stride=4);
         * colon at x=35 (3x24, stride=4). Write every packed byte once. */
        for (u32 y = 0; y < 24; ++y) {
            const u8 *a = glyphs[0] + y * 4, *b = glyphs[1] + y * 4;
            const u8 *c = glyphs[3] + y * 4, *d = glyphs[4] + y * 4;
            u8 colon = glyphs[2][y * 4];
            u8 *dst = pomo_ui_bitmap.pixels + y * 20;
            for (u32 i = 0; i < 4; ++i) {
                dst[i] = a[i];
                dst[4 + i] = b[i];
            }
            dst[8] = colon >> 6;
            dst[9] = (u8)(colon << 2) & 0xF0u;
            dst[10] = c[0] >> 2;
            for (u32 i = 0; i < 3; ++i) {
                dst[11 + i] = (u8)((c[i] << 6) | (c[i + 1] >> 2));
                dst[15 + i] = (u8)((d[i] << 6) | (d[i + 1] >> 2));
            }
            dst[14] = (u8)((c[3] << 6) | (d[0] >> 2));
            dst[18] = (u8)(d[3] << 6);
            dst[19] = 0;
        }
        *out = &pomo_ui_bitmap;
        return 1;
    }
    if (tag == STR && (key == 0x6142 || key == 0x6144 || key == 0x6145)) {
#ifdef ENABLE_I18N
        if (key == 0x6145) {
            *out = (void *)pomo_str(0x6145u, "Reset");
            return 1;
        }
        State state;
        pomo_snapshot(&state, 0);
        if (key == 0x6142) *out = (void *)(state.phase ? pomo_str(0x6171u, "Break") : pomo_str(0x6142u, "Focus"));
        else *out = (void *)(state.running ? pomo_str(0x6172u, "Pause") : pomo_str(0x6144u, "Start"));
        return 1;
#else
        if (key == 0x6145) {
            *out = "Reset";
            return 1;
        }
        State state;
        pomo_snapshot(&state, 0);
        if (key == 0x6142) *out = state.phase ? "Break" : "Focus";
        else *out = state.running ? "Pause" : "Start";
        return 1;
#endif
    }
    if (tag == MENU && key == 0x6141) {
        *out = FN(FW_A_0006F6A0, void *(*)(u32, u32))(tag, key);
        return *out != (void *)0;
    }
    return FN(FW_A_00070E30, int (*)(void *, u32, u32, void **))(owner, tag, key, out);
}

static void refresh(void *owner, u32 changed) {
    if (!pomo_ui_visible || !active(owner)) return;
    State state;
    pomo_snapshot(&state, 0);
    if (changed || state.phase != pomo_ui_phase) {
        pomo_ui_phase = state.phase;
        FN(FW_A_000397C8, void (*)(void *, u32, u32))(owner, STR, 0x6142);
    }
    FN(FW_A_000397C8, void (*)(void *, u32, u32))(owner, BMAP, 0x6143);
    if (changed) FN(FW_A_0007EE68, void (*)(void *))(PTR(owner, 0x24));

    if (state.running) {
        FN(FW_A_000CBA30, void (*)(void *))(pomo_ui_timer);
    } else stop();
}

int pomo_dispatch(u32 command, void *event) {
    if (command == LEAVE) {
        pomo_ui_visible = 0;
        if (pomo_ui_ready) stop();
        return 1;
    }
    if (command == TOGGLE || command == RESET) {
        void *owner = renderer();
        if (pomo_ui_visible && active(owner)) {
            pomo_control(command == RESET);
            refresh(owner, 1);
        }
        return 1;
    }
    int result = FN(FW_A_00097B98, int (*)(u32, void *))(command, event);
    if (command == SCREEN && result) {
        void *owner = renderer();
        if (active(owner)) {
            if (!pomo_ui_ready || pomo_ui_timer[8] != (u32)owner) {
                if (pomo_ui_ready) stop();
                FN(FW_A_00087184, void (*)(void *, void *, u32))(owner, pomo_ui_timer, 0);
                FN(FW_A_000C6DB4, void (*)(void *, u32))(pomo_ui_timer, 1000);
                pomo_ui_ready = 1;
            }
            pomo_ui_visible = 1;
            refresh(owner, 1);
        }
    }
    return result;
}

int pomo_ui_event(void *owner, void *event) {
    if (event && WORD(event, 4) == TIME && PTR(event, 8) == pomo_ui_timer) {
        if (pomo_ui_visible && active(owner)) {
            refresh(owner, 0);
        } else {
            pomo_ui_visible = 0;
            if (pomo_ui_ready) stop();
        }
        return 1;
    }
    return FN(FW_A_0007C954, int (*)(void *, void *))(owner, event);
}
