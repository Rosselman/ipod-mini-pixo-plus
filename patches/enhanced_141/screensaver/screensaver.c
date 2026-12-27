/* Phase 41C Settings -> Display -> Screensaver (0x620F..0x6217, BIT_SCREENSAVER = 0x20)
 * for iPod Mini 2G (PP5022) & Mini 1G (PP5020), Pixo OS 1.4.1.
 *
 * Persisted bits:
 *   prefs[0xB22] bits 4..5: Timer (0 = Off, 1 = 15s, 2 = 30s, 3 = 1m)
 *   prefs[0xB43] bit  2:    Style (0 = Classic, 1 = Plus)
 *                           [bit 0 = Battery % (read-only here), bit 1 = Hold Menu]
 *   prefs[0xB24] bit  0:    Stock Time format (0 = 12-hour with AM/PM, 1 = 24-hour)
 *
 * Classic mode (style == 0):
 *   - Stock Pixo anti-aliased 2bpp HH:MM clock (BMap 0x25BA..0x25C3 + 0x25B9) + 12h AM/PM
 *   - Single mutually exclusive left status slot: 14x18 2bpp padlock (Hold ON) OR Play OR Pause
 *   - Right battery slot honoring Settings -> Display -> Battery % (Off = 42x20 gauge, On = % + 10x18 vertical battery)
 *
 * Zero .data, zero __aeabi_*div* / 0x14DCC, zero BLX, zero HoldObj / 0x1039D9CC writes.
 */
#include "../common/fw_addrs.h"
#include "../common/battery_pct.h"
#include "../common/modal_mask.h"
#include "ss_glyphs.h"

#ifdef SCREENSAVER_NEXT_UI_LYRICS
extern int lyrics_ui_event(void *owner, void *event);
#endif
#ifdef SCREENSAVER_NEXT_UI_SCREEN_LOCK
extern int screen_lock_ui_event(void *owner, void *event);
#endif
#ifdef SCREENSAVER_NEXT_UI_STOPWATCH
extern int stopwatch_ui_event(void *owner, void *event);
#endif
#ifdef SCREENSAVER_NEXT_UI_POMODORO
extern int pomo_ui_event(void *owner, void *event);
#endif
#ifdef SCREENSAVER_NEXT_UI_UP_NEXT
extern int up_next_ui_event(void *owner, void *event);
#endif
#ifdef SCREENSAVER_WITH_SCREEN_LOCK
extern volatile u32 g_screen_locked;
extern int screen_lock_is_view_open(void);
extern int screen_lock_is_push_pending(void);
extern void screen_lock_on_screensaver_wake(void);
#endif

typedef signed int i32;

#define SS_MENU_ID         0x620Fu
#define SS_SCREEN_VIEW_ID  0x6210u
#define SS_PROP_TIMER      0x6211u
#define SS_PROP_STYLE      0x6212u
#define SS_STR_15S         0x6213u
#define SS_STR_30S         0x6214u
#define SS_STR_1M          0x6215u
#define SS_STR_CLASSIC     0x6216u
#define SS_STR_EXTENDED    0x6217u

#define STOCK_STR_OFF      0x27A2u
#define STOCK_CMD_TOGGLE   0x283Fu

#define TAG_PRID           0x70724944u
#define TAG_WILDCARD       0x2A2A2A2Au
#define SS_TIME_4CC        0x74696D65u
#define SS_BMAP_4CC        0x424D6170u

#define SS_EV_USB_CONNECT  0x33000002u
#define SS_EV_HOLD_ON      0x33000010u
#define SS_EV_HOLD_OFF     0x33000011u

#define SS_TAG_WHEEL       0x5765656Cu /* 'Weel' */
#define SS_TAG_KDWN        0x6B44776Eu /* 'kDwn' */
#define SS_TAG_KUP         0x6B557020u /* 'kUp ' */
#define SS_TAG_KAUT        0x6B417574u /* 'kAut' */
#define SS_TAG_KHLD        0x6B486C64u /* 'kHld' */
#define SS_TAG_KPH         0x6B502648u /* 'kP&H' */

#define SS_PREFS_TIMER_OFF 0x0B22u
#define SS_PREFS_24H_OFF   0x0B24u
#define SS_PREFS_STYLE_OFF 0x0B43u
#define SS_STYLE_BIT       0x04u
#define SS_STYLE_SHIFT     2u

#define SS_SWALLOW_KEY_MAX_MS   30000u
#define SS_SWALLOW_WHEEL_MAX_MS 250u

typedef struct {
    u16 year;
    u8  month;
    u8  day;
    u16 year_day;
    u8  weekday;
    u8  zone;
    u8  hour;
    u8  minute;
    u8  second;
    u8  flags;
} SSDate;

typedef struct {
    u32 timer_mode;              /* +0x00: 0=Off, 1=15s, 2=30s, 3=1m */
    u32 style;                   /* +0x04: 0=Classic, 1=Extended */
    u32 last_input_ms;           /* +0x08 */
    u32 last_sig;                /* +0x0C */
    u32 last_item;               /* +0x10 */
    u32 paint_count;             /* +0x14 */
    u32 suppress_count;          /* +0x18 */
    u8  timer_ready;             /* +0x1C */
    u8  usb_inhibit;             /* +0x1D */
    u8  swallow_key;             /* +0x1E */
    u8  ext_inhibit;             /* +0x1F */
    u32 ui_timer[10];            /* +0x20: 40 B native Pixo Timer */
    u32 wheel_swallow_until_ms;  /* +0x48: post-wake multi-tick wheel swallow deadline */
    u32 last_us;                 /* +0x4C: last raw 32-bit USEC_TIMER sample */
    u32 rem_us;                  /* +0x50: sub-millisecond remainder (0..999) */
    u32 mono_ms;                 /* +0x54: wrap-safe 32-bit monotonic ms */
    u32 swallow_key_until_ms;    /* +0x58: 30000ms fail-safe ceiling for wake key release */
    u8  clock_init;              /* +0x5C: 1 once last_us is seeded */
    u8  prev_hold;               /* +0x5D: previous observed physical Hold lock state */
    u8  timer_armed;             /* +0x5E: 1 while ui_timer is scheduled */
    u8  anim_state;              /* +0x5F: bits 0..3 = chg phase (0..9), bit 7 (0x80) = 1Hz chg active */
} ScreensaverState;

_Static_assert(sizeof(ScreensaverState) == 96u, "ScreensaverState must be 96 bytes");

volatile u32 g_screensaver_active;
ScreensaverState g_ss;

static void ss_sync_modal_gates(void) {
    if (g_screensaver_active != 0u || g_ss.swallow_key != 0u || g_ss.wheel_swallow_until_ms != 0u)
        modal_mask_set(BIT_SCREENSAVER);
    else
        modal_mask_clear(BIT_SCREENSAVER);
    modal_mask_set_ss_armed((g_ss.timer_armed != 0u && g_ss.timer_mode != 0u) ? 1u : 0u);
}

static u32 ss_div1000_small(u32 us, u32 *rem) {
    u32 ms = 0u;
    while (us >= 1000000000u) { us -= 1000000000u; ms += 1000000u; }
    while (us >= 100000000u)  { us -= 100000000u;  ms += 100000u;  }
    while (us >= 10000000u)   { us -= 10000000u;   ms += 10000u;   }
    while (us >= 1000000u)    { us -= 1000000u;    ms += 1000u;    }
    while (us >= 100000u)     { us -= 100000u;     ms += 100u;     }
    while (us >= 10000u)      { us -= 10000u;      ms += 10u;      }
    while (us >= 1000u)       { us -= 1000u;       ms += 1u;       }
    *rem = us;
    return ms;
}

/* Full 32-bit wrap-safe millisecond clock using raw USEC_TIMER (FW_A_0008385C)
 * delta accumulation: wraps cleanly at 0xFFFFFFFF -> 0 instead of 4,294,967 -> 0,
 * with zero __aeabi_*div* / 0x14DCC calls.
 */
static u32 ss_now_ms(void) {
    u32 us = CALL(FW_A_0008385C, u32 (*)(void))();
    if (!g_ss.clock_init) {
        g_ss.clock_init = 1u;
        g_ss.last_us = us;
        g_ss.mono_ms = ss_div1000_small(us, &g_ss.rem_us);
        if (g_ss.mono_ms == 0u)
            g_ss.mono_ms = 1u;
        return g_ss.mono_ms;
    }
    u32 delta_us = us - g_ss.last_us;
    g_ss.last_us = us;
    u32 add_rem = 0u;
    u32 add_ms = ss_div1000_small(delta_us, &add_rem);
    g_ss.rem_us += add_rem;
    if (g_ss.rem_us >= 1000u) {
        g_ss.rem_us -= 1000u;
        add_ms += 1u;
    }
    g_ss.mono_ms += add_ms;
    if (g_ss.mono_ms == 0u)
        g_ss.mono_ms = 1u;
    return g_ss.mono_ms;
}

/* Pure read-only, cold-boot-guarded Hold state query.
 * NEVER mutates HoldObj (*FW_A_10419754), GPIOA_INT_LEV/EN, or 0x1039D9CC..0x1039D9CF,
 * preserving HoldThread's 100 ms Hold-OFF debounce -> post_sensor(5) -> 0x33000011.
 */
static u32 ss_read_hold_locked(void) {
    if (BYTE(FW_A_1039D9CC, 1u) == 0u)
        return 0u;
    if (BYTE(FW_A_1039D9CC, 0u) != 0u)
        return 1u;
    if (*(void *volatile *)FW_A_10419754 == (void *)0)
        return 0u;
    return CALL(FW_A_000834C0, u32 (*)(void))() ? 1u : 0u;
}

static void *ss_renderer(void) {
    return CALL(FW_A_000623FC, void *(*)(u32))(0x2500u);
}

static u8 *ss_get_ui(void) {
    return *(u8 *volatile *)FW_A_1041E7B4;
}

static u8 *ss_get_query(void) {
    u8 *ui = ss_get_ui();
    return ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
}

static u8 *ss_get_prefs(void) {
    u8 *query = ss_get_query();
    return query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
}

static u8 *ss_get_root_view(void) {
    if (*(volatile u32 *)FW_A_10419D30 == 0u)
        return (u8 *)0;
    u8 *vm = CALL(FW_A_0006966C, u8 *(*)(void))();
    return vm ? (u8 *)WORD(vm, 0x18u) : (u8 *)0;
}

static void ss_invalidate_root_view(void) {
    u8 *root = ss_get_root_view();
    if (root)
        CALL(FW_A_0007EE68, void (*)(u8 *))(root);
}

static void ss_restore_root_view(void) {
    ss_invalidate_root_view();
#ifdef SCREENSAVER_WITH_SCREEN_LOCK
    if (g_screen_locked != 0u)
        screen_lock_on_screensaver_wake();
#endif
}

static void ss_notify_settings_prop(u8 *settings, u32 prop) {
    u32 vt = WORD(settings, 0u);
    if (!vt) return;
    CALL(vt + WORD(vt, 0x48u), void (*)(u8 *, u32, u32))(settings, TAG_WILDCARD, prop);
}

static void ss_read_rtc(SSDate *out) {
    CALL(FW_A_0009179C, int (*)(int))(0x123);
    CALL(FW_A_000B185C, void (*)(SSDate *))(out);
    CALL(FW_A_00091AFC, int (*)(int))(0x123);
}

static void ss_stop_timer(void) {
    if (g_ss.timer_ready)
        CALL(FW_A_000CC7F4, void (*)(void *))(g_ss.ui_timer);
    g_ss.timer_armed = 0u;
    ss_sync_modal_gates();
}

static void ss_arm_timer_ms(u32 ms) {
    void *owner = ss_renderer();
    if (!owner) {
        g_ss.timer_armed = 0u;
        ss_sync_modal_gates();
        return;
    }
    if (ms == 0u) ms = 10u;
    if (!g_ss.timer_ready || g_ss.ui_timer[8] != (u32)owner) {
        if (g_ss.timer_ready)
            CALL(FW_A_000CC7F4, void (*)(void *))(g_ss.ui_timer);
        CALL(FW_A_00087184, void (*)(void *, void *, u32))(owner, g_ss.ui_timer, 0u);
        g_ss.timer_ready = 1u;
    }
    CALL(FW_A_000C6DB4, void (*)(void *, u32))(g_ss.ui_timer, ms);
    CALL(FW_A_000CBA30, void (*)(void *))(g_ss.ui_timer);
    g_ss.timer_armed = 1u;
    ss_sync_modal_gates();
}

static void ss_sync_live_prefs(void) {
    u8 *prefs = ss_get_prefs();
    if (!prefs) return;
    g_ss.timer_mode = (u32)((prefs[SS_PREFS_TIMER_OFF] >> 4) & 3u);
    g_ss.style = (u32)((prefs[SS_PREFS_STYLE_OFF] >> SS_STYLE_SHIFT) & 1u);
}

static u32 ss_div100(u32 val) {
    u32 q = 0u;
    while (val >= 100u) {
        val -= 100u;
        q += 1u;
    }
    return q;
}

static u32 ss_div10(u32 val, u32 *rem_out) {
    u32 q = (val * 205u) >> 11;
    if (q * 10u > val) q -= 1u;
    if (rem_out) *rem_out = val - q * 10u;
    return q;
}

static u32 ss_next_minute_ms(void) {
    SSDate now;
    CALL(FW_A_00014C14, void (*)(void *, u32))(&now, sizeof(now));
    ss_read_rtc(&now);
    u32 sec = (u32)now.second;
    u32 rem = (sec < 60u) ? (60u - sec) : 1u;
    return rem * 1000u + 50u;
}

static u32 ss_is_ext_charged(u32 ext_or_chg, u32 charge_st, u32 pct) {
    if (ext_or_chg == 0u)
        return 0u;
    return (charge_st == 2u || charge_st == 3u || (charge_st == 0u && pct >= 100u)) ? 1u : 0u;
}

static u32 ss_anim_frame_count(u32 style, u32 batt_pct_en, u32 ext_or_chg, u32 charge_st, u32 pct) {
    if (batt_pct_en != 0u || ext_or_chg == 0u)
        return 0u;
    if (style == 0u)
        return ss_is_ext_charged(ext_or_chg, charge_st, pct) ? 0u : 4u;
    if (charge_st == 3u || (charge_st == 0u && pct >= 100u))
        return 0u;
    return (charge_st == 2u) ? 10u : 5u;
}

static u32 ss_active_period_ms(void) {
    return ((g_ss.anim_state & 0x80u) != 0u) ? 1000u : ss_next_minute_ms();
}

int screensaver_is_inhibited(void) {
    if (BYTE(FW_A_1039D9CC, 1u) == 0u)
        return 1;
#ifdef SCREENSAVER_WITH_SCREEN_LOCK
    if (g_screensaver_active == 0u && screen_lock_is_push_pending() != 0)
        return 1;
    if (g_screen_locked == 0u && screen_lock_is_view_open() != 0)
        return 1;
#endif
    return (g_ss.usb_inhibit != 0u || g_ss.ext_inhibit != 0u) ? 1 : 0;
}

u32 screensaver_timeout_ms(u32 mode) {
    switch (mode) {
    case 1u: return 15000u;
    case 2u: return 30000u;
    case 3u: return 60000u;
    default: return 0u;
    }
}

static void ss_arm_idle_timer(u32 now_ms) {
    if (g_ss.timer_mode == 0u || screensaver_is_inhibited()) {
        ss_stop_timer();
        return;
    }
    if (g_screensaver_active != 0u) {
        ss_arm_timer_ms(ss_active_period_ms());
        return;
    }
    u32 timeout = screensaver_timeout_ms(g_ss.timer_mode);
    if (timeout == 0u) {
        ss_stop_timer();
        return;
    }
    u32 elapsed = now_ms - g_ss.last_input_ms;
    u32 rem = (elapsed >= timeout) ? 10u : (timeout - elapsed);
    ss_arm_timer_ms(rem);
}

void screensaver_dismiss_for_lock(void) {
    u32 was_active = g_screensaver_active;
    ss_stop_timer();
    g_ss.timer_ready = 0u;
    g_screensaver_active = 0u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    g_ss.swallow_key = 0u;
    g_ss.swallow_key_until_ms = 0u;
    g_ss.wheel_swallow_until_ms = 0u;
    ss_sync_modal_gates();
    if (was_active != 0u)
        ss_restore_root_view();
}

void screensaver_set_external_inhibit(u32 on) {
    g_ss.ext_inhibit = (on != 0u) ? 1u : 0u;
    if (g_ss.ext_inhibit != 0u)
        screensaver_dismiss_for_lock();
    else
        ss_sync_modal_gates();
}

void screensaver_sync_prefs(u8 *prefs) {
    if (prefs) {
        u8 b22 = prefs[SS_PREFS_TIMER_OFF];
        u8 b43 = prefs[SS_PREFS_STYLE_OFF];
        g_ss.timer_mode = (u32)((b22 >> 4) & 3u);
        g_ss.style = (u32)((b43 >> SS_STYLE_SHIFT) & 1u);
    } else {
        g_ss.timer_mode = 0u;
        g_ss.style = 0u;
    }
    ss_stop_timer();
    g_ss.timer_ready = 0u;
    g_ss.usb_inhibit = 0u;
    g_ss.swallow_key = 0u;
    g_ss.swallow_key_until_ms = 0u;
    g_ss.wheel_swallow_until_ms = 0u;
    g_ss.clock_init = 0u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    g_ss.last_input_ms = 0u;
    if (g_ss.timer_mode == 0u)
        g_screensaver_active = 0u;
    ss_sync_modal_gates();
}

void screensaver_reset_prefs(void) {
    g_ss.timer_mode = 0u;
    g_ss.style = 0u;
    g_screensaver_active = 0u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    g_ss.swallow_key = 0u;
    g_ss.swallow_key_until_ms = 0u;
    g_ss.wheel_swallow_until_ms = 0u;
    g_ss.usb_inhibit = 0u;
    ss_stop_timer();
}

u32 screensaver_get(u8 *settings, u32 prop_id) {
    u8 *bridge = settings ? (u8 *)WORD(settings, 0x58u) : (u8 *)0;
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (prop_id == SS_PROP_TIMER) {
        u32 mode = prefs ? (u32)((prefs[SS_PREFS_TIMER_OFF] >> 4) & 3u) : g_ss.timer_mode;
        switch (mode) {
        case 1u: return SS_STR_15S;
        case 2u: return SS_STR_30S;
        case 3u: return SS_STR_1M;
        default: return STOCK_STR_OFF;
        }
    }
    if (prop_id == SS_PROP_STYLE) {
        u32 style = prefs ? (u32)((prefs[SS_PREFS_STYLE_OFF] >> SS_STYLE_SHIFT) & 1u) : g_ss.style;
        return style ? SS_STR_EXTENDED : SS_STR_CLASSIC;
    }
    return 0u;
}

int screensaver_set(u8 *settings, u32 tag, u32 prop_id, const u16 *val_ptr) {
    u8 *bridge, *prefs;
    u32 val;
    if (!settings || tag != TAG_PRID || !val_ptr)
        return 0;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0;
    val = (u32)(*val_ptr);

    if (prop_id == SS_PROP_TIMER) {
        u8 old_b22 = prefs[SS_PREFS_TIMER_OFF];
        u32 cur = (u32)((old_b22 >> 4) & 3u);
        u32 next;
        if (val == STOCK_CMD_TOGGLE)
            next = (cur + 1u) & 3u;
        else if (val == STOCK_STR_OFF)
            next = 0u;
        else if (val == SS_STR_15S)
            next = 1u;
        else if (val == SS_STR_30S)
            next = 2u;
        else if (val == SS_STR_1M)
            next = 3u;
        else
            return 0;

        u8 new_b22 = (u8)((old_b22 & (u8)~0x30u) | (u8)(next << 4));
        if (new_b22 != old_b22) {
            prefs[SS_PREFS_TIMER_OFF] = new_b22;
            CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
            ss_notify_settings_prop(settings, SS_PROP_TIMER);
        }
        g_ss.timer_mode = next;
        if (next == 0u) {
            g_screensaver_active = 0u;
            ss_stop_timer();
        } else {
            g_ss.last_input_ms = ss_now_ms();
            ss_arm_idle_timer(g_ss.last_input_ms);
        }
        return 1;
    }

    if (prop_id == SS_PROP_STYLE) {
        u8 old_b43 = prefs[SS_PREFS_STYLE_OFF];
        u32 cur = (u32)((old_b43 >> SS_STYLE_SHIFT) & 1u);
        u32 next;
        if (val == STOCK_CMD_TOGGLE)
            next = cur ^ 1u;
        else if (val == SS_STR_CLASSIC)
            next = 0u;
        else if (val == SS_STR_EXTENDED)
            next = 1u;
        else
            return 0;

        u8 new_b43 = (u8)((old_b43 & (u8)~SS_STYLE_BIT) | (u8)(next << SS_STYLE_SHIFT));
        if (new_b43 != old_b43) {
            prefs[SS_PREFS_STYLE_OFF] = new_b43;
            CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
            ss_notify_settings_prop(settings, SS_PROP_STYLE);
        }
        g_ss.style = next;
        g_ss.last_sig = 0u;
        g_ss.last_item = 0u;
        return 1;
    }

    return 0;
}

/* ---- 2bpp Canvas Rendering Helpers ---- */

static void ss_fill_box(void *ctx, i32 top, i32 left, i32 bottom, i32 right) {
    if (top >= bottom || left >= right) return;
    i32 rect[4] = { top, left, bottom, right };
    CALL(FW_A_0009F054, void (*)(void *, const i32 *))(ctx, rect);
}

static void ss_draw_1bpp_u16(void *ctx, i32 x0, i32 y0, i32 w, i32 h, const u16 *rows) {
    for (i32 y = 0; y < h; ++y) {
        u32 bits = (u32)rows[y];
        if (!bits) continue;
        i32 x = 0;
        while (x < w) {
            while (x < w && (bits & (0x8000u >> (u32)x)) == 0u) ++x;
            if (x >= w) break;
            i32 sx = x;
            while (x < w && (bits & (0x8000u >> (u32)x)) != 0u) ++x;
            ss_fill_box(ctx, y0 + y, x0 + sx, y0 + y + 1, x0 + x);
        }
    }
}

static int ss_blit_bmap_ptr(void *ctx, const u8 *res, i32 sx, i32 sy, i32 sw, i32 sh, i32 dx, i32 dy) {
    if (!res) return 0;
    u32 src_ctx[17];
    u32 src_surf[44];
    CALL(FW_A_000EEEF0, void *(*)(void *, void *, const void *))(src_ctx, src_surf, res);
    i32 src_rect[4] = { sy, sx, sy + sh, sx + sw };
    i32 dst_rect[4] = { dy, dx, dy + sh, dx + sw };
    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 1);
    CALL(FW_A_00047458, void (*)(void *, void *, const i32 *, const i32 *))(ctx, src_ctx, src_rect, dst_rect);
    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);
    CALL(FW_A_000F98A4, void (*)(void *, u32))(src_ctx, 0u);
    return 1;
}

static int ss_blit_bmap_sub(void *ctx, u32 bmap_id, i32 sx, i32 sy, i32 sw, i32 sh, i32 dx, i32 dy) {
    const u8 *res = CALL(FW_A_0006F6A0, const u8 *(*)(u32, u32))(SS_BMAP_4CC, bmap_id);
    return ss_blit_bmap_ptr(ctx, res, sx, sy, sw, sh, dx, dy);
}

static void ss_blit_hb_icon(void *ctx, u32 bmap_id, const u8 *fallback, i32 dx, i32 dy) {
    const u8 *res = CALL(FW_A_0006F6A0, const u8 *(*)(u32, u32))(SS_BMAP_4CC, bmap_id);
    (void)ss_blit_bmap_ptr(ctx, res ? res : fallback, 0, 0, 8, 10, dx, dy);
}

static void ss_draw_clock_bmap(void *ctx, u8 *root, i32 y0, u32 hour24, u32 minute, u32 is_24h) {
    static const u32 style_ampm[4] = { 0x252Fu, 9u, 0u, 1u };
    u32 black = 0x00000000u;
    u8 align = 0u;
    u32 d[4];
    u32 count;
    u32 m1, m0;
    i32 clock_right;
    if (hour24 >= 24u) hour24 = 0u;
    if (minute >= 60u) minute = 0u;
    m1 = ss_div10(minute, &m0);
    if (is_24h != 0u) {
        u32 h1, h0;
        h1 = ss_div10(hour24, &h0);
        d[0] = h1; d[1] = h0; d[2] = m1; d[3] = m0;
        count = 4u;
    } else {
        u32 h12 = hour24;
        if (h12 >= 12u) h12 -= 12u;
        if (h12 == 0u) h12 = 12u;
        if (h12 >= 10u) {
            d[0] = 1u; d[1] = h12 - 10u; d[2] = m1; d[3] = m0;
            count = 4u;
        } else {
            d[0] = h12; d[1] = m1; d[2] = m0;
            count = 3u;
        }
    }

    /* Exact Extras -> Clock BMap 0x25BA..0x25C3 (16x24) + 0x25B9 colon (3x24) metrics. */
    if (count == 4u) {
        i32 x0 = 32; /* (138 - 73) / 2 */
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[0], 0, 0, 16, 24, x0 + 0,  y0);
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[1], 0, 0, 16, 24, x0 + 16, y0);
        (void)ss_blit_bmap_sub(ctx, 0x25B9u,        0, 0,  3, 24, x0 + 35, y0);
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[2], 0, 0, 16, 24, x0 + 41, y0);
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[3], 0, 0, 16, 24, x0 + 57, y0);
        clock_right = x0 + 73;
    } else {
        i32 x0 = 40; /* (138 - 57) / 2 */
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[0], 0, 0, 16, 24, x0 + 0,  y0);
        (void)ss_blit_bmap_sub(ctx, 0x25B9u,        0, 0,  3, 24, x0 + 19, y0);
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[1], 0, 0, 16, 24, x0 + 25, y0);
        (void)ss_blit_bmap_sub(ctx, 0x25BAu + d[2], 0, 0, 16, 24, x0 + 41, y0);
        clock_right = x0 + 57;
    }

    if (is_24h == 0u) {
        const char *ampm = (hour24 < 12u) ? "AM" : "PM";
        CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_ampm, ctx, &align);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
        CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, clock_right + 4, y0 + 21);
        CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, ampm, 26, (u32)align);
    }
}

static void ss_draw_play_16x17(void *ctx, i32 x0, i32 y0) {
    for (i32 dy = 0; dy < 17; ++dy) {
        i32 k = (dy <= 8) ? dy : (16 - dy);
        i32 w = (k == 8) ? 16 : (1 + k * 2);
        ss_fill_box(ctx, y0 + dy, x0, y0 + dy + 1, x0 + w);
    }
}

static void ss_draw_pause_14x18(void *ctx, i32 x0, i32 y0) {
    ss_fill_box(ctx, y0, x0, y0 + 18, x0 + 5);
    ss_fill_box(ctx, y0, x0 + 9, y0 + 18, x0 + 14);
}

/* Classic horizontal battery gauge:
 *   - ext_mode == 0 (Unplugged): 42x20 gauge at (rx, gy) with static proportional fill (0..33 px).
 *   - ext_mode == 1 (Actively charging): 46x20 composite at (rx, gy) — 42x20 battery at bx = rx + 4
 *     with 4-step animated left-to-right fill bar (11 -> 18 -> 26 -> 33 px) + 14x20 2bpp stock-style
 *     anti-aliased lightning bolt straddling the LEFT wall (4 px overhang + 1-2 px white contour halo).
 *   - ext_mode == 2 (Charged on external power): static 46x20 composite with 100% (33 px) solid fill
 *     + static left-wall lightning bolt (matching stock Pixo BMap 0x25C7 / 0x25DC Charged state).
 */
static void ss_draw_classic_gauge(void *ctx, i32 rx, i32 gy, u32 pct, u32 ext_mode, u32 anim_step) {
    static const u8 k_chg_fw[4] = { 11u, 18u, 26u, 33u };
    u32 white = 0x00FFFFFFu; /* 2bpp shade 0 */
    u32 dgrey = 0x00555555u; /* 2bpp shade 2 (dark grey fill bar) */
    u32 black = 0x00000000u; /* 2bpp shade 3 (1px frame & bolt) */
    i32 bx = (ext_mode != 0u) ? (rx + 4) : rx;

    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);

    /* Explicit 2px shade-0 white interior margin */
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
    ss_fill_box(ctx, gy + 1, bx + 1, gy + 19, bx + 38);

    /* Explicit 4-border 1px black frame (39x20) + 3x8 terminal nub = 42x20 */
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
    ss_fill_box(ctx, gy,      bx,      gy + 1,  bx + 39);
    ss_fill_box(ctx, gy + 19, bx,      gy + 20, bx + 39);
    ss_fill_box(ctx, gy + 1,  bx,      gy + 19, bx + 1);
    ss_fill_box(ctx, gy + 1,  bx + 38, gy + 19, bx + 39);
    ss_fill_box(ctx, gy + 6,  bx + 39, gy + 14, bx + 42);

    /* 33x14 dark-grey fill bar inset by 2px white margin */
    u32 fw;
    if (ext_mode == 1u) {
        fw = (u32)k_chg_fw[anim_step & 3u];
    } else if (ext_mode != 0u) {
        fw = 33u;
    } else {
        if (pct > 100u) pct = 100u;
        fw = ss_div100(pct * 33u + 50u);
        if (fw > 33u) fw = 33u;
    }
    if (fw > 0u) {
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &dgrey);
        ss_fill_box(ctx, gy + 3, bx + 3, gy + 17, bx + 3 + (i32)fw);
    }

    /* Stock-style 14x20 2bpp left-wall lightning bolt with 1-2px white contour halo */
    if (ext_mode != 0u) {
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
        ss_draw_1bpp_u16(ctx, rx, gy, 16, 20, k_ss_bolt_halo_16x20);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
        (void)ss_blit_bmap_ptr(ctx, (const u8 *)&k_ss_bolt_14x20_bmap, 0, 0, 14, 20, rx, gy);
    }
}

/* Unified vertical battery gauge for Battery %: On:
 *   - Classic (10x18 @ y=63..80): bw=10, bh=18, cap_h=2, max_fh=12 (4x2 cap + 10x16 body)
 *   - Plus    ( 6x10 @ y= 4..13): bw= 6, bh=10, cap_h=1, max_fh= 5 (4x1 cap +  6x9 body, matching BMap 0x61B6)
 *   1px black border, 1px white inner margin, division-free bottom-up dark fill bar.
 */
static void ss_draw_vert_batt(void *ctx, i32 bx, i32 by, i32 bw, i32 bh, i32 cap_h, u32 max_fh, u32 pct) {
    u32 white = 0x00FFFFFFu;
    u32 black = 0x00000000u;
    i32 cap_x = (bw - 4) >> 1;

    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
    ss_fill_box(ctx, by + cap_h + 1, bx + 1, by + bh - 1, bx + bw - 1);

    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
    ss_fill_box(ctx, by,             bx + cap_x,  by + cap_h,     bx + cap_x + 4);
    ss_fill_box(ctx, by + cap_h,     bx,          by + cap_h + 1, bx + bw);
    ss_fill_box(ctx, by + bh - 1,    bx,          by + bh,        bx + bw);
    ss_fill_box(ctx, by + cap_h + 1, bx,          by + bh - 1,    bx + 1);
    ss_fill_box(ctx, by + cap_h + 1, bx + bw - 1, by + bh - 1,    bx + bw);

    if (pct > 100u) pct = 100u;
    u32 fh = ((pct * max_fh + 50u) * 656u) >> 16;
    if (fh > max_fh) fh = max_fh;
    if (fh > 0u)
        ss_fill_box(ctx, by + bh - 2 - (i32)fh, bx + 2, by + bh - 2, bx + bw - 2);
}

static u32 ss_utf16_to_utf8(const u16 *src, u32 u16_len, char *dst, u32 cap) {
    u32 out = 0u;
    if (!src || !dst || cap == 0u) {
        if (dst && cap > 0u) dst[0] = '\0';
        return 0u;
    }
    for (u32 i = 0u; i < u16_len; ++i) {
        u32 ch = (u32)src[i];
        if (ch == 0u) break;
        if (ch >= 0xD800u && ch <= 0xDFFFu) continue;
        if (ch < 0x80u) {
            if (out + 1u >= cap) break;
            dst[out++] = (char)ch;
        } else if (ch < 0x800u) {
            if (out + 2u >= cap) break;
            dst[out++] = (char)(0xC0u | (ch >> 6));
            dst[out++] = (char)(0x80u | (ch & 0x3Fu));
        } else {
            if (out + 3u >= cap) break;
            dst[out++] = (char)(0xE0u | (ch >> 12));
            dst[out++] = (char)(0x80u | ((ch >> 6) & 0x3Fu));
            dst[out++] = (char)(0x80u | (ch & 0x3Fu));
        }
    }
    dst[out] = '\0';
    return out;
}

static void ss_draw_centered_ellipsis(void *ctx, char *buf, u32 cap, i32 baseline, i32 max_w) {
    if (!buf || !buf[0] || cap < 4u) return;
    i32 w = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, buf);
    if (w > max_w) {
        u32 len = 0u;
        while (buf[len]) ++len;
        while (len > 0u) {
            --len;
            while (len > 0u && ((u8)buf[len] & 0xC0u) == 0x80u)
                --len;
            if (len + 4u <= cap) {
                buf[len] = '.';
                buf[len + 1u] = '.';
                buf[len + 2u] = '.';
                buf[len + 3u] = '\0';
                w = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, buf);
                if (w <= max_w) break;
            }
        }
    }
    i32 x = (138 - w) / 2;
    if (x < 4) x = 4;
    CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, x, baseline);
    CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, buf, max_w, 0u);
}

static void ss_format_date(const SSDate *d, char *buf) {
    u32 y = (u32)d->year;
    u32 m = (u32)d->month;
    u32 day = (u32)d->day;
    u32 d0 = 0u, d1 = 0u, d2 = 0u, d3 = 0u;
    if (y > 9999u) y = 9999u;
    while (y >= 1000u) { y -= 1000u; ++d0; }
    while (y >= 100u)  { y -= 100u;  ++d1; }
    d2 = ss_div10(y, &d3);
    buf[0] = (char)('0' + d0);
    buf[1] = (char)('0' + d1);
    buf[2] = (char)('0' + d2);
    buf[3] = (char)('0' + d3);
    buf[4] = '-';
    u32 m1, m0;
    m1 = ss_div10(m > 99u ? 99u : m, &m0);
    buf[5] = (char)('0' + m1);
    buf[6] = (char)('0' + m0);
    buf[7] = '-';
    u32 dy1, dy0;
    dy1 = ss_div10(day > 99u ? 99u : day, &dy0);
    buf[8] = (char)('0' + dy1);
    buf[9] = (char)('0' + dy0);
    buf[10] = '\0';
}

static u8 *ss_get_cur_item(u8 *query) {
    u8 *prefs = query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
    u8 *audio = prefs ? (u8 *)WORD(prefs, 0x04u) : (u8 *)0;
    u8 *queue = audio ? (u8 *)WORD(audio, 0x2A4u) : (u8 *)0;
    u8 *cur_item = audio ? (u8 *)WORD(audio, 0x2A8u) : (u8 *)0;
    if (!queue || !cur_item) return (u8 *)0;
    if (WORD(cur_item, 0x00u) != (u32)queue) return (u8 *)0;
    return cur_item;
}

static void ss_read_track_meta(u8 *query, u8 *cur_item, char *tbuf, u32 tcap, char *abuf, u32 acap) {
    if (tbuf && tcap > 0u) tbuf[0] = '\0';
    if (abuf && acap > 0u) abuf[0] = '\0';
    if (!cur_item) return;

    u8 *lock = query ? (u8 *)WORD(query, 0xA70u) : (u8 *)0;
    if (lock)
        CALL(FW_A_00093A78, void (*)(u8 *))(lock);

    if (query)
        cur_item = ss_get_cur_item(query);

    u8 *cur_trk = cur_item ? (u8 *)WORD(cur_item, 0x20u) : (u8 *)0;
    if (cur_trk) {
        u16 *u16_ptr = (u16 *)0;
        u32 u16_len = 0u;
        if (tbuf && tcap > 0u &&
            CALL(FW_A_00074F58, int (*)(u8 *, u16 **, u32 *))(cur_trk, &u16_ptr, &u16_len) == 0 &&
            u16_ptr && u16_len > 0u) {
            (void)ss_utf16_to_utf8(u16_ptr, u16_len, tbuf, tcap);
        }
        u16_ptr = (u16 *)0;
        u16_len = 0u;
        if (abuf && acap > 0u &&
            CALL(FW_A_00074B28, int (*)(u8 *, u16 **, u32 *))(cur_trk, &u16_ptr, &u16_len) == 0 &&
            u16_ptr && u16_len > 0u) {
            (void)ss_utf16_to_utf8(u16_ptr, u16_len, abuf, acap);
        }
    }

    if (lock)
        CALL(FW_A_000D8170, void (*)(u8 *))(lock);
}

static void ss_paint_frame(
    const SSDate *now,
    u32 is_24h,
    u32 play_state,
    u32 hold_locked,
    u32 batt_pct_en,
    u32 pct,
    u32 ext_or_chg,
    u32 charge_st,
    u32 anim_step,
    u32 style,
    u8 *query,
    u8 *cur_item
) {
    static const u32 style_chic12[4]  = { 0x2528u, 12u, 0u, 0u };
    static const u32 style_espy10b[4] = { 0x252Fu, 10u, 0u, 1u };
    static const u32 style_espy10[4]  = { 0x252Fu, 10u, 0u, 0u };
    static const u32 style_pixo6r[4]  = { 0x2523u,  6u, 0u, 0x200u }; /* Type 0x2547: Pixo 6 Regular right-aligned */
    u32 white = 0x00FFFFFFu;
    u32 black = 0x00000000u;
    u8 align = 0u;
    char tbuf[64];
    char abuf[64];
    void *surf = *(void *volatile *)FW_A_103CDC68;
    u8 *root = ss_get_root_view();
    u32 ctx[17];
    i32 full_rect[4] = { 0, 0, 110, 138 };

    tbuf[0] = '\0';
    abuf[0] = '\0';
    if (style != 0u && cur_item)
        ss_read_track_meta(query, cur_item, tbuf, sizeof(tbuf), abuf, sizeof(abuf));

    if (surf)
        CALL(FW_A_00038680, void (*)(void))();

    CALL(FW_A_000EEF50, void *(*)(void *))(ctx);
    if (surf)
        CALL(FW_A_000C3B40, void (*)(void *, void *, const i32 *))(ctx, surf, full_rect);

    /* Clear entire 138x110 display (hides stock 19px header bar). */
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
    ss_fill_box(ctx, 0, 0, 110, 138);
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);

    if (style == 0u) {
        /* Style 0: Classic (6th/7th-Gen iPod Classic 2-slot layout):
         *   Clock: stock Pixo 2bpp anti-aliased BMap 0x25BA..0x25C3 + 0x25B9 + 12h AM/PM
         *   Left slot (mutually exclusive): 14x18 2bpp Padlock (Hold ON) | Play | Pause
         *   Right slot: 42x20 / 46x20 left-bolt battery gauge (Battery % Off) |
         *               Chicago 12 "XX%" + 10x18 [vertical battery | bolt | plug] (Battery % On)
         */
        ss_draw_clock_bmap(ctx, root, 22, (u32)now->hour, (u32)now->minute, is_24h);

        u32 is_charged = ss_is_ext_charged(ext_or_chg, charge_st, pct);
        u32 ext_mode = (ext_or_chg == 0u) ? 0u : (is_charged ? 2u : 1u);
        i32 left_w = hold_locked ? 14 : ((play_state == 1u) ? 16 : 14);
        i32 right_w;
        char pbuf[8];
        i32 pw = 0;
        if (batt_pct_en == 0u) {
            right_w = (ext_mode != 0u) ? 46 : 42;
        } else {
            batt_pct_format_buf(pct, pbuf);
            CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_chic12, ctx, &align);
            CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            pw = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, pbuf);
            right_w = pw + 14;
        }
        i32 gap = (left_w + 14 + right_w <= 118) ? 14 : 12;
        i32 gx = (138 - (left_w + gap + right_w)) / 2;

        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
        if (hold_locked)
            (void)ss_blit_bmap_ptr(ctx, (const u8 *)&k_ss_lock_14x18_bmap, 0, 0, 14, 18, gx, 63);
        else if (play_state == 1u)
            ss_draw_play_16x17(ctx, gx, 63);
        else
            ss_draw_pause_14x18(ctx, gx, 63);

        i32 rx = gx + left_w + gap;
        if (batt_pct_en == 0u) {
            ss_draw_classic_gauge(ctx, rx, 62, pct, ext_mode, anim_step);
        } else {
            i32 ix = rx + pw + 4;
            CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_chic12, ctx, &align);
            CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, rx, 78);
            CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, pbuf, pw + 2, (u32)align);
            if (ext_mode == 0u) {
                ss_draw_vert_batt(ctx, ix, 63, 10, 18, 2, 12u, pct);
            } else if (ext_mode == 1u) {
                (void)ss_blit_bmap_ptr(ctx, (const u8 *)&k_ss_bolt_10x18_bmap, 0, 0, 10, 18, ix, 63);
            } else {
                (void)ss_blit_bmap_ptr(ctx, (const u8 *)&k_ss_plug_10x18_bmap, 0, 0, 10, 18, ix, 63);
            }
        }
    } else {
        /* Style 1: Plus (exact View 0x261D / View 0x334A system-header icon parity,
         * borderless with zero y=18 divider line and zero header title):
         *   Play/Pause: View 0x261D[1] (T=4, L=4, B=14, R=24) -> BMap 0x3330 / 0x332F (20x10)
         *   Hold:       View 0x261D[2] (T=3, L=24, B=13, R=32) -> BMap 0x25A7 (8x10, fixed slot)
         *   Battery Off: View 0x334A[0..19] (T=4, L=112, B=14, R=137) -> BMap 0x25C5..0x25D8 (25x10)
         *   Battery On:  View 0x334A[21..23] TextView 0x61B1 (T=5, L=104, B=14, R=128) Pixo 6 Regular
         *                + BMap 0x61B6..0x61B8 (T=4, L=129, B=14, R=137, 8x10)
         */
        if (play_state == 1u) {
            (void)ss_blit_bmap_sub(ctx, 0x3330u, 0, 0, 20, 10, 4, 4);
        } else if (play_state == 2u) {
            (void)ss_blit_bmap_sub(ctx, 0x332Fu, 0, 0, 20, 10, 4, 4);
        }
        if (hold_locked) {
            (void)ss_blit_bmap_sub(ctx, 0x25A7u, 0, 0, 8, 10, 24, 3);
        }

        if (batt_pct_en == 0u) {
            if (ext_or_chg != 0u) {
                if (charge_st == 3u || (charge_st == 0u && pct >= 100u)) {
                    (void)ss_blit_bmap_sub(ctx, 0x25C7u, 0, 0, 25, 10, 112, 4);
                } else if (charge_st == 2u) {
                    (void)ss_blit_bmap_sub(ctx, 0x25C6u, 0, (i32)(anim_step * 10u), 25, 10, 112, 4);
                } else {
                    (void)ss_blit_bmap_sub(ctx, 0x25C5u, 0, (i32)(anim_step * 10u), 25, 10, 112, 4);
                }
            } else {
                u32 cpct = (pct > 100u) ? 100u : pct;
                u32 step = ((cpct * 15u + 50u) * 41u) >> 12;
                if (step > 15u) step = 15u;
                (void)ss_blit_bmap_sub(ctx, 0x25C9u + step, 0, 0, 25, 10, 112, 4);
            }
        } else {
            char pbuf[8];
            batt_pct_format_buf(pct, pbuf);
            CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_pixo6r, ctx, &align);
            CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, 104, 12);
            CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, pbuf, 24, (u32)align);
            if (ext_or_chg == 0u) {
                u32 cpct = (pct > 100u) ? 100u : pct;
                u32 fh = ((cpct * 5u + 50u) * 656u) >> 16;
                if (fh > 5u) fh = 5u;
                ss_blit_hb_icon(ctx, 0x61B6u, (const u8 *)&k_ss_hb_61b6_bmap, 129, 4);
                if (fh < 5u) {
                    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
                    ss_fill_box(ctx, 7, 132, 12 - (i32)fh, 134);
                    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
                }
            } else if (ss_is_ext_charged(ext_or_chg, charge_st, pct)) {
                ss_blit_hb_icon(ctx, 0x61B8u, (const u8 *)&k_ss_hb_61b8_bmap, 129, 4);
            } else {
                ss_blit_hb_icon(ctx, 0x61B7u, (const u8 *)&k_ss_hb_61b7_bmap, 129, 4);
            }
        }

        ss_draw_clock_bmap(ctx, root, 30, (u32)now->hour, (u32)now->minute, is_24h);

        if (tbuf[0] != '\0' || abuf[0] != '\0') {
            if (tbuf[0] != '\0') {
                CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_espy10b, ctx, &align);
                CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
                ss_draw_centered_ellipsis(ctx, tbuf, sizeof(tbuf), 82, 130);
            }
            if (abuf[0] != '\0') {
                CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_espy10, ctx, &align);
                CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
                ss_draw_centered_ellipsis(ctx, abuf, sizeof(abuf), 97, 130);
            }
        } else {
            char dbuf[16];
            ss_format_date(now, dbuf);
            CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(root, style_espy10, ctx, &align);
            CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            ss_draw_centered_ellipsis(ctx, dbuf, sizeof(dbuf), 90, 130);
        }
    }

    CALL(FW_A_000F98A4, void (*)(void *, u32))(ctx, 0u);
    if (surf)
        CALL(FW_A_0005E380, void (*)(void))();
}

int screensaver_check_and_repaint(u32 force) {
    u8 *ui = ss_get_ui();
    u8 *query = ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
    u8 *prefs = query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
    SSDate now;
    u32 ext_or_chg = 0u;
    u32 charge_st = 0u;
    u32 pct = 100u;
    u32 is_24h, batt_pct_en, style, play_state, hold_locked;
    u8 *cur_item;

    ss_sync_live_prefs();
    style = g_ss.style & 1u;

    CALL(FW_A_00014C14, void (*)(void *, u32))(&now, sizeof(now));
    ss_read_rtc(&now);

    is_24h = prefs ? (u32)(prefs[SS_PREFS_24H_OFF] & 1u) : 0u;
    batt_pct_en = prefs ? (u32)(prefs[SS_PREFS_STYLE_OFF] & 1u) : 0u;
    play_state = query ? CALL(FW_A_00069038, u32 (*)(u8 *))(query) : 0u;
    if (play_state > 2u) play_state = 0u;
    hold_locked = ss_read_hold_locked();
    g_ss.prev_hold = (u8)hold_locked;

    if (ui) {
        batt_pct_get_state(ui, &ext_or_chg, &charge_st);
        pct = batt_pct_get_current(ui);
        if (pct > 100u) pct = 100u;
    }
    cur_item = (style != 0u) ? ss_get_cur_item(query) : (u8 *)0;

    u32 n_frames = ss_anim_frame_count(style, batt_pct_en, ext_or_chg, charge_st, pct);
    u32 anim_step = 0u;
    if (n_frames != 0u) {
        anim_step = (u32)(g_ss.anim_state & 0x0Fu);
        if (anim_step >= n_frames)
            anim_step = 0u;
        g_ss.anim_state = (u8)(anim_step | 0x80u);
    } else {
        g_ss.anim_state = 0u;
    }
    u32 hi4 = (n_frames != 0u) ? anim_step : ((style == 0u) ? 0u : ((u32)now.day & 15u));

    u32 sig = 1u
            | (((u32)now.hour & 31u) << 1)
            | (((u32)now.minute & 63u) << 6)
            | ((is_24h & 1u) << 12)
            | ((play_state & 3u) << 13)
            | ((hold_locked & 1u) << 15)
            | ((pct & 0x7Fu) << 16)
            | ((ext_or_chg & 1u) << 23)
            | ((charge_st & 3u) << 24)
            | ((batt_pct_en & 1u) << 26)
            | ((style & 1u) << 27)
            | ((hi4 & 15u) << 28);

    if (!force && sig == g_ss.last_sig && (style == 0u || (u32)cur_item == g_ss.last_item))
        return 0;

    g_ss.last_sig = sig;
    g_ss.last_item = (style != 0u) ? (u32)cur_item : 0u;
    g_ss.paint_count += 1u;
    ss_paint_frame(&now, is_24h, play_state, hold_locked, batt_pct_en, pct, ext_or_chg, charge_st, anim_step, style, query, cur_item);
    return 1;
}

void screensaver_paint(void) {
    (void)screensaver_check_and_repaint(1u);
}

void screensaver_on_sleep(void) {
    ss_stop_timer();
    g_ss.timer_ready = 0u;
    g_screensaver_active = 0u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    g_ss.swallow_key = 0u;
    g_ss.swallow_key_until_ms = 0u;
    g_ss.last_input_ms = 0u;
    g_ss.wheel_swallow_until_ms = 0u;
    g_ss.clock_init = 0u;
    ss_sync_modal_gates();
}

void screensaver_on_wake(void) {
    g_screensaver_active = 0u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    g_ss.swallow_key = 0u;
    g_ss.swallow_key_until_ms = 0u;
    g_ss.wheel_swallow_until_ms = 0u;
    g_ss.clock_init = 0u;
    g_ss.prev_hold = (u8)ss_read_hold_locked();
    ss_sync_live_prefs();
    if (g_ss.timer_mode != 0u && !screensaver_is_inhibited()) {
        g_ss.last_input_ms = ss_now_ms();
        ss_arm_idle_timer(g_ss.last_input_ms);
    } else {
        ss_stop_timer();
    }
}

void screensaver_on_usb_mount(void) {
    u32 was_active = g_screensaver_active;
    screensaver_on_sleep();
    g_ss.usb_inhibit = 1u;
    if (was_active != 0u)
        ss_invalidate_root_view();
}

void screensaver_on_db_loaded(void) {
    g_ss.usb_inhibit = 0u;
    ss_sync_live_prefs();
    if (g_screensaver_active == 0u && g_ss.timer_mode != 0u && !screensaver_is_inhibited()) {
        g_ss.last_input_ms = ss_now_ms();
        ss_arm_idle_timer(g_ss.last_input_ms);
    } else {
        ss_sync_modal_gates();
    }
}

static void ss_neutralize_wheel(void *ev, u32 ev_tag) {
    if (!ev) return;
    if (ev_tag == SS_TAG_WHEEL && BYTE(ev, 0u) != 2u) {
        BYTE(ev, 8u) = 1u;
        *(volatile short *)((u8 *)ev + 10u) = 0;
    } else if (BYTE(ev, 0u) == 2u) {
        WORD(ev, 20u) = 0u;
    }
}

static void ss_dismiss_to_root(u32 now_ms) {
    g_screensaver_active = 0u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    g_ss.last_input_ms = now_ms;
    ss_restore_root_view();
    ss_arm_idle_timer(now_ms);
    ss_sync_modal_gates();
}

void screensaver_activate(void) {
    ss_sync_live_prefs();
    g_screensaver_active = 1u;
    g_ss.anim_state = 0u;
    g_ss.last_sig = 0u;
    g_ss.last_item = 0u;
    ss_sync_modal_gates();
    (void)screensaver_check_and_repaint(1u);
    ss_arm_timer_ms(ss_active_period_ms());
}

void screensaver_dismiss(u32 wake_backlight) {
    u32 now_ms = ss_now_ms();
    g_ss.swallow_key = 0u;
    g_ss.swallow_key_until_ms = 0u;
    g_ss.wheel_swallow_until_ms = 0u;
    if (wake_backlight != 0u) {
        void *bf = ss_renderer();
        void *app = *(void *volatile *)FW_A_10419D18;
        if (bf && app && WORD(app, 0x18u) != 0u)
            CALL(FW_A_00033D28, void (*)(void *, void *))(bf, app);
    }
    ss_dismiss_to_root(now_ms);
}

int screensaver_on_event(void *bf, void *app, void *ev) {
    u32 ev_tag = ev ? WORD(ev, 4u) : 0u;
    short wheel_delta = 0;
    int is_wheel = 0;
    u32 key = 0u;
    int is_key_ev = 0;

    if (BYTE(FW_A_1039D9CC, 1u) == 0u)
        return 0;

    if (ev && (ev_tag == SS_TAG_KDWN || ev_tag == SS_TAG_KUP ||
               ev_tag == SS_TAG_KAUT || ev_tag == SS_TAG_KHLD ||
               ev_tag == SS_TAG_KPH)) {
        key = CALL(FW_A_000DC410, u32 (*)(void *))(ev) & 0xFFu;
        is_key_ev = 1;
        /* Wired/remote Hold ('F' = 0x46) ALWAYS passes untouched to stock 0x0A9658. */
        if (key == 0x46u) {
            g_ss.swallow_key = 0u;
            g_ss.swallow_key_until_ms = 0u;
            g_ss.wheel_swallow_until_ms = 0u;
            if (ev_tag == SS_TAG_KUP) {
                g_ss.prev_hold = 0u;
                u32 now_ms = ss_now_ms();
                if (g_screensaver_active != 0u) {
                    ss_dismiss_to_root(now_ms);
                } else {
                    g_ss.last_input_ms = now_ms;
                    ss_sync_modal_gates();
                }
            } else {
                g_ss.prev_hold = 1u;
                ss_sync_modal_gates();
                if (g_screensaver_active != 0u)
                    (void)screensaver_check_and_repaint(0u);
            }
            return 0;
        }
    }

    u32 hold_now = ss_read_hold_locked();
    u32 now_ms = ss_now_ms();
    ss_sync_live_prefs();

    if (g_ss.prev_hold != 0u && hold_now == 0u) {
        g_ss.prev_hold = 0u;
        g_ss.swallow_key = 0u;
        g_ss.swallow_key_until_ms = 0u;
        g_ss.wheel_swallow_until_ms = 0u;
        if (g_screensaver_active != 0u) {
            if (bf && app && WORD(app, 0x18u) != 0u)
                CALL(FW_A_00033D28, void (*)(void *, void *))(bf, app);
            ss_dismiss_to_root(now_ms);
        }
    }
    g_ss.prev_hold = (u8)hold_now;

    if (ev && !is_key_ev) {
        if (ev_tag == SS_TAG_WHEEL && BYTE(ev, 0u) != 2u) {
            wheel_delta = (short)CALL(FW_A_0008A5BC, i32 (*)(void *))(ev);
            if (wheel_delta != 0)
                is_wheel = 1;
        } else if (ev_tag == SS_TAG_WHEEL || BYTE(ev, 0u) == 2u) {
            if (CALL(FW_A_0008DBF8, int (*)(void *, short *))(ev, &wheel_delta) && wheel_delta != 0)
                is_wheel = 1;
        }
    }

    if (g_screensaver_active != 0u) {
        if (hold_now != 0u) {
            /* Hold is ON while Screensaver is active: swallow all buttons/wheel without waking! */
            g_ss.swallow_key = 0u;
            g_ss.swallow_key_until_ms = 0u;
            g_ss.wheel_swallow_until_ms = 0u;
            if (is_wheel)
                ss_neutralize_wheel(ev, ev_tag);
            (void)screensaver_check_and_repaint(0u);
            ss_sync_modal_gates();
            return (is_wheel || is_key_ev) ? 1 : 0;
        }
        if (is_wheel || is_key_ev) {
            g_ss.usb_inhibit = 0u;
            if (is_wheel) {
                ss_neutralize_wheel(ev, ev_tag);
                u32 dl = now_ms + SS_SWALLOW_WHEEL_MAX_MS;
                g_ss.wheel_swallow_until_ms = (dl == 0u) ? 1u : dl;
                g_ss.swallow_key = 0u;
                g_ss.swallow_key_until_ms = 0u;
            } else if (ev_tag == SS_TAG_KDWN) {
                g_ss.swallow_key = (u8)key;
                u32 kdl = now_ms + SS_SWALLOW_KEY_MAX_MS;
                g_ss.swallow_key_until_ms = (kdl == 0u) ? 1u : kdl;
                g_ss.wheel_swallow_until_ms = 0u;
            } else {
                g_ss.swallow_key = 0u;
                g_ss.swallow_key_until_ms = 0u;
                g_ss.wheel_swallow_until_ms = 0u;
            }
            if (bf && app && WORD(app, 0x18u) != 0u)
                CALL(FW_A_00033D28, void (*)(void *, void *))(bf, app);
            ss_dismiss_to_root(now_ms);
            return 1;
        }
        return 0;
    }

    g_ss.usb_inhibit = 0u;
    if (g_ss.wheel_swallow_until_ms != 0u) {
        u32 rem_sw = g_ss.wheel_swallow_until_ms - now_ms;
        if (hold_now == 0u && rem_sw > 0u && rem_sw <= SS_SWALLOW_WHEEL_MAX_MS) {
            if (is_wheel) {
                ss_neutralize_wheel(ev, ev_tag);
                g_ss.last_input_ms = now_ms;
                return 1;
            }
        } else {
            g_ss.wheel_swallow_until_ms = 0u;
            ss_sync_modal_gates();
        }
    }
    if (g_ss.swallow_key != 0u) {
        u32 rem_k = g_ss.swallow_key_until_ms - now_ms;
        if (hold_now != 0u || rem_k == 0u || rem_k > SS_SWALLOW_KEY_MAX_MS) {
            g_ss.swallow_key = 0u;
            g_ss.swallow_key_until_ms = 0u;
            ss_sync_modal_gates();
        } else if (is_key_ev && key == (u32)g_ss.swallow_key && ev_tag != SS_TAG_KDWN) {
            if (ev_tag == SS_TAG_KUP) {
                g_ss.swallow_key = 0u;
                g_ss.swallow_key_until_ms = 0u;
                ss_sync_modal_gates();
            }
            g_ss.last_input_ms = now_ms;
            return 1;
        }
    }
    if ((is_key_ev && ev_tag == SS_TAG_KDWN) || is_wheel) {
        if (g_ss.swallow_key != 0u || (is_key_ev && g_ss.wheel_swallow_until_ms != 0u)) {
            g_ss.swallow_key = 0u;
            g_ss.swallow_key_until_ms = 0u;
            if (is_key_ev)
                g_ss.wheel_swallow_until_ms = 0u;
            ss_sync_modal_gates();
        }
    }

    if (is_wheel || is_key_ev) {
        g_ss.last_input_ms = now_ms;
        if (g_ss.timer_mode != 0u && g_ss.timer_armed == 0u && !screensaver_is_inhibited())
            ss_arm_idle_timer(now_ms);
    }
    return 0;
}

int screensaver_poll_tick(u32 now_ms) {
    u32 timeout;
    ss_sync_live_prefs();
    if (g_ss.last_input_ms == 0u)
        g_ss.last_input_ms = now_ms;

    u32 hold_now = ss_read_hold_locked();
    if (g_ss.prev_hold != 0u && hold_now == 0u) {
        g_ss.prev_hold = 0u;
        g_ss.swallow_key = 0u;
        g_ss.swallow_key_until_ms = 0u;
        g_ss.wheel_swallow_until_ms = 0u;
        if (g_screensaver_active != 0u) {
            ss_dismiss_to_root(now_ms);
            return 0;
        }
        g_ss.last_input_ms = now_ms;
        ss_sync_modal_gates();
    }
    g_ss.prev_hold = (u8)hold_now;

    timeout = screensaver_timeout_ms(g_ss.timer_mode);
    if (timeout == 0u || screensaver_is_inhibited()) {
        if (g_screensaver_active != 0u) {
            g_screensaver_active = 0u;
            g_ss.anim_state = 0u;
            g_ss.last_sig = 0u;
            g_ss.last_item = 0u;
            ss_restore_root_view();
        }
        ss_stop_timer();
        return 0;
    }

    if (g_screensaver_active == 0u) {
        u32 elapsed = now_ms - g_ss.last_input_ms;
        if (elapsed >= timeout) {
            g_screensaver_active = 1u;
            g_ss.anim_state = 0u;
            g_ss.last_sig = 0u;
            g_ss.last_item = 0u;
            ss_sync_modal_gates();
            (void)screensaver_check_and_repaint(1u);
            ss_arm_timer_ms(ss_active_period_ms());
            return 1;
        }
        ss_arm_timer_ms(timeout - elapsed);
        return 0;
    }

    if ((g_ss.anim_state & 0x80u) != 0u)
        g_ss.anim_state = (u8)(((g_ss.anim_state + 1u) & 0x0Fu) | 0x80u);
    int painted = screensaver_check_and_repaint(0u);
    ss_arm_timer_ms(ss_active_period_ms());
    return painted;
}

int screensaver_ui_event(void *owner, void *event) {
    if (event) {
        u32 ev_tag = WORD(event, 4u);
        if (ev_tag == SS_TIME_4CC && WORD(event, 8u) == (u32)g_ss.ui_timer) {
            g_ss.timer_armed = 0u;
            (void)screensaver_poll_tick(ss_now_ms());
            return 1;
        }
        if (ev_tag == SS_EV_USB_CONNECT) {
            screensaver_on_usb_mount();
        } else if (ev_tag == SS_EV_HOLD_ON) {
            g_ss.swallow_key = 0u;
            g_ss.swallow_key_until_ms = 0u;
            g_ss.wheel_swallow_until_ms = 0u;
            g_ss.prev_hold = 1u;
            ss_sync_modal_gates();
            if (g_screensaver_active != 0u) {
                u32 was_anim = (u32)(g_ss.anim_state & 0x80u);
                (void)screensaver_check_and_repaint(0u);
                if ((u32)(g_ss.anim_state & 0x80u) != was_anim)
                    ss_arm_timer_ms(ss_active_period_ms());
            }
        } else if (ev_tag == SS_EV_HOLD_OFF) {
            g_ss.swallow_key = 0u;
            g_ss.swallow_key_until_ms = 0u;
            g_ss.wheel_swallow_until_ms = 0u;
            g_ss.prev_hold = 0u;
            u32 now_ms = ss_now_ms();
            if (g_screensaver_active != 0u) {
                ss_dismiss_to_root(now_ms);
            } else {
                g_ss.last_input_ms = now_ms;
                ss_arm_idle_timer(now_ms);
                ss_sync_modal_gates();
            }
        }
    }
#ifdef SCREENSAVER_OWN_UI_EVENT
#ifdef SCREENSAVER_NEXT_UI_LYRICS
    return lyrics_ui_event(owner, event);
#elif defined(SCREENSAVER_NEXT_UI_SCREEN_LOCK)
    return screen_lock_ui_event(owner, event);
#elif defined(SCREENSAVER_NEXT_UI_STOPWATCH)
    return stopwatch_ui_event(owner, event);
#elif defined(SCREENSAVER_NEXT_UI_POMODORO)
    return pomo_ui_event(owner, event);
#elif defined(SCREENSAVER_NEXT_UI_UP_NEXT)
    if (up_next_ui_event(owner, event))
        return 1;
    return CALL(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#else
    return CALL(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#endif
#else
    (void)owner;
    return 0;
#endif
}

void screensaver_on_window_draw(void *win) {
    if (win) {
        void *dirty_list = (void *)WORD(win, 0x8Cu);
        if (dirty_list) {
            i32 rect[4];
            while (CALL(FW_A_00097F10, int (*)(void *, i32 *))(dirty_list, rect) != 0) {
            }
        }
    }
    u32 hold_now = ss_read_hold_locked();
    if (g_ss.prev_hold != 0u && hold_now == 0u) {
        g_ss.prev_hold = 0u;
        g_ss.swallow_key = 0u;
        g_ss.swallow_key_until_ms = 0u;
        g_ss.wheel_swallow_until_ms = 0u;
        ss_dismiss_to_root(ss_now_ms());
        return;
    }
    g_ss.prev_hold = (u8)hold_now;
    g_ss.suppress_count += 1u;
    u32 was_anim = (u32)(g_ss.anim_state & 0x80u);
    (void)screensaver_check_and_repaint(0u);
    if ((u32)(g_ss.anim_state & 0x80u) != was_anim)
        ss_arm_timer_ms(ss_active_period_ms());
}

void screensaver_maybe_arm_boot_timer(void) {
    if (BYTE(FW_A_1039D9CC, 1u) == 0u)
        return;
    ss_sync_live_prefs();
    g_ss.prev_hold = (u8)ss_read_hold_locked();
    if (g_screensaver_active == 0u && g_ss.timer_mode != 0u && !g_ss.timer_armed && !screensaver_is_inhibited()) {
        g_ss.last_input_ms = ss_now_ms();
        ss_arm_idle_timer(g_ss.last_input_ms);
    }
}
