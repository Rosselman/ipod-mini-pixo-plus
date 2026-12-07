/* Podcast & Audiobook Skip Guard for Mini 2G 1.4.1.
 * Replaces short-press Next/Prev MediaUI selectors (0x1C7F34 / 0x1C7F38) for
 * audiobook/podcast tracks with a fixed-interval seek. Stock handlers are
 * tail-called for every non-matching case. Zero .bss/.data.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned int u32;
#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

#define STOCK_NEXT FW_A_00098E8C
#define STOCK_PREV FW_A_000A6FA0

static const u32 skip_ms[5] = {0u, 10000u, 15000u, 30000u, 60000u};

static void skip_guard_run(u8 *ui, u32 stock, u32 off, int is_next) {
    u8 *query, *prefs, *audio, *queue, *item, *track;
    u32 idx, delta_ms, pos, duration;
    void (*stock_fn)(u8 *) = (void (*)(u8 *))stock;

    if (!ui || !(query = (u8 *)WORD(ui, 0x1c)) ||
        !(prefs = (u8 *)WORD(query, 0x00)))
        goto fallback;
    audio = (u8 *)WORD(prefs, 0x04);
    queue = (u8 *)WORD(query, 0x44);
    if (!audio || !queue || WORD(audio, 0x2a4) != (u32)queue)
        goto fallback;
    item = (u8 *)WORD(audio, 0x2a8);
    if (!item || WORD(item, 0x00) != (u32)queue || (item[0x1d] & 1))
        goto fallback;
    track = (u8 *)WORD(item, 0x20);
    if (!track || (track[0xa6] & 0x19) == 0)
        goto fallback;

    idx = prefs[off];
    if (idx == 0 || idx >= 5)
        goto fallback;
    delta_ms = skip_ms[idx];

    if (!CALL(FW_A_000A1DA4, u32 (*)(u8 *))(audio))
        goto fallback;

    if (ui[0x190a])
        CALL(FW_A_0002DDB8, void (*)(u8 *))(ui);
    pos = CALL(FW_A_00069280, u32 (*)(u8 *))(query);
    duration = WORD(audio, 0x2998);

    if (is_next) {
        if (duration <= pos || (duration - pos) <= delta_ms)
            goto fallback;
        pos += delta_ms;
    } else {
        pos = (pos > delta_ms) ? (pos - delta_ms) : 0u;
    }
    CALL(FW_A_000C3660, int (*)(u8 *, u32))(query, pos);
    ui[0x191c] = 0;
    CALL(FW_A_000CAAE0, void (*)(u8 *))(ui);
    return;
fallback:
    stock_fn(ui);
}

void skip_guard_next(u8 *ui) { skip_guard_run(ui, STOCK_NEXT, 0xb42, 1); }
void skip_guard_prev(u8 *ui) { skip_guard_run(ui, STOCK_PREV, 0xb41, 0); }

u32 skip_guard_set(u8 *settings, u32 tag, u32 prop, const u32 *value) {
    u8 *bridge, *prefs;
    u32 off, cur, next, v;
    if (!settings || tag != 0x70724944u || !value)
        return 0;
    bridge = (u8 *)WORD(settings, 0x58);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00) : (u8 *)0;
    if (!prefs)
        return 0;
    off = (prop == 0x6178u) ? 0xB41u : 0xB42u;
    v = *value;
    if (v == 0x283Fu) {
        cur = prefs[off];
        if (cur >= 5u)
            cur = 0u;
        next = (cur < 4u) ? (cur + 1u) : 0u;
    } else if (v == 0x27A2u) {
        next = 0u;
    } else if (v >= 0x617Au && v <= 0x617Du) {
        next = v - 0x6179u;
    } else {
        return 0;
    }
    if (prefs[off] != next) {
        prefs[off] = (u8)next;
        CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
    }
    return 1;
}
