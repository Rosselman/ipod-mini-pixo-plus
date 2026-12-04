/* Live 1% header-bar battery percentage, shared zero-I2C engine integration,
 * targeted dirty-rect gate, and Settings toggle (prefs[0xB43]) for Mini 2G 1.4.1.
 */
#include "battery_pct.h"

static u8 *hb_prefs_from_ui(void *ui) {
    u8 *query;
    if (!ui)
        return (u8 *)0;
    query = (u8 *)WORD(ui, 0x1Cu);
    return query ? (u8 *)WORD(query, 0x00u) : (u8 *)0;
}

u32 header_battery_is_enabled(void *ui) {
    u8 *prefs = hb_prefs_from_ui(ui);
    return (prefs && prefs[0xB43u] != 0u) ? 1u : 0u;
}

u32 header_battery_select(void *ui, u32 view_id) {
    u32 ext_or_chg = 0u;
    u32 charge_st = 0u;
    u32 en = (view_id == 0x334Bu) ? 0u : header_battery_is_enabled(ui);
    u32 pct, step;

    batt_pct_get_state(ui, &ext_or_chg, &charge_st);
    if (ext_or_chg != 0u) {
        if (CALL(0x00067160u, u32 (*)(void *))(ui) != 0u)
            return 3u;
        if (!en) {
            if (charge_st == 2u)
                return 1u;
            if (charge_st == 3u)
                return 2u;
            return 0u;
        }
        pct = batt_pct_get_current(ui);
        if (charge_st == 3u || charge_st == 2u || (charge_st == 0u && pct >= 100u))
            return 23u;
        return 22u;
    }

    if (CALL(0x000D8C88u, u32 (*)(void *))(ui) != 0u)
        return 20u;
    pct = batt_pct_get_current(ui);
    if (en)
        return 21u;
    if (pct > 100u)
        pct = 100u;
    step = ((pct * 15u + 50u) * 41u) >> 12;
    if (step > 15u)
        step = 15u;
    return step + 4u;
}

void header_battery_update_all(void) {
    u32 *vec = (u32 *)0x1041F134u;
    int n = (int)vec[1];
    int i;
    for (i = 0; i < n; ++i) {
        u8 **slot = CALL(0x00060514u, u8 **(*)(void *, int))(vec, i);
        u8 *v = slot ? *slot : (u8 *)0;
        if (v) {
            u32 idx = CALL(0x0003BEB4u, u32 (*)(u8 *))(v);
            CALL(0x000C94C8u, void (*)(u8 *, u32))(v, idx);
        }
    }
}

u32 header_battery_poll_gate(void *ui) {
    u32 ext_pwr = 0u;
    u32 charge_st = 0u;
    u32 disp = batt_pct_poll_sample(ui, &ext_pwr);
    u32 en;
    u32 sig;

    batt_pct_get_state(ui, &ext_pwr, &charge_st);
    en = header_battery_is_enabled(ui);
    sig = 1u + ((en << 10) | ((charge_st & 3u) << 8) | (ext_pwr << 7) | (disp & 0x7Fu));

    if (ext_pwr == 0u && (*(volatile u8 *)0x10419796u) == 0u && sig == (u32)g_batt_state.last_sig)
        return 0u;

    g_batt_state.last_sig = (u16)sig;
    return 1u;
}

#ifdef HEADER_BATTERY_NEXT_ABOUT_BATTERY
u32 header_battery_about_show_row(u8 *settings) {
    u8 *bridge, *prefs;
    if (!settings)
        return 0x27A1u;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    return (prefs && prefs[0xB43u] != 0u) ? 0x27A2u : 0x27A1u;
}

void header_battery_sync_about(void *ui) {
    u8 *app = *(u8 *volatile *)0x10419D18u;
    u8 *top, *vm, *focus;
    u32 want_row, cur_cid;

    if (!app || BYTE(app, 0x108u) != 0u)
        return;
    top = (u8 *)WORD(app, 0x104u);
    if (!top || WORD(top, 0x08u) != ((1755u << 2) | 2u))
        return;
    vm = CALL(0x0006966Cu, u8 *(*)(void))();
    focus = vm ? (u8 *)WORD(vm, 0x24u) : (u8 *)0;
    if (!focus)
        return;

    want_row = header_battery_is_enabled(ui) ? 0u : 1u;
    cur_cid = (u32)HALF(focus, 0x1Cu);
    if (want_row != 0u && cur_cid == 0x61B5u) {
        CALL(0x000630ACu, void (*)(u8 *, u32))(vm, 0x2630u);
        CALL(0x0001BBACu, void (*)(u8 *, u32))(vm, 0x2633u);
    } else if (want_row == 0u && cur_cid == 0x2633u) {
        CALL(0x000630ACu, void (*)(u8 *, u32))(vm, 0x61B2u);
        CALL(0x0001BBACu, void (*)(u8 *, u32))(vm, 0x61B5u);
    }
}
#endif

void header_battery_format(void *ui, char *buf) {
    batt_pct_format_current(ui, buf);
}

u32 header_battery_set(u8 *settings, u32 tag, const unsigned short *value) {
    u8 *bridge, *prefs, *app, *ui;
    u32 cur, next;
    if (!settings || tag != 0x70724944u || !value)
        return 0u;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0u;
    cur = (prefs[0xB43u] != 0u) ? 1u : 0u;
    switch (*value) {
    case 0x27A1u: next = 1u; break;
    case 0x27A2u: next = 0u; break;
    case 0x283Fu: next = cur ^ 1u; break;
    default: return 0u;
    }
    if (cur != next) {
        prefs[0xB43u] = (u8)next;
        CALL(0x000992B0u, void (*)(u8 *))(prefs);
        app = CALL(0x0006D27Cu, u8 *(*)(void))();
        ui = app ? (u8 *)WORD(app, 0x18u) : (u8 *)0;
        if (ui) {
            batt_pct_mark_skip_adc_once();
            CALL(0x00099D4Cu, void (*)(u8 *))(ui);
        }
    }
    return 1u;
}
