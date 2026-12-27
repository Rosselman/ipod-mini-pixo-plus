/* Phase 34B Now Playing Embedded Lyrics (View 0x616A / BitmapView 0x616C, Prop 0x6169)
 * for iPod Mini 2G (PP5022) & Mini 1G (PP5020), Pixo OS 1.4.1.
 *
 * Features:
 *   - Settings -> Lyrics (Prop/Str 0x6169, prefs[0xB22] bit 6: 0=On, 1=Off)
 *   - Zero-spin-up Queue 5 prefetch riding gapless 6000 ms PM window + audible Track* keying
 *   - Safe 3-arg ADS 1.2 VFS::seek64 wrapper, bounded <= 8192 B I/O, 0 mdat/covr/APIC reads
 *   - Iterative MP4 (©lyr, QT/ISO meta, size==0/1, UTF-8/UTF-16), ID3v2.2/2.3/2.4 (USLT/SYLT/ULT/SLT)
 *   - Multi-tag LRC parser with [offset:+/-ms], <mm:ss.xx> strip, & NFD->NFC 1..3B UTF-8 normalizer
 *   - Dual-mode 138x91 GrafPort renderer (Espy 10B synced teleprompter + 6-row reader & 2px scrollbar)
 *
 * Zero .data, zero __aeabi_*div*, zero BLX, zero static IRAM growth.
 */
#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"

#ifndef LYR_OPEN_ATOM
#error "LYR_OPEN_ATOM must be defined by the build script to match TCmd 0x2380"
#endif

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int i32;
typedef signed short s16;

#define CALL(addr, type) ((type)(addr))
#define BYTE(p, n)       (*(volatile u8 *)((u8 *)(p) + (n)))
#define WORD(p, n)       (*(volatile u32 *)((u8 *)(p) + (n)))
#define PTR(p, n)        (*(void *volatile *)((u8 *)(p) + (n)))

#define LYR_PROP_ID           0x6169u
#define LYR_PROBE_PROP_ID     0x616Bu
#define LYR_WAKE_KEEP_PROP_ID 0x616Du
#define LYR_VIEW_ID           0x616Au
#define LYR_BMP_ID            0x616Cu

#define LYR_PAD_RESUME_SLEEP  0x01u
#define LYR_PAD_SAVED_PREVIEW 0x02u
#define STOCK_STR_ON      0x27A1u
#define STOCK_STR_OFF     0x27A2u
#define STOCK_CMD_TOGGLE  0x283Fu
#define TAG_PRID          0x70724944u
#define TAG_STR           0x53747220u
#define TAG_BMAP          0x424D6170u
#define TAG_TIME          0x74696D65u
#define TAG_WHEEL         0x5765656Cu /* 'Weel' */
#define TAG_WILDCARD      0x2A2A2A2Au
#define TAG_FILE          0x46494C45u
#define TAG_DATA_FORK     0x64617461u /* 'data' */
#define TAG_TDAT          0x74646174u /* 'tdat' */
#define TAG_TRCH          0x74726368u /* 'trch' */
#define LYR_FD_TRCH       (-2)

#define PREFS_LYR_OFF    0x0B22u
#define PREFS_LYR_MASK   0x40u

#define LYR_NONE         0u
#define LYR_UNSYNCED     1u
#define LYR_SYNCED       2u

#define LYR_MAX_IO_BYTES 8192u
#define LYR_MAX_CUES     224u
#define LYR_MAX_VLINES   512u
#define LYR_TEXT_CAP     5120u
#define LYR_PREVIEW_US   2500000u
#define LYR_WHEEL_DIV    3

#define LYR_CMD_OPEN           (((u32)(LYR_OPEN_ATOM) + 0u) * 4u + 2u)
#define LYR_CMD_SCREEN         (((u32)(LYR_OPEN_ATOM) + 1u) * 4u + 2u)
#define LYR_CMD_LEAVE          (((u32)(LYR_OPEN_ATOM) + 2u) * 4u + 2u)
#define LYR_CMD_TRY_ENTER      (((u32)(LYR_OPEN_ATOM) + 3u) * 4u + 2u)
#define LYR_CMD_PUSH_INSTANT   (((u32)(LYR_OPEN_ATOM) + 4u) * 4u + 2u)
#define LYR_CMD_SKIP_TO_NP     (((u32)(LYR_OPEN_ATOM) + 5u) * 4u + 2u)
#define LYR_CMD_WHEEL          (((u32)(LYR_OPEN_ATOM) + 6u) * 4u + 2u)
#define LYR_CMD_EXIT_NP        (((u32)(LYR_OPEN_ATOM) + 7u) * 4u + 2u)
#define LYR_CMD_EXIT_MENU      (((u32)(LYR_OPEN_ATOM) + 8u) * 4u + 2u)
#define LYR_CMD_HOLD_SELECT    (((u32)(LYR_OPEN_ATOM) + 9u) * 4u + 2u)
#define LYR_CMD_RATING_TIMEOUT (((u32)(LYR_OPEN_ATOM) + 10u) * 4u + 2u)
#define LYR_CMD_FROM_RATING    (((u32)(LYR_OPEN_ATOM) + 11u) * 4u + 2u)
#define LYR_CMD_FROM_SPEED     (((u32)(LYR_OPEN_ATOM) + 12u) * 4u + 2u)

#ifdef LYRICS_WITH_SCREEN_LOCK
extern volatile u32 g_screen_locked;
#endif
#ifdef LYRICS_WITH_GAPLESS
extern volatile u32 gapless_handoff_state[];
extern volatile u32 gapless_engine_timing[] __attribute__((weak));
#endif
extern int gapless_is_skip_coalescing(void) __attribute__((weak));

#ifdef LYRICS_NEXT_DISP_SCREEN_LOCK
extern int screen_lock_dispatch(u32 command, void *event);
#endif
#ifdef LYRICS_NEXT_DISP_STOPWATCH
extern int stopwatch_dispatch(u32 command, void *event);
#endif
#ifdef LYRICS_NEXT_DISP_POMODORO
extern int pomo_dispatch(u32 command, void *event);
#endif

#ifdef LYRICS_NEXT_UI_SCREEN_LOCK
extern int screen_lock_ui_event(void *owner, void *event);
#endif
#ifdef LYRICS_NEXT_UI_STOPWATCH
extern int stopwatch_ui_event(void *owner, void *event);
#endif
#ifdef LYRICS_NEXT_UI_POMODORO
extern int pomo_ui_event(void *owner, void *event);
#endif
#ifdef LYRICS_NEXT_UI_UP_NEXT
extern int up_next_ui_event(void *owner, void *event);
#endif

typedef struct {
    u32 ts_ms;
    u16 text_off;
    u16 pad;
} lyr_cue_t;

typedef struct {
    u16 off[LYR_MAX_VLINES];
    u8  len[LYR_MAX_VLINES];
} lyr_vlines_t;

typedef struct {
    u32 ui_timer[10];      /* +0x00: 40 B native Pixo Timer (200 ms foreground-only) */
    u32 track_ptr;         /* +0x28: cached audible Track* */
    u32 preview_start_us;  /* +0x2C: USEC_TIMER (0x08385C) manual wheel hold start */
    s16 active_cue;        /* +0x30 */
    s16 preview_cue;       /* +0x32 */
    u16 cue_count;         /* +0x34 */
    u16 vline_count;       /* +0x36 */
    u16 top_vline;         /* +0x38 */
    u16 text_len;          /* +0x3A */
    u8  mode;              /* +0x3C: 0=NONE, 1=UNSYNCED, 2=SYNCED */
    u8  visible;           /* +0x3D */
    u8  timer_ready;       /* +0x3E */
    u8  timer_active;      /* +0x3F */
    u8  preview_active;    /* +0x40 */
    u8  wrapped_ready;     /* +0x41 */
    u8  lazy_open_state;   /* +0x42: 0=unattempted, 1=open, 2=failed/closed */
    u8  pm_held;           /* +0x43 */
    const u8 *active_trch; /* +0x44: matching TrackCache* during LYR_FD_TRCH load */
    u32 fallback_sz;       /* +0x48: cached file size during LYR_FD_TRCH load */
    u8  io_err;            /* +0x4C: transient VFS open/seek/read failure during parse */
    u8  io_retries;        /* +0x4D: bounded retry counter (0..3) on 200 ms ticks */
    signed char wheel_accum; /* +0x4E: Click Wheel 3-event detent accumulator */
    u8  pad0;                /* +0x4F */
    union {
        lyr_cue_t    cues[LYR_MAX_CUES]; /* 1,792 B (Synced) */
        lyr_vlines_t vlines;             /* 1,536 B (Unsynced) */
    } u;                   /* +0x50: 1,792 B */
    char text_buf[LYR_TEXT_CAP]; /* +0x750: 5,120 B normalized 1..3B UTF-8 */
    i32 lazy_fd;                 /* +0x1B50: full 32-bit ((gen << 8) | slot) VFS fd (-1 closed) */
} LyricsState;

_Static_assert(sizeof(LyricsState) == 6996u, "LyricsState must be 6996 bytes");

typedef struct {
    int  drive;
    char path[260];
} LyrPxPath;

_Static_assert(sizeof(LyrPxPath) == 264u, "LyrPxPath must be stock 0x108 PxPath");

typedef struct {
    u32 pos;
    u32 end;
} lyr_mp4_span_t;

typedef struct {
    LyrPxPath px;                  /* 264 B */
    union {
        lyr_mp4_span_t mp4_st[6];  /* 48 B */
        u32            line_ts[14]; /* 56 B */
    } scratch;                     /* 56 B */
} LyrIoScratch;

_Static_assert(sizeof(LyrIoScratch) == 320u, "LyrIoScratch must be 320 bytes");

LyricsState g_lyr;
static LyrIoScratch g_lyr_io;

static u32 lyr_is_locked(void) {
#ifdef LYRICS_WITH_SCREEN_LOCK
    return g_screen_locked != 0u ? 1u : 0u;
#else
    return 0u;
#endif
}

static u32 lyr_handoff_busy(void) {
#ifdef LYRICS_WITH_GAPLESS
    /* Active handoff state ONLY:
     *   [8]  PHASE       (+32: nonzero during EOF hold / handoff FSM)
     *   [14] WAKE_COOKIE (+56: pre-wake in flight)
     *   [15] DISPATCHING (+60: synthetic handoff dispatch)
     * NEVER read [0] (GENERATION), which is >= 1 for the entire uptime. */
    return (gapless_handoff_state[8] |
            gapless_handoff_state[14] |
            gapless_handoff_state[15]) != 0u ? 1u : 0u;
#else
    return 0u;
#endif
}

/* Division-free O(32) unsigned integer division (zero __aeabi_uidiv). */
u32 lyrics_udiv(u32 num, u32 den) {
    u32 quot = 0u;
    u32 rem = 0u;
    if (den == 0u)
        return 0u;
    for (i32 i = 31; i >= 0; --i) {
        rem = (rem << 1) | ((num >> (u32)i) & 1u);
        if (rem >= den) {
            rem -= den;
            quot |= (1u << (u32)i);
        }
    }
    return quot;
}

static u32 lyr_be16(const u8 *p) {
    return ((u32)p[0] << 8) | (u32)p[1];
}

static u32 lyr_le16(const u8 *p) {
    return (u32)p[0] | ((u32)p[1] << 8);
}

static u32 lyr_be24(const u8 *p) {
    return ((u32)p[0] << 16) | ((u32)p[1] << 8) | (u32)p[2];
}

static u32 lyr_be32(const u8 *p) {
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | (u32)p[3];
}

static int lyr_syncsafe28(const u8 *p, u32 *out) {
    if (((p[0] | p[1] | p[2] | p[3]) & 0x80u) != 0u)
        return 0;
    *out = ((u32)p[0] << 21) | ((u32)p[1] << 14) | ((u32)p[2] << 7) | (u32)p[3];
    return 1;
}

static void lyr_zero_bytes(void *dst, u32 len) {
    u8 *d = (u8 *)dst;
    for (u32 i = 0u; i < len; ++i)
        d[i] = 0u;
}

static u8 *lyr_get_ui(void) {
    return *(u8 *volatile *)FW_A_1041E7B4;
}

static u8 *lyr_get_prefs(u8 *ui) {
    u8 *query = ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
    return query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
}

static u8 *lyr_get_audio(u8 *ui) {
    u8 *prefs = lyr_get_prefs(ui);
    return prefs ? (u8 *)WORD(prefs, 0x04u) : (u8 *)0;
}

static int lyr_is_enabled(u8 *ui) {
    u8 *prefs = lyr_get_prefs(ui);
    if (!prefs)
        return 1;
    return ((BYTE(prefs, PREFS_LYR_OFF) & PREFS_LYR_MASK) == 0u) ? 1 : 0;
}

static void *lyr_renderer(void) {
    return CALL(FW_A_000623FC, void *(*)(u32))(0x2500u);
}

static void lyr_invalidate(void *owner) {
    if (owner)
        CALL(FW_A_000397C8, void (*)(void *, u32, u32))(owner, TAG_BMAP, LYR_BMP_ID);
}

static void lyr_stop_timer(void) {
    if (g_lyr.timer_ready)
        CALL(FW_A_000CC7F4, void (*)(void *))(g_lyr.ui_timer);
    g_lyr.timer_active = 0u;
}

static void lyr_arm_timer_ms(void *owner, u32 ms) {
    if (!owner)
        return;
    if (ms == 0u)
        ms = 200u;
    if (!g_lyr.timer_ready || g_lyr.ui_timer[8] != (u32)owner) {
        if (g_lyr.timer_ready)
            CALL(FW_A_000CC7F4, void (*)(void *))(g_lyr.ui_timer);
        CALL(FW_A_00087184, void (*)(void *, void *, u32))(owner, g_lyr.ui_timer, 0u);
        g_lyr.timer_ready = 1u;
    }
    CALL(FW_A_000C6DB4, void (*)(void *, u32))(g_lyr.ui_timer, ms);
    CALL(FW_A_000CBA30, void (*)(void *))(g_lyr.ui_timer);
    g_lyr.timer_active = 1u;
}

/* ---- Settings -> Lyrics (Prop 0x6169, prefs[0xB22] bit 6: 0=On, 1=Off) ---- */

static void lyr_notify_settings_prop(u8 *settings, u32 prop) {
    u32 vt = WORD(settings, 0u);
    if (!vt)
        return;
    CALL(vt + WORD(vt, 0x48u), void (*)(u8 *, u32, u32))(settings, TAG_WILDCARD, prop);
}

u32 lyrics_settings_get(u8 *settings) {
    u8 *bridge = settings ? (u8 *)WORD(settings, 0x58u) : (u8 *)0;
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    u32 off_bit = prefs ? ((u32)BYTE(prefs, PREFS_LYR_OFF) & PREFS_LYR_MASK) : 0u;
    return off_bit ? STOCK_STR_OFF : STOCK_STR_ON;
}

int lyrics_settings_set(u8 *settings, u32 tag, const u16 *val_ptr) {
    u8 *bridge, *prefs;
    u32 old_byte, cur_off, val, next_off, new_byte;

    if (!settings || tag != TAG_PRID || !val_ptr)
        return 0;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0;

    old_byte = (u32)BYTE(prefs, PREFS_LYR_OFF);
    cur_off = (old_byte & PREFS_LYR_MASK) ? 1u : 0u;
    val = (u32)(*val_ptr);
    if (val == STOCK_CMD_TOGGLE)
        next_off = cur_off ^ 1u;
    else if (val == STOCK_STR_ON)
        next_off = 0u;
    else if (val == STOCK_STR_OFF)
        next_off = 1u;
    else
        return 0;

    new_byte = (old_byte & ~PREFS_LYR_MASK) | (next_off ? PREFS_LYR_MASK : 0u);
    if (new_byte != old_byte) {
        BYTE(prefs, PREFS_LYR_OFF) = (u8)new_byte;
        CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
        lyr_notify_settings_prop(settings, LYR_PROP_ID);
    }
    return 1;
}

/* ---- Safe 3-arg ADS 1.2 VFS Wrappers ---- */

int lyrics_seek64_safe(int fd, u32 off_lo, u32 off_hi) {
    if (fd < 0 || off_hi != 0u || off_lo > 0x7FFFFFFFu)
        return -1;
    return CALL(FW_A_0008EB0C, int (*)(int, u32, u32))(fd, off_lo, 0u);
}

static int lyr_is_sdram_ptr(const void *p) {
    u32 a = (u32)p;
    return (a >= 0x10000000u && a < 0x1C000000u && (a & 3u) == 0u) ? 1 : 0;
}

static int lyr_is_valid_track(const u8 *trk) {
    if (!lyr_is_sdram_ptr(trk))
        return 0;
    u32 db = WORD(trk, 0x00u);
    if (db != 0u) {
        if (!lyr_is_sdram_ptr((const void *)db))
            return 0;
        return (WORD((const u8 *)db, 0x04u) == TAG_TDAT) ? 1 : 0;
    }
    u32 kind = WORD(trk, 0x0Cu);
    return (kind == TAG_FILE || kind == 0x4D46494Cu) ? 1 : 0;
}

static u8 *lyr_get_matching_trch(u8 *audio, const u8 *trk) {
    if (!lyr_is_sdram_ptr(audio) || !lyr_is_valid_track(trk))
        return (u8 *)0;
    u8 *trch = (u8 *)WORD(audio, 0x29D0u);
    if (!lyr_is_sdram_ptr(trch) || WORD(trch, 0x04u) != TAG_TRCH)
        return (u8 *)0;
    u32 tid = WORD(trk, 0x14u);
    if (tid == 0u || WORD(trch, 0x18u) != tid)
        return (u8 *)0;
    if (WORD(trch, 0x20u) == 0u && BYTE(trch, 0x148u) == 0u)
        return (u8 *)0;
    return trch;
}

static int lyr_trch_read_at(const u8 *trch, u32 pos, void *dst, u32 len) {
    if (!lyr_is_sdram_ptr(trch) || !dst || len == 0u)
        return -1;
    const u8 *s = (const u8 *)WORD(trch, 0x20u);
    for (u32 spans = 0u; spans < 64u && lyr_is_sdram_ptr(s); ++spans) {
        u32 s_off = WORD(s, 0x0Cu);
        u32 s_fill = WORD(s, 0x10u);
        if (pos >= s_off) {
            u32 delta = pos - s_off;
            if (delta < s_fill && len <= s_fill - delta) {
                u32 rel = delta;
                u32 rem = len;
                u8 *out = (u8 *)dst;
                const u8 *c = (const u8 *)WORD(s, 0x04u);
                for (u32 chunks = 0u; chunks < 256u && lyr_is_sdram_ptr(c) && rem > 0u; ++chunks) {
                    u32 clen = WORD(c, 0x0Cu);
                    if (rel >= clen) {
                        rel -= clen;
                    } else {
                        u32 avail = clen - rel;
                        u32 take = (avail < rem) ? avail : rem;
                        const u8 *src = c + 0x10u + rel;
                        for (u32 k = 0u; k < take; ++k)
                            out[k] = src[k];
                        out += take;
                        rem -= take;
                        rel = 0u;
                    }
                    c = (const u8 *)WORD(c, 0x00u);
                }
                return (rem == 0u) ? 0 : -1;
            }
        }
        s = (const u8 *)WORD(s, 0x00u);
    }
    return -1;
}

static int lyr_vfs_open_ro(const LyrPxPath *px) {
    int fd = -1;
    if (!px || px->drive < 0 || px->path[0] == '\0')
        return -1;
    if (CALL(FW_A_0008EA68, int (*)(const void *, u32, int, int *))(px, TAG_DATA_FORK, 1, &fd) != 0 ||
        fd == -1 || fd == LYR_FD_TRCH) {
        g_lyr.io_err = 1u;
        return -1;
    }
    return fd;
}

static void lyr_vfs_close(int fd) {
    if (fd != -1 && fd != LYR_FD_TRCH)
        (void)CALL(FW_A_0008E9C8, int (*)(int))(fd);
}

static int lyr_ensure_lazy_fd(void) {
    if (g_lyr.lazy_open_state == 1u)
        return g_lyr.lazy_fd;
    if (g_lyr.lazy_open_state != 0u || !g_lyr.active_trch)
        return -1;
    if (!g_lyr.pm_held) {
        CALL(FW_A_0004BC5C, int (*)(u32, u32))(3u, 0u);
        g_lyr.pm_held = 1u;
    }
    int fd = lyr_vfs_open_ro(&g_lyr_io.px);
    if (fd != -1) {
        g_lyr.lazy_fd = fd;
        g_lyr.lazy_open_state = 1u;
        return fd;
    }
    g_lyr.lazy_open_state = 2u;
    return -1;
}

static int lyr_vfs_get_size(int fd, u32 *out_sz) {
    u32 sz64[2] = {0u, 0u};
    if (!out_sz)
        return -1;
    if (fd == LYR_FD_TRCH) {
        if (g_lyr.fallback_sz > 0u && g_lyr.fallback_sz <= 0x7FFFFFFFu) {
            *out_sz = g_lyr.fallback_sz;
            return 0;
        }
        fd = lyr_ensure_lazy_fd();
    }
    if (fd == -1)
        return -1;
    if (CALL(FW_A_0008E9EC, int (*)(int, u32 *))(fd, sz64) == 0) {
        if (sz64[1] == 0u && sz64[0] > 0u && sz64[0] <= 0x7FFFFFFFu) {
            *out_sz = sz64[0];
            return 0;
        }
        if (sz64[1] != 0u || sz64[0] > 0x7FFFFFFFu)
            return -1;
    }
    sz64[0] = 0u;
    sz64[1] = 0u;
    if (CALL(FW_A_0008EA34, int (*)(int, u32 *))(fd, sz64) == 0 &&
        sz64[1] == 0u && sz64[0] <= 0x7FFFFFFFu) {
        *out_sz = sz64[0];
        return 0;
    }
    g_lyr.io_err = 1u;
    return -1;
}

static int lyr_vfs_read_at(int fd, u32 pos, void *dst, u32 len, u32 *budget) {
    u32 act = 0u;
    if (len == 0u)
        return 0;
    if (!dst || !budget || len > *budget)
        return -1;
    if (fd == LYR_FD_TRCH) {
        if (g_lyr.active_trch && lyr_trch_read_at(g_lyr.active_trch, pos, dst, len) == 0) {
            *budget -= len;
            return 0;
        }
        fd = lyr_ensure_lazy_fd();
    }
    if (fd == -1)
        return -1;
    if (lyrics_seek64_safe(fd, pos, 0u) != 0 ||
        CALL(FW_A_0008EAD4, int (*)(int, void *, u32, int, u32 *))(fd, dst, len, 0, &act) != 0) {
        g_lyr.io_err = 1u;
        return -1;
    }
    if (act != len)
        return -1;
    *budget -= len;
    return 0;
}

/* ---- UTF-8 (1..3 B) & Apple Music Typography / NFD->NFC Normalizer ---- */

static u32 lyr_cp1252_to_uni(u8 b) {
    static const u16 k_cp1252[32] = {
        0x20ACu, 0x0020u, 0x201Au, 0x0192u, 0x201Eu, 0x2026u, 0x2020u, 0x2021u,
        0x02C6u, 0x2030u, 0x0160u, 0x2039u, 0x0152u, 0x0020u, 0x017Du, 0x0020u,
        0x0020u, 0x2018u, 0x2019u, 0x201Cu, 0x201Du, 0x2022u, 0x2013u, 0x2014u,
        0x02DCu, 0x2122u, 0x0161u, 0x203Au, 0x0153u, 0x0020u, 0x017Eu, 0x0178u,
    };
    if (b < 0x80u)
        return (u32)b;
    if (b < 0xA0u)
        return (u32)k_cp1252[b - 0x80u];
    return (u32)b;
}

static u32 lyr_compose_nfd(u32 base, u32 comb) {
    if (comb == 0x0300u) {
        if (base == 'A') return 0x00C0u;
        if (base == 'E') return 0x00C8u;
        if (base == 'I') return 0x00CCu;
        if (base == 'O') return 0x00D2u;
        if (base == 'U') return 0x00D9u;
        if (base == 'a') return 0x00E0u;
        if (base == 'e') return 0x00E8u;
        if (base == 'i') return 0x00ECu;
        if (base == 'o') return 0x00F2u;
        if (base == 'u') return 0x00F9u;
    } else if (comb == 0x0301u) {
        if (base == 'A') return 0x00C1u;
        if (base == 'E') return 0x00C9u;
        if (base == 'I') return 0x00CDu;
        if (base == 'O') return 0x00D3u;
        if (base == 'U') return 0x00DAu;
        if (base == 'Y') return 0x00DDu;
        if (base == 'a') return 0x00E1u;
        if (base == 'e') return 0x00E9u;
        if (base == 'i') return 0x00EDu;
        if (base == 'o') return 0x00F3u;
        if (base == 'u') return 0x00FAu;
        if (base == 'y') return 0x00FDu;
    } else if (comb == 0x0302u) {
        if (base == 'A') return 0x00C2u;
        if (base == 'E') return 0x00CAu;
        if (base == 'I') return 0x00CEu;
        if (base == 'O') return 0x00D4u;
        if (base == 'U') return 0x00DBu;
        if (base == 'a') return 0x00E2u;
        if (base == 'e') return 0x00EAu;
        if (base == 'i') return 0x00EEu;
        if (base == 'o') return 0x00F4u;
        if (base == 'u') return 0x00FBu;
    } else if (comb == 0x0303u) {
        if (base == 'A') return 0x00C3u;
        if (base == 'N') return 0x00D1u;
        if (base == 'O') return 0x00D5u;
        if (base == 'a') return 0x00E3u;
        if (base == 'n') return 0x00F1u;
        if (base == 'o') return 0x00F5u;
    } else if (comb == 0x0308u) {
        if (base == 'A') return 0x00C4u;
        if (base == 'E') return 0x00CBu;
        if (base == 'I') return 0x00CFu;
        if (base == 'O') return 0x00D6u;
        if (base == 'U') return 0x00DCu;
        if (base == 'a') return 0x00E4u;
        if (base == 'e') return 0x00EBu;
        if (base == 'i') return 0x00EFu;
        if (base == 'o') return 0x00F6u;
        if (base == 'u') return 0x00FCu;
        if (base == 'y') return 0x00FFu;
    } else if (comb == 0x030Au) {
        if (base == 'A') return 0x00C5u;
        if (base == 'a') return 0x00E5u;
    } else if (comb == 0x0327u) {
        if (base == 'C') return 0x00C7u;
        if (base == 'c') return 0x00E7u;
    }
    return 0u;
}

static u32 lyr_emit_utf8_cp(char *dst, u32 w, u32 limit, u32 cp) {
    if (cp < 0x80u) {
        if (w + 1u <= limit)
            dst[w++] = (char)cp;
    } else if (cp < 0x0800u) {
        if (w + 2u <= limit) {
            dst[w++] = (char)(0xC0u | (cp >> 6));
            dst[w++] = (char)(0x80u | (cp & 0x3Fu));
        }
    } else if (cp <= 0xFFFDu) {
        if (w + 3u <= limit) {
            dst[w++] = (char)(0xE0u | (cp >> 12));
            dst[w++] = (char)(0x80u | ((cp >> 6) & 0x3Fu));
            dst[w++] = (char)(0x80u | (cp & 0x3Fu));
        }
    }
    return w;
}

static u32 lyr_emit_normalized_cp(char *dst, u32 w, u32 src_pos, u32 cp, int allow_expand, u32 *last_ascii) {
    u32 lim = (src_pos < (LYR_TEXT_CAP - 1u)) ? src_pos : (LYR_TEXT_CAP - 1u);
    if (dst == (char *)0)
        return w;

    if (cp == 0xFEFFu || (cp >= 0x200Bu && cp <= 0x200Fu) ||
        (cp >= 0x2028u && cp <= 0x202Eu) || cp == 0x2060u || cp == 0x00ADu ||
        (cp >= 0xD800u && cp <= 0xDFFFu) || cp >= 0x10000u || cp == 0u) {
        *last_ascii = 0u;
        return w;
    }

    if (cp >= 0x0300u && cp <= 0x036Fu) {
        if (*last_ascii != 0u && w > 0u) {
            u32 nfc = lyr_compose_nfd(*last_ascii, cp);
            if (nfc != 0u && (w - 1u) + 2u <= lim) {
                w = lyr_emit_utf8_cp(dst, w - 1u, lim, nfc);
                *last_ascii = 0u;
                return w;
            }
        }
        *last_ascii = 0u;
        return w;
    }

    if (cp == '\r' || cp == '\n') {
        *last_ascii = 0u;
        return lyr_emit_utf8_cp(dst, w, lim, '\n');
    }
    if (cp == '\t' || cp == 0x00A0u || (cp >= 0x2000u && cp <= 0x200Au) ||
        cp == 0x202Fu || cp == 0x205Fu || cp == 0x3000u) {
        *last_ascii = 0u;
        return lyr_emit_utf8_cp(dst, w, lim, ' ');
    }
    if ((cp >= 0x2018u && cp <= 0x201Bu) || cp == 0x2032u || cp == 0x2035u ||
        cp == 0x02BCu || cp == 0x00B4u) {
        *last_ascii = 0u;
        return lyr_emit_utf8_cp(dst, w, lim, '\'');
    }
    if ((cp >= 0x201Cu && cp <= 0x201Fu) || cp == 0x2033u || cp == 0x2036u ||
        cp == 0x00ABu || cp == 0x00BBu) {
        *last_ascii = 0u;
        return lyr_emit_utf8_cp(dst, w, lim, '"');
    }
    if ((cp >= 0x2010u && cp <= 0x2015u) || cp == 0x2212u) {
        *last_ascii = 0u;
        return lyr_emit_utf8_cp(dst, w, lim, '-');
    }
    if (cp == 0x2026u) {
        *last_ascii = 0u;
        if (w + 3u <= lim) {
            dst[w++] = '.';
            dst[w++] = '.';
            dst[w++] = '.';
        } else if (w + 1u <= lim) {
            dst[w++] = '.';
        }
        return w;
    }
    if (cp < 0x20u) {
        *last_ascii = 0u;
        return w;
    }
    if (!allow_expand && cp >= 0x80u && w + (cp < 0x0800u ? 2u : 3u) > lim) {
        *last_ascii = 0u;
        return lyr_emit_utf8_cp(dst, w, lim, '?');
    }
    u32 new_w = lyr_emit_utf8_cp(dst, w, lim, cp);
    *last_ascii = (cp < 0x80u && new_w > w) ? cp : 0u;
    return new_w;
}

/* Normalizes src[start_off .. start_off + raw_len) into dst[0..], overlapping safely. */
static u32 lyr_normalize_range(u32 start_off, u32 raw_len, u32 enc, u32 out_off, int truncate_tail_nl, int default_le) {
    u8 *buf = (u8 *)g_lyr.text_buf;
    u32 r = start_off;
    u32 end = start_off + raw_len;
    u32 w = out_off;
    u32 last_ascii = 0u;
    int le = (enc == 1u) ? default_le : 0;

    if (enc == 1u) {
        if (raw_len >= 2u && buf[r] == 0xFFu && buf[r + 1u] == 0xFEu) {
            le = 1;
            r += 2u;
        } else if (raw_len >= 2u && buf[r] == 0xFEu && buf[r + 1u] == 0xFFu) {
            le = 0;
            r += 2u;
        }
    } else if (enc == 2u) {
        if (raw_len >= 2u && buf[r] == 0xFEu && buf[r + 1u] == 0xFFu) {
            r += 2u;
        } else if (raw_len >= 2u && buf[r] == 0xFFu && buf[r + 1u] == 0xFEu) {
            le = 1;
            r += 2u;
        }
    }

    while (r < end && w < (LYR_TEXT_CAP - 1u)) {
        u32 cp = 0u;
        int can_expand = 1;
        if (enc == 0u) {
            cp = lyr_cp1252_to_uni(buf[r]);
            if (cp == '\r' && r + 1u < end && buf[r + 1u] == '\n')
                ++r;
            ++r;
        } else if (enc == 1u || enc == 2u) {
            if (r + 1u >= end)
                break;
            u32 u = le ? lyr_le16(buf + r) : lyr_be16(buf + r);
            r += 2u;
            if (u >= 0xD800u && u <= 0xDBFFu) {
                if (r + 1u < end) {
                    u32 u2 = le ? lyr_le16(buf + r) : lyr_be16(buf + r);
                    if (u2 >= 0xDC00u && u2 <= 0xDFFFu)
                        r += 2u;
                }
                continue;
            }
            if (u >= 0xDC00u && u <= 0xDFFFu)
                continue;
            if (u == '\r' && r + 1u < end) {
                u32 u_next = le ? lyr_le16(buf + r) : lyr_be16(buf + r);
                if (u_next == '\n')
                    r += 2u;
            }
            cp = u;
        } else {
            u8 b0 = buf[r];
            if (b0 < 0x80u) {
                cp = (u32)b0;
                if (b0 == '\r' && r + 1u < end && buf[r + 1u] == '\n')
                    ++r;
                ++r;
            } else if (b0 >= 0xC2u && b0 <= 0xDFu && r + 1u < end && (buf[r + 1u] & 0xC0u) == 0x80u) {
                cp = ((u32)(b0 & 0x1Fu) << 6) | (u32)(buf[r + 1u] & 0x3Fu);
                r += 2u;
            } else if (b0 >= 0xE0u && b0 <= 0xEFu && r + 2u < end &&
                       (buf[r + 1u] & 0xC0u) == 0x80u && (buf[r + 2u] & 0xC0u) == 0x80u &&
                       !(b0 == 0xE0u && buf[r + 1u] < 0xA0u) &&
                       !(b0 == 0xEDu && buf[r + 1u] >= 0xA0u)) {
                cp = ((u32)(b0 & 0x0Fu) << 12) | ((u32)(buf[r + 1u] & 0x3Fu) << 6) | (u32)(buf[r + 2u] & 0x3Fu);
                r += 3u;
            } else if (b0 >= 0xF0u && b0 <= 0xF4u && r + 3u < end &&
                       (buf[r + 1u] & 0xC0u) == 0x80u && (buf[r + 2u] & 0xC0u) == 0x80u &&
                       (buf[r + 3u] & 0xC0u) == 0x80u) {
                r += 4u;
                continue;
            } else {
                cp = lyr_cp1252_to_uni(b0);
                ++r;
                can_expand = 0;
            }
        }
        w = lyr_emit_normalized_cp(g_lyr.text_buf, w, r, cp, can_expand, &last_ascii);
    }

    if (truncate_tail_nl && w > out_off) {
        u32 scan_min = (w > out_off + 256u) ? (w - 256u) : out_off;
        for (u32 k = w; k > scan_min; --k) {
            if (g_lyr.text_buf[k - 1u] == '\n') {
                w = k - 1u;
                break;
            }
        }
    }
    g_lyr.text_buf[w] = '\0';
    return w - out_off;
}

/* ---- LRC Parser (0 *div*, Multi-Tag Chorus Sharing & Stable Insertion Sort) ---- */

static int lyr_is_digit(char c) {
    return (c >= '0' && c <= '9') ? 1 : 0;
}

static char lyr_lower_ascii(char c) {
    return (c >= 'A' && c <= 'Z') ? (char)(c + 32) : c;
}

static int lyr_parse_ts_tag(const char *p, const char *end, u32 *out_ms, const char **out_next) {
    const char *s = p;
    u32 n1 = 0u, n2 = 0u, n3 = 0u;
    u32 d1 = 0u, d2 = 0u, d3 = 0u;
    u32 frac = 0u;

    if (s >= end || *s != '[')
        return 0;
    ++s;
    while (s < end && lyr_is_digit(*s) && d1 < 3u) {
        n1 = n1 * 10u + (u32)(*s - '0');
        ++s;
        ++d1;
    }
    if (d1 == 0u || s >= end || *s != ':')
        return 0;
    ++s;
    while (s < end && lyr_is_digit(*s) && d2 < 2u) {
        n2 = n2 * 10u + (u32)(*s - '0');
        ++s;
        ++d2;
    }
    if (d2 != 2u || s >= end)
        return 0;

    u32 secs_total = 0u;
    if (*s == ':' && s + 3 < end && lyr_is_digit(s[1]) && lyr_is_digit(s[2]) &&
        (s[3] == '.' || s[3] == ':' || s[3] == ']')) {
        if (s[3] == '.' || s[3] == ':') {
            ++s;
            while (s < end && lyr_is_digit(*s) && d3 < 2u) {
                n3 = n3 * 10u + (u32)(*s - '0');
                ++s;
                ++d3;
            }
            if (d3 != 2u || n2 >= 60u || n3 >= 60u)
                return 0;
            secs_total = n1 * 3600u + n2 * 60u + n3;
        } else {
            if (n2 >= 60u)
                return 0;
            secs_total = n1 * 60u + n2;
            frac = ((u32)(s[1] - '0') * 10u + (u32)(s[2] - '0')) * 10u;
            s += 3;
        }
    } else {
        if (n2 >= 60u)
            return 0;
        secs_total = n1 * 60u + n2;
    }

    if (s < end && (*s == '.' || *s == ':')) {
        u32 fdigits = 0u;
        u32 fval = 0u;
        ++s;
        while (s < end && lyr_is_digit(*s)) {
            if (fdigits < 3u)
                fval = fval * 10u + (u32)(*s - '0');
            ++fdigits;
            ++s;
        }
        if (fdigits == 0u)
            return 0;
        if (fdigits == 1u)
            frac = fval * 100u;
        else if (fdigits == 2u)
            frac = fval * 10u;
        else
            frac = fval;
    }

    if (s >= end || *s != ']')
        return 0;
    ++s;
    *out_ms = secs_total * 1000u + frac;
    *out_next = s;
    return 1;
}

static int lyr_parse_offset_line(const char *p, const char *end, i32 *out_off) {
    const char *k_tag = "[offset:";
    if ((u32)(end - p) < 9u)
        return 0;
    for (u32 i = 0u; i < 8u; ++i) {
        if (lyr_lower_ascii(p[i]) != k_tag[i])
            return 0;
    }
    const char *s = p + 8;
    while (s < end && *s == ' ')
        ++s;
    int neg = 0;
    if (s < end && (*s == '+' || *s == '-')) {
        neg = (*s == '-');
        ++s;
    }
    u32 mag = 0u;
    u32 digits = 0u;
    while (s < end && lyr_is_digit(*s)) {
        if (mag < 600000u)
            mag = mag * 10u + (u32)(*s - '0');
        ++digits;
        ++s;
    }
    while (s < end && *s == ' ')
        ++s;
    if (digits == 0u || s >= end || *s != ']')
        return 0;
    *out_off = neg ? -(i32)mag : (i32)mag;
    return 1;
}

static int lyr_is_meta_tag_line(const char *p, const char *end) {
    static const char *const k_tags[] = {
        "[ar:", "[ti:", "[al:", "[au:", "[by:", "[length:", "[re:", "[ve:", "[tool:", "[offset:"
    };
    for (u32 t = 0u; t < 10u; ++t) {
        const char *tag = k_tags[t];
        u32 i = 0u;
        while (tag[i] && p + i < end && lyr_lower_ascii(p[i]) == tag[i])
            ++i;
        if (tag[i] == '\0') {
            for (const char *s = p + i; s < end; ++s) {
                if (*s == ']')
                    return 1;
            }
        }
    }
    return 0;
}

static int lyr_skip_karaoke_tag(const char *p, const char *end, const char **out_next) {
    const char *s = p;
    if (s >= end || *s != '<')
        return 0;
    ++s;
    u32 d = 0u;
    while (s < end && lyr_is_digit(*s)) { ++s; ++d; }
    if (d == 0u || s >= end || *s != ':')
        return 0;
    ++s;
    d = 0u;
    while (s < end && lyr_is_digit(*s)) { ++s; ++d; }
    if (d == 0u || s >= end)
        return 0;
    if (*s == '.' || *s == ':') {
        ++s;
        while (s < end && lyr_is_digit(*s)) ++s;
    }
    if (s >= end || *s != '>')
        return 0;
    *out_next = s + 1;
    return 1;
}

static void lyr_sort_cues(u32 n_cues) {
    for (u32 i = 1u; i < n_cues; ++i) {
        lyr_cue_t key = g_lyr.u.cues[i];
        u32 j = i;
        while (j > 0u && g_lyr.u.cues[j - 1u].ts_ms > key.ts_ms) {
            g_lyr.u.cues[j] = g_lyr.u.cues[j - 1u];
            --j;
        }
        g_lyr.u.cues[j] = key;
    }
}

static u32 lyr_parse_lrc_or_plain(u32 norm_len) {
    if (norm_len == 0u)
        return LYR_NONE;

    const char *base = g_lyr.text_buf;
    const char *end = base + norm_len;
    int has_timed = 0;

    for (const char *p = base; p < end;) {
        const char *nl = p;
        while (nl < end && *nl != '\n')
            ++nl;
        const char *s = p;
        while (s < nl && *s == ' ')
            ++s;
        u32 dummy_ms = 0u;
        const char *dummy_next = (const char *)0;
        if (lyr_parse_ts_tag(s, nl, &dummy_ms, &dummy_next)) {
            has_timed = 1;
            break;
        }
        p = (nl < end) ? (nl + 1) : end;
    }

    if (!has_timed) {
        g_lyr.text_len = (u16)norm_len;
        return LYR_UNSYNCED;
    }

    i32 offset_ms = 0;
    u32 n_cues = 0u;
    u32 w = 0u;

    for (const char *p = base; p < end;) {
        const char *nl = p;
        while (nl < end && *nl != '\n')
            ++nl;
        const char *s = p;
        while (s < nl && *s == ' ')
            ++s;

        i32 parsed_off = 0;
        if (lyr_parse_offset_line(s, nl, &parsed_off)) {
            offset_ms = parsed_off;
            p = (nl < end) ? (nl + 1) : end;
            continue;
        }
        if (lyr_is_meta_tag_line(s, nl)) {
            p = (nl < end) ? (nl + 1) : end;
            continue;
        }

        u32 *line_ts = g_lyr_io.scratch.line_ts;
        u32 n_tags = 0u;
        u32 ts_tmp = 0u;
        const char *next_s = s;
        while (lyr_parse_ts_tag(s, nl, &ts_tmp, &next_s)) {
            if (n_tags < 14u)
                line_ts[n_tags++] = ts_tmp;
            s = next_s;
        }
        if (n_tags == 0u) {
            p = (nl < end) ? (nl + 1) : end;
            continue;
        }

        while (s < nl && *s == ' ')
            ++s;

        if (w >= (LYR_TEXT_CAP - 1u))
            break;
        u16 shared_off = (u16)w;
        while (s < nl && w < (LYR_TEXT_CAP - 1u)) {
            const char *knext = s;
            if (*s == '<' && lyr_skip_karaoke_tag(s, nl, &knext)) {
                s = knext;
                continue;
            }
            g_lyr.text_buf[w++] = *s++;
        }
        g_lyr.text_buf[w++] = '\0';

        for (u32 k = 0u; k < n_tags && n_cues < LYR_MAX_CUES; ++k) {
            g_lyr.u.cues[n_cues].ts_ms = line_ts[k];
            g_lyr.u.cues[n_cues].text_off = shared_off;
            g_lyr.u.cues[n_cues].pad = 0u;
            ++n_cues;
        }
        p = (nl < end) ? (nl + 1) : end;
    }

    if (n_cues == 0u) {
        g_lyr.text_len = 0u;
        g_lyr.text_buf[0] = '\0';
        return LYR_NONE;
    }

    if (offset_ms != 0) {
        for (u32 i = 0u; i < n_cues; ++i) {
            i32 adj = (i32)g_lyr.u.cues[i].ts_ms - offset_ms;
            g_lyr.u.cues[i].ts_ms = (adj < 0) ? 0u : (u32)adj;
        }
    }

    lyr_sort_cues(n_cues);
    g_lyr.cue_count = (u16)n_cues;
    g_lyr.text_len = (u16)w;
    return LYR_SYNCED;
}

/* ---- Hostile MP4 / M4A / ALAC (©lyr) Box Walker ---- */

static u32 lyr_parse_mp4(int fd, u32 file_sz, u32 *budget) {
    /* Levels: 0->moov, 1->udta, 2->meta, 3->ilst, 4->©lyr, 5->data */
    static const u32 k_mp4_targets[6] = {
        0x6D6F6F76u, /* 'moov' */
        0x75647461u, /* 'udta' */
        0x6D657461u, /* 'meta' */
        0x696C7374u, /* 'ilst' */
        0xA96C7972u, /* '©lyr' */
        0x64617461u, /* 'data' */
    };
    lyr_mp4_span_t *st = g_lyr_io.scratch.mp4_st;
    st[0].pos = 0u;
    st[0].end = file_sz;

    i32 lvl = 0;
    u32 boxes = 0u;
    while (lvl >= 0 && boxes < 384u) {
        u8 hbuf[8];
        if (st[lvl].pos >= st[lvl].end) {
            --lvl;
            continue;
        }
        u32 rem = st[lvl].end - st[lvl].pos;
        if (rem < 8u) {
            --lvl;
            continue;
        }
        if (lyr_vfs_read_at(fd, st[lvl].pos, hbuf, 8u, budget) != 0)
            return LYR_NONE;
        ++boxes;
        u32 sz32 = lyr_be32(hbuf);
        u32 btype = lyr_be32(hbuf + 4);
        u32 hdr = 8u;
        u32 box_sz = sz32;
        if (sz32 == 1u) {
            u8 ext[8];
            if (rem < 16u || lyr_vfs_read_at(fd, st[lvl].pos + 8u, ext, 8u, budget) != 0)
                return LYR_NONE;
            u32 hi = lyr_be32(ext);
            u32 lo = lyr_be32(ext + 4);
            if (hi != 0u || lo < 16u || lo > rem)
                return LYR_NONE;
            hdr = 16u;
            box_sz = lo;
        } else if (sz32 == 0u) {
            box_sz = rem;
        } else if (sz32 < 8u || sz32 > rem) {
            return LYR_NONE;
        }

        u32 child_start = st[lvl].pos + hdr;
        u32 child_end = st[lvl].pos + box_sz;
        st[lvl].pos = child_end;

        if (btype != k_mp4_targets[lvl])
            continue;

        if (lvl == 2) {
            u8 mbuf[8];
            if (child_end - child_start < 12u)
                continue;
            if (lyr_vfs_read_at(fd, child_start, mbuf, 8u, budget) != 0)
                return LYR_NONE;
            u32 w0 = lyr_be32(mbuf);
            u32 w1 = lyr_be32(mbuf + 4);
            if (w1 == 0x68646C72u || w1 == 0x696C7374u || w1 == 0x6B657973u ||
                w1 == 0x66726565u || w1 == 0x6D646972u) {
                /* QuickTime meta (+8) */
            } else if ((w0 >> 24) == 0u) {
                child_start += 4u; /* ISO FullBox meta (+12) */
            } else {
                continue;
            }
        }

        if (lvl < 5) {
            ++lvl;
            st[lvl].pos = child_start;
            st[lvl].end = child_end;
            continue;
        }

        /* lvl == 5: matched 'data' box inside ©lyr */
        if (child_end - child_start < 8u)
            continue;
        u8 dbuf[8];
        if (lyr_vfs_read_at(fd, child_start, dbuf, 8u, budget) != 0)
            return LYR_NONE;
        u32 type_ind = lyr_be32(dbuf) & 0x00FFFFFFu;
        if (type_ind > 2u)
            continue;

        u32 pay_off = child_start + 8u;
        u32 raw_len = child_end - pay_off;
        if (raw_len == 0u)
            continue;

        u32 is_utf8 = (type_ind != 2u) ? 1u : 0u;
        u32 cap = is_utf8 ? 5119u : 3400u;
        u32 read_len = raw_len;
        if (read_len > *budget)
            read_len = *budget;
        if (read_len > cap)
            read_len = cap;
        if (!is_utf8)
            read_len &= ~1u;
        if (read_len == 0u)
            return LYR_NONE;

        u32 start_off = is_utf8 ? (5119u - read_len) : (LYR_TEXT_CAP - read_len);
        if (lyr_vfs_read_at(fd, pay_off, g_lyr.text_buf + start_off, read_len, budget) != 0)
            return LYR_NONE;

        u32 norm_len = lyr_normalize_range(
            start_off, read_len, is_utf8 ? 3u : 2u, 0u, (raw_len > read_len) ? 1 : 0, 0
        );
        return lyr_parse_lrc_or_plain(norm_len);
    }

    return LYR_NONE;
}

/* ---- Hostile ID3v2.2 / v2.3 / v2.4 (USLT / SYLT / ULT / SLT) Parser ---- */

static u32 lyr_id3_deunsync(u8 *p, u32 len) {
    u32 w = 0u;
    int prev_ff = 0;
    for (u32 r = 0u; r < len; ++r) {
        u8 b = p[r];
        if (prev_ff && b == 0x00u) {
            prev_ff = 0;
            continue;
        }
        p[w++] = b;
        prev_ff = (b == 0xFFu) ? 1 : 0;
    }
    return w;
}

static u32 lyr_decode_uslt(int fd, u32 pay_off, u32 pay_len, int unsync, u32 *budget) {
    u32 read_len = pay_len;
    if (read_len < 5u)
        return LYR_NONE;
    if (read_len > *budget)
        read_len = *budget;
    if (read_len > 5119u)
        read_len = 5119u;

    u32 start_off = 5119u - read_len;
    if (lyr_vfs_read_at(fd, pay_off, g_lyr.text_buf + start_off, read_len, budget) != 0)
        return LYR_NONE;

    u8 *p = (u8 *)g_lyr.text_buf + start_off;
    if (unsync)
        read_len = lyr_id3_deunsync(p, read_len);
    if (read_len < 5u)
        return LYR_NONE;

    u32 enc = p[0];
    if (enc > 3u)
        return LYR_NONE;

    u32 off = 4u; /* skip encoding + 3-byte lang */
    int desc_le = 0;
    if (enc == 0u || enc == 3u) {
        while (off < read_len && p[off] != 0u)
            ++off;
        if (off >= read_len)
            return LYR_NONE;
        ++off;
    } else {
        if (off + 2u <= read_len &&
            ((p[off] == 0xFFu && p[off + 1u] == 0xFEu) || (p[off] == 0xFEu && p[off + 1u] == 0xFFu))) {
            desc_le = (p[off] == 0xFFu) ? 1 : 0;
            off += 2u;
        }
        while (off + 1u < read_len && (p[off] != 0u || p[off + 1u] != 0u))
            off += 2u;
        if (off + 1u >= read_len)
            return LYR_NONE;
        off += 2u;
    }

    if (off >= read_len)
        return LYR_NONE;
    u32 body_off = start_off + off;
    u32 body_len = read_len - off;
    if (enc == 1u || enc == 2u)
        body_len &= ~1u;
    if (body_len == 0u)
        return LYR_NONE;

    if (enc == 0u && body_len > 2560u)
        body_len = 2560u;
    if ((enc == 1u || enc == 2u) && body_len > 3400u)
        body_len = 3400u;

    /* Ensure src sits at tail so expansion never catches up. */
    if ((enc == 0u || enc == 1u || enc == 2u) && body_off < (LYR_TEXT_CAP - body_len)) {
        u32 dst_off = LYR_TEXT_CAP - body_len;
        for (u32 k = body_len; k > 0u; --k)
            g_lyr.text_buf[dst_off + k - 1u] = g_lyr.text_buf[body_off + k - 1u];
        body_off = dst_off;
    }

    u32 norm_len = lyr_normalize_range(body_off, body_len, enc, 0u, (pay_len > read_len) ? 1 : 0, desc_le);
    return lyr_parse_lrc_or_plain(norm_len);
}

static u32 lyr_decode_sylt(int fd, u32 pay_off, u32 pay_len, int unsync, u32 *budget) {
    u32 read_len = pay_len;
    if (read_len < 7u)
        return LYR_NONE;
    if (read_len > *budget)
        read_len = *budget;
    if (read_len > 3072u)
        read_len = 3072u;

    /* Place raw SYLT at tail of text_buf (bytes 2048..5120) so cues[0..2048) never overlap! */
    u32 start_off = LYR_TEXT_CAP - read_len;
    if (lyr_vfs_read_at(fd, pay_off, g_lyr.text_buf + start_off, read_len, budget) != 0)
        return LYR_NONE;

    u8 *p = (u8 *)g_lyr.text_buf + start_off;
    if (unsync)
        read_len = lyr_id3_deunsync(p, read_len);
    if (read_len < 7u)
        return LYR_NONE;

    u32 enc = p[0];
    u32 ts_fmt = p[4];
    if (enc > 3u || ts_fmt != 2u) /* Reject ts_fmt != 2 (MPEG frames), allowing USLT fallback */
        return LYR_NONE;

    u32 off = 6u; /* enc(1) + lang(3) + ts_fmt(1) + ctype(1) */
    int cur_le = 0;
    if (enc == 0u || enc == 3u) {
        while (off < read_len && p[off] != 0u)
            ++off;
        if (off >= read_len)
            return LYR_NONE;
        ++off;
    } else {
        if (off + 2u <= read_len &&
            ((p[off] == 0xFFu && p[off + 1u] == 0xFEu) || (p[off] == 0xFEu && p[off + 1u] == 0xFFu))) {
            cur_le = (p[off] == 0xFFu) ? 1 : 0;
            off += 2u;
        }
        while (off + 1u < read_len && (p[off] != 0u || p[off + 1u] != 0u))
            off += 2u;
        if (off + 1u >= read_len)
            return LYR_NONE;
        off += 2u;
    }

    u32 w = 0u;
    u32 n_cues = 0u;
    u32 cur_cue_start = 0u;
    int have_cue = 0;

    while (off < read_len) {
        u32 t_start = off;
        u32 t_end = off;
        u32 ts_ms = 0u;

        if (enc == 0u || enc == 3u) {
            while (t_end < read_len && p[t_end] != 0u)
                ++t_end;
            if (t_end + 5u > read_len)
                break;
            ts_ms = lyr_be32(p + t_end + 1u);
            off = t_end + 5u;
        } else {
            while (t_end + 1u < read_len && (p[t_end] != 0u || p[t_end + 1u] != 0u))
                t_end += 2u;
            if (t_end + 6u > read_len)
                break;
            ts_ms = lyr_be32(p + t_end + 2u);
            off = t_end + 6u;
        }

        u32 frag_raw_len = t_end - t_start;
        if (enc == 1u && frag_raw_len >= 2u) {
            if (p[t_start] == 0xFFu && p[t_start + 1u] == 0xFEu)
                cur_le = 1;
            else if (p[t_start] == 0xFEu && p[t_start + 1u] == 0xFFu)
                cur_le = 0;
        }
        if (w + 2u >= start_off)
            break;
        u32 frag_off = (have_cue && w + 1u < start_off) ? (w + 1u) : w;
        u32 frag_len = lyr_normalize_range(start_off + t_start, frag_raw_len, enc, frag_off, 0, cur_le);
        /* Trim leading newlines while detecting line break boundary */
        int starts_nl = 0;
        u32 trim = 0u;
        while (trim < frag_len && g_lyr.text_buf[frag_off + trim] == '\n') {
            starts_nl = 1;
            ++trim;
        }
        if (trim > 0u) {
            for (u32 k = trim; k <= frag_len; ++k)
                g_lyr.text_buf[frag_off + k - trim] = g_lyr.text_buf[frag_off + k];
            frag_len -= trim;
        }
        for (u32 k = 0u; k < frag_len; ++k) {
            if (g_lyr.text_buf[frag_off + k] == '\n')
                g_lyr.text_buf[frag_off + k] = ' ';
        }

        if (!have_cue || starts_nl) {
            if (have_cue && w < frag_off)
                g_lyr.text_buf[w++] = '\0';
            if (n_cues >= LYR_MAX_CUES || w + frag_len + 2u > start_off)
                break;
            cur_cue_start = w;
            if (frag_off != cur_cue_start) {
                for (u32 k = 0u; k < frag_len; ++k)
                    g_lyr.text_buf[cur_cue_start + k] = g_lyr.text_buf[frag_off + k];
            }
            w = cur_cue_start + frag_len;
            g_lyr.u.cues[n_cues].ts_ms = ts_ms;
            g_lyr.u.cues[n_cues].text_off = (u16)cur_cue_start;
            g_lyr.u.cues[n_cues].pad = 0u;
            ++n_cues;
            have_cue = 1;
        } else {
            /* Word-level entry lacking leading '\n': coalesce onto current cue */
            if (w + frag_len + 1u > start_off)
                break;
            if (frag_off != w) {
                for (u32 k = 0u; k < frag_len; ++k)
                    g_lyr.text_buf[w + k] = g_lyr.text_buf[frag_off + k];
            }
            w += frag_len;
        }
    }

    if (have_cue && w < LYR_TEXT_CAP)
        g_lyr.text_buf[w++] = '\0';

    if (n_cues == 0u)
        return LYR_NONE;

    lyr_sort_cues(n_cues);
    g_lyr.cue_count = (u16)n_cues;
    g_lyr.text_len = (u16)w;
    return LYR_SYNCED;
}

static u32 lyr_parse_id3(int fd, u32 file_sz, const u8 hdr[10], u32 *budget) {
    u32 ver = hdr[3];
    u32 tag_sz = 0u;
    if ((ver < 2u || ver > 4u) || hdr[4] == 0xFFu || !lyr_syncsafe28(hdr + 6, &tag_sz))
        return LYR_NONE;

    u32 tag_end = 10u + tag_sz;
    if (tag_end > file_sz)
        tag_end = file_sz;

    int unsync_tag = ((hdr[5] & 0x80u) != 0u) ? 1 : 0;
    int has_ext = ((hdr[5] & 0x40u) != 0u) ? 1 : 0;
    if (ver == 2u && has_ext)
        return LYR_NONE;

    u32 pos = 10u;
    if (has_ext) {
        u8 eh[4];
        if (tag_end - pos < 4u || lyr_vfs_read_at(fd, pos, eh, 4u, budget) != 0)
            return LYR_NONE;
        if (ver == 3u) {
            u32 ext_rem = lyr_be32(eh);
            if (ext_rem < 6u || ext_rem > tag_end - 14u)
                return LYR_NONE;
            pos = 14u + ext_rem;
        } else {
            u32 ext_tot = 0u;
            if (!lyr_syncsafe28(eh, &ext_tot) || ext_tot < 6u || ext_tot > tag_end - 10u)
                return LYR_NONE;
            pos = 10u + ext_tot;
        }
    }

    int have_uslt = 0;
    u32 uslt_off = 0u;
    u32 uslt_len = 0u;
    int uslt_unsync = 0;

    u32 fhdr_len = (ver == 2u) ? 6u : 10u;
    for (u32 frames = 0u; frames < 256u && pos + fhdr_len <= tag_end; ++frames) {
        u8 fh[10];
        if (lyr_vfs_read_at(fd, pos, fh, fhdr_len, budget) != 0)
            break;
        if (fh[0] == 0u)
            break;
        u32 id_len = (ver == 2u) ? 3u : 4u;
        int valid_id = 1;
        for (u32 k = 0u; k < id_len; ++k) {
            if (!((fh[k] >= 'A' && fh[k] <= 'Z') || (fh[k] >= '0' && fh[k] <= '9')))
                valid_id = 0;
        }
        if (!valid_id)
            break;

        u32 fsize = 0u;
        if (ver == 2u) {
            fsize = lyr_be24(fh + 3);
        } else if (ver == 3u) {
            fsize = lyr_be32(fh + 4);
        } else {
            if (!lyr_syncsafe28(fh + 4, &fsize))
                break;
        }
        if (fsize > tag_end - (pos + fhdr_len))
            break;

        u32 next_pos = pos + fhdr_len + fsize;
        u32 extra = 0u;
        int f_unsync = unsync_tag;
        int skip = 0;

        if (ver == 3u) {
            u32 ff = lyr_be16(fh + 8);
            if ((ff & 0x00C0u) != 0u)
                skip = 1;
            if ((ff & 0x0020u) != 0u)
                extra = 1u;
        } else if (ver == 4u) {
            u32 ff = lyr_be16(fh + 8);
            if ((ff & 0x000Cu) != 0u)
                skip = 1;
            if ((ff & 0x0040u) != 0u)
                extra += 1u;
            if ((ff & 0x0001u) != 0u)
                extra += 4u; /* Data Length Indicator (+4 B) */
            if ((ff & 0x0002u) != 0u)
                f_unsync = 1;
        }

        if (!skip && fsize > extra) {
            u32 pay_off = pos + fhdr_len + extra;
            u32 pay_len = fsize - extra;
            u32 fid = (ver == 2u)
                ? (((u32)fh[0] << 16) | ((u32)fh[1] << 8) | (u32)fh[2])
                : lyr_be32(fh);

            if ((ver == 2u && fid == 0x534C54u) || (ver >= 3u && fid == 0x53594C54u)) {
                /* 'SLT' / 'SYLT' */
                if (lyr_decode_sylt(fd, pay_off, pay_len, f_unsync, budget) == LYR_SYNCED)
                    return LYR_SYNCED;
            } else if (!have_uslt && pay_len >= 5u &&
                       ((ver == 2u && fid == 0x554C54u) || (ver >= 3u && fid == 0x55534C54u))) {
                /* 'ULT' / 'USLT' */
                have_uslt = 1;
                uslt_off = pay_off;
                uslt_len = pay_len;
                uslt_unsync = f_unsync;
            }
        }
        pos = next_pos;
    }

    if (have_uslt)
        return lyr_decode_uslt(fd, uslt_off, uslt_len, uslt_unsync, budget);
    return LYR_NONE;
}

u32 lyrics_load_fd(int fd) {
    u32 file_sz = 0u;
    u32 budget = LYR_MAX_IO_BYTES;
    u8 hdr[10];

    if (fd == -1)
        return LYR_NONE;
    if (lyr_vfs_get_size(fd, &file_sz) != 0 || file_sz < 10u)
        return LYR_NONE;
    if (lyr_vfs_read_at(fd, 0u, hdr, 10u, &budget) != 0)
        return LYR_NONE;
    if (hdr[0] == 'I' && hdr[1] == 'D' && hdr[2] == '3')
        return lyr_parse_id3(fd, file_sz, hdr, &budget);
    return lyr_parse_mp4(fd, file_sz, &budget);
}

/* ---- Audible Track Resolution, Position & Zero-Spin-Up Queue-5 Prefetch ---- */

static u32 lyr_transition_unsettled(u8 *audio) {
    if (gapless_is_skip_coalescing && gapless_is_skip_coalescing() != 0)
        return 1u;
    if (lyr_handoff_busy())
        return 1u;
    if (lyr_is_sdram_ptr(audio) && WORD(audio, 0x2768u) == 1u &&
        CALL(FW_A_00061E20, u8 *(*)(u8 *))(audio) == (u8 *)0)
        return 1u;
    return 0u;
}

u8 *lyrics_get_audible_track(u8 *audio) {
    if (!lyr_is_sdram_ptr(audio))
        return (u8 *)0;

    u8 *item = (u8 *)WORD(audio, 0x2A8u);
    u8 *cur_trk = (u8 *)0;
    if (lyr_is_sdram_ptr(item) && (BYTE(item, 0x1Du) & 1u) == 0u) {
        u8 *cand = (u8 *)WORD(item, 0x20u);
        if (lyr_is_valid_track(cand))
            cur_trk = cand;
    }

#ifdef LYRICS_WITH_GAPLESS
    /* UI-before-Decoder pre-stage (t - 2.2 s): req_1 sits on RETIRED_HEAD ([17])
     * with [req_1 + 0x2B6] == 0 while DecoderTask still plays req_1's cookie
     * (gapless_engine_timing[8]). Keep audible pinned to Track 1 until splice.
     */
    {
        u8 *ret_req = (u8 *)gapless_handoff_state[17];
        u32 live_ck = gapless_engine_timing ? gapless_engine_timing[8] : 0u;
        if (lyr_is_sdram_ptr(ret_req) && live_ck != 0u && WORD(ret_req, 0x2CCu) == live_ck) {
            u32 ret_tid = WORD(ret_req, 0x08u);
            u8 *prev_trk = (u8 *)g_lyr.track_ptr;
            if (ret_tid != 0u && lyr_is_valid_track(prev_trk) && WORD(prev_trk, 0x14u) == ret_tid)
                return prev_trk;
        }
    }
#endif

    if (WORD(audio, 0x2768u) == 1u) {
        u8 *req = CALL(FW_A_00061E20, u8 *(*)(u8 *))(audio);
        if (lyr_is_sdram_ptr(req)) {
            u32 req_tid = WORD(req, 0x08u);
            if (req_tid != 0u && (!cur_trk || WORD(cur_trk, 0x14u) != req_tid)) {
                u8 *prev_trk = (u8 *)g_lyr.track_ptr;
                if (lyr_is_valid_track(prev_trk) && WORD(prev_trk, 0x14u) == req_tid)
                    return prev_trk;
            }
        }
    }

    return cur_trk;
}

static u32 lyr_get_playback_ms(u8 *audio) {
    if (!audio)
        return 0u;
    if (WORD(audio, 0x2768u) == 1u) {
        u8 *tply = CALL(FW_A_000A2540, u8 *(*)(u8 *))(audio);
        if (tply) {
            u32 live_ms = 0u;
            if (CALL(FW_A_000D51C0, int (*)(u8 *, u32 *))(tply, &live_ms) == 0) {
                if (WORD(audio, 0x274Cu) != 0u) {
                    u32 off = CALL(FW_A_000A235C, u32 (*)(u8 *))(audio);
                    return (live_ms > off) ? (live_ms - off) : 0u;
                }
                return live_ms;
            }
        }
    }
    u32 pos = CALL(FW_A_000A235C, u32 (*)(u8 *))(audio);
    return pos ? pos : WORD(audio, 0x2778u);
}

static s16 lyr_find_cue_for_ms(u32 pos_ms) {
    u32 n = g_lyr.cue_count;
    if (n == 0u)
        return 0;
    if (pos_ms < g_lyr.u.cues[0].ts_ms)
        return 0;
    u32 lo = 0u;
    u32 hi = n;
    while (lo + 1u < hi) {
        u32 mid = lo + ((hi - lo) >> 1);
        if (g_lyr.u.cues[mid].ts_ms <= pos_ms)
            lo = mid;
        else
            hi = mid;
    }
    return (s16)lo;
}

static void lyr_clear_payload(void) {
    g_lyr.active_cue = 0;
    g_lyr.preview_cue = 0;
    g_lyr.cue_count = 0u;
    g_lyr.vline_count = 0u;
    g_lyr.top_vline = 0u;
    g_lyr.text_len = 0u;
    g_lyr.mode = LYR_NONE;
    g_lyr.preview_active = 0u;
    g_lyr.wrapped_ready = 0u;
    g_lyr.wheel_accum = 0;
    g_lyr.text_buf[0] = '\0';
}

u32 lyrics_ensure_loaded(u8 *ui, u8 *trk, int allow_spinup) {
    if (g_lyr.lazy_open_state == 1u && g_lyr.lazy_fd != -1)
        lyr_vfs_close(g_lyr.lazy_fd);
    g_lyr.lazy_fd = -1;
    g_lyr.lazy_open_state = 0u;

    if (!lyr_is_valid_track(trk)) {
        g_lyr.track_ptr = 0u;
        g_lyr.io_err = 0u;
        g_lyr.io_retries = 0u;
        lyr_clear_payload();
        return LYR_NONE;
    }
    if ((u32)trk == g_lyr.track_ptr)
        return (u32)g_lyr.mode;

    u8 *audio = lyr_get_audio(ui);
    u8 *trch = lyr_get_matching_trch(audio, trk);
    if (!allow_spinup && (lyr_transition_unsettled(audio) ||
        (trch == (u8 *)0 && CALL(FW_A_0006B470, int (*)(void))() == 0)))
        return (u32)g_lyr.mode;

    u8 *query = ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
    u8 *lock = query ? (u8 *)WORD(query, 0xA70u) : (u8 *)0;
    int path_ok = 0;

    /* Hydrate lazy Track* metadata BEFORE acquiring FW_DB_LOCK (0x0A6D2C acquires stream locks inside 'lpdt'). */
    if (BYTE(trk, 0x12u) != 1u)
        (void)CALL(FW_A_000A6D2C, int (*)(u8 *, int))(trk, 0);

    lyr_zero_bytes(&g_lyr_io.px, sizeof(g_lyr_io.px));
    g_lyr_io.px.drive = -1;

    if (lock)
        CALL(FW_A_00093A78, void (*)(u8 *))(lock);
    if (BYTE(trk, 0x12u) == 1u &&
        (BYTE(trk + 0xB0u, 0x25u) != 0u || BYTE(trk + 0xB0u, 0u) != 0u)) {
        if (CALL(FW_A_000D57E8, int (*)(const void *, void *))(trk + 0xB0u, &g_lyr_io.px) == 0 &&
            g_lyr_io.px.drive >= 0 && g_lyr_io.px.path[0] != '\0')
            path_ok = 1;
    }
    u32 trk_fsize = WORD(trk, 0x70u);
    if (lock)
        CALL(FW_A_000D8170, void (*)(u8 *))(lock);

    trch = lyr_get_matching_trch(audio, trk);
    if (!path_ok && trch != (u8 *)0) {
        const u8 *src = trch + 0x3Cu;
        u8 *dst = (u8 *)&g_lyr_io.px;
        for (u32 k = 0u; k < (u32)sizeof(g_lyr_io.px); ++k)
            dst[k] = src[k];
        if (g_lyr_io.px.drive >= 0 && g_lyr_io.px.path[0] != '\0')
            path_ok = 1;
    }

    lyr_clear_payload();
    g_lyr.io_err = 0u;

    if (trch != (u8 *)0) {
        u32 trch_sz = WORD(trch, 0x1Cu);
        g_lyr.active_trch = trch;
        g_lyr.fallback_sz = (trch_sz != 0u) ? trch_sz : trk_fsize;
        g_lyr.lazy_fd = -1;
        g_lyr.lazy_open_state = path_ok ? 0u : 2u;
        g_lyr.pm_held = 0u;
        g_lyr.mode = (u8)lyrics_load_fd(LYR_FD_TRCH);
        if (g_lyr.lazy_open_state == 1u && g_lyr.lazy_fd != -1)
            lyr_vfs_close(g_lyr.lazy_fd);
        if (g_lyr.pm_held)
            CALL(FW_A_0004BB8C, int (*)(u32, u32))(3u, 0u);
        g_lyr.active_trch = (const u8 *)0;
        g_lyr.fallback_sz = 0u;
        g_lyr.lazy_fd = -1;
        g_lyr.lazy_open_state = 0u;
        g_lyr.pm_held = 0u;
    } else if (path_ok) {
        CALL(FW_A_0004BC5C, int (*)(u32, u32))(3u, 0u);
        int fd = lyr_vfs_open_ro(&g_lyr_io.px);
        if (fd != -1) {
            g_lyr.mode = (u8)lyrics_load_fd(fd);
            lyr_vfs_close(fd);
        }
        CALL(FW_A_0004BB8C, int (*)(u32, u32))(3u, 0u);
    }

    if (g_lyr.mode == LYR_NONE && g_lyr.io_err != 0u && g_lyr.io_retries < 3u) {
        g_lyr.io_retries++;
        g_lyr.track_ptr = 0u;
    } else {
        g_lyr.io_retries = 0u;
        g_lyr.track_ptr = (u32)trk;
    }
    return (u32)g_lyr.mode;
}

static void lyr_sync_after_load(u8 *audio) {
    if (g_lyr.mode == LYR_SYNCED) {
        g_lyr.active_cue = lyr_find_cue_for_ms(lyr_get_playback_ms(audio));
        g_lyr.preview_cue = g_lyr.active_cue;
    } else {
        g_lyr.active_cue = 0;
        g_lyr.preview_cue = 0;
    }
}

static void lyrics_request_exit_np(void) {
    lyr_stop_timer();
    g_lyr.visible = 0u;
    g_lyr.preview_active = 0u;
    modal_mask_clear(BIT_LYRICS);
    CALL(FW_A_0008C664, int (*)(u32, void *))(LYR_CMD_EXIT_NP, (void *)0);
}

void lyrics_on_progress_tick(u8 *ui) {
    if (g_lyr.visible == 0u)
        return;
    if (!ui)
        ui = lyr_get_ui();
    if (!ui || !lyr_is_enabled(ui))
        return;
    if (lyr_is_locked())
        return;

    u8 *audio = lyr_get_audio(ui);
    u8 *audible = lyrics_get_audible_track(audio);
    if (!audible) {
        g_lyr.track_ptr = 0u;
        lyr_clear_payload();
        lyrics_request_exit_np();
        return;
    }
    if (lyr_transition_unsettled(audio))
        return;
    if ((u32)audible == g_lyr.track_ptr) {
        if (g_lyr.mode == LYR_NONE)
            lyrics_request_exit_np();
        return;
    }

    if (g_lyr.track_ptr != 0u)
        g_lyr.io_retries = 0u;
    (void)lyrics_ensure_loaded(ui, audible, 1);
    if (g_lyr.track_ptr == 0u)
        return;
    if (g_lyr.mode == LYR_NONE) {
        lyrics_request_exit_np();
        return;
    }
    lyr_sync_after_load(audio);
    lyr_invalidate(lyr_renderer());
}

/* ---- Wheel Scroll, Clicker Parity, ScriptVM Dispatch & UI Event Handlers ---- */

static int lyr_extract_wheel_delta(void *event, short *out_delta) {
    if (!event || !out_delta)
        return 0;
    if (WORD(event, 4u) == TAG_WHEEL && BYTE(event, 0u) != 2u) {
        *out_delta = (short)CALL(FW_A_0008A5BC, i32 (*)(void *))(event);
        return 1;
    }
    return CALL(FW_A_0008DBF8, int (*)(void *, short *))(event, out_delta);
}

static int lyr_scroll_step(i32 delta) {
    if (delta == 0)
        return 0;
    i32 unit = (delta > 0) ? 1 : -1;
    i32 acc = (i32)g_lyr.wheel_accum;
    if ((acc > 0 && unit < 0) || (acc < 0 && unit > 0))
        acc = 0;
    acc += unit;
    if (acc > -LYR_WHEEL_DIV && acc < LYR_WHEEL_DIV) {
        g_lyr.wheel_accum = (signed char)acc;
        if (g_lyr.mode == LYR_SYNCED && g_lyr.preview_active != 0u)
            g_lyr.preview_start_us = CALL(FW_A_0008385C, u32 (*)(void))();
        return 0;
    }
    i32 step = (acc >= LYR_WHEEL_DIV) ? 1 : -1;
    g_lyr.wheel_accum = 0;

    if (g_lyr.mode == LYR_SYNCED) {
        if (g_lyr.cue_count == 0u)
            return 0;
        i32 cur = g_lyr.preview_active ? (i32)g_lyr.preview_cue : (i32)g_lyr.active_cue;
        i32 nxt = cur + step;
        i32 max_idx = (i32)g_lyr.cue_count - 1;
        if (nxt < 0) nxt = 0;
        if (nxt > max_idx) nxt = max_idx;
        if (nxt == cur) {
            if (g_lyr.preview_active)
                g_lyr.preview_start_us = CALL(FW_A_0008385C, u32 (*)(void))();
            return 0;
        }
        g_lyr.preview_start_us = CALL(FW_A_0008385C, u32 (*)(void))();
        g_lyr.preview_active = 1u;
        g_lyr.preview_cue = (s16)nxt;
        CALL(FW_UI_CLICKER_TICK, void (*)(u32))(1u);
        return 1;
    }
    if (g_lyr.mode == LYR_UNSYNCED && g_lyr.wrapped_ready) {
        u32 max_top = (g_lyr.vline_count > 6u) ? (u32)(g_lyr.vline_count - 6u) : 0u;
        i32 old_top = (i32)g_lyr.top_vline;
        i32 nxt = old_top + step;
        if (nxt < 0) nxt = 0;
        if ((u32)nxt > max_top) nxt = (i32)max_top;
        g_lyr.top_vline = (u16)nxt;
        if (nxt == old_top)
            return 0;
        CALL(FW_UI_CLICKER_TICK, void (*)(u32))(1u);
        return 1;
    }
    return 0;
}

static int lyr_next_dispatch(u32 command, void *event) {
#ifdef LYRICS_NEXT_DISP_SCREEN_LOCK
    return screen_lock_dispatch(command, event);
#elif defined(LYRICS_NEXT_DISP_STOPWATCH)
    return stopwatch_dispatch(command, event);
#elif defined(LYRICS_NEXT_DISP_POMODORO)
    return pomo_dispatch(command, event);
#else
    return CALL(FW_A_00097B98, int (*)(u32, void *))(command, event);
#endif
}

u32 lyrics_try_prepare(u8 *settings) {
    u8 *ui = lyr_get_ui();
    u8 *prefs = lyr_get_prefs(ui);
    if (!prefs && settings) {
        u8 *bridge = (u8 *)WORD(settings, 0x58u);
        prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    }
    if (!ui || (prefs && (BYTE(prefs, PREFS_LYR_OFF) & PREFS_LYR_MASK) != 0u))
        return STOCK_STR_OFF;
    u8 *audio = lyr_get_audio(ui);
    if (!audio && prefs)
        audio = (u8 *)WORD(prefs, 0x04u);
    u8 *audible = lyrics_get_audible_track(audio);
    if (!audible || lyrics_ensure_loaded(ui, audible, 1) == LYR_NONE)
        return STOCK_STR_OFF;
    return STOCK_STR_ON;
}

void lyrics_on_sleep(void) {
    if (g_lyr.visible != 0u && g_lyr.track_ptr != 0u && g_lyr.mode != LYR_NONE) {
        g_lyr.pad0 = (u8)(LYR_PAD_RESUME_SLEEP |
                          (g_lyr.preview_active ? LYR_PAD_SAVED_PREVIEW : 0u));
        lyr_stop_timer();
    } else {
        g_lyr.pad0 = 0u;
    }
}

u32 lyrics_wake_keep(u8 *settings) {
    u8 *ui = lyr_get_ui();
    u8 *prefs = lyr_get_prefs(ui);
    if (!prefs && settings) {
        u8 *bridge = (u8 *)WORD(settings, 0x58u);
        prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    }
    u8 *audio = lyr_get_audio(ui);
    if (!audio && prefs)
        audio = (u8 *)WORD(prefs, 0x04u);
    u8 *audible = lyrics_get_audible_track(audio);
    if ((g_lyr.pad0 & LYR_PAD_RESUME_SLEEP) != 0u &&
        ui && (!prefs || (BYTE(prefs, PREFS_LYR_OFF) & PREFS_LYR_MASK) == 0u) &&
        audible != (u8 *)0 && (u32)audible == g_lyr.track_ptr &&
        g_lyr.mode != LYR_NONE) {
        if (lyr_is_locked() != 0u) {
            lyr_stop_timer();
            g_lyr.visible = 0u;
            modal_mask_clear(BIT_LYRICS);
            return STOCK_STR_ON;
        }
        u8 saved = g_lyr.pad0;
        void *owner = lyr_renderer();
        g_lyr.pad0 = 0u;
        g_lyr.preview_active = (saved & LYR_PAD_SAVED_PREVIEW) ? 1u : 0u;
        if (g_lyr.preview_active && g_lyr.mode == LYR_SYNCED)
            g_lyr.preview_start_us = CALL(FW_A_0008385C, u32 (*)(void))();
        if (g_lyr.mode == LYR_SYNCED)
            g_lyr.active_cue = lyr_find_cue_for_ms(lyr_get_playback_ms(audio));
        g_lyr.visible = 1u;
        modal_mask_set(BIT_LYRICS);
        lyr_arm_timer_ms(owner, 200u);
        lyr_invalidate(owner);
        return STOCK_STR_ON;
    }
    g_lyr.pad0 = 0u;
    lyr_stop_timer();
    g_lyr.visible = 0u;
    g_lyr.preview_active = 0u;
    if (!audible) {
        g_lyr.track_ptr = 0u;
        g_lyr.mode = LYR_NONE;
        g_lyr.wrapped_ready = 0u;
    }
    modal_mask_clear(BIT_LYRICS);
    return STOCK_STR_OFF;
}

void lyrics_on_disk_mode(void) {
    lyr_stop_timer();
    if (g_lyr.lazy_open_state == 1u && g_lyr.lazy_fd != -1)
        lyr_vfs_close(g_lyr.lazy_fd);
    g_lyr.lazy_fd = -1;
    g_lyr.lazy_open_state = 0u;
    g_lyr.io_err = 0u;
    g_lyr.io_retries = 0u;
    g_lyr.active_trch = (const u8 *)0;
    g_lyr.visible = 0u;
    g_lyr.track_ptr = 0u;
    g_lyr.mode = LYR_NONE;
    g_lyr.preview_active = 0u;
    g_lyr.wrapped_ready = 0u;
    g_lyr.wheel_accum = 0;
    g_lyr.pad0 = 0u;
    modal_mask_clear(BIT_LYRICS);
}

int lyrics_dispatch(u32 command, void *event) {
    if (command == LYR_CMD_TRY_ENTER) {
        if (lyrics_try_prepare((u8 *)0) != STOCK_STR_ON)
            return lyr_next_dispatch(LYR_CMD_SKIP_TO_NP, event);
        return lyr_next_dispatch(LYR_CMD_PUSH_INSTANT, event);
    }
    if (command == LYR_CMD_LEAVE || command == LYR_CMD_EXIT_NP || command == LYR_CMD_EXIT_MENU) {
        lyr_stop_timer();
        g_lyr.visible = 0u;
        g_lyr.preview_active = 0u;
        g_lyr.wheel_accum = 0;
        if (command != LYR_CMD_LEAVE || lyr_is_locked() == 0u)
            g_lyr.pad0 = 0u;
        modal_mask_clear(BIT_LYRICS);
        return lyr_next_dispatch(command, event);
    }
    if (command == LYR_CMD_WHEEL) {
        short delta = 0;
        if (!lyr_is_locked() && lyr_extract_wheel_delta(event, &delta) &&
            delta != 0 && lyr_scroll_step((i32)delta)) {
            lyr_invalidate(lyr_renderer());
        }
        return 1;
    }

    int result = lyr_next_dispatch(command, event);
    if (command == LYR_CMD_SCREEN && result) {
        u8 *ui = lyr_get_ui();
        u8 *audio = lyr_get_audio(ui);
        u8 *audible = lyrics_get_audible_track(audio);
        void *owner = lyr_renderer();
        g_lyr.visible = 1u;
        modal_mask_set(BIT_LYRICS);
        g_lyr.wheel_accum = 0;
        if ((g_lyr.pad0 & LYR_PAD_RESUME_SLEEP) != 0u &&
            audible != (u8 *)0 && (u32)audible == g_lyr.track_ptr &&
            g_lyr.mode != LYR_NONE) {
            u8 saved = g_lyr.pad0;
            g_lyr.pad0 = 0u;
            g_lyr.preview_active = (saved & LYR_PAD_SAVED_PREVIEW) ? 1u : 0u;
            if (g_lyr.preview_active && g_lyr.mode == LYR_SYNCED)
                g_lyr.preview_start_us = CALL(FW_A_0008385C, u32 (*)(void))();
            if (g_lyr.mode == LYR_SYNCED)
                g_lyr.active_cue = lyr_find_cue_for_ms(lyr_get_playback_ms(audio));
        } else {
            g_lyr.pad0 = 0u;
            g_lyr.preview_active = 0u;
            lyr_sync_after_load(audio);
        }
        lyr_arm_timer_ms(owner, 200u);
        lyr_invalidate(owner);
    }
    return result;
}

int lyrics_ui_event(void *owner, void *event) {
    if (event && WORD(event, 4u) == TAG_TIME && PTR(event, 8u) == g_lyr.ui_timer) {
        g_lyr.timer_active = 0u;
        if (!g_lyr.visible) {
            lyr_stop_timer();
            modal_mask_clear(BIT_LYRICS);
            return 1;
        }
        if (lyr_is_locked()) {
            lyr_arm_timer_ms(owner, 200u);
            return 1;
        }

        u8 *ui = lyr_get_ui();
        u8 *audio = lyr_get_audio(ui);
        u8 *audible = lyrics_get_audible_track(audio);
        int changed = 0;

        if (!audible) {
            g_lyr.track_ptr = 0u;
            lyr_clear_payload();
            lyrics_request_exit_np();
            return 1;
        }

        if ((u32)audible != g_lyr.track_ptr) {
            if (lyr_transition_unsettled(audio)) {
                lyr_arm_timer_ms(owner, 200u);
                return 1;
            }
            if (g_lyr.track_ptr != 0u)
                g_lyr.io_retries = 0u;
            (void)lyrics_ensure_loaded(ui, audible, 1);
            if (g_lyr.track_ptr == 0u) {
                lyr_arm_timer_ms(owner, 200u);
                return 1;
            }
            if (g_lyr.mode == LYR_NONE) {
                lyrics_request_exit_np();
                return 1;
            }
            lyr_sync_after_load(audio);
            changed = 1;
        } else if (!lyr_transition_unsettled(audio) && g_lyr.mode == LYR_NONE) {
            lyrics_request_exit_np();
            return 1;
        }

        if (g_lyr.mode == LYR_SYNCED) {
            s16 new_act = lyr_find_cue_for_ms(lyr_get_playback_ms(audio));
            if (new_act != g_lyr.active_cue) {
                g_lyr.active_cue = new_act;
                if (!g_lyr.preview_active)
                    changed = 1;
            }
            if (g_lyr.preview_active) {
                u32 now_us = CALL(FW_A_0008385C, u32 (*)(void))();
                if ((u32)(now_us - g_lyr.preview_start_us) >= LYR_PREVIEW_US) {
                    g_lyr.preview_active = 0u;
                    g_lyr.preview_cue = g_lyr.active_cue;
                    changed = 1;
                }
            }
        }

        if (changed)
            lyr_invalidate(owner);
        lyr_arm_timer_ms(owner, 200u);
        return 1;
    }

    if (g_lyr.visible != 0u && !lyr_is_locked() && event && WORD(event, 4u) == TAG_WHEEL) {
        short delta = 0;
        if (lyr_extract_wheel_delta(event, &delta) && delta != 0 && lyr_scroll_step((i32)delta))
            lyr_invalidate(owner);
        return 1;
    }

#ifdef LYRICS_NEXT_UI_SCREEN_LOCK
    return screen_lock_ui_event(owner, event);
#elif defined(LYRICS_NEXT_UI_STOPWATCH)
    return stopwatch_ui_event(owner, event);
#elif defined(LYRICS_NEXT_UI_POMODORO)
    return pomo_ui_event(owner, event);
#elif defined(LYRICS_NEXT_UI_UP_NEXT)
    if (up_next_ui_event(owner, event))
        return 1;
    return CALL(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#else
    return CALL(FW_A_0007C954, int (*)(void *, void *))(owner, event);
#endif
}

/* ---- Dual-Mode 138x91 GrafPort Renderer (Espy 10B & Espy 10 only) ---- */

static u32 lyr_utf8_char_len(const char *s) {
    u8 b = (u8)s[0];
    if (b == 0u) return 0u;
    if (b < 0x80u) return 1u;
    if ((b & 0xE0u) == 0xC0u && s[1]) return 2u;
    if ((b & 0xF0u) == 0xE0u && s[1] && s[2]) return 3u;
    return 1u;
}

typedef struct {
    u16 off;
    u8  len;
} lyr_span_t;

static u32 lyr_wrap_span(void *ctx, const char *s, u32 len, i32 max_w, lyr_span_t *out, u32 max_rows) {
    char tmp[128];
    u32 rows = 0u;
    u32 pos = 0u;

    if (len == 0u) {
        if (max_rows > 0u) {
            out[0].off = 0u;
            out[0].len = 0u;
            return 1u;
        }
        return 0u;
    }

    while (pos < len && rows < max_rows) {
        while (pos < len && s[pos] == ' ' && rows > 0u)
            ++pos;
        if (pos >= len)
            break;

        u32 start = pos;
        u32 cur = pos;
        u32 last_space = start;
        u32 fit_end = start;
        int broke_line = 0;

        while (cur < len) {
            if (s[cur] == '\n') {
                fit_end = cur;
                cur += 1u;
                broke_line = 1;
                break;
            }
            u32 clen = lyr_utf8_char_len(s + cur);
            if (clen == 0u || cur + clen > len || (cur - start + clen) >= sizeof(tmp))
                break;

            u32 next_cur = cur + clen;
            u32 tlen = next_cur - start;
            for (u32 k = 0u; k < tlen; ++k)
                tmp[k] = s[start + k];
            tmp[tlen] = '\0';

            i32 w = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, tmp);
            if (w <= max_w) {
                fit_end = next_cur;
                if (s[cur] == ' ')
                    last_space = cur;
                cur = next_cur;
            } else {
                if (last_space > start) {
                    fit_end = last_space;
                    cur = last_space + 1u;
                } else if (fit_end > start) {
                    cur = fit_end;
                } else {
                    fit_end = next_cur;
                    cur = next_cur;
                }
                broke_line = 1;
                break;
            }
        }

        if (!broke_line && cur < len && cur == fit_end) {
            /* Hit sizeof(tmp) buffer limit cleanly on a codepoint boundary */
        }

        u32 seg_len = fit_end - start;
        while (seg_len > 0u && s[start + seg_len - 1u] == ' ' && cur > fit_end)
            --seg_len;
        out[rows].off = (u16)start;
        out[rows].len = (u8)seg_len;
        ++rows;
        pos = cur;
    }
    return rows;
}

static void lyr_ensure_vlines(void *view, void *ctx, const u32 *style_reg, u8 *align_out) {
    if (g_lyr.wrapped_ready || g_lyr.mode != LYR_UNSYNCED)
        return;

    CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_reg, ctx, align_out);

    const char *base = g_lyr.text_buf;
    u32 total = g_lyr.text_len;
    u32 p = 0u;
    u32 nv = 0u;

    while (p < total && nv < LYR_MAX_VLINES) {
        u32 nl = p;
        while (nl < total && base[nl] != '\n')
            ++nl;
        u32 seg_len = nl - p;
        if (seg_len == 0u) {
            g_lyr.u.vlines.off[nv] = (u16)p;
            g_lyr.u.vlines.len[nv] = 0u;
            ++nv;
        } else {
            lyr_span_t spans[16];
            u32 rem_off = p;
            while (rem_off < nl && nv < LYR_MAX_VLINES) {
                u32 chunk = nl - rem_off;
                u32 nr = lyr_wrap_span(ctx, base + rem_off, chunk, 128, spans, 16u);
                if (nr == 0u)
                    break;
                for (u32 r = 0u; r < nr && nv < LYR_MAX_VLINES; ++r) {
                    g_lyr.u.vlines.off[nv] = (u16)(rem_off + spans[r].off);
                    g_lyr.u.vlines.len[nv] = spans[r].len;
                    ++nv;
                }
                u32 adv = (u32)spans[nr - 1u].off + (u32)spans[nr - 1u].len;
                while (rem_off + adv < nl && base[rem_off + adv] == ' ')
                    ++adv;
                if (adv == 0u)
                    break;
                rem_off += adv;
            }
        }
        p = (nl < total) ? (nl + 1u) : total;
    }

    g_lyr.vline_count = (u16)nv;
    g_lyr.wrapped_ready = 1u;
}

static void lyr_fill_box(void *ctx, i32 top, i32 left, i32 bottom, i32 right) {
    if (top >= bottom || left >= right)
        return;
    i32 rect[4] = {top, left, bottom, right};
    CALL(FW_A_0009F054, void (*)(void *, const i32 *))(ctx, rect);
}

static void lyr_draw_centered_slice(void *ctx, const char *s, u32 len, i32 baseline, i32 max_w, u32 align) {
    char tmp[128];
    if (len == 0u)
        return;
    if (len >= sizeof(tmp))
        len = sizeof(tmp) - 1u;
    for (u32 i = 0u; i < len; ++i)
        tmp[i] = s[i];
    tmp[len] = '\0';
    i32 w = CALL(FW_A_000962A0, i32 (*)(void *, const char *))(ctx, tmp);
    i32 x = (138 - w) >> 1;
    if (x < 4)
        x = 4;
    i32 clip_w = (w > max_w) ? max_w : (134 - x);
    if (clip_w <= 0)
        return;
    CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, x, baseline);
    CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, tmp, clip_w, align);
}

static void lyr_draw_scrollbar(void *ctx, u32 pos, u32 max_pos, u32 thumb_h, u32 grey, u32 black) {
    if (thumb_h < 8u)
        thumb_h = 8u;
    if (thumb_h > 84u)
        thumb_h = 84u;
    u32 thumb_y = 3u;
    if (max_pos > 0u)
        thumb_y += lyrics_udiv((84u - thumb_h) * pos, max_pos);
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &grey);
    lyr_fill_box(ctx, 3, 135, 87, 137);
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);
    lyr_fill_box(ctx, (i32)thumb_y, 135, (i32)(thumb_y + thumb_h), 137);
}

static u32 lyr_cstr_len(const char *s) {
    u32 n = 0u;
    while (s[n])
        ++n;
    return n;
}

void lyrics_paint(void *view) {
    static const u32 style_espy10b[4] = {0x252Fu, 10u, 0u, 1u};
    static const u32 style_espy10[4]  = {0x252Fu, 10u, 0u, 0u};
    u32 white = 0x00FFFFFFu;
    u32 grey  = 0x00AAAAAAu;
    u32 dgrey = 0x00555555u;
    u32 black = 0x00000000u;
    u8 align = 0u;
    u32 ctx[17];

    if (lyr_is_locked())
        return;

    if ((g_lyr.pad0 & LYR_PAD_RESUME_SLEEP) != 0u) {
        u8 saved = g_lyr.pad0;
        g_lyr.pad0 = 0u;
        g_lyr.preview_active = (saved & LYR_PAD_SAVED_PREVIEW) ? 1u : 0u;
        if (g_lyr.preview_active && g_lyr.mode == LYR_SYNCED)
            g_lyr.preview_start_us = CALL(FW_A_0008385C, u32 (*)(void))();
        g_lyr.visible = 1u;
        modal_mask_set(BIT_LYRICS);
    }
    if (g_lyr.visible != 0u && !g_lyr.timer_active)
        lyr_arm_timer_ms(lyr_renderer(), 200u);

    CALL(FW_A_000EEF50, void *(*)(void *))(ctx);
    CALL(FW_A_00064644, void (*)(void *, void *))(view, ctx);
    CALL(FW_A_000C4AA8, void (*)(void *, i32))(ctx, 0);

    /* Clear 138x91 content area (screen y = 19..109; y = 18 hairline preserved). */
    CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &white);
    lyr_fill_box(ctx, 0, 0, 91, 138);

    if (g_lyr.mode == LYR_SYNCED && g_lyr.cue_count > 0u) {
        s16 focus = g_lyr.preview_active ? g_lyr.preview_cue : g_lyr.active_cue;
        if (focus < 0) focus = 0;
        if (focus >= (s16)g_lyr.cue_count) focus = (s16)g_lyr.cue_count - 1;

        CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_espy10b, ctx, &align);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);

        const char *act_s = g_lyr.text_buf + g_lyr.u.cues[focus].text_off;
        lyr_span_t act_spans[3];
        u32 act_rows = lyr_wrap_span(ctx, act_s, lyr_cstr_len(act_s), 130, act_spans, 3u);
        if (act_rows == 0u)
            act_rows = 1u, act_spans[0].off = 0u, act_spans[0].len = 0u;
        i32 act_h = (i32)(act_rows * 13u);
        i32 act_top = (91 - act_h) >> 1;

        for (u32 r = 0u; r < act_rows; ++r) {
            i32 baseline = act_top + (i32)(r * 13u) + 11;
            lyr_draw_centered_slice(ctx, act_s + act_spans[r].off, act_spans[r].len, baseline, 130, (u32)align);
        }

        CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_espy10, ctx, &align);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &dgrey);

        /* Context cues above active verse */
        i32 cur_bot = act_top - 5;
        for (i32 c = (i32)focus - 1; c >= 0 && cur_bot >= 13; --c) {
            const char *cs = g_lyr.text_buf + g_lyr.u.cues[c].text_off;
            lyr_span_t cspans[4];
            u32 cr = lyr_wrap_span(ctx, cs, lyr_cstr_len(cs), 130, cspans, 4u);
            for (i32 r = (i32)cr - 1; r >= 0 && cur_bot >= 13; --r) {
                i32 baseline = cur_bot - 2;
                lyr_draw_centered_slice(ctx, cs + cspans[r].off, cspans[r].len, baseline, 130, (u32)align);
                cur_bot -= 13;
            }
            cur_bot -= 4;
        }

        /* Context cues below active verse */
        i32 cur_top = act_top + act_h + 5;
        for (i32 c = (i32)focus + 1; c < (i32)g_lyr.cue_count && cur_top + 13 <= 91; ++c) {
            const char *cs = g_lyr.text_buf + g_lyr.u.cues[c].text_off;
            lyr_span_t cspans[4];
            u32 cr = lyr_wrap_span(ctx, cs, lyr_cstr_len(cs), 130, cspans, 4u);
            for (u32 r = 0u; r < cr && cur_top + 13 <= 91; ++r) {
                i32 baseline = cur_top + 11;
                lyr_draw_centered_slice(ctx, cs + cspans[r].off, cspans[r].len, baseline, 130, (u32)align);
                cur_top += 13;
            }
            cur_top += 4;
        }

        if (g_lyr.preview_active && g_lyr.cue_count > 1u) {
            u32 thumb_h = lyrics_udiv(84u, (u32)g_lyr.cue_count);
            lyr_draw_scrollbar(ctx, (u32)focus, (u32)(g_lyr.cue_count - 1u), thumb_h, grey, black);
        }
    } else if (g_lyr.mode == LYR_UNSYNCED) {
        lyr_ensure_vlines(view, ctx, style_espy10, &align);
        u32 max_top = (g_lyr.vline_count > 6u) ? (u32)(g_lyr.vline_count - 6u) : 0u;
        if ((u32)g_lyr.top_vline > max_top)
            g_lyr.top_vline = (u16)max_top;

        CALL(FW_A_000C3DAC, void (*)(void *, const void *, void *, void *))(view, style_espy10, ctx, &align);
        CALL(FW_A_000C3DA4, void (*)(void *, const void *))(ctx, &black);

        char row[128];
        for (u32 r = 0u; r < 6u; ++r) {
            u32 idx = (u32)g_lyr.top_vline + r;
            if (idx >= g_lyr.vline_count)
                break;
            u32 slen = g_lyr.u.vlines.len[idx];
            if (slen == 0u)
                continue;
            if (slen >= sizeof(row))
                slen = sizeof(row) - 1u;
            const char *src = g_lyr.text_buf + g_lyr.u.vlines.off[idx];
            for (u32 k = 0u; k < slen; ++k)
                row[k] = src[k];
            row[slen] = '\0';
            i32 baseline = 14 + (i32)(r * 14u);
            CALL(FW_A_000978A0, void (*)(void *, i32, i32))(ctx, 4, baseline);
            CALL(FW_A_00058C18, void (*)(void *, const char *, i32, u32))(ctx, row, 128, (u32)align);
        }

        if (g_lyr.vline_count > 6u) {
            u32 thumb_h = lyrics_udiv(84u * 6u, (u32)g_lyr.vline_count);
            lyr_draw_scrollbar(ctx, (u32)g_lyr.top_vline, max_top, thumb_h, grey, black);
        }
    }

    CALL(FW_A_000F98A4, void (*)(void *, u32))(ctx, 0u);
}
