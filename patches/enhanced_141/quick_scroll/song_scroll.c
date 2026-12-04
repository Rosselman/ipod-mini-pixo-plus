/* Main Songs title initial cache and ARM fast-target scan for 1.4.1. */
#include "quick_scroll.h"

static u32 u16_at(const u8 *p, u32 i) {
    return (u32)(p[i * 2] | ((u32)p[i * 2 + 1] << 8));
}

static u32 strip_article(const u8 *p, u32 len) {
    #define LOWER(c) ((c) >= 'A' && (c) <= 'Z' ? (c) + 32 : (c))
    if (len > 4 && LOWER(u16_at(p, 0)) == 't' && LOWER(u16_at(p, 1)) == 'h' &&
        LOWER(u16_at(p, 2)) == 'e' && u16_at(p, 3) == ' ')
        return 4;
    if (len > 3 && LOWER(u16_at(p, 0)) == 'a' && LOWER(u16_at(p, 1)) == 'n' && u16_at(p, 2) == ' ')
        return 3;
    if (len > 2 && LOWER(u16_at(p, 0)) == 'a' && u16_at(p, 1) == ' ')
        return 2;
    #undef LOWER
    return 0;
}

void songs_cache_title(const u16 *name, u32 length, u8 *track) {
    /* Authoritative host mhod 27 Sort Title (bit 7) wins over display title. */
    if (track[0xff] & 0x80) return;
    /* Skip only leading whitespace (keep punctuation in '#' to match mhod 52 order). */
    const u8 *p = (const u8 *)name;
    u32 idx = 0;
    while (idx < length) {
        u32 c = u16_at(p, idx);
        if (c == ' ' || (c >= 9 && c <= 13)) ++idx;
        else break;
    }
    u32 skip = strip_article(p + idx * 2, length - idx);
    if (skip) {
        u32 after = idx + skip;
        while (after < length) {
            u32 c = u16_at(p, after);
            if (c == ' ' || (c >= 9 && c <= 13)) ++after;
            else break;
        }
        if (after < length) idx = after;
    }
    if (idx >= length) {
        track[0xff] = '#';
        return;
    }
    u16 first = (u16)u16_at(p, idx);
    u32 letter = letters_group(&first, 1);
    track[0xff] = (u8)(letter ? letter : '#');
}

static inline u32 initial(void **index, u32 row) {
    u8 *track = PTR(index[row], 0x20);
    u32 letter = track ? (track[0xff] & 0x7f) : 0;
    return letter ? letter : '#';
}

__attribute__((noinline))
static i32 scan(void **index, u32 count, u32 row, i32 direction, u32 *letter) {
    u32 group = initial(index, row);
    if (direction > 0) {
        for (u32 next = row + 1; next < count; ++next) {
            u32 candidate = initial(index, next);
            if (candidate != group) {
                row = next;
                group = candidate;
                break;
            }
        }
    } else if (direction < 0) {
        u32 crossed = 0;
        while (row) {
            u32 candidate = initial(index, row - 1);
            if (candidate != group) {
                if (crossed) break;
                crossed = 1;
                group = candidate;
            }
            --row;
        }
    }
    *letter = group;
    return (i32)row;
}

/* direction == 0 reads current group in O(1); Main Songs (0xA74==4, 0x670==0) only. */
i32 songs_fast_target(void *list, u32 row, i32 direction, u32 *letter) {
    void *model = PTR(list, 0x8c);
    if (!model || WORD(model, 0) != VTABLE_MODEL_141) return -1;
    void *ui = PTR(model, 0x18);
    if (!ui || WORD(ui, 0) != VTABLE_UI_141) return -1;
    void *query = PTR(ui, 0x1c);
    if (!query || WORD(query, 0xa74) != 4 || HALF(query, 0x670)) return -1;
    u32 count = WORD(query, 0xab0);
    void **index = PTR(query, 0xaac);
    if (!index || row >= count || count > 65535 || WORD(ui, 0x1500) != count ||
        WORD(list, 0x9c) || WORD(list, 0xa0) != count)
        return -1;
    return scan(index, count, row, direction, letter);
}
