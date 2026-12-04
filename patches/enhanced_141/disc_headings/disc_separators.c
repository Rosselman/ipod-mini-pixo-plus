/* Mini 2G 1.4.1 Album Songs disc headings (index footer, row mapping, reveal & vtable hooks). */
#include "quick_scroll.h"

#define DISCS_MAGIC 0x44495343u
#define MAX_GROUPS  256u

struct groups {
    u32 magic;
    u32 count;
    u32 first[MAX_GROUPS];
};

_Static_assert(sizeof(struct groups) == 1032, "struct groups must be 1032 bytes");

extern void discs_header_draw(void *list, const int *clip, const int *rect, unsigned disc);

void *discs_index_alloc(u32 bytes) {
    return FN(FW_DB_MALLOC_141, void *(*)(u32))(bytes + sizeof(struct groups));
}

void discs_index_finish(void *query, void **index, u32 count) {
    struct groups *g = (struct groups *)(index + count);
    g->magic = DISCS_MAGIC;
    g->count = 0;
    if (!count || count > 65535 || !HALF(query, 0x670) || HALF(query, 0x670) > 255)
        return;
    u32 prior = 0;
    u32 groups = 0;
    u32 multiple = 0;
    for (u32 i = 0; i < count; ++i) {
        void *track = PTR(index[i], 0x20);
        if (!track || !HALF(track, 0x88)) return;
        u32 disc = HALF(track, 0x88);
        if (disc > 1 || HALF(track, 0x8a) > 1) multiple = 1;
        if (disc != prior) {
            if (groups == MAX_GROUPS) return;
            g->first[groups++] = i;
            prior = disc;
        }
    }
    if (multiple || groups > 1) g->count = groups;
}

static struct groups *ui_groups(void *ui) {
    if (!ui || WORD(ui, 0) != VTABLE_UI_141) return 0;
    void *query = PTR(ui, 0x1c);
    if (!query || !HALF(query, 0x670) || HALF(query, 0x670) > 255) return 0;
    u32 n = WORD(query, 0xab0);
    void **index = PTR(query, 0xaac);
    if (!index || !n || n > 65535 || WORD(ui, 0x1500) != n) return 0;
    struct groups *g = (struct groups *)(index + n);
    return (g->magic == DISCS_MAGIC && g->count && g->count <= MAX_GROUPS) ? g : 0;
}

static struct groups *list_groups(void *list, void **ui) {
    if (!list || WORD(list, 0) != VTABLE_LIST_141 || HALF(list, 0x1c) != 0x3301)
        return 0;
    void *model = PTR(list, 0x8c);
    if (!model || WORD(model, 0) != VTABLE_MODEL_141) return 0;
    *ui = PTR(model, 0x18);
    struct groups *g = ui_groups(*ui);
    return (g && WORD(list, 0x9c) == 0 && WORD(list, 0xa0) == WORD(*ui, 0x1500) + g->count) ? g : 0;
}

static u32 song_row(struct groups *g, u32 row, u32 *header) {
    u32 lo = 0, hi = g->count;
    while (lo < hi) {
        u32 mid = lo + (hi - lo) / 2;
        if (g->first[mid] + mid <= row) lo = mid + 1;
        else hi = mid;
    }
    *header = lo && g->first[lo - 1] + lo - 1 == row;
    return *header ? g->first[lo - 1] : row - lo;
}

u32 discs_visible_count(void *ui, u32 property) {
    u32 n = FN(FW_UI_SONGS_COUNT_141, u32 (*)(void *))(ui);
    /* Only 0x3301 (Songs list view) adds headings; 0x330B stays logical count. */
    if (property != 0x3301) return n;
    struct groups *g = ui_groups(ui);
    return n + (g ? g->count : 0);
}

u32 discs_model_property(void *model, u32 tag, u32 property, u32 *out) {
    void *ui;
    if (property == 0x3367 || property == 0x3368) {
        struct groups *g = list_groups(PTR(model, 0x1c), &ui);
        u32 row = WORD(model, 0x14);
        if (g && row < WORD(ui, 0x1500) + g->count) {
            u32 header;
            row = song_row(g, row, &header);
            *out = header
                ? (property == 0x3367 ? (u32)"" : 0)
                : FN(FW_UI_INDEXED_PROP_141, u32 (*)(void *, u32, u32, u32))(ui, tag, property, row);
            return 1;
        }
    }
    return FN(FW_MODEL_GET_PROP_141, u32 (*)(void *, u32, u32, u32 *))(model, tag, property, out);
}

void discs_select(void *list, i32 row, u32 notification) {
    void *ui;
    struct groups *g = list_groups(list, &ui);
    if (g && row >= 0 && (u32)row < WORD(list, 0xa0)) {
        u32 header;
        song_row(g, (u32)row, &header);
        if (header) {
            i32 old = FN(FW_LIST_GET_SELECTED_141, i32 (*)(void *))(list);
            if (!row && old > 0 && (i32)WORD(list, 0xa4) < 0 &&
                !(WORD(list, 0x20) & 0x04000000u)) {
                row = (i32)WORD(list, 0xa0) - 1;
            } else {
                row += (row > 0 && old > row) ? -1 : 1;
            }
        }
    }
    FN(FW_LIST_SELECT_NOTIFY_141, void (*)(void *, i32, u32))(list, row, notification);
}

i32 discs_selected_song(void *list) {
    i32 row = FN(FW_LIST_GET_SELECTED_141, i32 (*)(void *))(list);
    void *ui;
    struct groups *g = list_groups(list, &ui);
    if (g && row >= 0 && (u32)row < WORD(list, 0xa0)) {
        u32 header;
        u32 song = song_row(g, (u32)row, &header);
        return header ? -1 : (i32)song;
    }
    return row;
}

void discs_flash_song(void *renderer, i32 row) {
    void *ui;
    struct groups *g = list_groups(PTR(renderer, 0x24), &ui);
    if (g && row >= 0 && (u32)row < WORD(ui, 0x1500)) {
        u32 lo = 0, hi = g->count;
        while (lo < hi) {
            u32 mid = lo + (hi - lo) / 2;
            if (g->first[mid] <= (u32)row) lo = mid + 1;
            else hi = mid;
        }
        row += (i32)lo;
    }
    FN(FW_RENDERER_FLASH_SONG_141, void (*)(void *, i32))(renderer, row);
}

void discs_draw_row(void *list, void *model, const i32 *clip, u32 row,
                    const i32 *rect, u32 highlight, u32 alternate) {
    void *ui;
    struct groups *g = list_groups(list, &ui);
    if (g && row < WORD(list, 0xa0)) {
        u32 header;
        u32 song = song_row(g, row, &header);
        if (header) {
            void **index = PTR(PTR(ui, 0x1c), 0xaac);
            discs_header_draw(list, clip, rect, HALF(PTR(index[song], 0x20), 0x88));
            return;
        }
    }
    FN(FW_LIST_DRAW_ROW_141, void (*)(void *, void *, const i32 *, u32, const i32 *, u32, u32))(
        list, model, clip, row, rect, highlight, alternate);
}

u32 discs_previous_min(void *list) {
    void *ui;
    return list_groups(list, &ui) ? 1 : WORD(list, 0x9c);
}

void discs_reveal_rect(void *list, i32 *rect) {
    void *ui;
    struct groups *g = list_groups(list, &ui);
    if (!g) return;
    i32 row = FN(FW_LIST_GET_SELECTED_141, i32 (*)(void *))(list);
    if (row <= 0 || (u32)row >= WORD(list, 0xa0)) return;
    u32 header;
    song_row(g, (u32)row - 1, &header);
    if (!header) return;
    i32 height = rect[2] - rect[0];
    rect[0] -= height;
    void *state = PTR(list, 0xe4);
    void *parent = PTR(list, 0x10);
    if (!state || WORD(state, 44) != LETTER_STATE_MAGIC || !WORD(state, 92) ||
        !parent || WORD(parent, 0) != VTABLE_VIEWPORT_141 || !(WORD(parent, 0x20) & 2))
        return;
    i32 viewport = (i32)WORD(parent, 0x60) - (i32)WORD(parent, 0x58);
    /* Mini 2G 138x110 LCD height sanity cap (tightened from 4G's 128). */
    if (height <= 0 || viewport > 110 || height > viewport / 2) return;
    /* Native sdiv takes (denom, num). */
    rect[2] = rect[0] + FN(FW_SDIV_141, i32 (*)(i32, i32))(height, viewport) * height;
}

i32 discs_fast_target(void *list, u32 row, i32 direction, u32 *number) {
    void *ui;
    struct groups *g = list_groups(list, &ui);
    if (!g || g->count < 2 || !row || row >= WORD(list, 0xa0)) return -1;
    u32 lo = 0, hi = g->count;
    while (lo < hi) {
        u32 mid = lo + (hi - lo) / 2;
        if (g->first[mid] + mid < row) lo = mid + 1;
        else hi = mid;
    }
    u32 group = lo - 1;
    u32 first = g->first[group] + group + 1;
    if (direction > 0) {
        if (group + 1 < g->count) ++group;
    } else if (direction < 0 && row <= first && group) {
        --group;
    }
    void **index = PTR(PTR(ui, 0x1c), 0xaac);
    *number = HALF(PTR(index[g->first[group]], 0x20), 0x88);
    return (i32)(g->first[group] + group + 1);
}

u32 discs_fast_number(void *list, u32 row) {
    void *ui;
    struct groups *g = list_groups(list, &ui);
    if (!g || g->count < 2 || row >= WORD(list, 0xa0)) return 0;
    u32 header;
    u32 song = song_row(g, row, &header);
    if (header) return 0;
    void **index = PTR(PTR(ui, 0x1c), 0xaac);
    return HALF(PTR(index[song], 0x20), 0x88);
}
