/* Phase 32A Extras -> Stopwatch runtime & 138x91 monochrome View 0x6133/0x613F.
 * Zero .data, zero *div* / 0x14DCC calls, zero BLX, zero background timer ticks
 * when paused or navigated away.
 */
#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"

#ifndef SW_OPEN_ATOM
#error "SW_OPEN_ATOM must be defined by the build script to match TCmd 0x2380"
#endif

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int i32;

#define FN(a, t) ((t)(a))
#define BYTE(p, n) (*(volatile u8 *)((u8 *)(p) + (n)))
#define WORD(p, n) (*(u32 *)((u8 *)(p) + (n)))
#define PTR(p, n) (*(void **)((u8 *)(p) + (n)))

#define USEC_TIMER (*(volatile u32 *)0x60005010u)

#define STR_4CC   0x53747220u
#define BMAP_4CC  0x424D6170u
#define TIME_4CC  0x74696D65u
#define WHEEL_4CC 0x5765656Cu /* 'Weel' */

#define SW_MAX_LAPS 64u
#define SW_VIEW_ID  0x6133u
#define SW_BMP_ID   0x613Fu

#define SW_CMD_SCREEN     (((u32)(SW_OPEN_ATOM) + 1u) * 4u + 2u)
#define SW_CMD_LEAVE      (((u32)(SW_OPEN_ATOM) + 2u) * 4u + 2u)
#define SW_CMD_SELECT     (((u32)(SW_OPEN_ATOM) + 3u) * 4u + 2u)
#define SW_CMD_PLAY       (((u32)(SW_OPEN_ATOM) + 4u) * 4u + 2u)
#define SW_CMD_RESET      (((u32)(SW_OPEN_ATOM) + 5u) * 4u + 2u)
#define SW_CMD_HOLD_RESET (((u32)(SW_OPEN_ATOM) + 6u) * 4u + 2u)
#define SW_CMD_WHEEL      (((u32)(SW_OPEN_ATOM) + 7u) * 4u + 2u)

#ifdef STOPWATCH_WITH_POMODORO
extern int pomo_dispatch(u32 command, void *event);
extern int pomo_ui_event(void *owner, void *event);
#endif
#ifdef STOPWATCH_WITH_UP_NEXT
extern int up_next_ui_event(void *owner, void *event);
#endif

typedef struct {
    u32 running;
    u32 visible;
    u32 timer_ready;
    u32 ignore_select_release;
    u32 last_us;
    u32 last_ms;
    u32 total_cs;
    u32 total_rem_us;
    u32 lap_cs_cur;
    u32 lap_rem_us;
    u32 lap_count;
    u32 lap_sum_cs;
    u32 lap_min_cs;
    u32 lap_max_cs;
    u32 scroll_top;
    u32 lap_cs[SW_MAX_LAPS];
    u32 ui_timer[10];
} StopwatchState;

StopwatchState g_sw;

/* Division-free O(32) unsigned integer division/modulo (zero __aeabi_uidiv). */
u32 stopwatch_udivmod(u32 num, u32 den, u32 *rem_out) {
    u32 quot = 0;
    u32 rem = 0;
    if (!den) {
        if (rem_out) *rem_out = 0;
        return 0;
    }
    for (int i = 31; i >= 0; --i) {
        rem = (rem << 1) | ((num >> (u32)i) & 1u);
        if (rem >= den) {
            rem -= den;
            quot |= (1u << (u32)i);
        }
    }
    if (rem_out) *rem_out = rem;
    return quot;
}

static void sw_add_cs_rem(u32 add_cs, u32 rem_us) {
    g_sw.total_cs += add_cs;
    g_sw.total_rem_us += rem_us;
    if (g_sw.total_rem_us >= 10000u) {
        g_sw.total_rem_us -= 10000u;
        g_sw.total_cs += 1u;
    }
    g_sw.lap_cs_cur += add_cs;
    g_sw.lap_rem_us += rem_us;
    if (g_sw.lap_rem_us >= 10000u) {
        g_sw.lap_rem_us -= 10000u;
        g_sw.lap_cs_cur += 1u;
    }
}

void stopwatch_advance(void) {
    if (!g_sw.running) return;
    u32 now_us = USEC_TIMER;
    u32 now_ms = FN(FW_A_00069604, u32 (*)(void))();
    u32 dms = now_ms - g_sw.last_ms;
    if (dms < 1800000u) {
        u32 du = now_us - g_sw.last_us;
        u32 rem = 0;
        u32 add_cs = stopwatch_udivmod(du, 10000u, &rem);
        sw_add_cs_rem(add_cs, rem);
    } else {
        /* Fallback across >30 min background runs prevents 71.5-min USEC_TIMER wrap ambiguity. */
        u32 rem_ms = 0;
        u32 add_cs = stopwatch_udivmod(dms, 10u, &rem_ms);
        sw_add_cs_rem(add_cs, rem_ms * 1000u);
    }
    g_sw.last_us = now_us;
    g_sw.last_ms = now_ms;
}

void stopwatch_start_pause(void) {
    if (!g_sw.running) {
        g_sw.last_us = USEC_TIMER;
        g_sw.last_ms = FN(FW_A_00069604, u32 (*)(void))();
        g_sw.running = 1u;
    } else {
        stopwatch_advance();
        g_sw.running = 0u;
    }
}

void stopwatch_lap(void) {
    if (!g_sw.running) {
        stopwatch_start_pause();
        return;
    }
    stopwatch_advance();
    if (g_sw.lap_count < SW_MAX_LAPS) {
        u32 cur = g_sw.lap_cs_cur;
        g_sw.lap_cs[g_sw.lap_count] = cur;
        g_sw.lap_sum_cs += cur;
        if (g_sw.lap_count == 0u || cur < g_sw.lap_min_cs) g_sw.lap_min_cs = cur;
        if (g_sw.lap_count == 0u || cur > g_sw.lap_max_cs) g_sw.lap_max_cs = cur;
        g_sw.lap_count += 1u;
        g_sw.lap_cs_cur = 0u;
        g_sw.lap_rem_us = 0u;
    }
}

void stopwatch_reset(void) {
    if (g_sw.running) return;
    if (g_sw.total_cs == 0u && g_sw.total_rem_us == 0u && g_sw.lap_count == 0u) return;
    g_sw.total_cs = 0u;
    g_sw.total_rem_us = 0u;
    g_sw.lap_cs_cur = 0u;
    g_sw.lap_rem_us = 0u;
    g_sw.lap_count = 0u;
    g_sw.lap_sum_cs = 0u;
    g_sw.lap_min_cs = 0u;
    g_sw.lap_max_cs = 0u;
    g_sw.scroll_top = 0u;
}

/* Returns 1 (and fires the native Settings-honoring clicker once) only when the clamped
 * viewport actually moved; hitting the 0 / max_top stops or spinning with no scrollable
 * laps produces 0 clicks and no repaint. */
int stopwatch_scroll(i32 delta) {
    u32 total_rows = g_sw.lap_count ? (4u + g_sw.lap_count) : 0u;
    u32 max_top = total_rows > 3u ? (total_rows - 3u) : 0u;
    u32 old_top = g_sw.scroll_top;
    i32 next = (i32)old_top + delta;
    if (next < 0) next = 0;
    if ((u32)next > max_top) next = (i32)max_top;
    g_sw.scroll_top = (u32)next;
    if ((u32)next == old_top)
        return 0;
    FN(FW_UI_CLICKER_TICK, void (*)(u32))(1u);
    return 1;
}

static char *sw_append_2d(char *dst, u32 val) {
    u32 tens = stopwatch_udivmod(val, 10u, &val);
    *dst++ = (char)('0' + tens);
    *dst++ = (char)('0' + val);
    return dst;
}

static char *sw_append_uint(char *dst, u32 val) {
    char rev[12];
    u32 n = 0;
    do {
        u32 rem = 0;
        val = stopwatch_udivmod(val, 10u, &rem);
        rev[n++] = (char)('0' + rem);
    } while (val != 0u && n < sizeof(rev));
    while (n > 0u) *dst++ = rev[--n];
    return dst;
}

void stopwatch_format_cs(u32 cs, char *buf) {
    u32 rem = 0;
    u32 hours = stopwatch_udivmod(cs, 360000u, &rem);
    u32 mins = stopwatch_udivmod(rem, 6000u, &rem);
    u32 secs = stopwatch_udivmod(rem, 100u, &rem);
    char *p = buf;
    if (hours > 0u) {
        p = sw_append_uint(p, hours);
        *p++ = ':';
    }
    p = sw_append_2d(p, mins);
    *p++ = ':';
    p = sw_append_2d(p, secs);
    *p++ = '.';
    p = sw_append_2d(p, rem);
    *p = '\0';
}

static const char *sw_str(u32 id, const char *fallback) {
#ifdef ENABLE_I18N
    const char *s = FN(FW_A_0006F6A0, const char *(*)(u32, u32))(STR_4CC, id);
    return (s && s[0]) ? s : fallback;
#else
    (void)id;
    return fallback;
#endif
}

static char *sw_append_cstr(char *dst, const char *src, u32 cap) {
    u32 i = 0;
    while (i + 1u < cap && src[i]) {
        dst[i] = src[i];
        ++i;
    }
    dst[i] = '\0';
    return dst + i;
}

static void sw_fill_box(void *ctx, i32 top, i32 left, i32 bottom, i32 right) {
    if (top >= bottom || left >= right) return;
    i32 rect[4] = {top, left, bottom, right};
    FN(FW_A_0009F054, void (*)(void *, const i32 *))(ctx, rect);
}

static void sw_draw_text_clip(void *ctx, i32 x, i32 baseline, i32 max_w, u32 align, const char *s) {
    if (max_w <= 0 || !s || !s[0]) return;
    FN(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, x, baseline);
    FN(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, s, max_w, align);
}

static int sw_blit_bmap(void *ctx, u32 bmap_id, i32 top, i32 left, i32 w, i32 h) {
    const u8 *res = FN(FW_A_0006F6A0, const u8 *(*)(u32, u32))(BMAP_4CC, bmap_id);
    if (!res) return 0;
    u32 src_ctx[17];
    u32 src_surf[44];
    FN(FW_A_000EEEF0, void *(*)(void *, void *, const void *))(src_ctx, src_surf, res);
    i32 src_rect[4] = {0, 0, h, w};
    i32 dst_rect[4] = {top, left, top + h, left + w};
    FN(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 1);
    FN(FW_A_00047458, void (*)(void *, void *, const i32 *, const i32 *))(
        ctx, src_ctx, src_rect, dst_rect);
    FN(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);
    FN(FW_A_000F98A4, void (*)(void *, u32))(src_ctx, 0);
    return 1;
}

static void sw_draw_row(void *view, void *ctx, const u32 *style, u32 color_black,
                        i32 baseline, const char *label, const char *val, i32 right_x) {
    u8 align = 0;
    FN(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style, ctx, &align);
    FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &color_black);
    i32 val_w = FN(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, val);
    i32 val_x = right_x - val_w;
    if (val_x < 56) val_x = 56;
    sw_draw_text_clip(ctx, val_x, baseline, right_x - val_x + 1, align, val);
    if (label && label[0]) {
        sw_draw_text_clip(ctx, 4, baseline, val_x - 8, align, label);
    }
}

/* Custom monochrome 138x91 renderer called from BitmapView::paint hook when id == 0x613F. */
void stopwatch_paint(void *view) {
    u32 ctx[17];
    static const u32 style_espy9[4]  = {0x252Fu, 9u, 0u, 1u};
    static const u32 style_espy10b[4] = {0x252Fu, 10u, 0u, 1u};
    static const u32 style_chic12[4] = {0x2528u, 12u, 0u, 0u};
    u32 white = 0x00FFFFFFu;
    u32 grey  = 0x00AAAAAAu;
    u32 black = 0x00000000u;
    u8 align = 0;
    char tbuf[20];
    char lbuf[48];

    FN(FW_A_000EEF50, void *(*)(void *))(ctx);
    FN(FW_A_00064644, void (*)(void *, void *))(view, ctx);

    /* Clear 138x91 content area (screen y = 19..109). */
    FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
    sw_fill_box(ctx, 0, 0, 91, 138);
    FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);

    /* Running / paused badge on left of banner. */
    if (g_sw.running) {
        sw_fill_box(ctx, 10, 6, 17, 7);
        sw_fill_box(ctx, 11, 7, 16, 8);
        sw_fill_box(ctx, 12, 8, 15, 9);
        sw_fill_box(ctx, 13, 9, 14, 10);
    } else if (g_sw.total_cs > 0u) {
        sw_fill_box(ctx, 10, 5, 17, 7);
        sw_fill_box(ctx, 10, 9, 17, 11);
    }

    /* Main timer banner (local y = 2..26 -> screen y = 21..45). */
    if (g_sw.total_cs < 360000u) {
        u32 rem = 0;
        u32 mins = stopwatch_udivmod(g_sw.total_cs, 6000u, &rem);
        u32 secs = stopwatch_udivmod(rem, 100u, &rem);
        u32 m1 = 0, m0 = 0, s1 = 0, s0 = 0, c1 = 0, c0 = 0;
        m1 = stopwatch_udivmod(mins, 10u, &m0);
        s1 = stopwatch_udivmod(secs, 10u, &s0);
        c1 = stopwatch_udivmod(rem, 10u, &c0);
        int ok = 1;
        ok &= sw_blit_bmap(ctx, 0x25BAu + m1, 2, 23, 16, 24);
        ok &= sw_blit_bmap(ctx, 0x25BAu + m0, 2, 39, 16, 24);
        ok &= sw_blit_bmap(ctx, 0x25B9u,      2, 57,  3, 24);
        ok &= sw_blit_bmap(ctx, 0x25BAu + s1, 2, 62, 16, 24);
        ok &= sw_blit_bmap(ctx, 0x25BAu + s0, 2, 78, 16, 24);
        if (ok) {
            tbuf[0] = '.';
            tbuf[1] = (char)('0' + c1);
            tbuf[2] = (char)('0' + c0);
            tbuf[3] = '\0';
            FN(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_espy10b, ctx, &align);
            FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            sw_draw_text_clip(ctx, 95, 24, 38, align, tbuf);
        } else {
            stopwatch_format_cs(g_sw.total_cs, tbuf);
            FN(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_chic12, ctx, &align);
            FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            i32 tw = FN(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, tbuf);
            i32 tx = (138 - tw) / 2;
            if (tx < 14) tx = 14;
            sw_draw_text_clip(ctx, tx, 20, 134 - tx, align, tbuf);
        }
    } else {
        stopwatch_format_cs(g_sw.total_cs, tbuf);
        FN(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_chic12, ctx, &align);
        FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
        i32 tw = FN(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, tbuf);
        i32 tx = (138 - tw) / 2;
        if (tx < 14) tx = 14;
        sw_draw_text_clip(ctx, tx, 20, 134 - tx, align, tbuf);
    }

    /* Current lap strip (local y = 29..41 -> screen y = 48..60). */
    FN(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_espy9, ctx, &align);
    FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
    if (g_sw.running || g_sw.total_cs > 0u || g_sw.lap_count > 0u) {
        char *lp = sw_append_cstr(lbuf, sw_str(0x613Bu, "Lap"), 24u);
        *lp++ = ' ';
        lp = sw_append_uint(lp, g_sw.lap_count + 1u);
        *lp++ = ':';
        *lp = '\0';
        stopwatch_format_cs(g_sw.lap_cs_cur, tbuf);
        sw_draw_row(view, ctx, style_espy9, black, 39, lbuf, tbuf, 134);
    } else {
        char *lp = sw_append_cstr(lbuf, sw_str(0x6134u, "Start"), 20u);
        lp = sw_append_cstr(lp, " / ", 4u);
        sw_append_cstr(lp, sw_str(0x6136u, "Pause"), 20u);
        i32 tw = FN(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, lbuf);
        i32 tx = (138 - tw) / 2;
        if (tx < 4) tx = 4;
        sw_draw_text_clip(ctx, tx, 39, 134 - tx, align, lbuf);
    }

    /* Horizontal 1 px rule (local y = 43 -> screen y = 62). */
    sw_fill_box(ctx, 43, 4, 44, 134);

    /* Scrollable Summary & Lap History (local y = 45..87 -> screen y = 64..106). */
    if (g_sw.lap_count == 0u) {
        if (g_sw.running) {
            char *lp = sw_append_cstr(lbuf, sw_str(0x6135u, "Lap"), 20u);
            lp = sw_append_cstr(lp, " / ", 4u);
            sw_append_cstr(lp, sw_str(0x6136u, "Pause"), 20u);
            i32 tw = FN(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, lbuf);
            i32 tx = (138 - tw) / 2;
            if (tx < 4) tx = 4;
            sw_draw_text_clip(ctx, tx, 56, 134 - tx, align, lbuf);
        } else if (g_sw.total_cs > 0u) {
            char *lp = sw_append_cstr(lbuf, sw_str(0x6134u, "Start"), 20u);
            lp = sw_append_cstr(lp, " / ", 4u);
            sw_append_cstr(lp, sw_str(0x6137u, "Reset"), 20u);
            i32 tw = FN(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, lbuf);
            i32 tx = (138 - tw) / 2;
            if (tx < 4) tx = 4;
            sw_draw_text_clip(ctx, tx, 56, 134 - tx, align, lbuf);
        } else {
            char *lp = sw_append_cstr(lbuf, sw_str(0x613Bu, "Lap"), 24u);
            lp = sw_append_cstr(lp, " 1:", 4u);
            sw_draw_row(view, ctx, style_espy9, black, 56, lbuf, "00:00.00", 134);
        }
    } else {
        u32 total_rows = 4u + g_sw.lap_count;
        u32 max_top = total_rows > 3u ? (total_rows - 3u) : 0u;
        if (g_sw.scroll_top > max_top) g_sw.scroll_top = max_top;
        i32 right_x = total_rows > 3u ? 131 : 134;

        for (u32 r = 0u; r < 3u; ++r) {
            u32 idx = g_sw.scroll_top + r;
            if (idx >= total_rows) break;
            i32 baseline = 56 + (i32)(r * 14u);
            const char *lbl = lbuf;
            u32 val_cs = 0u;
            if (idx == 0u) {
                lbl = sw_str(0x6138u, "Shortest");
                val_cs = g_sw.lap_min_cs;
            } else if (idx == 1u) {
                lbl = sw_str(0x6139u, "Longest");
                val_cs = g_sw.lap_max_cs;
            } else if (idx == 2u) {
                lbl = sw_str(0x613Au, "Average");
                val_cs = stopwatch_udivmod(g_sw.lap_sum_cs, g_sw.lap_count, (u32 *)0);
            } else if (idx == 3u) {
                lbl = sw_str(0x613Du, "Total");
                val_cs = g_sw.total_cs;
            } else {
                u32 lap_num = g_sw.lap_count - (idx - 4u);
                char *lp = sw_append_cstr(lbuf, sw_str(0x613Bu, "Lap"), 24u);
                *lp++ = ' ';
                sw_append_uint(lp, lap_num);
                val_cs = g_sw.lap_cs[lap_num - 1u];
            }
            stopwatch_format_cs(val_cs, tbuf);
            sw_draw_row(view, ctx, style_espy9, black, baseline, lbl, tbuf, right_x);
        }

        if (total_rows > 3u) {
            u32 track_h = 41u;
            u32 thumb_h = stopwatch_udivmod(track_h * 3u, total_rows, (u32 *)0);
            if (thumb_h < 6u) thumb_h = 6u;
            if (thumb_h > track_h) thumb_h = track_h;
            u32 thumb_y = 46u;
            if (max_top > 0u) {
                thumb_y += stopwatch_udivmod((track_h - thumb_h) * g_sw.scroll_top, max_top, (u32 *)0);
            }
            FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &grey);
            sw_fill_box(ctx, 46, 135, 87, 136);
            FN(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            sw_fill_box(ctx, (i32)thumb_y, 134, (i32)(thumb_y + thumb_h), 136);
        }
    }

    FN(FW_A_000F98A4, void (*)(void *, u32))(ctx, 0u);
}

static void *sw_renderer(void) {
    return FN(FW_A_000623FC, void *(*)(u32))(0x2500u);
}

static void sw_stop_timer(void) {
    FN(FW_A_000CC7F4, void (*)(void *))(g_sw.ui_timer);
}

static void sw_sync_timer(void *owner) {
    if (!owner) return;
    if (g_sw.visible && g_sw.running) {
        if (!g_sw.timer_ready || g_sw.ui_timer[8] != (u32)owner) {
            if (g_sw.timer_ready) sw_stop_timer();
            FN(FW_A_00087184, void (*)(void *, void *, u32))(owner, g_sw.ui_timer, 0u);
            FN(FW_A_000C6DB4, void (*)(void *, u32))(g_sw.ui_timer, 100u);
            g_sw.timer_ready = 1u;
        }
        FN(FW_A_000CBA30, void (*)(void *))(g_sw.ui_timer);
    } else if (g_sw.timer_ready) {
        sw_stop_timer();
    }
}

static void sw_invalidate(void *owner) {
    if (owner) FN(FW_A_000397C8, void (*)(void *, u32, u32))(owner, BMAP_4CC, SW_BMP_ID);
}

static int sw_next_dispatch(u32 command, void *event) {
#ifdef STOPWATCH_WITH_POMODORO
    return pomo_dispatch(command, event);
#else
    return FN(FW_A_00097B98, int (*)(u32, void *))(command, event);
#endif
}

static int sw_extract_wheel_delta(void *event, short *out_delta) {
    if (!event || !out_delta)
        return 0;
    if (WORD(event, 4) == WHEEL_4CC && BYTE(event, 0) != 2u) {
        *out_delta = (short)FN(FW_A_0008A5BC, i32 (*)(void *))(event);
        return 1;
    }
    return FN(FW_A_0008DBF8, int (*)(void *, short *))(event, out_delta);
}

int stopwatch_dispatch(u32 command, void *event) {
    if (command == SW_CMD_LEAVE) {
        g_sw.visible = 0u;
        g_sw.ignore_select_release = 0u;
        if (g_sw.timer_ready) sw_stop_timer();
        modal_mask_clear(BIT_STOPWATCH);
        return sw_next_dispatch(command, event);
    }
    if (command == SW_CMD_SELECT) {
        if (g_sw.ignore_select_release) {
            g_sw.ignore_select_release = 0u;
            return 1;
        }
        if (g_sw.running) stopwatch_lap();
        else stopwatch_start_pause();
        void *owner = sw_renderer();
        sw_sync_timer(owner);
        sw_invalidate(owner);
        return 1;
    }
    if (command == SW_CMD_PLAY) {
        g_sw.ignore_select_release = 0u;
        stopwatch_start_pause();
        void *owner = sw_renderer();
        sw_sync_timer(owner);
        sw_invalidate(owner);
        return 1;
    }
    if (command == SW_CMD_RESET) {
        stopwatch_reset();
        sw_invalidate(sw_renderer());
        return 1;
    }
    if (command == SW_CMD_HOLD_RESET) {
        g_sw.ignore_select_release = 1u;
        stopwatch_reset();
        sw_invalidate(sw_renderer());
        return 1;
    }
    if (command == SW_CMD_WHEEL) {
        short delta = 0;
        if (sw_extract_wheel_delta(event, &delta) && delta != 0 && stopwatch_scroll((i32)delta))
            sw_invalidate(sw_renderer());
        return 1;
    }

    int result = sw_next_dispatch(command, event);
    if (command == SW_CMD_SCREEN && result) {
        void *owner = sw_renderer();
        g_sw.visible = 1u;
        modal_mask_set(BIT_STOPWATCH);
        g_sw.ignore_select_release = 0u;
        if (g_sw.running) stopwatch_advance();
        sw_sync_timer(owner);
        sw_invalidate(owner);
    }
    return result;
}

void stopwatch_on_disk_mode(void) {
    g_sw.visible = 0u;
    g_sw.ignore_select_release = 0u;
    if (g_sw.timer_ready)
        sw_stop_timer();
    modal_mask_clear(BIT_STOPWATCH);
}

int stopwatch_ui_event(void *owner, void *event) {
    if (g_sw.visible != 0u || (g_active_modal_mask & BIT_STOPWATCH) != 0u) {
        u8 *cur = owner ? (u8 *)PTR(owner, 0x24u) : (u8 *)0;
        if (cur) {
            u32 vid = (u32)(WORD(cur, 0x1Cu) & 0xFFFFu);
            if (vid != 0u && vid != SW_VIEW_ID && vid != SW_BMP_ID) {
                g_sw.visible = 0u;
                g_sw.ignore_select_release = 0u;
                if (g_sw.timer_ready)
                    sw_stop_timer();
                modal_mask_clear(BIT_STOPWATCH);
            }
        }
    }
    if (event && WORD(event, 4) == TIME_4CC && PTR(event, 8) == g_sw.ui_timer) {
        if (g_sw.visible && g_sw.running) {
            stopwatch_advance();
            sw_invalidate(owner);
            FN(FW_A_000CBA30, void (*)(void *))(g_sw.ui_timer);
        } else if (g_sw.timer_ready) {
            sw_stop_timer();
        }
        return 1;
    }
    if (g_sw.visible && event && WORD(event, 4) == WHEEL_4CC
    ) {
        short delta = 0;
        if (sw_extract_wheel_delta(event, &delta) && delta != 0 && stopwatch_scroll((i32)delta))
            sw_invalidate(owner);
        return 1;
    }
#ifdef STOPWATCH_WITH_UP_NEXT
    if (up_next_ui_event(owner, event))
        return 1;
#endif
#ifdef STOPWATCH_WITH_POMODORO
    return pomo_ui_event(owner, event);
#else
    return FN(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#endif
}
