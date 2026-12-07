/* Live Playing Queue viewer, in-place track jump & safe queue editor for Mini 2G 1.4.1.
 * Zero .data, 20-byte .bss (g_up_next), zero memcpy/memset/div/libgcc/BLX/Thumb.
 */

#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int i32;

#define WORD(p, o)  (*(volatile u32 *)((u8 *)(p) + (o)))
#define SWORD(p, o) (*(volatile i32 *)((u8 *)(p) + (o)))
#define HALF(p, o)  (*(volatile u16 *)((u8 *)(p) + (o)))
#define BYTE(p, o)  (*(volatile u8 *)((u8 *)(p) + (o)))
#define CALL(a, t)  ((t)(a))

#define UN_PROP_LIST           0x000061F5u
#define UN_PROP_TITLE          0x000061F6u
#define UN_PROP_ICON           0x000061F7u

#define UN_BMAP_PLAYING        0x00003337u
#define UN_BMAP_PAUSED         0x00003338u

#define TAG_VMIN               0x564D696Eu /* 'VMin' */
#define TAG_VMAX               0x564D6178u /* 'VMax' */
#define TAG_VVAL               0x5656616Cu /* 'VVal' */
#define TAG_STR                0x53747220u /* 'Str ' */
#define TAG_BMAP               0x424D6170u /* 'BMap' */

#define UN_MAX_QUEUE           16384u
#define UN_SEL_CURRENT         0xFFFFFFFFu
#define UN_SEL_CLAMP           0xFFFFFFFEu
#define UN_TITLE_MAX_CHARS     120u

#define APP_SINGLETON_PTR      FW_A_10419D18
#define FW_EXIT_SCRUB          CALL(FW_A_0002DDB8, void (*)(u8 *))
#define FW_REMOVE_ITEM         CALL(FW_A_0004F610, int (*)(u8 *))
#define FW_INVALIDATE_SLOT     CALL(FW_A_00051AB8, void (*)(u8 *, u32))
#define FW_DYNAMIC_CAST        CALL(FW_A_0005B224, u8 *(*)(u8 *, u32))
#define FW_LOAD_BMAP           CALL(FW_A_000671F0, u32 (*)(u8 *, u32))
#define FW_PLAYBACK_STATE      CALL(FW_A_00069038, u32 (*)(u8 *))
#define FW_GET_VIEW_MGR        CALL(FW_A_0006966C, u8 *(*)(void))
#define FW_ITEM_AT             CALL(FW_A_0006B6C0, u8 *(*)(u8 *, u32, u32, u32))
#define FW_ITEM_INDEX          CALL(FW_A_0006EC8C, i32 (*)(u8 *, u32, u32))
#define FW_GET_STR_BY_ID       CALL(FW_A_000731C0, int (*)(u8 *, u32, u16 *))
#define FW_LIST_INVALIDATE     CALL(FW_A_0008C2DC, void (*)(u8 *))
#define FW_LIST_GET_SELECTED   CALL(FW_A_00092018, i32 (*)(u8 *))
#define FW_LINK_ITEM           CALL(FW_A_00092730, int (*)(u8 *, u32 *, u32))
#define FW_DB_LOCK             CALL(FW_A_00093A78, void (*)(u8 *))
#define FW_PLAY_ITEM           CALL(FW_A_000A2EC0, int (*)(u8 *, u8 *, u32))
#define FW_PLAYLIST_CHANGED    CALL(FW_A_000A4768, void (*)(u8 *))
#define FW_LIST_REVEAL_TOP     CALL(FW_A_000A5804, void (*)(u8 *, i32))
#define FW_UTF16_TO_SCRATCH    CALL(FW_A_000C4E74, void (*)(u8 *, const u16 *))
#define FW_BUILD_SHUFFLE       CALL(FW_A_000C996C, int (*)(u8 *, u8 *, u32))
#define FW_LIST_SELECT_NOTIFY  CALL(FW_A_000C9FB0, void (*)(u8 *, i32, i32))
#define FW_UNLINK_ITEM         CALL(FW_A_000D7F60, int (*)(u8 *, u32))
#define FW_DB_UNLOCK           CALL(FW_A_000D8170, void (*)(u8 *))
#define FW_MUSIC_UI_REFRESH    CALL(FW_A_000D9478, void (*)(u8 *))

extern u8 *play_next_detach_otg_queue(u8 *query, u8 *audio, u8 *otg, u8 *cur_item, u8 **out_cur);

#ifdef UP_NEXT_WITH_GAPLESS
extern volatile u32 gapless_handoff_state[];
#endif

typedef struct {
    u32 pending_sel;       /* +0x00: UN_SEL_CURRENT, UN_SEL_CLAMP, or explicit target row */
    u32 staged_row;        /* +0x04: row index staged at Hold-Center */
    const u8 *staged_item; /* +0x08: PlaylistItem * identity staged at Hold-Center */
    u32 last_total;        /* +0x0C: last queue count notified to ListView */
    u8 staged_valid;       /* +0x10: 1 when staged_item is valid */
    u8 pad[3];             /* +0x11..+0x13 */
} UpNextState;

_Static_assert(sizeof(UpNextState) == 20u, "UpNextState must be 20 bytes");

UpNextState g_up_next;

static u32 un_udiv(u32 num, u32 denom) {
    u32 q = 0u;
    u32 r = 0u;
    if (denom == 0u)
        return 0u;
    for (i32 bit = 31; bit >= 0; --bit) {
        r = (r << 1) | ((num >> (u32)bit) & 1u);
        if (r >= denom) {
            r -= denom;
            q |= (1u << (u32)bit);
        }
    }
    return q;
}

static void un_notify_prop(u8 *ui, u32 fourcc, u32 prop_id) {
    u32 vtbl = WORD(ui, 0x00u);
    u32 fn = vtbl + WORD(vtbl, 0x48u);
    CALL(fn, void (*)(u8 *, u32, u32))(ui, fourcc, prop_id);
}

static u8 *un_active_list_view(void) {
    u8 *vm = FW_GET_VIEW_MGR();
    if (!vm)
        return (u8 *)0;
    u8 *cur = (u8 *)WORD(vm, 0x24u);
    for (u32 hop = 0u; hop < 8u && cur; ++hop) {
        u8 *lv = FW_DYNAMIC_CAST(cur, 0x1700u);
        if (lv)
            return ((u32)HALF(lv, 0x1Cu) == UN_PROP_LIST) ? lv : (u8 *)0;
        u8 *cont = FW_DYNAMIC_CAST(cur, 0x1100u);
        if (!cont)
            break;
        u32 c_vt = WORD(cont, 0x00u);
        if (!c_vt)
            break;
        i32 child_off = SWORD((u8 *)c_vt, 0xE4u);
        cur = CALL(c_vt + (u32)child_off, u8 *(*)(u8 *, int, int))(cont, 1, 1);
    }
    return (u8 *)0;
}

static int un_resolve_queue(
    u8 *ui,
    u8 **out_query,
    u8 **out_app,
    u8 **out_audio,
    u8 **out_queue,
    u8 **out_q_root,
    u8 **out_cur_item
) {
    if (!ui)
        return 0;
    u8 *query = (u8 *)WORD(ui, 0x1Cu);
    if (!query)
        return 0;
    u8 *app = (u8 *)WORD(query, 0x00u);
    if (!app)
        return 0;
    u8 *audio = (u8 *)WORD(app, 0x04u);
    u8 *queue = (u8 *)WORD(query, 0x44u);
    if (!audio || !queue || WORD(audio, 0x2A4u) != (u32)queue)
        return 0;
    u8 *q_root = (u8 *)WORD(queue, 0x24u);
    u8 *cur_item = (u8 *)WORD(audio, 0x2A8u);
    if (!q_root || !cur_item || WORD(cur_item, 0x00u) != (u32)queue)
        return 0;
    u32 total = (u32)HALF(q_root, 0x2Eu);
    if (total == 0u || total > UN_MAX_QUEUE)
        return 0;

    if (out_query)
        *out_query = query;
    if (out_app)
        *out_app = app;
    if (out_audio)
        *out_audio = audio;
    if (out_queue)
        *out_queue = queue;
    if (out_q_root)
        *out_q_root = q_root;
    if (out_cur_item)
        *out_cur_item = cur_item;
    return 1;
}

static void un_sort_params(u8 *audio, u8 *queue, u32 *out_sort, u32 *out_rev) {
    if (BYTE(audio, 0x233u) != 0u) {
        *out_sort = 4u;
        *out_rev = 0u;
    } else {
        *out_sort = 39u;
        *out_rev = ((u32)BYTE(queue, 0xE5u) >> 1) & 1u;
    }
}

static void un_ensure_shuffle_ready_locked(u8 *audio, u8 *queue, u8 *cur_item) {
    if (BYTE(audio, 0x233u) != 0u)
        return;
    if ((BYTE(queue, 0xE4u) & 3u) == 1u) {
        FW_BUILD_SHUFFLE(queue, cur_item, 0u);
        FW_INVALIDATE_SLOT(queue, 2u);
    }
}

static u8 *un_item_at_locked(u8 *audio, u8 *queue, u32 idx) {
    u32 sort = 0u;
    u32 rev = 0u;
    un_sort_params(audio, queue, &sort, &rev);
    return FW_ITEM_AT(queue, sort, rev, idx);
}

static i32 un_item_rank_locked(u8 *audio, u8 *queue, u8 *item) {
    u32 sort = 0u;
    u32 rev = 0u;
    if (!item)
        return -1;
    un_sort_params(audio, queue, &sort, &rev);
    return FW_ITEM_INDEX(item, sort, rev);
}

static u32 un_queue_count(u8 *ui) {
    u8 *q_root = (u8 *)0;
    if (!un_resolve_queue(ui, 0, 0, 0, 0, &q_root, 0))
        return 0u;
    return (u32)HALF(q_root, 0x2Eu);
}

static void un_flush_gapless(u8 *app) {
    if (app)
        WORD(app, 0xB54u) = 0u;
#ifdef UP_NEXT_WITH_GAPLESS
    /* Clear PROSPECT (+44) before NEXT_ITEM (+48) and NEXT_ID (+52). */
    gapless_handoff_state[44u / 4u] = 0u;
    gapless_handoff_state[48u / 4u] = 0u;
    gapless_handoff_state[52u / 4u] = 0u;
#endif
}

static int un_queue_is_aliased(u8 *query, u8 *queue) {
    if (!query || !queue)
        return 0;
    if (WORD(query, 0x48u) == (u32)queue ||
        WORD(query, 0x50u) == (u32)queue ||
        WORD(query, 0x54u) == (u32)queue ||
        WORD(query, 0x58u) == (u32)queue)
        return 1;
    u32 pl_cnt = WORD(query, 0xA80u);
    u8 **pl_arr = (u8 **)WORD(query, 0xA7Cu);
    if (pl_arr && pl_cnt > 0u && pl_cnt <= 4096u) {
        for (u32 i = 0u; i < pl_cnt; ++i) {
            if (pl_arr[i] == queue)
                return 1;
        }
    }
    return 0;
}

static int un_detach_if_aliased_locked(
    u8 *query,
    u8 *audio,
    u8 **io_queue,
    u8 **io_q_root,
    u8 **io_cur_item
) {
    u8 *old_q = *io_queue;
    u8 *old_cur = *io_cur_item;
    if (!un_queue_is_aliased(query, old_q))
        return 1;

    u8 saved_e5_bits = (u8)(BYTE(old_q, 0xE5u) & 0x82u);
    u32 saved_a8 = WORD(old_q, 0xA8u);
    u8 *new_cur = (u8 *)0;
    u8 *new_q = play_next_detach_otg_queue(query, audio, old_q, old_cur, &new_cur);
    if (!new_q || !new_cur)
        return 0;

    BYTE(new_q, 0xE5u) = (u8)((BYTE(new_q, 0xE5u) & ~0x82u) | saved_e5_bits);
    WORD(new_q, 0xA8u) = saved_a8;
    u8 *new_root = (u8 *)WORD(new_q, 0x24u);
    if (!new_root)
        return 0;

    *io_queue = new_q;
    *io_q_root = new_root;
    *io_cur_item = new_cur;
    return 1;
}

static u8 *un_find_staged_item_locked(u8 *audio, u8 *queue, u8 *q_root) {
    if (!g_up_next.staged_valid || !g_up_next.staged_item)
        return (u8 *)0;

    u32 total = (u32)HALF(q_root, 0x2Eu);
    const u8 *staged = g_up_next.staged_item;
    if (g_up_next.staged_row < total) {
        u8 *fast = un_item_at_locked(audio, queue, g_up_next.staged_row);
        if (fast == staged)
            return fast;
    }

    u32 steps = 0u;
    for (u8 *it = (u8 *)WORD(q_root, 0x20u); it && steps < total; it = (u8 *)WORD(it, 0x08u), ++steps) {
        if (it == staged)
            return it;
    }
    return (u8 *)0;
}

static int un_normalize_queue_order_locked(u8 *audio, u8 *queue, u8 *q_root) {
    u32 total = (u32)HALF(q_root, 0x2Eu);
    u32 sort = 0u;
    u32 rev = 0u;
    u32 old_a8 = WORD(queue, 0xA8u);
    u8 album_mode = BYTE(audio, 0x233u);

    un_sort_params(audio, queue, &sort, &rev);
    if (album_mode == 0u && old_a8 <= 1u && rev == 0u)
        return 1;

    if (album_mode == 0u && old_a8 <= 1u && rev != 0u) {
        u8 *old_head = (u8 *)WORD(q_root, 0x20u);
        u8 *old_tail = (u8 *)WORD(q_root, 0x24u);
        u8 *it = old_head;
        u32 steps = 0u;
        while (it && steps < total) {
            u8 *next = (u8 *)WORD(it, 0x08u);
            u8 *prev = (u8 *)WORD(it, 0x0Cu);
            WORD(it, 0x08u) = (u32)prev;
            WORD(it, 0x0Cu) = (u32)next;
            it = next;
            ++steps;
        }
        WORD(q_root, 0x20u) = (u32)old_tail;
        WORD(q_root, 0x24u) = (u32)old_head;
        BYTE(queue, 0xE5u) = (u8)(BYTE(queue, 0xE5u) & ~2u);
        FW_INVALIDATE_SLOT(queue, 1u);
        return 1;
    }

    if (total == 0u || !un_item_at_locked(audio, queue, total - 1u))
        return 0;

    int desc = 0;
    if (album_mode == 0u && old_a8 == 2u) {
        desc = (rev != 0u);
    } else {
        for (u32 i = 0u; i < total; ++i) {
            u8 *it = un_item_at_locked(audio, queue, i);
            if (!it || WORD(it, 0x04u) != (u32)q_root)
                return 0;
            WORD(it, 0x24u) = i;
        }
    }

    u8 *head = (u8 *)WORD(q_root, 0x20u);
    for (u32 width = 1u; width < total; width <<= 1) {
        u8 *cur = head;
        u8 *new_head = (u8 *)0;
        u8 *new_tail = (u8 *)0;
        while (cur) {
            u8 *left = cur;
            u8 *l_tail = left;
            for (u32 k = 1u; k < width && l_tail; ++k)
                l_tail = (u8 *)WORD(l_tail, 0x08u);
            u8 *right = l_tail ? (u8 *)WORD(l_tail, 0x08u) : (u8 *)0;
            if (l_tail)
                WORD(l_tail, 0x08u) = 0u;
            u8 *r_tail = right;
            for (u32 k = 1u; k < width && r_tail; ++k)
                r_tail = (u8 *)WORD(r_tail, 0x08u);
            cur = r_tail ? (u8 *)WORD(r_tail, 0x08u) : (u8 *)0;
            if (r_tail)
                WORD(r_tail, 0x08u) = 0u;

            while (left && right) {
                u32 kl = WORD(left, 0x24u);
                u32 kr = WORD(right, 0x24u);
                int take_left = desc ? (kl >= kr) : (kl <= kr);
                u8 *pick = take_left ? left : right;
                if (take_left)
                    left = (u8 *)WORD(left, 0x08u);
                else
                    right = (u8 *)WORD(right, 0x08u);
                WORD(pick, 0x08u) = 0u;
                if (new_tail)
                    WORD(new_tail, 0x08u) = (u32)pick;
                else
                    new_head = pick;
                new_tail = pick;
            }
            u8 *rem = left ? left : right;
            if (rem) {
                if (new_tail)
                    WORD(new_tail, 0x08u) = (u32)rem;
                else
                    new_head = rem;
                while (WORD(rem, 0x08u) != 0u)
                    rem = (u8 *)WORD(rem, 0x08u);
                new_tail = rem;
            }
        }
        head = new_head;
    }

    u8 *prev = (u8 *)0;
    for (u8 *it = head; it; it = (u8 *)WORD(it, 0x08u)) {
        WORD(it, 0x0Cu) = (u32)prev;
        prev = it;
    }
    WORD(q_root, 0x20u) = (u32)head;
    WORD(q_root, 0x24u) = (u32)prev;

    BYTE(queue, 0xE4u) = (u8)(BYTE(queue, 0xE4u) & ~3u);
    FW_INVALIDATE_SLOT(queue, 2u);
    BYTE(audio, 0x233u) = 0u;
    WORD(audio, 0x29B4u) = WORD(audio, 0x29B4u) & ~0x300u;
    WORD(queue, 0xA8u) = 1u;
    BYTE(queue, 0xE5u) = (u8)(BYTE(queue, 0xE5u) & ~2u);
    FW_INVALIDATE_SLOT(queue, 1u);
    if (old_a8 > 1u && old_a8 < 39u)
        FW_INVALIDATE_SLOT(queue, old_a8);
    if (album_mode != 0u)
        FW_INVALIDATE_SLOT(queue, 4u);
    return 1;
}

static i32 un_read_top_row(u8 *lv) {
    i32 vmin = SWORD(lv, 0x9Cu);
    i32 top = vmin;
    if (WORD(lv, 0xB0u) & 1u) {
        top = SWORD(lv, 0xA8u);
    } else {
        u8 *vp = (u8 *)WORD(lv, 0x90u);
        i32 rh = vp ? (SWORD(vp, 0x60u) - SWORD(vp, 0x58u)) : 0;
        i32 diff = SWORD(lv, 0x78u) - SWORD(lv, 0x58u);
        if (rh > 0 && diff > 0)
            top = vmin + (i32)un_udiv((u32)diff, (u32)rh);
    }
    return top;
}

static void un_apply_list_viewport(u8 *lv, i32 sel, i32 top) {
    if (WORD(lv, 0xB0u) & 1u) {
        FW_LIST_SELECT_NOTIFY(lv, sel, 0);
        SWORD(lv, 0xA8u) = top;
        WORD(lv, 0xA4u) = 0u;
    } else {
        FW_LIST_SELECT_NOTIFY(lv, 0, 0);
        FW_LIST_REVEAL_TOP(lv, top);
        FW_LIST_SELECT_NOTIFY(lv, sel, 0);
    }
    FW_LIST_INVALIDATE(lv);
}

u32 up_next_get_prop(u8 *ui, u32 fourcc, u32 prop_id, u32 *out) {
    if (!out || prop_id != UN_PROP_LIST)
        return 0u;
    if (fourcc == TAG_VMIN || fourcc == TAG_VVAL) {
        *out = 0u;
        return 1u;
    }
    if (fourcc == TAG_VMAX) {
        *out = un_queue_count(ui);
        return 1u;
    }
    return 0u;
}

u32 up_next_get_indexed_prop(u8 *ui, u32 fourcc, u32 prop_id, u32 row_idx, u32 *out) {
    u8 *query = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;

    if (!out)
        return 0u;

    if (prop_id == UN_PROP_TITLE) {
        if (fourcc != TAG_STR)
            return 0u;
        if (!un_resolve_queue(ui, &query, 0, &audio, &queue, &q_root, &cur_item)) {
            BYTE(ui, 0x1520u) = 0u;
            *out = (u32)(ui + 0x1520u);
            return 0u;
        }
        u8 *lock = (u8 *)WORD(query, 0xA70u);
        u16 utf16_buf[260];
        utf16_buf[0] = 0u;
        if (lock)
            FW_DB_LOCK(lock);
        u32 total = (u32)HALF(q_root, 0x2Eu);
        int in_range = (row_idx < total);
        if (in_range) {
            u8 *item = un_item_at_locked(audio, queue, row_idx);
            u8 *track = item ? (u8 *)WORD(item, 0x20u) : (u8 *)0;
            if (track && lock)
                FW_GET_STR_BY_ID(lock + 0xB0u, WORD(track, 0x24u), utf16_buf);
        }
        if (lock)
            FW_DB_UNLOCK(lock);
        if (!in_range) {
            BYTE(ui, 0x1520u) = 0u;
            *out = (u32)(ui + 0x1520u);
            return 0u;
        }
        if (utf16_buf[0] > UN_TITLE_MAX_CHARS)
            utf16_buf[0] = UN_TITLE_MAX_CHARS;
        FW_UTF16_TO_SCRATCH(ui, utf16_buf);
        *out = (u32)(ui + 0x1520u);
        return 1u;
    }

    if (prop_id == UN_PROP_ICON) {
        if (fourcc != TAG_BMAP)
            return 0u;
        *out = 0u;
        if (!un_resolve_queue(ui, &query, 0, &audio, &queue, &q_root, &cur_item))
            return 0u;
        u8 *lock = (u8 *)WORD(query, 0xA70u);
        if (lock)
            FW_DB_LOCK(lock);
        u32 total = (u32)HALF(q_root, 0x2Eu);
        u8 *item = (row_idx < total) ? un_item_at_locked(audio, queue, row_idx) : (u8 *)0;
        int is_cur = (item != (u8 *)0 && item == cur_item);
        if (lock)
            FW_DB_UNLOCK(lock);
        if (is_cur) {
            u32 state = FW_PLAYBACK_STATE(query);
            u32 bmap_id = (state == 1u) ? UN_BMAP_PLAYING : ((state == 2u) ? UN_BMAP_PAUSED : 0u);
            if (bmap_id != 0u) {
                u8 *res_prov = (u8 *)WORD(ui, 0x10u);
                if (res_prov)
                    *out = FW_LOAD_BMAP(res_prov, bmap_id);
            }
        }
        return 1u;
    }

    return 0u;
}

void up_next_on_track_changed(u8 *ui) {
    u8 *lv = un_active_list_view();
    if (!lv)
        return;

    i32 orig_sel = FW_LIST_GET_SELECTED(lv);
    i32 orig_top = un_read_top_row(lv);
    i32 vis = SWORD(lv, 0xACu);
    if (vis <= 0)
        vis = 5;

    u32 total = un_queue_count(ui);
    if (total != g_up_next.last_total) {
        g_up_next.last_total = total;
        un_notify_prop(ui, TAG_VMAX, UN_PROP_LIST);
    }
    un_notify_prop(ui, TAG_VVAL, UN_PROP_LIST);

    if (total > 0u) {
        i32 sel = orig_sel;
        if (sel < 0)
            sel = 0;
        if ((u32)sel >= total)
            sel = (i32)(total - 1u);

        i32 max_top = ((i32)total > vis) ? ((i32)total - vis) : 0;
        i32 top = orig_top;
        if (top < 0)
            top = 0;
        if (top > max_top)
            top = max_top;
        if (sel < top)
            top = sel;
        else if (sel >= top + vis)
            top = sel - vis + 1;
        if (top < 0)
            top = 0;
        if (top > max_top)
            top = max_top;

        if (FW_LIST_GET_SELECTED(lv) != sel || un_read_top_row(lv) != top)
            un_apply_list_viewport(lv, sel, top);
        else
            FW_LIST_INVALIDATE(lv);
    } else {
        FW_LIST_INVALIDATE(lv);
    }
}

static int un_preflight(u8 *ui) {
    u8 *query = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, 0, &audio, &queue, &q_root, &cur_item)) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }
    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);
    u32 total = (u32)HALF(q_root, 0x2Eu);
    if (lock)
        FW_DB_UNLOCK(lock);
    if (total == 0u)
        return 0;

    g_up_next.pending_sel = UN_SEL_CURRENT;
    g_up_next.staged_row = 0u;
    g_up_next.staged_item = (const u8 *)0;
    g_up_next.staged_valid = 0u;
    return 1;
}

static int un_sync_list_view(u8 *ui) {
    u8 *lv = un_active_list_view();
    if (!lv)
        return 0;
    u8 *query = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, 0, &audio, &queue, &q_root, &cur_item))
        return 0;

    i32 orig_sel = FW_LIST_GET_SELECTED(lv);
    i32 orig_top = un_read_top_row(lv);
    i32 vis = SWORD(lv, 0xACu);
    if (vis <= 0)
        vis = 5;

    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);
    u32 total = (u32)HALF(q_root, 0x2Eu);
    i32 cur_idx = un_item_rank_locked(audio, queue, cur_item);
    if (lock)
        FW_DB_UNLOCK(lock);
    if (total == 0u)
        return 0;
    if (cur_idx < 0 || (u32)cur_idx >= total)
        cur_idx = 0;

    if (total != g_up_next.last_total) {
        g_up_next.last_total = total;
        un_notify_prop(ui, TAG_VMAX, UN_PROP_LIST);
    }
    un_notify_prop(ui, TAG_VVAL, UN_PROP_LIST);

    i32 max_top = ((i32)total > vis) ? ((i32)total - vis) : 0;
    u32 mode = g_up_next.pending_sel;
    g_up_next.pending_sel = UN_SEL_CLAMP;

    i32 sel = 0;
    i32 top = 0;
    if (mode == UN_SEL_CURRENT) {
        sel = cur_idx;
        top = (sel >= 2) ? (sel - 2) : 0;
    } else if (mode == UN_SEL_CLAMP) {
        sel = orig_sel;
        if (sel < 0)
            sel = 0;
        if ((u32)sel >= total)
            sel = (i32)(total - 1u);
        top = orig_top;
        if (top < 0)
            top = 0;
        if (top > max_top)
            top = max_top;
        if (sel < top)
            top = sel;
        else if (sel >= top + vis)
            top = sel - vis + 1;
    } else {
        sel = (i32)mode;
        if (sel < 0)
            sel = 0;
        if ((u32)sel >= total)
            sel = (i32)(total - 1u);
        top = orig_top;
        if (top < 0)
            top = 0;
        if (top > max_top)
            top = max_top;
        if (sel < top || sel >= top + vis)
            top = (sel >= 2) ? (sel - 2) : 0;
    }

    if (top < 0)
        top = 0;
    if (top > max_top)
        top = max_top;
    un_apply_list_viewport(lv, sel, top);
    return 1;
}

static int un_jump_selected(u8 *ui) {
    u8 *lv = un_active_list_view();
    if (!lv)
        return 0;
    i32 r = FW_LIST_GET_SELECTED(lv);
    if (r < 0)
        return 0;

    u8 *query = (u8 *)0;
    u8 *app = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, &app, &audio, &queue, &q_root, &cur_item))
        return 0;

    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);
    u32 total = (u32)HALF(q_root, 0x2Eu);
    u8 *target = ((u32)r < total) ? un_item_at_locked(audio, queue, (u32)r) : (u8 *)0;
    if (lock)
        FW_DB_UNLOCK(lock);
    if (!target)
        return 0;

    if (target == cur_item && WORD(audio, 0x2768u) != 0u)
        return 1;

    if (BYTE(ui, 0x190Au) != 0u)
        FW_EXIT_SCRUB(ui);
    un_flush_gapless(app);

    if (FW_PLAY_ITEM(audio, target, 0u) != 0)
        return 0;
    WORD(ui, 0x191Cu) = 0u;
    FW_MUSIC_UI_REFRESH(ui);
    return 1;
}

static int un_stage_hold(u8 *ui) {
    g_up_next.pending_sel = UN_SEL_CLAMP;
    u8 *lv = un_active_list_view();
    if (!lv) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }
    i32 r = FW_LIST_GET_SELECTED(lv);
    if (r < 0) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }

    u8 *query = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, 0, &audio, &queue, &q_root, &cur_item)) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }

    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);
    u32 total = (u32)HALF(q_root, 0x2Eu);
    u8 *target = ((u32)r < total) ? un_item_at_locked(audio, queue, (u32)r) : (u8 *)0;
    i32 cur_idx = un_item_rank_locked(audio, queue, cur_item);
    if (lock)
        FW_DB_UNLOCK(lock);

    if (!target || cur_idx < 0 || (u32)cur_idx >= total) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }

    if (target != cur_item) {
        g_up_next.staged_row = (u32)r;
        g_up_next.staged_item = target;
        g_up_next.staged_valid = 1u;
        return 1;
    }

    if ((u32)cur_idx + 1u < total) {
        g_up_next.staged_row = (u32)cur_idx;
        g_up_next.staged_item = cur_item;
        g_up_next.staged_valid = 1u;
        return 2;
    }

    g_up_next.staged_valid = 0u;
    g_up_next.staged_item = (const u8 *)0;
    return 0;
}

static int un_move_next(u8 *ui) {
    u8 *query = (u8 *)0;
    u8 *app = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, &app, &audio, &queue, &q_root, &cur_item)) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }

    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);

    u8 *target = un_find_staged_item_locked(audio, queue, q_root);
    if (!target || target == cur_item) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 0;
    }

    i32 cur_idx = un_item_rank_locked(audio, queue, cur_item);
    i32 target_idx = un_item_rank_locked(audio, queue, target);
    if (cur_idx < 0 || target_idx < 0) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 0;
    }

    if ((u32)target_idx == (u32)cur_idx + 1u) {
        g_up_next.pending_sel = (u32)target_idx;
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 1;
    }

    if (un_queue_is_aliased(query, queue)) {
        if (!un_detach_if_aliased_locked(query, audio, &queue, &q_root, &cur_item)) {
            if (lock)
                FW_DB_UNLOCK(lock);
            return 0;
        }
        target = un_item_at_locked(audio, queue, (u32)target_idx);
        if (!target || target == cur_item) {
            if (lock)
                FW_DB_UNLOCK(lock);
            return 0;
        }
    }

    un_flush_gapless(app);

    if ((BYTE(queue, 0xE4u) & 1u) == 0u || BYTE(audio, 0x233u) != 0u) {
        if (!un_normalize_queue_order_locked(audio, queue, q_root)) {
            if (lock)
                FW_DB_UNLOCK(lock);
            return 0;
        }
    }

    u32 pos[2];
    pos[0] = (u32)q_root;
    pos[1] = (u32)cur_item;
    FW_UNLINK_ITEM(target, 0u);
    FW_LINK_ITEM(target, pos, 0u);

    if ((BYTE(queue, 0xE4u) & 3u) == 3u) {
        u32 total = (u32)HALF(q_root, 0x2Eu);
        u32 cur_key = WORD(cur_item, 0x24u);
        u32 rev = ((u32)BYTE(queue, 0xE5u) >> 1) & 1u;
        u32 steps = 0u;
        for (u8 *it = (u8 *)WORD(q_root, 0x20u); it && steps < total; it = (u8 *)WORD(it, 0x08u), ++steps) {
            if (it == target)
                continue;
            u32 k = WORD(it, 0x24u);
            if ((rev == 0u && k > cur_key) || (rev != 0u && k >= cur_key))
                WORD(it, 0x24u) = k + 1u;
        }
        WORD(target, 0x24u) = (rev == 0u) ? (cur_key + 1u) : cur_key;
        WORD(queue, 0xE0u) = WORD(queue, 0xE0u) + 1u;
        FW_INVALIDATE_SLOT(queue, 2u);
    }

    i32 new_cur_idx = un_item_rank_locked(audio, queue, cur_item);
    g_up_next.pending_sel = (new_cur_idx >= 0) ? ((u32)new_cur_idx + 1u) : 0u;
    g_up_next.staged_valid = 0u;
    g_up_next.staged_item = (const u8 *)0;
    if (lock)
        FW_DB_UNLOCK(lock);

    FW_PLAYLIST_CHANGED(queue);
    FW_MUSIC_UI_REFRESH(ui);
    return 1;
}

static int un_remove(u8 *ui) {
    u8 *query = (u8 *)0;
    u8 *app = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, &app, &audio, &queue, &q_root, &cur_item)) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }

    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);

    u8 *target = un_find_staged_item_locked(audio, queue, q_root);
    if (!target || target == cur_item) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 0;
    }

    i32 old_idx = un_item_rank_locked(audio, queue, target);
    i32 cur_idx = un_item_rank_locked(audio, queue, cur_item);
    if (old_idx < 0 || cur_idx < 0) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 0;
    }

    if (un_queue_is_aliased(query, queue)) {
        if (!un_detach_if_aliased_locked(query, audio, &queue, &q_root, &cur_item)) {
            if (lock)
                FW_DB_UNLOCK(lock);
            return 0;
        }
        target = un_item_at_locked(audio, queue, (u32)old_idx);
        if (!target || target == cur_item) {
            if (lock)
                FW_DB_UNLOCK(lock);
            return 0;
        }
    }

    if ((u32)old_idx == (u32)cur_idx + 1u)
        un_flush_gapless(app);

    FW_REMOVE_ITEM(target);
    u32 new_total = (u32)HALF(q_root, 0x2Eu);
    g_up_next.pending_sel = ((u32)old_idx < new_total)
                            ? (u32)old_idx
                            : ((new_total > 0u) ? (new_total - 1u) : 0u);
    g_up_next.staged_valid = 0u;
    g_up_next.staged_item = (const u8 *)0;
    if (lock)
        FW_DB_UNLOCK(lock);

    FW_PLAYLIST_CHANGED(queue);
    FW_MUSIC_UI_REFRESH(ui);
    return 1;
}

static int un_clear_upcoming(u8 *ui) {
    u8 *query = (u8 *)0;
    u8 *app = (u8 *)0;
    u8 *audio = (u8 *)0;
    u8 *queue = (u8 *)0;
    u8 *q_root = (u8 *)0;
    u8 *cur_item = (u8 *)0;
    if (!un_resolve_queue(ui, &query, &app, &audio, &queue, &q_root, &cur_item)) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        return 0;
    }

    u8 *lock = (u8 *)WORD(query, 0xA70u);
    if (lock)
        FW_DB_LOCK(lock);
    un_ensure_shuffle_ready_locked(audio, queue, cur_item);

    u32 total = (u32)HALF(q_root, 0x2Eu);
    i32 cur_idx = un_item_rank_locked(audio, queue, cur_item);
    if (cur_idx < 0 || (u32)cur_idx >= total) {
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 0;
    }

    if ((u32)cur_idx + 1u >= total) {
        g_up_next.pending_sel = (u32)cur_idx;
        g_up_next.staged_valid = 0u;
        g_up_next.staged_item = (const u8 *)0;
        if (lock)
            FW_DB_UNLOCK(lock);
        return 1;
    }

    if (!un_detach_if_aliased_locked(query, audio, &queue, &q_root, &cur_item)) {
        if (lock)
            FW_DB_UNLOCK(lock);
        return 0;
    }

    un_flush_gapless(app);

    u32 sort = 0u;
    u32 rev = 0u;
    un_sort_params(audio, queue, &sort, &rev);
    u8 e4 = BYTE(queue, 0xE4u);
    u8 album_mode = BYTE(audio, 0x233u);

    if ((e4 & 3u) == 3u && rev == 0u && album_mode == 0u) {
        u32 cur_key = WORD(cur_item, 0x24u);
        u32 steps = 0u;
        for (u8 *it = (u8 *)WORD(q_root, 0x20u); it && steps < total; ++steps) {
            u8 *next = (u8 *)WORD(it, 0x08u);
            if (it != cur_item && WORD(it, 0x24u) > cur_key)
                FW_REMOVE_ITEM(it);
            it = next;
        }
    } else if ((e4 & 1u) == 0u && rev == 0u && album_mode == 0u && WORD(queue, 0xA8u) <= 1u) {
        u32 steps = 0u;
        for (u8 *it = (u8 *)WORD(cur_item, 0x08u); it && steps < total; ++steps) {
            u8 *next = (u8 *)WORD(it, 0x08u);
            if (it != cur_item)
                FW_REMOVE_ITEM(it);
            it = next;
        }
    } else {
        for (u32 i = total; i-- > (u32)cur_idx + 1u; ) {
            u8 *it = un_item_at_locked(audio, queue, i);
            if (it && it != cur_item)
                FW_REMOVE_ITEM(it);
        }
    }

    g_up_next.pending_sel = (u32)cur_idx;
    g_up_next.staged_valid = 0u;
    g_up_next.staged_item = (const u8 *)0;
    if (lock)
        FW_DB_UNLOCK(lock);

    FW_PLAYLIST_CHANGED(queue);
    FW_MUSIC_UI_REFRESH(ui);
    return 1;
}

int up_next_dispatch(u8 *ui, int op) {
    switch (op) {
    case -9:  return un_preflight(ui);
    case -10: return un_sync_list_view(ui);
    case -11: return un_jump_selected(ui);
    case -12: return un_stage_hold(ui);
    case -13: return un_move_next(ui);
    case -14: return un_remove(ui);
    case -15: return un_clear_upcoming(ui);
    default:  return 0;
    }
}
