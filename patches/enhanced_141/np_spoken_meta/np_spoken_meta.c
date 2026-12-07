/* Now Playing Spoken-Word Metadata (Podcast Release Date + Audiobook Chapters/Parts)
 * for iPod Mini 2G (Pixo OS 1.4.1).
 */

#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;

#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(u16 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

#define TAG_STR         0x53747220u
#define TAG_NAME        0x6E616D65u
#define PROP_LINE3      0x00003322u
#define PROP_COUNTER    0x00003326u

#define STR_DATE_FMT    0x000061C8u
#define STR_CH_OF       0x000061C9u
#define STR_CH_SLASH    0x000061CAu
#define STR_PART_OF     0x000061CBu
#define STR_CHAPTER_OF  0x000061CCu
#define STR_DISC_OF     0x000061CDu
#define STR_PART_SLASH  0x000061CEu
#define STR_MON_BASE    0x0000008Du

#define KIND_MUSIC      0u
#define KIND_PODCAST    1u
#define KIND_AUDIOBOOK  2u

struct np_meta_cache {
    u32 track_key;
    u32 chap_idx;
    u32 cur_start_ms;
    u32 next_start_ms;
};

struct np_chap_state {
    u32 chap_idx;
    u32 chap_count;
    u32 cur_start_ms;
    u32 next_start_ms;
    u32 title_ts_ms;
    u8 *chap_obj;
};

struct np_meta_cache g_np_meta;

static const u8 k_mdays[12] = {
    31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31
};

static const char *const k_mon_fallback[12] = {
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"
};

static const char *np_get_str(u32 res_id, const char *fallback) {
    const char *s = CALL(FW_A_0006F6A0, const char *(*)(u32, u32))(TAG_STR, res_id);
    return (s && s[0]) ? s : fallback;
}

static u32 np_append_str(char *dst, u32 pos, u32 max_len, const char *src, int lower_first) {
    u32 i = 0u;
    if (!src || max_len == 0u)
        return pos;
    while (src[i] && pos + 1u < max_len) {
        char c = src[i];
        if (lower_first && i == 0u && c >= 'A' && c <= 'Z')
            c = (char)(c + ('a' - 'A'));
        dst[pos++] = c;
        i++;
    }
    dst[pos] = '\0';
    return pos;
}

static u32 np_append_u32(char *dst, u32 pos, u32 max_len, u32 val) {
    char tmp[12];
    u32 n = 0u;
    if (max_len == 0u)
        return pos;
    if (val == 0u) {
        if (pos + 1u < max_len)
            dst[pos++] = '0';
        dst[pos] = '\0';
        return pos;
    }
    while (val != 0u && n < sizeof(tmp)) {
        u32 q = (u32)(((u64)val * 0xCCCCCCCDULL) >> 35);
        u32 r = val - q * 10u;
        tmp[n++] = (char)('0' + r);
        val = q;
    }
    while (n != 0u && pos + 1u < max_len)
        dst[pos++] = tmp[--n];
    dst[pos] = '\0';
    return pos;
}

static void np_format_pair(u32 res_id, const char *fallback, u32 a, u32 b, char *out, u32 max_len) {
    const char *fmt = np_get_str(res_id, fallback);
    u32 pos = 0u;
    u32 arg_idx = 0u;
    if (max_len == 0u)
        return;
    out[0] = '\0';
    while (*fmt && pos + 1u < max_len) {
        if (fmt[0] == '%' && fmt[1] == 'u') {
            pos = np_append_u32(out, pos, max_len, (arg_idx == 0u) ? a : b);
            arg_idx++;
            fmt += 2;
        } else {
            out[pos++] = *fmt++;
            out[pos] = '\0';
        }
    }
}

u32 np_format_hfs_date(u32 hfs_sec, char *out, u32 max_len) {
    u32 q0, days, q4, rem, year, leap, m, day, pos;
    const char *mon;
    const char *fmt;

    if (hfs_sec == 0u || !out || max_len < 8u)
        return 0u;

    q0 = hfs_sec >> 7;
    days = (u32)(((u64)q0 * 0xC22E4507ULL) >> 41);

    q4 = (days * 45934u) >> 26;
    rem = days - q4 * 1461u;
    year = 1904u + (q4 << 2);
    leap = 1u;
    if (rem >= 366u) {
        rem -= 366u;
        year++;
        leap = 0u;
        while (rem >= 365u) {
            rem -= 365u;
            year++;
        }
    }
    for (m = 0u; m < 11u; m++) {
        u32 dim = (u32)k_mdays[m] + ((m == 1u) ? leap : 0u);
        if (rem < dim)
            break;
        rem -= dim;
    }
    day = rem + 1u;

    mon = np_get_str(STR_MON_BASE + m, k_mon_fallback[m]);
    fmt = np_get_str(STR_DATE_FMT, "%M %D, %Y");
    pos = 0u;
    out[0] = '\0';
    while (*fmt && pos + 1u < max_len) {
        if (fmt[0] == '%' && fmt[1] != '\0') {
            char spec = fmt[1];
            fmt += 2;
            if (spec == 'M') {
                pos = np_append_str(out, pos, max_len, mon, 0);
            } else if (spec == 'm') {
                pos = np_append_str(out, pos, max_len, mon, 1);
            } else if (spec == 'D') {
                pos = np_append_u32(out, pos, max_len, day);
            } else if (spec == 'Y') {
                pos = np_append_u32(out, pos, max_len, year);
            } else {
                out[pos++] = spec;
                out[pos] = '\0';
            }
        } else {
            out[pos++] = *fmt++;
            out[pos] = '\0';
        }
    }
    return pos;
}

static int np_u16_empty(const u16 *s) {
    return (!s || s[0] == 0u);
}

static int np_u16_eq_ci(const u16 *a, const u16 *b) {
    u32 len, i;
    if (!a || !b)
        return 0;
    len = a[0];
    if (len != b[0])
        return 0;
    for (i = 0u; i < len; i++) {
        u16 ca = a[1u + i];
        u16 cb = b[1u + i];
        if (ca >= 'A' && ca <= 'Z') ca = (u16)(ca + ('a' - 'A'));
        if (cb >= 'A' && cb <= 'Z') cb = (u16)(cb + ('a' - 'A'));
        if (ca != cb)
            return 0;
    }
    return 1;
}

static u32 np_classify_track(u8 *ui, u8 **out_query, u8 **out_track) {
    u8 *query = ui ? (u8 *)WORD(ui, 0x1Cu) : (u8 *)0;
    u8 *track = (u8 *)0;
    u32 is_pod, is_ab;

    if (query) {
        u8 *prefs = (u8 *)WORD(query, 0x00u);
        u8 *audio = prefs ? (u8 *)WORD(prefs, 0x04u) : (u8 *)0;
        u8 *queue = (u8 *)WORD(query, 0x44u);
        if (audio && queue && WORD(audio, 0x2A4u) == (u32)queue) {
            u8 *item = (u8 *)WORD(audio, 0x2A8u);
            if (item && WORD(item, 0x00u) == (u32)queue && !(item[0x1Du] & 1u))
                track = (u8 *)WORD(item, 0x20u);
        }
    }
    if (out_query) *out_query = query;
    if (out_track) *out_track = track;
    if (!ui)
        return KIND_MUSIC;

    is_pod = (u32)(((track && (track[0xA6u] & 0x11u)) || ui[0x1999u]) ? 1u : 0u);
    if (is_pod)
        return KIND_PODCAST;
    is_ab = (u32)(((track && (track[0xA6u] & 0x08u)) || ui[0x1998u]) ? 1u : 0u);
    return is_ab ? KIND_AUDIOBOOK : KIND_MUSIC;
}

static u32 np_track_key(u8 *ui, u8 *track) {
    if (track)
        return (u32)track;
    return WORD(ui, 0x147Cu) | 1u;
}

static u8 *np_get_chap_obj(u8 *ui, u8 *track) {
    if (WORD(ui, 0x20u) & 0x20000000u)
        return (u8 *)WORD(ui, 0x1474u);
    if (track)
        return (u8 *)WORD(track, 0xA8u);
    return (u8 *)0;
}

static void np_resolve_chapter(u8 *ui, u8 *query, u8 *track, struct np_chap_state *st) {
    u8 *chap_obj = np_get_chap_obj(ui, track);
    u32 pos_ms, n, k, best_k, best_ts, lo, hi;

    st->chap_idx = 0u;
    st->chap_count = 0u;
    st->cur_start_ms = 0u;
    st->next_start_ms = 0xFFFFFFFFu;
    st->title_ts_ms = 0u;
    st->chap_obj = chap_obj;

    pos_ms = CALL(FW_A_00075DD4, u32 (*)(u8 *))(ui);

    if (chap_obj) {
        n = CALL(FW_A_0003D124, u32 (*)(u8 *))(chap_obj);
        if (n == 0u)
            return;
        best_k = 1u;
        best_ts = CALL(FW_A_0003D0E0, u32 (*)(u8 *, u32))(chap_obj, 1u);
        lo = 0u;
        hi = 0xFFFFFFFFu;
        for (k = 2u; k <= n; k++) {
            u32 ts = CALL(FW_A_0003D0E0, u32 (*)(u8 *, u32))(chap_obj, k);
            if (ts <= pos_ms) {
                best_k = k;
                best_ts = ts;
                lo = ts;
            } else {
                hi = ts;
                break;
            }
        }
        st->chap_idx = best_k;
        st->chap_count = n;
        st->cur_start_ms = lo;
        st->next_start_ms = hi;
        st->title_ts_ms = best_ts;
        return;
    }

    if (!query)
        return;
    n = CALL(FW_A_00069254, u32 (*)(u8 *))(query);
    if (n <= 1u)
        return;
    n -= 1u;
    if (n > 128u)
        n = 128u;
    best_k = 1u;
    lo = 0u;
    hi = 0xFFFFFFFFu;
    for (k = 2u; k <= n; k++) {
        u32 ts = CALL(FW_A_000691CC, u32 (*)(u8 *, u32))(query, k - 1u);
        if (ts <= pos_ms) {
            best_k = k;
            lo = ts;
        } else {
            hi = ts;
            break;
        }
    }
    st->chap_idx = best_k;
    st->chap_count = n;
    st->cur_start_ms = lo;
    st->next_start_ms = hi;
}

static void np_sync_cache(u8 *ui, u8 *track, const struct np_chap_state *st) {
    g_np_meta.track_key = np_track_key(ui, track);
    g_np_meta.chap_idx = (st->chap_count > 1u) ? st->chap_idx : 0u;
    g_np_meta.cur_start_ms = st->cur_start_ms;
    g_np_meta.next_start_ms = st->next_start_ms;
}

static void np_notify_prop(u8 *ui, u32 prop_id) {
    u32 vtbl = WORD(ui, 0x00u);
    u32 fn = vtbl + WORD(vtbl, 0x48u);
    CALL(fn, void (*)(u8 *, u32, u32))(ui, TAG_STR, prop_id);
}

u32 np_meta_fill_counter(u8 *ui, char *out) {
    u8 *query, *track;
    u32 kind = np_classify_track(ui, &query, &track);
    struct np_chap_state st;

    if (kind == KIND_MUSIC || !out)
        return 0u;

    np_resolve_chapter(ui, query, track, &st);
    np_sync_cache(ui, track, &st);

    if (st.chap_count > 1u) {
        if (st.chap_count < 100u)
            np_format_pair(STR_CH_OF, "Ch. %u of %u", st.chap_idx, st.chap_count, out, 64u);
        else
            np_format_pair(STR_CH_SLASH, "Ch. %u/%u", st.chap_idx, st.chap_count, out, 64u);
        return 1u;
    }

    if (kind == KIND_AUDIOBOOK) {
        u32 tnum = WORD(ui, 0x1028u);
        u32 tcnt = WORD(ui, 0x102Cu);
        if (tnum > 0u && tcnt > 1u && tnum <= tcnt) {
            if (tcnt < 100u)
                np_format_pair(STR_PART_OF, "Part %u of %u", tnum, tcnt, out, 64u);
            else
                np_format_pair(STR_PART_SLASH, "Pt. %u/%u", tnum, tcnt, out, 64u);
            return 1u;
        }
        if (query) {
            u32 ptot = CALL(FW_A_0006E674, u32 (*)(u8 *))(query);
            u32 pidx = CALL(FW_A_000690D8, u32 (*)(u8 *))(query) + 1u;
            if (ptot > 1u && pidx >= 1u && pidx <= ptot) {
                if (ptot < 100u)
                    np_format_pair(STR_PART_OF, "Part %u of %u", pidx, ptot, out, 64u);
                else
                    np_format_pair(STR_PART_SLASH, "Pt. %u/%u", pidx, ptot, out, 64u);
                return 1u;
            }
        }
    }
    return 0u;
}

u32 np_meta_fill_line2(u8 *ui, char *out) {
    u8 *query, *track;
    u32 kind = np_classify_track(ui, &query, &track);
    const u16 *title, *artist, *album;

    if (kind == KIND_MUSIC || !out)
        return 0u;

    title = (const u16 *)(ui + 0x28u);
    artist = (const u16 *)(ui + 0x428u);
    album = (const u16 *)(ui + 0x628u);

    if (kind == KIND_PODCAST) {
        if (!np_u16_empty(album)) {
            CALL(FW_A_000C4E74, void (*)(u8 *, const u16 *))(ui, album);
            return 1u;
        }
        return 0u;
    }

    if (np_u16_empty(artist) && !np_u16_empty(album) && !np_u16_eq_ci(album, title)) {
        CALL(FW_A_000C4E74, void (*)(u8 *, const u16 *))(ui, album);
        return 1u;
    }
    return 0u;
}

u32 np_meta_fill_line3(u8 *ui, char *out) {
    u8 *query, *track;
    u32 kind = np_classify_track(ui, &query, &track);
    const u16 *title, *artist, *album;
    u32 year;

    if (kind == KIND_MUSIC || !out)
        return 0u;

    title = (const u16 *)(ui + 0x28u);
    artist = (const u16 *)(ui + 0x428u);
    album = (const u16 *)(ui + 0x628u);
    year = (u32)HALF(ui, 0x1030u);

    if (kind == KIND_PODCAST) {
        u32 ts = (WORD(ui, 0x20u) & 0x40000000u)
                     ? WORD(ui, 0x1478u)
                     : (track ? WORD(track, 0xACu) : 0u);
        if (ts != 0u && np_format_hfs_date(ts, out, 64u) != 0u)
            return 1u;
        if (!np_u16_empty(album) && !np_u16_empty(artist) && !np_u16_eq_ci(artist, album)) {
            CALL(FW_A_000C4E74, void (*)(u8 *, const u16 *))(ui, artist);
            return 1u;
        }
        if (year >= 1900u && year <= 2099u) {
            np_append_u32(out, 0u, 16u, year);
            return 1u;
        }
        out[0] = '\0';
        return 1u;
    }

    {
        struct np_chap_state st;
        np_resolve_chapter(ui, query, track, &st);
        np_sync_cache(ui, track, &st);

        if (st.chap_count >= 1u) {
            if (st.chap_obj) {
                u16 u16_buf[256];
                u16_buf[0] = 0u;
                if (CALL(FW_A_0003CC40, int (*)(u8 *, u32, u32, u32, u32, u16 *))(
                        st.chap_obj, st.title_ts_ms, TAG_NAME, 0u, 0x200u, u16_buf) == 0 &&
                    u16_buf[0] > 0u) {
                    if (st.chap_count > 1u || !np_u16_eq_ci(u16_buf, title)) {
                        if (u16_buf[0] > 120u)
                            u16_buf[0] = 120u;
                        CALL(FW_A_000C4E74, void (*)(u8 *, const u16 *))(ui, u16_buf);
                        return 1u;
                    }
                }
            }
            if (st.chap_count > 1u) {
                np_format_pair(STR_CHAPTER_OF, "Chapter %u of %u", st.chap_idx, st.chap_count, out, 64u);
                return 1u;
            }
        }
    }

    if (!np_u16_empty(album) && !np_u16_eq_ci(album, title))
        return 0u;

    {
        u32 dnum = (u32)HALF(ui, 0x1264u);
        u32 dcnt = (u32)HALF(ui, 0x1266u);
        if (dnum > 0u && dcnt > 1u && dnum <= dcnt) {
            np_format_pair(STR_DISC_OF, "Disc %u of %u", dnum, dcnt, out, 64u);
            return 1u;
        }
    }

    if (year >= 1900u && year <= 2099u) {
        np_append_u32(out, 0u, 16u, year);
        return 1u;
    }
    out[0] = '\0';
    return 1u;
}

void np_meta_on_refresh(u8 *ui) {
    u8 *query, *track;
    u32 kind = np_classify_track(ui, &query, &track);
    u32 tkey, pos_ms, prev_idx, prev_key;
    struct np_chap_state st;

    if (kind == KIND_MUSIC) {
        g_np_meta.track_key = 0u;
        return;
    }

    tkey = np_track_key(ui, track);
    pos_ms = CALL(FW_A_00075DD4, u32 (*)(u8 *))(ui);

    if (g_np_meta.track_key == tkey &&
        pos_ms >= g_np_meta.cur_start_ms &&
        pos_ms < g_np_meta.next_start_ms) {
        if (g_np_meta.chap_idx != 0u || np_get_chap_obj(ui, track) != (u8 *)0 || !query ||
            CALL(FW_A_00069254, u32 (*)(u8 *))(query) <= 1u)
            return;
    }

    prev_key = g_np_meta.track_key;
    prev_idx = g_np_meta.chap_idx;
    np_resolve_chapter(ui, query, track, &st);
    np_sync_cache(ui, track, &st);

    if (g_np_meta.chap_idx != prev_idx || (prev_key != tkey && g_np_meta.chap_idx != 0u)) {
        np_notify_prop(ui, PROP_COUNTER);
        if (kind == KIND_AUDIOBOOK)
            np_notify_prop(ui, PROP_LINE3);
    }
}
