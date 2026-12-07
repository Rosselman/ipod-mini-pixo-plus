#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned int u32;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define BYTE(p, o) (*(volatile u8 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

#define SS_MICRO_MIN_MS     5000u
#define SS_SHORT_MAX_MS     30000u
#define SS_CAP_MS           240000u
#define SS_MAX_TICK_DELTA   5000u
#define SS_EOF_TAIL_MAX_MS  1500u
#define SS_RESTART_ZONE_MS  2000u

struct smart_scrobble_state {
    u32 tracked_item;        /* +0x00: PlaylistItem * (audio[0x2A8]) */
    u32 tracked_track;       /* +0x04: Track * (item[0x20]) */
    u32 last_pos_ms;         /* +0x08: last observed track-relative pos_ms */
    u32 listened_ms;         /* +0x0C: cumulative genuinely played ms in current pass */
    u32 max_pos_seen_ms;     /* +0x10: highest genuinely played pos_ms in current pass */
    u8  scrobbled_this_pass; /* +0x14: 1 once 0x047F0C(track, 1) committed this pass */
    u8  eof_suppress;        /* +0x15: latched across 0x0A2220 entry -> 0x0A22EC tail */
    u8  pad[2];              /* +0x16..0x17: explicit alignment padding (24B total) */
};

volatile struct smart_scrobble_state g_smart_scrobble;

static void ss_reset_pass(void) {
    /* CRITICAL: NEVER touch g_smart_scrobble.eof_suppress here! */
    g_smart_scrobble.tracked_item = 0u;
    g_smart_scrobble.tracked_track = 0u;
    g_smart_scrobble.last_pos_ms = 0u;
    g_smart_scrobble.listened_ms = 0u;
    g_smart_scrobble.max_pos_seen_ms = 0u;
    g_smart_scrobble.scrobbled_this_pass = 0u;
}

static void ss_start_tracking(u8 *item, u8 *track, u32 rel_pos) {
    /* CRITICAL: NEVER touch g_smart_scrobble.eof_suppress here! */
    g_smart_scrobble.tracked_item = (u32)item;
    g_smart_scrobble.tracked_track = (u32)track;
    g_smart_scrobble.last_pos_ms = rel_pos;
    g_smart_scrobble.listened_ms = 0u;
    g_smart_scrobble.max_pos_seen_ms = rel_pos;
    g_smart_scrobble.scrobbled_this_pass = 0u;
}

static u32 ss_is_bypassed(u8 *track) {
    const char *path;
    u32 len;

    if (!track)
        return 1u;
    /* Stock Podcast (0x01), media_filter Audiobook (0x08), media_filter Podcast (0x10) */
    if ((BYTE(track, 0xA6u) & 0x19u) != 0u)
        return 1u;
    /* Audible .aa file_kind == 2 (set at 0x0A69EC) */
    if (BYTE(track, 0x12u) == 2u)
        return 1u;
    /* Duration-0 HTTP/SHRD live stream (0x08DE20) */
    if (CALL(FW_A_0008DE20, u32 (*)(u8 *))(track) != 0u)
        return 1u;
    /* Standalone .m4b/.aa path check when media_filter is disabled (0x015774 + 0x08CE88) */
    path = (const char *)(track + 0xB0u);
    if (path[0] != '\0') {
        len = CALL(FW_A_00015774, u32 (*)(const char *))(path);
        if (len > 3u && CALL(FW_A_0008CE88, u32 (*)(const char *, u32))(path, len) != 0u)
            return 1u;
    }
    return 0u;
}

static u32 ss_is_scrubbing(u8 *audio) {
    u8 *app;
    u8 *ui;

    if (WORD(audio, 0x29C0u) != 0u || BYTE(audio, 0x234u) != 0u)
        return 1u;
    app = CALL(FW_A_0006D27C, u8 *(*)(void))();
    if (app) {
        ui = (u8 *)WORD(app, 0x18u);
        if (ui && BYTE(ui, 0x190Au) != 0u)
            return 1u;
    }
    return 0u;
}

static void ss_get_bounds(u8 *audio, u8 *track, u32 *out_start, u32 *out_dur) {
    u32 raw_dur = WORD(audio, 0x2998u);
    u32 trk_dur = track ? WORD(track, 0x5Cu) : 0u;
    u32 start_ms = WORD(audio, 0x299Cu);
    u32 stop_ms = WORD(audio, 0x29A0u);
    u32 eff_dur;

    if (raw_dur == 0u || (trk_dur != 0u && raw_dur != trk_dur)) {
        raw_dur = trk_dur;
        start_ms = track ? WORD(track, 0x60u) : 0u;
        stop_ms = track ? WORD(track, 0x64u) : 0u;
    }
    if (stop_ms == 0u || stop_ms > raw_dur)
        stop_ms = raw_dur;
    if (start_ms >= stop_ms) {
        start_ms = 0u;
        eff_dur = raw_dur;
    } else {
        eff_dur = stop_ms - start_ms;
    }
    *out_start = start_ms;
    *out_dur = eff_dur;
}

static u32 ss_rel_pos(u32 raw_pos, u32 start_ms, u32 dur) {
    u32 rel = (raw_pos > start_ms) ? (raw_pos - start_ms) : 0u;
    if (dur != 0u && rel > dur)
        rel = dur;
    return rel;
}

static u32 ss_threshold_ms(u32 dur) {
    u32 half = dur >> 1;
    return (half < SS_CAP_MS) ? half : SS_CAP_MS;
}

void smart_scrobble_on_tick(u8 *audio) {
    u8 *item;
    u8 *track;
    u32 start_ms;
    u32 dur;
    u32 rel;
    u32 prev;

    if (!audio)
        return;
    if (WORD(audio, 0x2768u) != 1u || BYTE(audio, 0x29B0u) != 0u)
        return;

    item = (u8 *)WORD(audio, 0x2A8u);
    if (!item) {
        ss_reset_pass();
        return;
    }
    track = (u8 *)WORD(item, 0x20u);
    if (!track || ss_is_bypassed(track)) {
        ss_reset_pass();
        return;
    }

    ss_get_bounds(audio, track, &start_ms, &dur);
    rel = ss_rel_pos(WORD(audio, 0x2778u), start_ms, dur);

    if (g_smart_scrobble.tracked_item != (u32)item ||
        g_smart_scrobble.tracked_track != (u32)track) {
        ss_start_tracking(item, track, rel);
        return;
    }

    if (ss_is_scrubbing(audio)) {
        g_smart_scrobble.last_pos_ms = rel;
        return;
    }

    prev = g_smart_scrobble.last_pos_ms;
    if (rel > prev) {
        u32 delta = rel - prev;
        if (delta <= SS_MAX_TICK_DELTA) {
            g_smart_scrobble.listened_ms += delta;
            if (rel > g_smart_scrobble.max_pos_seen_ms)
                g_smart_scrobble.max_pos_seen_ms = rel;
        }
    }
    g_smart_scrobble.last_pos_ms = rel;

    if (dur > SS_SHORT_MAX_MS && g_smart_scrobble.scrobbled_this_pass == 0u) {
        if (g_smart_scrobble.listened_ms >= ss_threshold_ms(dur)) {
            g_smart_scrobble.scrobbled_this_pass = 1u;
            CALL(FW_A_00047F0C, void (*)(u8 *, u32))(track, 1u);
        }
    }
}

void smart_scrobble_on_eof_pre(u8 *audio) {
    u8 *item;
    u8 *track;
    u32 start_ms;
    u32 dur;
    u32 suppress = 0u;

    g_smart_scrobble.eof_suppress = 0u;

    if (!audio || BYTE(audio, 0x29D5u) != 0u)
        return;

    item = (u8 *)WORD(audio, 0x2A8u);
    if (!item) {
        ss_reset_pass();
        return;
    }
    track = (u8 *)WORD(item, 0x20u);
    if (!track || ss_is_bypassed(track)) {
        ss_reset_pass();
        return;
    }

    ss_get_bounds(audio, track, &start_ms, &dur);

    if (dur < SS_MICRO_MIN_MS) {
        ss_reset_pass();
        g_smart_scrobble.eof_suppress = 0u;
        return;
    }

    if (g_smart_scrobble.tracked_item == (u32)item &&
        g_smart_scrobble.tracked_track == (u32)track &&
        !ss_is_scrubbing(audio)) {
        u32 cur_raw = WORD(audio, 0x2778u);
        u8 *tply = CALL(FW_A_000A2540, u8 *(*)(u8 *))(audio);
        if (tply) {
            u32 live_raw = 0u;
            if (CALL(FW_A_000D51C0, u32 (*)(u8 *, u32 *))(tply, &live_raw) == 0u) {
                u32 seg_base = 0u;
                if (WORD(audio, 0x274Cu) != 0u)
                    seg_base = CALL(FW_A_000A235C, u32 (*)(u8 *))(audio);
                if (live_raw >= seg_base) {
                    u32 live_pos = live_raw - seg_base;
                    if (live_pos > cur_raw)
                        cur_raw = live_pos;
                }
            }
        }
        {
            u32 rel = ss_rel_pos(cur_raw, start_ms, dur);
            if (rel > g_smart_scrobble.last_pos_ms) {
                u32 delta = rel - g_smart_scrobble.last_pos_ms;
                if (delta <= SS_MAX_TICK_DELTA) {
                    g_smart_scrobble.listened_ms += delta;
                    if (rel > g_smart_scrobble.max_pos_seen_ms)
                        g_smart_scrobble.max_pos_seen_ms = rel;
                }
                g_smart_scrobble.last_pos_ms = rel;
            }
        }
        if (dur > g_smart_scrobble.last_pos_ms) {
            u32 tail = dur - g_smart_scrobble.last_pos_ms;
            if (tail <= SS_EOF_TAIL_MAX_MS) {
                g_smart_scrobble.listened_ms += tail;
                g_smart_scrobble.last_pos_ms = dur;
                if (dur > g_smart_scrobble.max_pos_seen_ms)
                    g_smart_scrobble.max_pos_seen_ms = dur;
            }
        }
    }

    if (dur <= SS_SHORT_MAX_MS) {
        if (g_smart_scrobble.tracked_item == (u32)item &&
            g_smart_scrobble.tracked_track == (u32)track &&
            g_smart_scrobble.listened_ms >= (dur >> 1)) {
            suppress = 0u;
        } else {
            suppress = 1u;
        }
    } else {
        if (g_smart_scrobble.scrobbled_this_pass != 0u) {
            suppress = 1u;
        } else if (g_smart_scrobble.tracked_item == (u32)item &&
                   g_smart_scrobble.tracked_track == (u32)track &&
                   g_smart_scrobble.listened_ms >= ss_threshold_ms(dur)) {
            suppress = 0u;
        } else {
            suppress = 1u;
        }
    }

    ss_reset_pass();
    g_smart_scrobble.eof_suppress = (u8)suppress;
}

void smart_scrobble_on_seek(u8 *audio, u32 seek_status) {
    u8 *item;
    u8 *track;
    u32 start_ms;
    u32 dur;
    u32 rel;

    if (!audio || seek_status != 0u)
        return;

    item = (u8 *)WORD(audio, 0x2A8u);
    if (!item) {
        ss_reset_pass();
        return;
    }
    track = (u8 *)WORD(item, 0x20u);
    if (!track || ss_is_bypassed(track)) {
        ss_reset_pass();
        return;
    }

    ss_get_bounds(audio, track, &start_ms, &dur);
    rel = ss_rel_pos(WORD(audio, 0x2778u), start_ms, dur);

    if (g_smart_scrobble.tracked_item != (u32)item ||
        g_smart_scrobble.tracked_track != (u32)track) {
        ss_start_tracking(item, track, rel);
        return;
    }

    if (rel <= SS_RESTART_ZONE_MS &&
        (g_smart_scrobble.max_pos_seen_ms > SS_RESTART_ZONE_MS ||
         g_smart_scrobble.scrobbled_this_pass != 0u)) {
        g_smart_scrobble.last_pos_ms = rel;
        g_smart_scrobble.listened_ms = 0u;
        g_smart_scrobble.max_pos_seen_ms = rel;
        g_smart_scrobble.scrobbled_this_pass = 0u;
        return;
    }

    g_smart_scrobble.last_pos_ms = rel;
}

void smart_scrobble_on_play_start(u8 *audio, u8 *item) {
    u8 *track;
    u32 start_ms;
    u32 dur;
    u32 rel;

    if (!audio)
        return;
    if (!item) {
        ss_reset_pass();
        return;
    }
    track = (u8 *)WORD(item, 0x20u);
    if (!track || ss_is_bypassed(track)) {
        ss_reset_pass();
        return;
    }

    ss_get_bounds(audio, track, &start_ms, &dur);
    rel = ss_rel_pos(WORD(audio, 0x2778u), start_ms, dur);

    if (g_smart_scrobble.tracked_item == (u32)item &&
        g_smart_scrobble.tracked_track == (u32)track) {
        if (rel <= SS_RESTART_ZONE_MS &&
            (g_smart_scrobble.max_pos_seen_ms > SS_RESTART_ZONE_MS ||
             g_smart_scrobble.scrobbled_this_pass != 0u)) {
            g_smart_scrobble.last_pos_ms = rel;
            g_smart_scrobble.listened_ms = 0u;
            g_smart_scrobble.max_pos_seen_ms = rel;
            g_smart_scrobble.scrobbled_this_pass = 0u;
        } else {
            g_smart_scrobble.last_pos_ms = rel;
        }
        return;
    }

    ss_start_tracking(item, track, rel);
}
