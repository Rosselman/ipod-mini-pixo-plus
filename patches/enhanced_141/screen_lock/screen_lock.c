/* Phase 33 Extras -> Screen Lock runtime & 138x91 4-digit tumbler View 0x615A/0x615B
 * for iPod Mini 2G (PP5022) & Mini 1G (PP5020), Pixo OS 1.4.1.
 *
 * Persisted state:
 *   prefs[0xB22] bit 7 (0x80): pin_set (0 = unset, 1 = configured)
 *   prefs[0xB23]:              (d0 << 4) | d1 (BCD 0..9)
 *   prefs[0xB29]:              (d2 << 4) | d3 (BCD 0..9)
 *   prefs[0xB34] bit 26:       Main Menu pin (key 0x6151 -> 0x04000000)
 *   iPod_Control\Device\_locked (1-byte marker via 264B PxPath, flush=1)
 *
 * Zero .data, zero __aeabi_*div* / 0x14DCC, zero BLX, zero 0x069604 wrap bug.
 */
#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"

#ifndef SL_OPEN_ATOM
#error "SL_OPEN_ATOM must be defined by the build script to match TCmd 0x2380"
#endif

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int i32;

#define CALL(addr, type) ((type)(addr))
#define BYTE(p, n)       (*(volatile u8 *)((u8 *)(p) + (n)))
#define HALF(p, n)       (*(volatile u16 *)((u8 *)(p) + (n)))
#define WORD(p, n)       (*(volatile u32 *)((u8 *)(p) + (n)))
#define PTR(p, n)        (*(void *volatile *)((u8 *)(p) + (n)))

#define SL_STR_4CC       0x53747220u
#define SL_BMAP_4CC      0x424D6170u
#define SL_TIME_4CC      0x74696D65u
#define SL_WHEEL_4CC     0x5765656Cu /* 'Weel' */
#define SL_KDWN_4CC      0x6B44776Eu /* 'kDwn' */
#define SL_KUP_4CC       0x6B557020u /* 'kUp ' */
#define SL_KAUT_4CC      0x6B417574u /* 'kAut' */
#define SL_KHLD_4CC      0x6B486C64u /* 'kHld' */
#define SL_KPH_4CC       0x6B502648u /* 'kP&H' */

#define SL_VIEW_LOCK_ID  0x615Au
#define SL_BMP_LOCK_ID   0x615Bu
#define SL_STR_ENTER     0x6154u
#define SL_STR_NEW       0x6155u
#define SL_STR_CONFIRM   0x6156u
#define SL_STR_TRY_AGAIN 0x6157u
#define SL_STR_SAVED     0x6158u

#define SL_PREFS_FLAG_OFF 0x0B22u
#define SL_PREFS_D01_OFF  0x0B23u
#define SL_PREFS_D23_OFF  0x0B29u

#define SL_CMD_MENU_OPEN   (((u32)(SL_OPEN_ATOM) + 0u) * 4u + 2u)
#define SL_CMD_MENU_SCREEN (((u32)(SL_OPEN_ATOM) + 1u) * 4u + 2u)
#define SL_CMD_TURN_ON     (((u32)(SL_OPEN_ATOM) + 2u) * 4u + 2u)
#define SL_CMD_SET_COMBO   (((u32)(SL_OPEN_ATOM) + 3u) * 4u + 2u)
#define SL_CMD_LOCK_OPEN   (((u32)(SL_OPEN_ATOM) + 4u) * 4u + 2u)
#define SL_CMD_LOCK_SCREEN (((u32)(SL_OPEN_ATOM) + 5u) * 4u + 2u)
#define SL_CMD_LOCK_LEAVE  (((u32)(SL_OPEN_ATOM) + 6u) * 4u + 2u)
#define SL_CMD_SELECT      (((u32)(SL_OPEN_ATOM) + 7u) * 4u + 2u)
#define SL_CMD_PREV        (((u32)(SL_OPEN_ATOM) + 8u) * 4u + 2u)
#define SL_CMD_MENU        (((u32)(SL_OPEN_ATOM) + 9u) * 4u + 2u)
#define SL_CMD_WHEEL       (((u32)(SL_OPEN_ATOM) + 10u) * 4u + 2u)
#define SL_CMD_NOOP        (((u32)(SL_OPEN_ATOM) + 11u) * 4u + 2u)
#define SL_CMD_POP         (((u32)(SL_OPEN_ATOM) + 12u) * 4u + 2u)

#define SL_MODE_UNLOCK        0u
#define SL_MODE_SETUP_NEW     1u
#define SL_MODE_SETUP_CONFIRM 2u
#define SL_MODE_CHANGE_VERIFY 3u

#define SL_FLASH_NONE      0u
#define SL_FLASH_TRY_AGAIN 1u
#define SL_FLASH_SAVED     2u

#ifdef SL_WITH_STOPWATCH
extern int stopwatch_dispatch(u32 command, void *event);
extern int stopwatch_ui_event(void *owner, void *event);
#endif
#ifdef SL_WITH_POMODORO
extern int pomo_dispatch(u32 command, void *event);
extern int pomo_ui_event(void *owner, void *event);
#endif
#ifdef SL_WITH_UP_NEXT
extern int up_next_ui_event(void *owner, void *event);
#endif
#ifdef SL_WITH_SCREENSAVER
extern void screensaver_dismiss_for_lock(void);
#endif

typedef struct {
    u32 view_visible;   /* +0x00 */
    u32 pending_push;   /* +0x04 */
    u32 timer_ready;    /* +0x08 */
    u32 timer_active;   /* +0x0C */
    u32 mode;           /* +0x10 */
    u32 slot;           /* +0x14 */
    u32 flash_kind;     /* +0x18 */
    u32 arm_after_save; /* +0x1C */
    u8  digits[4];      /* +0x20 */
    u8  draft[4];       /* +0x24 */
    u32 ui_timer[10];   /* +0x28: 40 B native Pixo Timer */
    signed char wheel_accum;      /* +0x50: de-accelerated signed detent accumulator */
    u8          focus_armed;      /* +0x51: 1 once focus_view 0x615A/0x615B observed */
    u8          heal_swallow_key; /* +0x52: self-heal kDwn keycode swallowed on matching kUp */
    u8          wheel_pad;        /* +0x53 */
} ScreenLockState;                /* 84 bytes */

_Static_assert(sizeof(ScreenLockState) == 84u, "ScreenLockState must be 84 bytes");

/* WheelEvent::get_delta (0x08A5BC -> 0x0601E4/0x0601A0) returns the post-divider Pixo
 * scroll-step counter delta (one stock ListView row per step, ~20 steps/rev), not raw
 * 96-tick angular deltas. Stock Pixo fires no clicker before the view handles 'Weel'
 * (the clicker 0x06019C is only called by ListView after an effective move), so each
 * event is clamped to +/-1 and SL_WHEEL_DIV clamped events make one digit detent. */
#define SL_WHEEL_DIV 3

typedef struct {
    int  drive;
    char path[260];
} SlPath;

_Static_assert(sizeof(SlPath) == 264u, "SlPath must be stock 0x108 PxPath");

volatile u32 g_screen_locked;
ScreenLockState g_sl;

static void sl_sync_modal_mask(void) {
    if (g_screen_locked != 0u || g_sl.view_visible != 0u || g_sl.pending_push != 0u)
        modal_mask_set(BIT_SCREEN_LOCK);
    else
        modal_mask_clear(BIT_SCREEN_LOCK);
}

static void sl_zero_words(volatile u32 *dst, u32 nwords) {
    for (u32 i = 0u; i < nwords; ++i)
        dst[i] = 0u;
}

static void sl_zero_digits(void) {
    for (u32 i = 0u; i < 4u; ++i)
        g_sl.digits[i] = 0u;
    g_sl.wheel_accum = 0;
}

static void *sl_renderer(void) {
    return CALL(FW_A_000623FC, void *(*)(u32))(0x2500u);
}

static u8 *sl_get_ui(void) {
    return *(u8 *volatile *)FW_A_1041E7B4;
}

static u8 *sl_get_query(void) {
    u8 *ui = sl_get_ui();
    return ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
}

static u8 *sl_get_prefs(void) {
    u8 *query = sl_get_query();
    return query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
}

static int sl_can_push_view(void) {
    u8 *ui = sl_get_ui();
    return (ui && WORD(ui, 0x19B4u) != 0u && *(volatile u32 *)FW_A_10419D30 != 0u) ? 1 : 0;
}

static void sl_invalidate(void *owner) {
    if (owner)
        CALL(FW_A_000397C8, void (*)(void *, u32, u32))(owner, SL_BMAP_4CC, SL_BMP_LOCK_ID);
}

static void sl_stop_timer(void) {
    if (g_sl.timer_ready)
        CALL(FW_A_000CC7F4, void (*)(void *))(g_sl.ui_timer);
    g_sl.timer_active = 0u;
}

static void sl_arm_timer_ms(u32 ms) {
    void *owner = sl_renderer();
    if (!owner) return;
    if (ms == 0u) ms = 10u;
    if (!g_sl.timer_ready || g_sl.ui_timer[8] != (u32)owner) {
        if (g_sl.timer_ready)
            CALL(FW_A_000CC7F4, void (*)(void *))(g_sl.ui_timer);
        CALL(FW_A_00087184, void (*)(void *, void *, u32))(owner, g_sl.ui_timer, 0u);
        g_sl.timer_ready = 1u;
    }
    CALL(FW_A_000C6DB4, void (*)(void *, u32))(g_sl.ui_timer, ms);
    CALL(FW_A_000CBA30, void (*)(void *))(g_sl.ui_timer);
    g_sl.timer_active = 1u;
}

static int sl_read_pin(const u8 *prefs, u8 out[4]) {
    if (!prefs) return 0;
    if ((prefs[SL_PREFS_FLAG_OFF] & 0x80u) == 0u) return 0;
    u8 b01 = prefs[SL_PREFS_D01_OFF];
    u8 b23 = prefs[SL_PREFS_D23_OFF];
    u8 d0 = (u8)(b01 >> 4);
    u8 d1 = (u8)(b01 & 0x0Fu);
    u8 d2 = (u8)(b23 >> 4);
    u8 d3 = (u8)(b23 & 0x0Fu);
    if (d0 > 9u || d1 > 9u || d2 > 9u || d3 > 9u) return 0;
    if (out) {
        out[0] = d0;
        out[1] = d1;
        out[2] = d2;
        out[3] = d3;
    }
    return 1;
}

static void sl_save_pin_and_flush(const u8 pin[4]) {
    u8 *prefs = sl_get_prefs();
    if (!prefs) return;
    prefs[SL_PREFS_D01_OFF] = (u8)(((pin[0] & 0x0Fu) << 4) | (pin[1] & 0x0Fu));
    prefs[SL_PREFS_D23_OFF] = (u8)(((pin[2] & 0x0Fu) << 4) | (pin[3] & 0x0Fu));
    prefs[SL_PREFS_FLAG_OFF] = (u8)(prefs[SL_PREFS_FLAG_OFF] | 0x80u);
    CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
    if (WORD(prefs, 4u) != 0u) {
        CALL(FW_A_0004BC5C, int (*)(u32, u32))(3u, 0u);
        CALL(FW_A_000DD88C, void (*)(u8 *))(prefs);
        CALL(FW_A_0004BB8C, int (*)(u32, u32))(3u, 0u);
    }
}

static int sl_make_locked_path(SlPath *p) {
    const char *name = "iPod_Control\\Device\\_locked";
    u32 i = 0u;
    sl_zero_words((volatile u32 *)p, sizeof(*p) / 4u);
    p->drive = CALL(FW_A_0009D37C, int (*)(void))();
    do {
        p->path[i] = name[i];
    } while (name[i++]);
    return p->drive != -1;
}

static int sl_locked_file_exists(void) {
    SlPath path;
    if (!sl_make_locked_path(&path))
        return 0;
    int handle = CALL(FW_A_0009DA78, int (*)(int, const char *, int))(path.drive, path.path, 1);
    if (handle < 0)
        return 0;
    (void)CALL(FW_A_0008E9C8, int (*)(int))(handle);
    return 1;
}

static int sl_write_locked_file(void) {
    SlPath path;
    int handle = -1;
    u32 count = 0u;
    u8 marker = 1u;
    int ok = 0;

    CALL(FW_A_0004BC5C, int (*)(u32, u32))(3u, 0u);
    if (sl_make_locked_path(&path)) {
        int rc = CALL(FW_A_0008EA68, int (*)(void *, u32, int, int *))(
            &path, 0x64617461u, 2, &handle);
        if (rc != 0 || handle < 0) {
            handle = -1;
            if (CALL(FW_A_000488B0, int (*)(void))() == 0 &&
                CALL(FW_A_00048A00, int (*)(void))() == 0 &&
                sl_make_locked_path(&path)) {
                rc = CALL(FW_A_0008EA68, int (*)(void *, u32, int, int *))(
                    &path, 0x64617461u, 2, &handle);
            }
        }
        if (rc == 0 && handle >= 0) {
            if (CALL(FW_A_0008ECDC, int (*)(int, const void *, u32, int, u32 *))(
                    handle, &marker, 1u, 1, &count) == 0 && count == 1u) {
                ok = 1;
            }
            if (CALL(FW_A_0008E9C8, int (*)(int))(handle) != 0)
                ok = 0;
        }
    }
    CALL(FW_A_0004BB8C, int (*)(u32, u32))(3u, 0u);
    return ok;
}

static int sl_unlink_locked_file(void) {
    SlPath path;
    if (!sl_make_locked_path(&path))
        return 0;
    CALL(FW_A_0004BC5C, int (*)(u32, u32))(3u, 0u);
    int rc = CALL(FW_A_0008EB4C, int (*)(const void *))(&path);
    CALL(FW_A_0004BB8C, int (*)(u32, u32))(3u, 0u);
    return rc == 0;
}

void screen_lock_sync_prefs(u8 *prefs) {
    if (!prefs) return;
    if ((prefs[SL_PREFS_FLAG_OFF] & 0x80u) != 0u && !sl_read_pin(prefs, (u8 *)0)) {
        prefs[SL_PREFS_FLAG_OFF] = (u8)(prefs[SL_PREFS_FLAG_OFF] & (u8)~0x80u);
        prefs[SL_PREFS_D01_OFF] = 0u;
        prefs[SL_PREFS_D23_OFF] = 0u;
    }
}

void screen_lock_reset_prefs(void) {
    sl_stop_timer();
    g_screen_locked = 0u;
    g_sl.view_visible = 0u;
    g_sl.pending_push = 0u;
    g_sl.timer_ready = 0u;
    g_sl.flash_kind = SL_FLASH_NONE;
    g_sl.arm_after_save = 0u;
    g_sl.slot = 0u;
    g_sl.mode = SL_MODE_UNLOCK;
    g_sl.focus_armed = 0u;
    g_sl.heal_swallow_key = 0u;
    sl_zero_digits();
    sl_sync_modal_mask();
}

int screen_lock_is_view_open(void) {
    return (g_sl.view_visible != 0u || g_sl.pending_push != 0u) ? 1 : 0;
}

int screen_lock_is_push_pending(void) {
    return g_sl.pending_push != 0u ? 1 : 0;
}

static int sl_next_dispatch(u32 command, void *event) {
#ifdef SL_WITH_STOPWATCH
    return stopwatch_dispatch(command, event);
#elif defined(SL_WITH_POMODORO)
    return pomo_dispatch(command, event);
#else
    return CALL(FW_A_00097B98, int (*)(u32, void *))(command, event);
#endif
}

static int sl_pop_view(void) {
    return CALL(FW_A_0008C664, int (*)(u32, void *))(SL_CMD_POP, (void *)0);
}

static __attribute__((noinline)) void sl_sync_focus_state(void *owner, int strict_focus);

int screen_lock_try_push_pending(void) {
    if (g_screen_locked == 0u || g_sl.pending_push == 0u || g_sl.view_visible != 0u)
        return 0;
    if (!sl_can_push_view())
        return 0;
    void *owner = sl_renderer();
    sl_sync_focus_state(owner, 1);
    if (g_sl.focus_armed != 0u) {
        g_sl.view_visible = 1u;
        g_sl.pending_push = 0u;
        sl_sync_modal_mask();
        sl_invalidate(owner);
        return 1;
    }
    g_sl.pending_push = 0u;
    sl_sync_modal_mask();
    (void)CALL(FW_A_0008C664, int (*)(u32, void *))(SL_CMD_LOCK_OPEN, (void *)0);
    return 1;
}

void screen_lock_maybe_arm_boot_timer(void) {
    if (g_screen_locked != 0u && g_sl.pending_push != 0u &&
        g_sl.view_visible == 0u && g_sl.timer_active == 0u) {
        sl_arm_timer_ms(10u);
    }
}

void screen_lock_on_db_loaded(u8 *query, int load_rc) {
    (void)load_rc;
    u8 *prefs = query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
    if (!prefs || BYTE(prefs, 3u) == 0u)
        return;

    if (!sl_locked_file_exists()) {
        g_screen_locked = 0u;
        g_sl.pending_push = 0u;
        sl_sync_modal_mask();
        return;
    }

    if (!sl_read_pin(prefs, (u8 *)0)) {
        (void)sl_unlink_locked_file();
        g_screen_locked = 0u;
        g_sl.pending_push = 0u;
        sl_sync_modal_mask();
        return;
    }

    g_screen_locked = 1u;
    g_sl.mode = SL_MODE_UNLOCK;
    g_sl.slot = 0u;
    g_sl.flash_kind = SL_FLASH_NONE;
    g_sl.arm_after_save = 0u;
    sl_zero_digits();
    g_sl.pending_push = 1u;
    sl_sync_modal_mask();
    (void)screen_lock_try_push_pending();
}

static __attribute__((noinline)) void sl_sync_focus_state(void *owner, int strict_focus) {
    if (!owner && strict_focus != 0 && *(volatile u32 *)FW_A_10419D30 != 0u)
        owner = sl_renderer();
    u8 *cur = owner ? (u8 *)PTR(owner, 0x24u) : (u8 *)0;
    if (cur) {
        u32 vid = (u32)HALF(cur, 0x1Cu);
        if (vid == SL_VIEW_LOCK_ID || vid == SL_BMP_LOCK_ID) {
            g_sl.focus_armed = 1u;
        } else if (vid != 0u && (strict_focus != 0 || g_sl.focus_armed != 0u)) {
            g_sl.view_visible = 0u;
            g_sl.focus_armed = 0u;
        }
    }
    u8 *app = *(u8 *volatile *)FW_A_10419D18;
    if (app && BYTE(app, 0x108u) == 0u) {
        u8 *top = (u8 *)WORD(app, 0x104u);
        if (top) {
            u32 top_cmd = WORD(top, 0x08u);
            if ((top_cmd & 3u) == 2u && top_cmd != SL_CMD_LOCK_SCREEN) {
                g_sl.view_visible = 0u;
                g_sl.focus_armed = 0u;
            }
        }
    }
}

void screen_lock_on_screensaver_wake(void) {
    if (g_screen_locked == 0u) {
        sl_sync_modal_mask();
        return;
    }
    void *owner = sl_renderer();
    sl_sync_focus_state(owner, 1);
    g_sl.mode = SL_MODE_UNLOCK;
    g_sl.wheel_accum = 0;
    g_sl.heal_swallow_key = 0u;
    if (g_sl.view_visible == 0u) {
        g_sl.pending_push = 1u;
        sl_sync_modal_mask();
        if (!screen_lock_try_push_pending())
            sl_arm_timer_ms(10u);
    } else {
        g_sl.pending_push = 0u;
        sl_sync_modal_mask();
        sl_invalidate(owner);
    }
}

void screen_lock_on_wake(void) {
    if (g_screen_locked == 0u) {
        sl_sync_modal_mask();
        return;
    }
    sl_stop_timer();
    g_sl.mode = SL_MODE_UNLOCK;
    g_sl.slot = 0u;
    g_sl.flash_kind = SL_FLASH_NONE;
    g_sl.arm_after_save = 0u;
    g_sl.heal_swallow_key = 0u;
    sl_zero_digits();
    if (g_sl.view_visible == 0u) {
        g_sl.pending_push = 1u;
        sl_sync_modal_mask();
        (void)screen_lock_try_push_pending();
    } else {
        sl_sync_modal_mask();
        sl_invalidate(sl_renderer());
    }
}

void screen_lock_on_disk_mode(void) {
    u32 was_locked = g_screen_locked;
    sl_stop_timer();
    g_screen_locked = 0u;
    g_sl.view_visible = 0u;
    g_sl.pending_push = 0u;
    g_sl.flash_kind = SL_FLASH_NONE;
    g_sl.arm_after_save = 0u;
    g_sl.slot = 0u;
    g_sl.focus_armed = 0u;
    g_sl.heal_swallow_key = 0u;
    sl_zero_digits();
    sl_sync_modal_mask();
    if (was_locked != 0u)
        (void)sl_unlink_locked_file();
}

static void sl_roll_digit(i32 delta) {
    if (delta == 0 || g_sl.slot >= 4u) return;
    if (g_sl.flash_kind == SL_FLASH_TRY_AGAIN) {
        sl_stop_timer();
        g_sl.flash_kind = SL_FLASH_NONE;
    } else if (g_sl.flash_kind == SL_FLASH_SAVED) {
        return;
    }
    i32 d = (i32)g_sl.digits[g_sl.slot] + delta;
    while (d >= 10) d -= 10;
    while (d < 0) d += 10;
    g_sl.digits[g_sl.slot] = (u8)d;
}

/* Returns 1 only when the displayed digit actually changed (1 detent = 1 click). */
static int sl_wheel_input(i32 delta) {
    if (delta == 0 || g_sl.slot >= 4u) return 0;
    if (g_sl.flash_kind == SL_FLASH_SAVED) {
        g_sl.wheel_accum = 0;
        return 0;
    }
    i32 step = (delta > 0) ? 1 : -1; /* strip velocity acceleration spikes */
    i32 acc = (i32)g_sl.wheel_accum;
    if ((acc > 0 && step < 0) || (acc < 0 && step > 0))
        acc = 0; /* zero dead-zone direction reversal */
    acc += step;
    if (acc < SL_WHEEL_DIV && acc > -SL_WHEEL_DIV) {
        g_sl.wheel_accum = (signed char)acc;
        return 0;
    }
    g_sl.wheel_accum = 0;
    u8 before = g_sl.digits[g_sl.slot];
    sl_roll_digit(step);
    if (g_sl.digits[g_sl.slot] == before)
        return 0;
    CALL(FW_UI_CLICKER_TICK, void (*)(u32))(1u);
    return 1;
}

static int sl_extract_wheel_delta(void *event, short *out_delta) {
    if (!event || !out_delta)
        return 0;
    if (WORD(event, 4u) == SL_WHEEL_4CC && BYTE(event, 0u) != 2u) {
        *out_delta = (short)CALL(FW_A_0008A5BC, i32 (*)(void *))(event);
        return 1;
    }
    return CALL(FW_A_0008DBF8, int (*)(void *, short *))(event, out_delta);
}

static void sl_neutralize_wheel(void *ev, u32 ev_tag) {
    if (ev && ev_tag == SL_WHEEL_4CC && BYTE(ev, 0u) != 2u) {
        BYTE(ev, 8u) = 1u;
        *(volatile short *)((u8 *)ev + 10u) = 0;
    }
}

int screen_lock_on_event(void *bf, void *app, void *ev) {
    (void)bf;
    (void)app;
    u32 ev_tag = ev ? WORD(ev, 4u) : 0u;
    u32 key = 0u;
    int is_key_ev = 0;

    if (ev && (ev_tag == SL_KDWN_4CC || ev_tag == SL_KUP_4CC ||
               ev_tag == SL_KAUT_4CC || ev_tag == SL_KHLD_4CC ||
               ev_tag == SL_KPH_4CC)) {
        key = CALL(FW_A_000DC410, u32 (*)(void *))(ev) & 0xFFu;
        is_key_ev = 1;
        /* HARD FAIL-SAFE #1: 'F' (0x46) Hold events ALWAYS pass untouched to stock 0x0A9658. */
        if (key == 0x46u)
            return 0;
    }

    if (g_screen_locked == 0u)
        return 0;

    int is_wheel = 0;
    if (ev && !is_key_ev) {
        if (ev_tag == SL_WHEEL_4CC || BYTE(ev, 0u) == 2u)
            is_wheel = 1;
    }

    sl_sync_focus_state((void *)0, 0);

    if (g_sl.heal_swallow_key != 0u) {
        if (is_key_ev && key == (u32)g_sl.heal_swallow_key && ev_tag != SL_KDWN_4CC) {
            if (ev_tag == SL_KUP_4CC)
                g_sl.heal_swallow_key = 0u;
            return 1;
        }
        if ((is_key_ev && ev_tag == SL_KDWN_4CC) || is_wheel)
            g_sl.heal_swallow_key = 0u;
    }

    int was_displaced = (g_sl.view_visible == 0u) ? 1 : 0;
    if (was_displaced) {
        g_sl.pending_push = 1u;
        sl_sync_modal_mask();
        if (!screen_lock_try_push_pending())
            sl_arm_timer_ms(10u);
        if (is_wheel) {
            sl_neutralize_wheel(ev, ev_tag);
            return 1;
        }
        if (is_key_ev) {
            if (ev_tag == SL_KDWN_4CC)
                g_sl.heal_swallow_key = (u8)key;
            return 1;
        }
        return 0;
    }

    if (is_wheel)
        return 0;

    if (is_key_ev) {
        /* Play/Pause (0x10): pass full key state machine (kDwn/kHld/kUp) so Hold Play/Pause
         * triggers native sleep (1979 -> 1978 -> 1980) while short tap hits SL_CMD_NOOP. */
        if (key == 0x10u)
            return 0;
        if (ev_tag != SL_KDWN_4CC && ev_tag != SL_KUP_4CC)
            return 1;
        if (key == 0x6Fu || key == 0x58u || key == 0x59u)
            return 0;
        if (key == 0x6Eu)
            return (g_sl.slot > 0u) ? 0 : 1;
        return 1;
    }

    return 0;
}

static void sl_commit_slot(void *owner) {
    g_sl.wheel_accum = 0;
    if (g_sl.flash_kind == SL_FLASH_SAVED) {
        sl_stop_timer();
        g_sl.flash_kind = SL_FLASH_NONE;
        (void)sl_pop_view();
        return;
    }
    if (g_sl.flash_kind == SL_FLASH_TRY_AGAIN) {
        sl_stop_timer();
        g_sl.flash_kind = SL_FLASH_NONE;
    }

    if (g_sl.slot < 3u) {
        g_sl.slot += 1u;
        sl_invalidate(owner);
        return;
    }

    if (g_sl.mode == SL_MODE_SETUP_NEW) {
        for (u32 i = 0u; i < 4u; ++i)
            g_sl.draft[i] = g_sl.digits[i];
        g_sl.mode = SL_MODE_SETUP_CONFIRM;
        g_sl.slot = 0u;
        sl_zero_digits();
        sl_invalidate(owner);
        return;
    }

    if (g_sl.mode == SL_MODE_SETUP_CONFIRM) {
        int match = 1;
        for (u32 i = 0u; i < 4u; ++i) {
            if (g_sl.digits[i] != g_sl.draft[i]) {
                match = 0;
                break;
            }
        }
        if (!match) {
            g_sl.mode = SL_MODE_SETUP_NEW;
            g_sl.slot = 0u;
            sl_zero_digits();
            g_sl.flash_kind = SL_FLASH_TRY_AGAIN;
            sl_arm_timer_ms(1200u);
            sl_invalidate(owner);
            return;
        }
        sl_save_pin_and_flush(g_sl.draft);
        if (g_sl.arm_after_save != 0u) {
            g_sl.arm_after_save = 0u;
            (void)sl_write_locked_file();
            g_screen_locked = 1u;
            g_sl.mode = SL_MODE_UNLOCK;
            g_sl.slot = 0u;
            g_sl.flash_kind = SL_FLASH_NONE;
            sl_zero_digits();
            sl_sync_modal_mask();
            sl_invalidate(owner);
        } else {
            g_sl.slot = 0u;
            g_sl.flash_kind = SL_FLASH_SAVED;
            sl_arm_timer_ms(800u);
            sl_invalidate(owner);
        }
        return;
    }

    u8 stored[4];
    int has_pin = sl_read_pin(sl_get_prefs(), stored);
    int pin_ok = has_pin ? 1 : 0;
    if (has_pin) {
        for (u32 i = 0u; i < 4u; ++i) {
            if (g_sl.digits[i] != stored[i]) {
                pin_ok = 0;
                break;
            }
        }
    }

    if (g_sl.mode == SL_MODE_CHANGE_VERIFY) {
        if (pin_ok) {
            g_sl.mode = SL_MODE_SETUP_NEW;
            g_sl.slot = 0u;
            g_sl.flash_kind = SL_FLASH_NONE;
            sl_zero_digits();
            sl_invalidate(owner);
        } else {
            g_sl.slot = 0u;
            sl_zero_digits();
            g_sl.flash_kind = SL_FLASH_TRY_AGAIN;
            sl_arm_timer_ms(1200u);
            sl_invalidate(owner);
        }
        return;
    }

    /* SL_MODE_UNLOCK */
    if (pin_ok || !has_pin) {
        sl_stop_timer();
        g_screen_locked = 0u;
        g_sl.pending_push = 0u;
        g_sl.flash_kind = SL_FLASH_NONE;
        g_sl.slot = 0u;
        sl_zero_digits();
        sl_sync_modal_mask();
        (void)sl_unlink_locked_file();
        (void)sl_pop_view();
    } else {
        g_sl.slot = 0u;
        sl_zero_digits();
        g_sl.flash_kind = SL_FLASH_TRY_AGAIN;
        sl_arm_timer_ms(1200u);
        sl_invalidate(owner);
    }
}

static void sl_step_back(void *owner, int allow_pop) {
    g_sl.wheel_accum = 0;
    if (g_sl.flash_kind == SL_FLASH_SAVED) {
        sl_stop_timer();
        g_sl.flash_kind = SL_FLASH_NONE;
        if (g_screen_locked == 0u)
            (void)sl_pop_view();
        return;
    }
    if (g_sl.flash_kind == SL_FLASH_TRY_AGAIN) {
        sl_stop_timer();
        g_sl.flash_kind = SL_FLASH_NONE;
    }
    if (g_sl.slot > 0u) {
        g_sl.slot -= 1u;
        sl_invalidate(owner);
        return;
    }
    if (allow_pop && g_screen_locked == 0u) {
        (void)sl_pop_view();
        return;
    }
    sl_invalidate(owner);
}

int screen_lock_dispatch(u32 command, void *event) {
    if (command == SL_CMD_TURN_ON) {
        u8 *prefs = sl_get_prefs();
        if (sl_read_pin(prefs, (u8 *)0)) {
            (void)sl_write_locked_file();
            g_screen_locked = 1u;
            g_sl.mode = SL_MODE_UNLOCK;
            g_sl.arm_after_save = 0u;
        } else {
#ifdef SL_WITH_SCREENSAVER
            screensaver_dismiss_for_lock();
#endif
            g_sl.mode = SL_MODE_SETUP_NEW;
            g_sl.arm_after_save = 1u;
        }
        g_sl.slot = 0u;
        g_sl.flash_kind = SL_FLASH_NONE;
        g_sl.focus_armed = 0u;
        g_sl.heal_swallow_key = 0u;
        sl_zero_digits();
        g_sl.pending_push = 0u;
        sl_sync_modal_mask();
        return sl_next_dispatch(SL_CMD_LOCK_OPEN, event);
    }
    if (command == SL_CMD_SET_COMBO) {
#ifdef SL_WITH_SCREENSAVER
        screensaver_dismiss_for_lock();
#endif
        u8 *prefs = sl_get_prefs();
        g_sl.mode = sl_read_pin(prefs, (u8 *)0) ? SL_MODE_CHANGE_VERIFY : SL_MODE_SETUP_NEW;
        g_sl.arm_after_save = 0u;
        g_sl.slot = 0u;
        g_sl.flash_kind = SL_FLASH_NONE;
        g_sl.focus_armed = 0u;
        g_sl.heal_swallow_key = 0u;
        sl_zero_digits();
        g_sl.pending_push = 0u;
        sl_sync_modal_mask();
        return sl_next_dispatch(SL_CMD_LOCK_OPEN, event);
    }
    if (command == SL_CMD_LOCK_LEAVE) {
        sl_stop_timer();
        g_sl.view_visible = 0u;
        g_sl.focus_armed = 0u;
        g_sl.flash_kind = SL_FLASH_NONE;
        g_sl.arm_after_save = 0u;
        if (g_screen_locked != 0u) {
            g_sl.pending_push = 1u;
            sl_arm_timer_ms(10u);
        }
        sl_sync_modal_mask();
        return sl_next_dispatch(command, event);
    }
    if (command == SL_CMD_LOCK_SCREEN &&
        g_screen_locked == 0u && g_sl.mode == SL_MODE_UNLOCK && g_sl.flash_kind == SL_FLASH_NONE) {
        g_sl.view_visible = 0u;
        g_sl.focus_armed = 0u;
        sl_sync_modal_mask();
        return sl_pop_view();
    }
    if (command == SL_CMD_SELECT) {
        sl_commit_slot(sl_renderer());
        return 1;
    }
    if (command == SL_CMD_PREV) {
        sl_step_back(sl_renderer(), 0);
        return 1;
    }
    if (command == SL_CMD_MENU) {
        sl_step_back(sl_renderer(), 1);
        return 1;
    }
    if (command == SL_CMD_WHEEL) {
        short delta = 0;
        if (sl_extract_wheel_delta(event, &delta) && sl_wheel_input((i32)delta))
            sl_invalidate(sl_renderer());
        return 1;
    }
    if (command == SL_CMD_NOOP)
        return 1;

    int result = sl_next_dispatch(command, event);
    if (command == SL_CMD_LOCK_SCREEN && result) {
        void *owner = sl_renderer();
        g_sl.view_visible = 1u;
        g_sl.wheel_accum = 0;
        g_sl.pending_push = 0u;
        sl_sync_focus_state(owner, 0);
        sl_sync_modal_mask();
        sl_invalidate(owner);
    }
    return result;
}

int screen_lock_ui_event(void *owner, void *event) {
    if (g_screen_locked != 0u)
        sl_sync_focus_state(owner, 0);

    if (event && WORD(event, 4u) == SL_TIME_4CC && PTR(event, 8u) == g_sl.ui_timer) {
        g_sl.timer_active = 0u;
        if (g_screen_locked != 0u && g_sl.view_visible == 0u) {
            g_sl.pending_push = 1u;
            sl_sync_modal_mask();
            if (!screen_lock_try_push_pending())
                sl_arm_timer_ms(20u);
            return 1;
        }
        if (g_sl.flash_kind == SL_FLASH_TRY_AGAIN) {
            g_sl.flash_kind = SL_FLASH_NONE;
            if (g_sl.view_visible != 0u)
                sl_invalidate(owner);
        } else if (g_sl.flash_kind == SL_FLASH_SAVED) {
            g_sl.flash_kind = SL_FLASH_NONE;
            if (g_sl.view_visible != 0u && g_screen_locked == 0u)
                (void)sl_pop_view();
        }
        return 1;
    }

    if (g_screen_locked != 0u && g_sl.view_visible == 0u) {
        g_sl.pending_push = 1u;
        sl_sync_modal_mask();
        if (!screen_lock_try_push_pending())
            sl_arm_timer_ms(20u);
    }

    if (g_sl.view_visible != 0u && event && WORD(event, 4u) == SL_WHEEL_4CC) {
        short delta = 0;
        if (sl_extract_wheel_delta(event, &delta) && sl_wheel_input((i32)delta))
            sl_invalidate(owner);
        return 1;
    }

    if (event && WORD(event, 4u) == 0x33000011u && g_screen_locked != 0u) {
        screen_lock_on_wake();
    }

#ifdef SL_NEXT_UI_STOPWATCH
    return stopwatch_ui_event(owner, event);
#elif defined(SL_NEXT_UI_POMODORO)
    return pomo_ui_event(owner, event);
#elif defined(SL_NEXT_UI_UP_NEXT)
    if (up_next_ui_event(owner, event))
        return 1;
    return CALL(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#else
    return CALL(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#endif
}

/* ---- 2bpp 138x91 Tumbler Canvas Renderer (View 0x615A / BitmapView 0x615B) ---- */

static const char *sl_str(u32 id, const char *fallback) {
#ifdef ENABLE_I18N
    const char *s = CALL(FW_A_0006F6A0, const char *(*)(u32, u32))(SL_STR_4CC, id);
    return (s && s[0]) ? s : fallback;
#else
    (void)id;
    return fallback;
#endif
}

static void sl_fill_box(void *ctx, i32 top, i32 left, i32 bottom, i32 right) {
    if (top >= bottom || left >= right) return;
    i32 rect[4] = {top, left, bottom, right};
    CALL(FW_A_0009F054, void (*)(void *, const i32 *))(ctx, rect);
}

static void sl_blit_padlock(void *ctx, i32 top, i32 left) {
    const u8 *res = CALL(FW_A_0006F6A0, const u8 *(*)(u32, u32))(SL_BMAP_4CC, 0x25A7u);
    if (!res) return;
    u32 src_ctx[17];
    u32 src_surf[44];
    CALL(FW_A_000EEEF0, void *(*)(void *, void *, const void *))(src_ctx, src_surf, res);
    i32 src_rect[4] = {0, 0, 10, 8};
    i32 dst_rect[4] = {top, left, top + 10, left + 8};
    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 1);
    CALL(FW_A_00047458, void (*)(void *, void *, const i32 *, const i32 *))(
        ctx, src_ctx, src_rect, dst_rect);
    /* MANDATORY: Restore opaque srcCopy (mode 0) immediately after BMap srcOr blit. */
    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);
    CALL(FW_A_000F98A4, void (*)(void *, u32))(src_ctx, 0u);
}

#define SL_DIGIT_BASELINE 57

void screen_lock_paint(void *view) {
    static const u32 style_espy10b[4] = {0x252Fu, 10u, 0u, 1u};
    static const u32 style_chic12[4]  = {0x2528u, 12u, 0u, 0u};
    u32 white = 0x00FFFFFFu;
    u32 black = 0x00000000u;
    u8 align = 0u;
    u32 ctx[17];

    CALL(FW_A_000EEF50, void *(*)(void *))(ctx);
    CALL(FW_A_00064644, void (*)(void *, void *))(view, ctx);
    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);

    /* Clear 138x91 content area (screen y = 19..109). */
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
    sl_fill_box(ctx, 0, 0, 91, 138);
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);

    /* Centered stock 8x10 padlock at top (x = 65, y = 5). */
    sl_blit_padlock(ctx, 5, 65);

    /* Prompt label (Espy 10 Bold, baseline = 30). */
    const char *prompt;
    if (g_sl.flash_kind == SL_FLASH_TRY_AGAIN) {
        prompt = sl_str(SL_STR_TRY_AGAIN, "Try Again");
    } else if (g_sl.flash_kind == SL_FLASH_SAVED) {
        prompt = sl_str(SL_STR_SAVED, "Saved");
    } else if (g_sl.mode == SL_MODE_SETUP_NEW) {
        prompt = sl_str(SL_STR_NEW, "New Combination");
    } else if (g_sl.mode == SL_MODE_SETUP_CONFIRM) {
        prompt = sl_str(SL_STR_CONFIRM, "Confirm");
    } else {
        prompt = sl_str(SL_STR_ENTER, "Enter Combination");
    }

    CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_espy10b, ctx, &align);
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
    i32 pw = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, prompt);
    i32 px = (138 - pw) / 2;
    if (px < 4) px = 4;
    CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, px, 30);
    CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, prompt, 134 - px, (u32)align);

    /* 4 Tumbler boxes (22x24 px at x = 16, 44, 72, 100; local y = 40..64). */
    CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_chic12, ctx, &align);
    for (u32 i = 0u; i < 4u; ++i) {
        i32 bx = 16 + (i32)(i * 28u);
        i32 by = 40;
        int is_active = (g_sl.flash_kind == SL_FLASH_NONE && i == g_sl.slot) ? 1 : 0;

        /* Same outer 22x24 rect for every box: solid black (3) border, pure-white (0)
         * interior (no 2bpp grey fills); active border is 2 px (inset inward). */
        i32 bw = is_active ? 2 : 1;
        CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
        sl_fill_box(ctx, by, bx, by + 24, bx + 22);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
        sl_fill_box(ctx, by + bw, bx + bw, by + 24 - bw, bx + 22 - bw);

        if (is_active) {
            /* Symmetric black carets (cols bx+8..bx+13), 2 px clear of the border. */
            CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
            i32 cx = bx + 11;
            sl_fill_box(ctx, by - 5, cx - 1, by - 4, cx + 1);
            sl_fill_box(ctx, by - 4, cx - 2, by - 3, cx + 2);
            sl_fill_box(ctx, by - 3, cx - 3, by - 2, cx + 3);
            sl_fill_box(ctx, by + 26, cx - 3, by + 27, cx + 3);
            sl_fill_box(ctx, by + 27, cx - 2, by + 28, cx + 2);
            sl_fill_box(ctx, by + 28, cx - 1, by + 29, cx + 1);
        }

        char dbuf[2];
        u32 digit = g_sl.digits[i];
        if (digit > 9u) digit = 0u;
        dbuf[0] = (char)('0' + digit);
        dbuf[1] = '\0';
        /* Black ink, srcOr transfer so the glyph cell never paints a background
         * rectangle; baseline SL_DIGIT_BASELINE optically centers the cap-height
         * digits (no descenders) inside the box. */
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
        i32 dw = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, dbuf);
        i32 dx = bx + ((22 - dw) / 2);
        CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 1);
        CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, dx, SL_DIGIT_BASELINE);
        CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, dbuf, 20, (u32)align);
        CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);
    }

    CALL(FW_A_000F98A4, void (*)(void *, u32))(ctx, 0u);
}
