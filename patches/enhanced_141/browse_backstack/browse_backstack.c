/* Single-detour (MAX_DEPTH = 1) HistNode Backstack & Query + MusicUI + Scroll-Row Restore
 * for iPod Mini 2G (Pixo OS 1.4.1).
 * Zero .data, zero compiler-synthesized memcpy/memset, zero libgcc div helpers, zero BLX/Thumb.
 */
#include "../common/fw_addrs.h"
#include "browse_backstack.h"

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int i32;

#define WORD(p, o)  (*(volatile u32 *)((u8 *)(p) + (o)))
#define SWORD(p, o) (*(volatile i32 *)((u8 *)(p) + (o)))
#define HALF(p, o)  (*(volatile u16 *)((u8 *)(p) + (o)))
#define BYTE(p, o)  (*(volatile u8 *)((u8 *)(p) + (o)))
#define CALL(a, t)  ((t)(a))

#define APP_SINGLETON_PTR        FW_A_10419D18
#define FW_GET_VIEW_MGR          CALL(FW_A_0006966C, u8 *(*)(void))
#define FW_GET_OWNER             CALL(FW_A_0006D27C, u8 *(*)(void))
#define FW_POP_SCREEN_INTERNAL   CALL(FW_A_000A4E44, void (*)(u8 *, int, u32))
#define FW_DYNAMIC_CAST          CALL(FW_A_0005B224, u8 *(*)(u8 *, u32))
#define FW_LIST_GET_SELECTED     CALL(FW_A_00092018, i32 (*)(u8 *))
#define FW_LIST_SELECT_NOTIFY    CALL(FW_A_000C9FB0, void (*)(u8 *, i32, i32))
#define FW_LIST_REVEAL_TOP       CALL(FW_A_000A5804, void (*)(u8 *, i32))
#define FW_LIST_INVALIDATE       CALL(FW_A_0008C2DC, void (*)(u8 *))
#define FW_QUERY_RESET           CALL(FW_A_000BFC14, int (*)(u8 *, int))
#define FW_QUERY_ENTER_PODCASTS  CALL(FW_A_000BFCF4, int (*)(u8 *))
#define FW_QUERY_INV_ALBUMS      CALL(FW_A_0008C380, void (*)(u8 *))
#define FW_QUERY_INV_SONGS       CALL(FW_A_0008C4FC, void (*)(u8 *))
#define FW_QUERY_REFRESH_AUX     CALL(FW_A_0008C524, void (*)(u8 *))
#define FW_QUERY_BUILD_GENRES    CALL(FW_A_0006E5E4, u32 (*)(u8 *))
#define FW_QUERY_BUILD_ARTISTS   CALL(FW_A_0006E454, u32 (*)(u8 *))
#define FW_QUERY_BUILD_COMPOSERS CALL(FW_A_0006E558, u32 (*)(u8 *))
#define FW_QUERY_BUILD_ALBUMS    CALL(FW_A_0006E3D0, u32 (*)(u8 *))
#define FW_QUERY_BUILD_PODCASTS  CALL(FW_A_0006E728, u32 (*)(u8 *))
#define FW_QUERY_BUILD_SONGS     CALL(FW_A_0006E7CC, u32 (*)(u8 *))

#define FW_UI_SEL_FA_ARTISTS       CALL(FW_A_000D8B2C, void (*)(u8 *))
#define FW_UI_SEL_FB_COMPOSERS     CALL(FW_A_000D92BC, void (*)(u8 *))
#define FW_UI_SEL_FC_ALBUMS        CALL(FW_A_000D89D0, void (*)(u8 *))
#define FW_UI_SEL_FD_GENRES        CALL(FW_A_000D9E9C, void (*)(u8 *))
#define FW_UI_SEL_FE_SONGS_OTG     CALL(FW_A_000DB3D4, void (*)(u8 *))
#define FW_UI_SEL_FF_AUDIOBOOKS    CALL(FW_A_000D8B7C, void (*)(u8 *))
#define FW_UI_SEL_100_PODCASTS     CALL(FW_A_000DA7B4, void (*)(u8 *))
#define FW_UI_SEL_101_PODCAST_SONGS CALL(FW_A_000D9AC0, void (*)(u8 *))

typedef struct {
    u32 active;           /* +0x000: 1 while single detour is live */
    u32 anchor_node;      /* +0x004: HistNode* of originating screen */
    u32 target_depth;     /* +0x008: HistNode depth at anchor_node */
    u32 anchor_atom;      /* +0x00C: screen_atom of anchor_node */
    u32 db_ptr;           /* +0x010: Query+0xA70 DB pointer invariant */
    u32 saved_pl_ptr;     /* +0x014: Playlist* validated on pop */
    u32 saved_pl_idx;     /* +0x018: Query+0x40 playlist index */
    u32 ui_1824[6];       /* +0x01C..+0x033: MusicUI+0x1824..0x1838 */
    u32 q_5c[5];          /* +0x034..+0x047: Query+0x5C..0x6C */
    u32 q_a74;            /* +0x048: Query+0xA74 browse_mode */
    u8  q_a78;            /* +0x04C: Query+0xA78 is_compilations_flag */
    u8  q_ab4;            /* +0x04D: Query+0xAB4 aux_flag */
    u8  q_ab5;            /* +0x04E: Query+0xAB5 is_podcasts_flag */
    u8  has_list;         /* +0x04F: 1 if originating list viewport saved */
    u32 list_view_id;     /* +0x050: originating View ID (or 0 for active) */
    i32 sel_row;          /* +0x054: originating ListView selected row */
    i32 top_row;          /* +0x058: originating ListView top visible row */
    i32 np_songs_sel;     /* +0x05C: hidden 0x260E selected row (for 1867) */
    i32 np_songs_top;     /* +0x060: hidden 0x260E top row (for 1867) */
    i32 np_albums_sel;    /* +0x064: hidden 0x260F selected row (for 1867) */
    i32 np_albums_top;    /* +0x068: hidden 0x260F top row (for 1867) */
    u8  np_has_songs;     /* +0x06C: 1 if hidden 0x260E captured */
    u8  np_has_albums;    /* +0x06D: 1 if hidden 0x260F captured */
    u8  ui_18a4;          /* +0x06E: MusicUI+0x18A4 */
    u8  ui_18a5;          /* +0x06F: MusicUI+0x18A5 */
    u8  q_filters[0xA00]; /* +0x070..+0xA6F: Query+0x070..0xA6F */
} BrowseSnap;

_Static_assert(sizeof(BrowseSnap) == 2672, "BrowseSnap must be 2672 bytes");

typedef struct {
    u32 valid;            /* +0x00 */
    u32 anchor_atom;      /* +0x04 */
    u32 list_view_id;     /* +0x08 */
    i32 sel_row;          /* +0x0C */
    i32 top_row;          /* +0x10 */
    i32 np_songs_sel;     /* +0x14 */
    i32 np_songs_top;     /* +0x18 */
    i32 np_albums_sel;    /* +0x1C */
    i32 np_albums_top;    /* +0x20 */
    u8  has_list;         /* +0x24 */
    u8  np_has_songs;     /* +0x25 */
    u8  np_has_albums;    /* +0x26 */
    u8  replacing;        /* +0x27 */
} PendingListRestore;

_Static_assert(sizeof(PendingListRestore) == 40, "PendingListRestore must be 40 bytes");

BrowseSnap g_browse_snap;
PendingListRestore g_bb_pending;

static u8 *bb_get_app(void) {
    return (u8 *)(*(volatile u32 *)APP_SINGLETON_PTR);
}

static u32 bb_atom_id(u32 sym_or_id) {
    return (sym_or_id >= 0x1000u && (sym_or_id & 3u) == 2u) ? (sym_or_id >> 2) : sym_or_id;
}

static u32 bb_udiv(u32 num, u32 denom) {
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

static void bb_copy_words(volatile u32 *dst, const volatile u32 *src, u32 words) {
    for (u32 i = 0u; i < words; ++i)
        dst[i] = src[i];
}

static void bb_zero_words(volatile u32 *dst, u32 words) {
    for (u32 i = 0u; i < words; ++i)
        dst[i] = 0u;
}

static u32 bb_hist_depth(u8 *app) {
    if (!app)
        return 0u;
    u8 *cur = (u8 *)WORD(app, 0x104u);
    u32 depth = 0u;
    while (cur && depth < 64u) {
        ++depth;
        cur = (u8 *)WORD(cur, 0x04u);
    }
    return depth;
}

static int bb_stack_contains(u8 *start_node, u32 target_node) {
    u8 *cur = start_node;
    for (u32 hop = 0u; hop < 64u && cur; ++hop) {
        if ((u32)cur == target_node)
            return 1;
        cur = (u8 *)WORD(cur, 0x04u);
    }
    return 0;
}

static int bb_stack_has_atom(u8 *start_node, u32 atom) {
    u8 *cur = start_node;
    for (u32 hop = 0u; hop < 64u && cur; ++hop) {
        if (bb_atom_id(WORD(cur, 0x08u)) == atom)
            return 1;
        cur = (u8 *)WORD(cur, 0x04u);
    }
    return 0;
}

static void bb_invalidate_ui_vmax_cache(u8 *ui) {
    for (u32 off = 0x1500u; off <= 0x1510u; off += 4u)
        WORD(ui, off) = 0xFFFFFFFFu;
    WORD(ui, 0x1518u) = 0xFFFFFFFFu;
    WORD(ui, 0x151Cu) = 0xFFFFFFFFu;
}

static u32 bb_screen_atom_to_view_id(u32 atom) {
    switch (atom) {
    case 1960u: return 0x2610u;
    case 1937u: return 0x2611u;
    case 1944u: return 0x260Fu;
    case 1966u: return 0x2612u;
    case 1927u: return 0x260Eu;
    case 1912u: return 0x330Eu;
    case 1920u: return 0x2614u;
    case 1951u: return 0x2615u;
    case 1954u: return 0x2616u;
    default:    return 0u;
    }
}

static void bb_dispatch_vmax(u8 *ui, u32 atom, u8 q_ab5) {
    switch (atom) {
    case 1960u: FW_UI_SEL_FA_ARTISTS(ui); break;
    case 1937u: FW_UI_SEL_FB_COMPOSERS(ui); break;
    case 1944u: FW_UI_SEL_FC_ALBUMS(ui); break;
    case 1966u: FW_UI_SEL_FD_GENRES(ui); break;
    case 1927u:
    case 1912u: FW_UI_SEL_FE_SONGS_OTG(ui); break;
    case 1920u: FW_UI_SEL_FF_AUDIOBOOKS(ui); break;
    case 1951u: FW_UI_SEL_100_PODCASTS(ui); break;
    case 1954u: FW_UI_SEL_101_PODCAST_SONGS(ui); break;
    case 1867u:
        if (q_ab5 != 0u) {
            FW_UI_SEL_101_PODCAST_SONGS(ui);
        } else {
            FW_UI_SEL_FE_SONGS_OTG(ui);
        }
        break;
    default:
        break;
    }
}

static u8 *bb_active_list(u8 *vm) {
    if (!vm)
        return (u8 *)0;
    u8 *focus = (u8 *)WORD(vm, 0x24u);
    return focus ? FW_DYNAMIC_CAST(focus, 0x1700u) : (u8 *)0;
}

static u8 *bb_find_list_by_view_id(u8 *vm, u32 view_id) {
    if (!vm || !view_id)
        return (u8 *)0;
    u8 *root = (u8 *)WORD(vm, 0x20u);
    if (!root)
        return (u8 *)0;
    u32 root_vt = WORD(root, 0x00u);
    if (!root_vt)
        return (u8 *)0;
    i32 find_off = SWORD((u8 *)root_vt, 0xCCu);
    u8 *view = CALL(root_vt + (u32)find_off, u8 *(*)(u8 *, u32))(root, view_id);
    if (!view)
        return (u8 *)0;
    u32 view_vt = WORD(view, 0x00u);
    if (!view_vt)
        return (u8 *)0;
    i32 foc_off = SWORD((u8 *)view_vt, 0xD0u);
    u8 *cur = CALL(view_vt + (u32)foc_off, u8 *(*)(u8 *, int, int))(view, 1, 1);
    for (u32 hop = 0u; hop < 8u && cur; ++hop) {
        u8 *lv = FW_DYNAMIC_CAST(cur, 0x1700u);
        if (lv)
            return lv;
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

static int bb_read_list_viewport(u8 *lv, i32 *out_sel, i32 *out_top) {
    if (!lv)
        return 0;
    i32 vmin = SWORD(lv, 0x9Cu);
    i32 sel = FW_LIST_GET_SELECTED(lv);
    i32 top = vmin;
    if (WORD(lv, 0xB0u) & 1u) {
        top = SWORD(lv, 0xA8u);
    } else {
        u8 *vp = (u8 *)WORD(lv, 0x90u);
        i32 rh = vp ? (SWORD(vp, 0x60u) - SWORD(vp, 0x58u)) : 0;
        i32 diff = SWORD(lv, 0x78u) - SWORD(lv, 0x58u);
        if (rh > 0 && diff > 0)
            top = vmin + (i32)bb_udiv((u32)diff, (u32)rh);
    }
    *out_sel = sel;
    *out_top = top;
    return 1;
}

static void bb_restore_list_viewport(u8 *lv, i32 sel, i32 top) {
    if (!lv)
        return;
    i32 vmin = SWORD(lv, 0x9Cu);
    i32 vmax = SWORD(lv, 0xA0u);
    if (vmax <= vmin)
        return;
    if (sel < vmin)
        sel = vmin;
    if (sel >= vmax)
        sel = vmax - 1;
    i32 vis = SWORD(lv, 0xACu);
    if (vis <= 0)
        vis = 1;
    if (top < vmin)
        top = vmin;
    i32 max_top = vmax - vis;
    if (max_top < vmin)
        max_top = vmin;
    if (top > max_top)
        top = max_top;
    if (sel < top)
        top = sel;
    else if (sel >= top + vis)
        top = sel - vis + 1;
    if (top < vmin)
        top = vmin;
    if (top > max_top)
        top = max_top;

    if (WORD(lv, 0xB0u) & 1u) {
        FW_LIST_SELECT_NOTIFY(lv, sel, 0);
        SWORD(lv, 0xA8u) = top;
        WORD(lv, 0xA4u) = 0u;
    } else {
        FW_LIST_SELECT_NOTIFY(lv, vmin, 0);
        FW_LIST_REVEAL_TOP(lv, top);
        FW_LIST_SELECT_NOTIFY(lv, sel, 0);
    }
    FW_LIST_INVALIDATE(lv);
}

int browse_backstack_is_active(void) {
    if (!g_browse_snap.active)
        return 0;
    u8 *app = bb_get_app();
    if (!app) {
        g_browse_snap.active = 0u;
        g_bb_pending.valid = 0u;
        return 0;
    }
    u8 *head = (u8 *)WORD(app, 0x104u);
    u32 live_depth = bb_hist_depth(app);
    if (live_depth <= g_browse_snap.target_depth ||
        !bb_stack_contains(head, g_browse_snap.anchor_node)) {
        g_browse_snap.active = 0u;
        g_bb_pending.valid = 0u;
        return 0;
    }
    return 1;
}

void bb_discard_snap(void) {
    g_browse_snap.active = 0u;
    g_bb_pending.valid = 0u;
}

void bb_reset_all(void) {
    g_browse_snap.active = 0u;
    g_bb_pending.valid = 0u;
    g_bb_pending.replacing = 0u;
}

void bb_capture_before_browse(u8 *ui) {
    g_bb_pending.valid = 0u;
    u8 *query = ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
    u8 *app = bb_get_app();
    u8 *head = app ? (u8 *)WORD(app, 0x104u) : (u8 *)0;
    if (!ui || !query || !app || !head) {
        g_browse_snap.active = 0u;
        return;
    }

    u32 depth = bb_hist_depth(app);
    u32 atom = bb_atom_id(WORD(head, 0x08u));
    g_browse_snap.anchor_node = (u32)head;
    g_browse_snap.target_depth = depth;
    g_browse_snap.anchor_atom = atom;
    g_browse_snap.db_ptr = WORD(query, 0xA70u);

    u8 ab5 = BYTE(query, 0xAB5u);
    i32 pl_idx = SWORD(query, 0x40u);
    u32 pl_ptr = 0u;
    if (ab5 != 0u) {
        pl_ptr = WORD(query, 0x58u);
    } else if (pl_idx >= 0 && WORD(query, 0xA7Cu) != 0u && (u32)pl_idx < WORD(query, 0xA80u)) {
        u8 **pl_arr = (u8 **)WORD(query, 0xA7Cu);
        pl_ptr = (u32)pl_arr[pl_idx];
    }
    g_browse_snap.saved_pl_ptr = pl_ptr;
    g_browse_snap.saved_pl_idx = (u32)pl_idx;

    for (u32 i = 0u; i < 6u; ++i)
        g_browse_snap.ui_1824[i] = WORD(ui, 0x1824u + i * 4u);
    for (u32 i = 0u; i < 5u; ++i)
        g_browse_snap.q_5c[i] = WORD(query, 0x5Cu + i * 4u);

    g_browse_snap.q_a74 = WORD(query, 0xA74u);
    g_browse_snap.q_a78 = BYTE(query, 0xA78u);
    g_browse_snap.q_ab4 = BYTE(query, 0xAB4u);
    g_browse_snap.q_ab5 = ab5;
    g_browse_snap.ui_18a4 = BYTE(ui, 0x18A4u);
    g_browse_snap.ui_18a5 = BYTE(ui, 0x18A5u);

    bb_copy_words((volatile u32 *)g_browse_snap.q_filters,
                  (const volatile u32 *)(query + 0x070u),
                  0xA00u >> 2);

    g_browse_snap.has_list = 0u;
    g_browse_snap.list_view_id = 0u;
    g_browse_snap.sel_row = 0;
    g_browse_snap.top_row = 0;
    g_browse_snap.np_has_songs = 0u;
    g_browse_snap.np_has_albums = 0u;
    g_browse_snap.np_songs_sel = 0;
    g_browse_snap.np_songs_top = 0;
    g_browse_snap.np_albums_sel = 0;
    g_browse_snap.np_albums_top = 0;

    u8 *vm = FW_GET_VIEW_MGR();
    if (vm) {
        if (atom == 1867u) {
            u8 *lv_s = bb_find_list_by_view_id(vm, 0x260Eu);
            u8 *lv_a = bb_find_list_by_view_id(vm, 0x260Fu);
            if (bb_read_list_viewport(lv_s, &g_browse_snap.np_songs_sel, &g_browse_snap.np_songs_top))
                g_browse_snap.np_has_songs = 1u;
            if (bb_read_list_viewport(lv_a, &g_browse_snap.np_albums_sel, &g_browse_snap.np_albums_top))
                g_browse_snap.np_has_albums = 1u;
        } else {
            u32 vid = bb_screen_atom_to_view_id(atom);
            u8 *lv = vid ? bb_find_list_by_view_id(vm, vid) : bb_active_list(vm);
            if (!lv) {
                lv = bb_active_list(vm);
                vid = 0u;
            }
            if (bb_read_list_viewport(lv, &g_browse_snap.sel_row, &g_browse_snap.top_row)) {
                g_browse_snap.has_list = 1u;
                g_browse_snap.list_view_id = vid;
            }
        }
    }

    g_browse_snap.active = 1u;
}

int bb_unwind_to_detour_base(u8 *ui) {
    (void)ui;
    if (!browse_backstack_is_active())
        return 0;
    u8 *app = bb_get_app();
    if (!app)
        return 0;

    g_bb_pending.replacing = 1u;
    for (u32 guard = 0u; guard < 32u; ++guard) {
        u8 *head = (u8 *)WORD(app, 0x104u);
        if (!head || (u32)head == g_browse_snap.anchor_node ||
            bb_hist_depth(app) <= g_browse_snap.target_depth)
            break;
        u8 *next_parent = (u8 *)WORD(head, 0x04u);
        u32 tgt = ((u32)next_parent == g_browse_snap.anchor_node && next_parent)
                  ? WORD(next_parent, 0x08u)
                  : 0xFFFFFFFFu;
        FW_POP_SCREEN_INTERNAL(app, 1, tgt);
    }
    g_bb_pending.replacing = 0u;
    return (WORD(app, 0x104u) == g_browse_snap.anchor_node) ? 1 : 0;
}

void bb_reset_dest_list(u32 view_id) {
    u8 *vm = FW_GET_VIEW_MGR();
    if (!vm)
        return;

    u8 *lv = bb_find_list_by_view_id(vm, view_id);
    if (!lv)
        return;
    i32 vmin = SWORD(lv, 0x9Cu);
    FW_LIST_SELECT_NOTIFY(lv, vmin, 0);
    if (WORD(lv, 0xB0u) & 1u) {
        SWORD(lv, 0xA8u) = vmin;
        WORD(lv, 0xA4u) = 0u;
    } else {
        FW_LIST_REVEAL_TOP(lv, vmin);
    }
    FW_LIST_INVALIDATE(lv);
}

void bb_on_pop_pre(u8 *app, u32 target_atom) {
    if (!g_browse_snap.active || g_bb_pending.replacing)
        return;
    u8 *parent = app ? (u8 *)WORD(app, 0x104u) : (u8 *)0;
    u32 live_depth = bb_hist_depth(app);
    if (!parent || live_depth < g_browse_snap.target_depth) {
        bb_discard_snap();
        return;
    }
    if ((u32)parent != g_browse_snap.anchor_node) {
        if (live_depth <= g_browse_snap.target_depth ||
            !bb_stack_contains(parent, g_browse_snap.anchor_node)) {
            bb_discard_snap();
        }
        return;
    }

    g_browse_snap.active = 0u;
    if (target_atom != 0u && bb_atom_id(WORD(parent, 0x08u)) != bb_atom_id(target_atom)) {
        g_bb_pending.valid = 0u;
        return;
    }

    u8 *owner = FW_GET_OWNER();
    u8 *ui = owner ? (u8 *)WORD(owner, 0x18u) : (u8 *)0;
    u8 *query = ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
    if (!ui || !query || g_browse_snap.db_ptr == 0u ||
        WORD(query, 0xA70u) != g_browse_snap.db_ptr ||
        WORD(query, 0xA7Cu) == 0u || WORD(query, 0xA80u) == 0u) {
        g_bb_pending.valid = 0u;
        return;
    }

    int pl_fallback = 0;
    u32 live_pl_idx = 0u;
    if (g_browse_snap.q_ab5 != 0u) {
        if (FW_QUERY_RESET(query, 0) != 0 ||
            FW_QUERY_ENTER_PODCASTS(query) != 0 ||
            WORD(query, 0x58u) == 0u ||
            (g_browse_snap.saved_pl_ptr != 0u && WORD(query, 0x58u) != g_browse_snap.saved_pl_ptr)) {
            pl_fallback = 1;
            FW_QUERY_RESET(query, 0);
        }
    } else {
        i32 saved_idx = (i32)g_browse_snap.saved_pl_idx;
        if (saved_idx > 0 && g_browse_snap.saved_pl_ptr != 0u) {
            u8 **pl_arr = (u8 **)WORD(query, 0xA7Cu);
            u32 pl_cnt = WORD(query, 0xA80u);
            int found = 0;
            for (u32 i = 1u; i < pl_cnt; ++i) {
                if ((u32)pl_arr[i] == g_browse_snap.saved_pl_ptr) {
                    live_pl_idx = i;
                    found = 1;
                    break;
                }
            }
            if (!found) {
                pl_fallback = 1;
                live_pl_idx = 0u;
            }
        } else if (saved_idx < 0) {
            pl_fallback = 1;
            live_pl_idx = 0u;
        }
        if (FW_QUERY_RESET(query, (int)live_pl_idx) != 0) {
            FW_QUERY_RESET(query, 0);
            pl_fallback = 1;
        }
    }

    /* Explicitly invalidate Albums (0x08C380) and Songs (0x08C4FC) BEFORE staged filter/index rebuild. */
    FW_QUERY_INV_ALBUMS(query);
    FW_QUERY_INV_SONGS(query);

    if (!pl_fallback) {
        u32 has_genre = (HALF(g_browse_snap.q_filters, 0x000u) != 0u) ? 1u : 0u;
        u32 has_art_cmp = ((HALF(g_browse_snap.q_filters, 0x200u) != 0u) ||
                           (HALF(g_browse_snap.q_filters, 0x400u) != 0u)) ? 1u : 0u;

        /* Stage 0: Reset & zero filters, restore sort/comp/aux flags, build unfiltered ancestor lists. */
        bb_zero_words((volatile u32 *)(query + 0x070u), 0xA00u >> 2);
        WORD(query, 0xA74u) = g_browse_snap.q_a74;
        BYTE(query, 0xA78u) = g_browse_snap.q_a78;
        BYTE(query, 0xAB4u) = g_browse_snap.q_ab4;
        FW_QUERY_REFRESH_AUX(query);

        if (g_browse_snap.q_ab5 != 0u) {
            if (bb_stack_has_atom(parent, 1951u))
                FW_QUERY_BUILD_PODCASTS(query);
        } else if (live_pl_idx == 0u) {
            if (bb_stack_has_atom(parent, 1966u))
                FW_QUERY_BUILD_GENRES(query);
            if (bb_stack_has_atom(parent, 1960u) && !has_genre)
                FW_QUERY_BUILD_ARTISTS(query);
            if (bb_stack_has_atom(parent, 1937u) && !has_genre)
                FW_QUERY_BUILD_COMPOSERS(query);
            if (bb_stack_has_atom(parent, 1944u) && !has_genre && !has_art_cmp)
                FW_QUERY_BUILD_ALBUMS(query);
        }

        /* Stage 1: Restore Genre filter (0x070..0x26F) if active, build Genre-filtered ancestors. */
        if (g_browse_snap.q_ab5 == 0u && live_pl_idx == 0u && has_genre) {
            bb_copy_words((volatile u32 *)(query + 0x070u),
                          (const volatile u32 *)g_browse_snap.q_filters,
                          0x200u >> 2);
            FW_QUERY_REFRESH_AUX(query);
            if (bb_stack_has_atom(parent, 1960u) && WORD(query, 0xA8Cu) == 0u)
                FW_QUERY_BUILD_ARTISTS(query);
            if (bb_stack_has_atom(parent, 1937u) && WORD(query, 0xA94u) == 0u)
                FW_QUERY_BUILD_COMPOSERS(query);
            if (bb_stack_has_atom(parent, 1944u) && WORD(query, 0xA9Cu) == 0u && !has_art_cmp)
                FW_QUERY_BUILD_ALBUMS(query);
        }

        /* Stage 2: Restore Artist (0x270..0x46F) & Composer (0x470..0x66F) filters, build Albums. */
        if (g_browse_snap.q_ab5 == 0u && live_pl_idx == 0u && has_art_cmp) {
            bb_copy_words((volatile u32 *)(query + 0x270u),
                          (const volatile u32 *)(g_browse_snap.q_filters + 0x200u),
                          0x400u >> 2);
            FW_QUERY_REFRESH_AUX(query);
            if (bb_stack_has_atom(parent, 1944u) && WORD(query, 0xA9Cu) == 0u)
                FW_QUERY_BUILD_ALBUMS(query);
        }

        /* Stage 3: Restore full filters + Album/Podcast + MusicUI state, rebuild Songs. */
        bb_copy_words((volatile u32 *)(query + 0x070u),
                      (const volatile u32 *)g_browse_snap.q_filters,
                      0xA00u >> 2);
        for (u32 i = 0u; i < 5u; ++i)
            WORD(query, 0x5Cu + i * 4u) = g_browse_snap.q_5c[i];
        WORD(query, 0xA74u) = g_browse_snap.q_a74;
        BYTE(query, 0xA78u) = g_browse_snap.q_a78;
        BYTE(query, 0xAB4u) = g_browse_snap.q_ab4;
        FW_QUERY_INV_SONGS(query);
        FW_QUERY_REFRESH_AUX(query);

        for (u32 i = 0u; i < 6u; ++i)
            WORD(ui, 0x1824u + i * 4u) = g_browse_snap.ui_1824[i];
        if (g_browse_snap.q_ab5 == 0u && live_pl_idx > 0u)
            WORD(ui, 0x1824u) = live_pl_idx - 1u;
        BYTE(ui, 0x18A4u) = g_browse_snap.ui_18a4;
        BYTE(ui, 0x18A5u) = g_browse_snap.ui_18a5;

        if (bb_stack_has_atom(parent, 1927u) || bb_stack_has_atom(parent, 1912u) ||
            bb_stack_has_atom(parent, 1954u) || bb_stack_has_atom(parent, 1867u))
            FW_QUERY_BUILD_SONGS(query);
    } else {
        for (u32 i = 0u; i < 6u; ++i)
            WORD(ui, 0x1824u + i * 4u) = 0xFFFFFFFFu;
        BYTE(ui, 0x18A4u) = 0u;
        BYTE(ui, 0x18A5u) = 0u;
        FW_QUERY_REFRESH_AUX(query);
    }

    bb_invalidate_ui_vmax_cache(ui);
    bb_dispatch_vmax(ui, g_browse_snap.anchor_atom, pl_fallback ? 0u : g_browse_snap.q_ab5);

    if (!pl_fallback) {
        g_bb_pending.anchor_atom = g_browse_snap.anchor_atom;
        g_bb_pending.list_view_id = g_browse_snap.list_view_id;
        g_bb_pending.sel_row = g_browse_snap.sel_row;
        g_bb_pending.top_row = g_browse_snap.top_row;
        g_bb_pending.np_songs_sel = g_browse_snap.np_songs_sel;
        g_bb_pending.np_songs_top = g_browse_snap.np_songs_top;
        g_bb_pending.np_albums_sel = g_browse_snap.np_albums_sel;
        g_bb_pending.np_albums_top = g_browse_snap.np_albums_top;
        g_bb_pending.has_list = g_browse_snap.has_list;
        g_bb_pending.np_has_songs = g_browse_snap.np_has_songs;
        g_bb_pending.np_has_albums = g_browse_snap.np_has_albums;
        g_bb_pending.valid = 1u;
    } else {
        g_bb_pending.valid = 0u;
    }
}

void bb_on_pop_post(u8 *app) {
    (void)app;
    if (!g_bb_pending.valid || g_bb_pending.replacing)
        return;
    g_bb_pending.valid = 0u;

    u8 *owner = FW_GET_OWNER();
    u8 *ui = owner ? (u8 *)WORD(owner, 0x18u) : (u8 *)0;
    if (ui) {
        bb_invalidate_ui_vmax_cache(ui);
        bb_dispatch_vmax(ui, g_bb_pending.anchor_atom, g_browse_snap.q_ab5);
    }

    u8 *vm = FW_GET_VIEW_MGR();
    if (!vm)
        return;

    if (g_bb_pending.anchor_atom == 1867u) {
        if (g_bb_pending.np_has_songs)
            bb_restore_list_viewport(bb_find_list_by_view_id(vm, 0x260Eu),
                                     g_bb_pending.np_songs_sel,
                                     g_bb_pending.np_songs_top);
        if (g_bb_pending.np_has_albums)
            bb_restore_list_viewport(bb_find_list_by_view_id(vm, 0x260Fu),
                                     g_bb_pending.np_albums_sel,
                                     g_bb_pending.np_albums_top);
    } else if (g_bb_pending.has_list) {
        u32 vid = g_bb_pending.list_view_id;
        u8 *lv = vid ? bb_find_list_by_view_id(vm, vid) : bb_active_list(vm);
        if (!lv)
            lv = bb_active_list(vm);
        bb_restore_list_viewport(lv, g_bb_pending.sel_row, g_bb_pending.top_row);
    }
}
