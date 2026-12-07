/* Contextual Podcast & Audiobook Now Playing actions and 2-state Repeat One for Mini 2G 1.4.1.
 * Called on the UI thread by Pixo selectors and Settings::set_property.
 * Zero writable globals, zero .bss/.data, single 512B stack buffer in actions_podcast.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(u16 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

#ifdef MEDIA_ACTIONS_WITH_OTG
extern int otg_album(u8 *ui, int operation);
#define NEXT_ALBUM otg_album
#else
extern int actions_album(u8 *ui, int row);
#define NEXT_ALBUM actions_album
#endif

static u8 *active_track(u8 *ui) {
    u8 *query, *prefs, *audio, *queue, *item;
    if (!ui || !(query = (u8 *)WORD(ui, 0x1c)) ||
        !(prefs = (u8 *)WORD(query, 0x00)))
        return 0;
    audio = (u8 *)WORD(prefs, 0x04);
    queue = (u8 *)WORD(query, 0x44);
    if (!audio || !queue || WORD(audio, 0x2a4) != (u32)queue)
        return 0;
    item = (u8 *)WORD(audio, 0x2a8);
    if (!item || WORD(item, 0x00) != (u32)queue || (item[0x1d] & 1))
        return 0;
    return (u8 *)WORD(item, 0x20);
}

static int actions_podcast(u8 *ui, int operation) {
    u8 *trk = active_track(ui);
    if (!trk)
        return 0;
    u8 *query = (u8 *)WORD(ui, 0x1c);
    u8 *prefs = (u8 *)WORD(query, 0x00);
    if (!WORD(query, 0xa7c) || !WORD(query, 0xa80))
        return 0;
    if (operation == -8)
        return CALL(FW_A_0006F044, u8 *(*)(u8 *))(query) != 0;
    if (operation != -9)
        return 0;

    u16 *album = (u16 *)(ui + 0x628);
    u16 copy[256];
    u32 len = album[0];
    if (len > 0 && len <= 255) {
        for (u32 i = 0; i <= len; ++i)
            copy[i] = album[i];
    } else {
        copy[0] = 0;
    }

    if (CALL(FW_A_000BFC14, int (*)(u8 *, int))(query, 0))
        return 0;
    if (CALL(FW_A_000BFCF4, int (*)(u8 *))(query))
        return 0;

    for (u32 offset = 0x1500; offset <= 0x1510; offset += 4)
        WORD(ui, offset) = (u32)-1;
    WORD(ui, 0x151c) = (u32)-1;
    for (u32 offset = 0x1824; offset <= 0x1838; offset += 4)
        WORD(ui, offset) = (u32)-1;
    ui[0x18a4] = 0;
    ui[0x18a5] = 0;

    CALL(FW_A_000DA7B4, void (*)(u8 *))(ui);
    u32 show_count = WORD(query, 0xaa8);
    u32 *show_ids = (u32 *)WORD(query, 0xaa4);
    int show_idx = -1;

    u8 *pl = (u8 *)WORD(query, 0x58);
    if (pl && WORD(pl, 0x24) && show_count > 0 && show_ids) {
        u8 *lock = (u8 *)WORD(query, 0xa70);
        if (lock)
            CALL(FW_A_00093A78, void (*)(u8 *))(lock);
        u32 n_ep = HALF((u8 *)WORD(pl, 0x24), 0x2e);
        for (u32 k = 0; k < n_ep; ++k) {
            u8 *ep = CALL(FW_A_0006B614, u8 *(*)(u8 *, int, int, u32))(pl, 1, 0, k);
            if (!ep || (ep[0x1d] & 1) || WORD(ep, 0x20) != (u32)trk)
                continue;
            u8 *parent = (u8 *)WORD(ep, 0x04);
            if (!parent)
                continue;
            u32 grp_id = WORD(parent, 0x28);
            for (u32 i = 0; i < show_count; ++i) {
                if (show_ids[i] == grp_id) {
                    show_idx = (int)i;
                    break;
                }
            }
            if (show_idx >= 0)
                break;
        }
        if (lock)
            CALL(FW_A_000D8170, void (*)(u8 *))(lock);
    }

    u16 *scratch = (u16 *)(query + 0x870);
    if (show_idx < 0 && copy[0] > 0 && show_count > 0 && show_ids) {
        for (u32 i = 0; i < show_count; ++i) {
            if (CALL(FW_A_0006BE34, int (*)(u8 *, u32, u16 *))(query, i, scratch) == 0 &&
                scratch[0] > 0 &&
                CALL(FW_A_00040CDC, int (*)(u8 *, u16 *, u32, u16 *, u32))(
                    prefs, scratch + 1, scratch[0], copy + 1, copy[0]) == 0) {
                show_idx = (int)i;
                break;
            }
        }
    }

    if (show_idx >= 0) {
        CALL(FW_A_000BFD90, int (*)(u8 *, int))(ui, show_idx);
        WORD(ui, 0x1500) = (u32)-1;
        CALL(FW_A_000D9AC0, void (*)(u8 *))(ui);
        return 2;
    }

    scratch[0] = 0;
    WORD(query, 0x6c) = (u32)-1;
    return 1;
}

int media_album(u8 *ui, int operation) {
    if (operation == -5) {
        u8 *trk = active_track(ui);
        u8 flags = trk ? trk[0xa6] : 0;
        if (flags & 0x11)
            return 0x6160;
        if (flags & 0x08)
            return 0x6163;
#ifdef MEDIA_ACTIONS_WITH_OTG
        return otg_album(ui, -5);
#else
        return 0x6100;
#endif
    }
    if (operation == -8 || operation == -9)
        return actions_podcast(ui, operation);
    return NEXT_ALBUM(ui, operation);
}

u32 repeat_one_set(u8 *settings, u32 tag, const u16 *value) {
    if (!settings || tag != 0x70724944u || !value)
        return 0;
    u8 *bridge = (u8 *)WORD(settings, 0x58);
    if (!bridge || !WORD(bridge, 0x00))
        return 0;
    u8 next;
    switch (*value) {
    case 0x27a1u:
        next = 1;
        break;
    case 0x27a2u:
        next = 0;
        break;
    case 0x283fu:
        next = (settings[0x1d] == 1) ? 0 : 1;
        break;
    default:
        return 0;
    }
    settings[0x1d] = next;
    CALL(FW_A_000C63FC, void (*)(u8 *, u32))(bridge, next);
    return 1;
}
