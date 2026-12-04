/* Mini 2G 1.4.1 alphabet & Main Songs quick scroll overlay, wheel/event/vtable handlers. */
#include "quick_scroll.h"
#include "letter_map.h"

u32 letters_group(const u16 *name, u32 length) {
    while (length && *name == ' ') {
        ++name;
        --length;
    }
    if (!length) return '#';
    u32 c = *name;
    if (c < 512 && letter_map[c]) {
        c = letter_map[c];
        return (c >= '0' && c <= '9') ? '#' : c;
    }
    if (c >= 0xd800 && c <= 0xdfff) return '#';
    return c >= 0x2e80 ? '!' : '#';
}

void *letters_index_alloc(u32 original_bytes) {
    return FN(FW_DB_MALLOC_141, void *(*)(u32))(original_bytes + (original_bytes >> 2));
}

void letters_index_compact(u8 *index, u32 capacity, u32 accepted) {
    if (capacity == accepted) return;
    u8 *source = index + 4 * capacity;
    u8 *dest = index + 4 * accepted;
    for (u32 i = 0; i < accepted; ++i)
        dest[i] = source[i];
}

static u32 now(void) {
    return FN(FW_NOW_US_141, u32 (*)(void))();
}

static void invalidate(void *list) {
    FN(FW_LIST_INVALIDATE_141, void (*)(void *))(list);
}

static void stop_timer(LetterState *s) {
    FN(FW_TIMER_STOP_141, void (*)(void *))(s->timer);
}

void *letters_accel_create(void) {
    LetterState *s = FN(FW_UI_MALLOC_141, void *(*)(u32))(sizeof(LetterState));
    if (!s) return s;
    FN(FW_ACCEL_INIT_141, void *(*)(void *, u32, u32))(s, 5, 1);
    s->magic = LETTER_STATE_MAGIC;
    s->ready = s->active = s->letter = s->last_input = s->last_step = 0;
    s->direction = 0;
    s->stroke_start = s->stroke_last = 0;
    s->stroke_distance = 0;
    s->previous_native_tick = s->native[0];
    return s;
}

static void reset_acceleration(LetterState *s) {
    u32 time = FN(FW_NOW_MS_141, u32 (*)(void))();
    s->native[0] = time;
    s->native[1] = time + 350;
    s->native[2] = time + 200;
    s->native[3] = 1;
    s->native[4] = s->native[5] = 0;
    s->previous_native_tick = time;
}

void letters_close(void *list, LetterState *s, u32 repaint) {
    if (!s) return;
    s->stroke_distance = 0;
    if (!s->active) return;
    s->active = 0;
    stop_timer(s);
    reset_acceleration(s);
    if (repaint) invalidate(list);
}

void letters_accel_destroy(LetterState *s, u32 release) {
    if (s && s->magic == LETTER_STATE_MAGIC) {
        if (s->ready) stop_timer(s);
        s->magic = 0;
    }
    FN(FW_ACCEL_DESTROY_141, void (*)(void *, u32))(s, release);
}

void songs_reveal_top(void *list) {
    void *row = PTR(list, 0x90);
    if (PTR(list, 0x10) && row && (i32)(WORD(row, 0x60) - WORD(row, 0x58)) > 0) {
        u32 selected = FN(FW_LIST_GET_SELECTED_141, u32 (*)(void *))(list);
        FN(FW_LIST_REVEAL_TOP_141, void (*)(void *, u32))(list, selected);
    }
    invalidate(list);
}

i32 letters_current_song(void *list) {
    if (!list || WORD(list, 0) != VTABLE_LIST_141 || HALF(list, 0x1c) != 0x3301)
        return -1;
    void *row = PTR(list, 0x90);
    if (!row || !list_row_method(row, 0x120)) return -1;
    return FN(FW_LIST_GET_SELECTED_141, i32 (*)(void *))(list);
}

/* Only the four named-index Music views (0x3302..0x3305). */
static const u8 *groups(void *list, u32 *count) {
    if (WORD(list, 0) != VTABLE_LIST_141) return 0;
    u32 offset;
    switch (HALF(list, 0x1c)) {
    case 0x3302: offset = 0xa9c; break; /* Albums */
    case 0x3303: offset = 0xa94; break; /* Composers */
    case 0x3304: offset = 0xa8c; break; /* Artists */
    case 0x3305: offset = 0xa84; break; /* Genres */
    default: return 0;
    }
    void *model = PTR(list, 0x8c);
    if (!model || WORD(model, 0) != VTABLE_MODEL_141) return 0;
    void *ui = PTR(model, 0x18);
    if (!ui || WORD(ui, 0) != VTABLE_UI_141) return 0;
    void *query = PTR(ui, 0x1c);
    if (!query) return 0;
    u32 n = WORD(query, offset + 4);
    u8 *index = PTR(query, offset);
    if (!index || !n || n > 65535 || WORD(list, 0x9c) != 0 ||
        WORD(list, 0xa0) != n + 1)
        return 0;
    *count = n;
    return index + n * 4;
}

static u32 row_group(const u8 *g, u32 row) {
    return row ? g[row - 1] : '#';
}

u32 letters_target(const u8 *g, u32 count, u32 row, i32 direction) {
    if (!count || row > count || !direction) return row;
    u32 at = row;
    u32 letter = row_group(g, row);
    if (direction > 0) {
        while (at < count && row_group(g, at + 1) == letter) ++at;
        return at < count ? at + 1 : row;
    }
    if (at && row_group(g, at - 1) != letter) letter = row_group(g, --at);
    while (at && row_group(g, at - 1) == letter) --at;
    return at;
}

void letters_arm_timeout(void *list, LetterState *s) {
    if (!s->ready) {
        FN(FW_TIMER_INIT_141, void (*)(void *, void *, u32))(list, s->timer, 0);
        s->ready = 1;
    }
    if (s->timer[1] != 1000)
        FN(FW_TIMER_SET_INTERVAL_141, void (*)(void *, u32))(s->timer, 1000);
    FN(FW_TIMER_START_141, void (*)(void *))(s->timer);
}

i32 letters_wheel_distance(LetterState *s) {
    i32 distance = 0;
    if (s->previous_native_tick) {
        distance = (i32)s->native[4];
        if ((s->native[8] & 0xffffu) == 1) {
            for (u32 factor = s->native[3]; factor > 1; factor >>= 1)
                distance >>= 1;
        }
    } else {
        s->stroke_distance = 0;
    }
    s->previous_native_tick = s->native[0];
    return distance;
}

static u32 fast_stroke(LetterState *s, i32 distance, u32 time, u32 *start_field, u32 start_val, u32 track_start) {
    if (!distance) return 0;
    if (!s->stroke_distance || time - s->stroke_start >= STROKE_WINDOW_US ||
        time - s->stroke_last >= STROKE_PAUSE_US ||
        (distance < 0) != (s->stroke_distance < 0)) {
        s->stroke_start = time;
        s->stroke_distance = 0;
        if (track_start) *start_field = start_val;
    }
    s->stroke_last = time;
    s->stroke_distance += distance;
    return s->stroke_distance >= STROKE_DISTANCE || s->stroke_distance <= -STROKE_DISTANCE;
}

u32 letters_wheel(void *list, i32 delta) {
    LetterState *s = letters_state(list);
    if (!s) return 0;
    u32 time = now();
    i32 distance = letters_wheel_distance(s);
    if (s->active && time - s->last_input >= LETTER_TIMEOUT_US)
        letters_close(list, s, 1);

    u32 number = 0;
    i32 current_song = letters_current_song(list);
    u32 songs = current_song >= 0 && songs_fast_target(list, (u32)current_song, 0, &number) >= 0;

    u32 count = 0;
    const u8 *g = 0;
    u32 current = 0;
    if (songs) {
        current = (u32)current_song;
    } else {
        g = groups(list, &count);
        void *normal = PTR(list, 0x90);
        if (!g || count < 32 || !normal || !list_row_method(normal, 0x120)) {
            letters_close(list, s, 1);
            return 0;
        }
        current = list_row_method(normal, 0x11c);
        if (current > count) {
            letters_close(list, s, 1);
            return 0;
        }
    }

    if (!s->active) {
        if (songs && !distance) distance = delta;
        u32 fast = fast_stroke(s, distance, time, &s->letter, number, songs);
        if (!fast && delta < 16 && delta > -16) return 0;
        if (songs && s->letter == number) return 0;
    }
    if (!delta) return s->active;

    i32 direction = delta > 0 ? 1 : -1;
    u32 entering = !s->active;
    s->last_input = time;
    letters_arm_timeout(list, s);
    if (!entering && direction == s->direction && time - s->last_step < LETTER_STEP_US)
        return 1;

    i32 target;
    u32 new_letter;
    u32 moving;
    if (songs) {
        if (entering) {
            target = current_song + delta;
            if (target < 0) target = 0;
            if ((u32)target >= WORD(list, 0xa0)) target = (i32)WORD(list, 0xa0) - 1;
            songs_fast_target(list, (u32)target, 0, &new_letter);
        } else {
            target = songs_fast_target(list, current, direction, &new_letter);
        }
        moving = target > current_song || (target < current_song && direction < 0);
    } else {
        u32 named_target = letters_target(g, count, current, direction);
        new_letter = row_group(g, named_target);
        target = (i32)named_target;
        moving = named_target != current;
    }

    s->active = 1;
    s->direction = direction;
    s->last_step = time;
    u32 previous_letter = s->letter;
    s->letter = new_letter;
    if (moving) {
        WORD(list, 0xa4) = (u32)direction;
        FN(FW_LIST_SELECT_141, void (*)(void *, u32))(list, (u32)target);
        FN(FW_CLICKER_CLICK_141, void (*)(u32))(1);
    }
    if (entering || moving || previous_letter != s->letter)
        songs_reveal_top(list);
    return 1;
}

u32 letters_event(void *list, void *event) {
    LetterState *s = letters_state(list);
    if (s && s->ready && WORD(event, 4) == 0x74696d65 && PTR(event, 8) == s->timer) {
        if (s->active) {
            u32 elapsed = now() - s->last_input;
            if (elapsed >= LETTER_TIMEOUT_US || !FN(FW_LIST_IS_VISIBLE_141, u32 (*)(void *))(list)) {
                letters_close(list, s, 1);
            } else {
                /* Native udiv takes (denom, num). */
                u32 milliseconds = FN(FW_UDIV_141, u32 (*)(u32, u32))(1000, LETTER_TIMEOUT_US - elapsed + 999);
                FN(FW_TIMER_SET_INTERVAL_141, void (*)(void *, u32))(s->timer, milliseconds);
                FN(FW_TIMER_START_141, void (*)(void *))(s->timer);
            }
        }
        return 1;
    }
    return FN(FW_LIST_EVENT_141, u32 (*)(void *, void *))(list, event);
}

void letters_visibility(void *list, u32 show) {
    if (!show) letters_close(list, letters_state(list), 0);
    FN(FW_LIST_VISIBILITY_141, void (*)(void *, u32))(list, show);
}

u32 letters_key(void *list, void *event) {
    letters_close(list, letters_state(list), 1);
    return FN(FW_LIST_KEY_141, u32 (*)(void *, void *))(list, event);
}

u32 letters_popup_begin(void *list, const i32 *clip, u32 *context, i32 *top_out, i32 *left_out) {
    if (!clip) return 0;
    const i32 *visible = (const i32 *)((u8 *)list + 0x78);
    i32 height = visible[2] - visible[0];
    i32 width = visible[3] - visible[1];
    if (height < 44 || width < 44) return 0;
    i32 bounded[4];
    for (u32 i = 0; i < 4; ++i) {
        bounded[i] = i < 2
            ? (clip[i] > visible[i] ? clip[i] : visible[i])
            : (clip[i] < visible[i] ? clip[i] : visible[i]);
    }
    if (bounded[0] >= bounded[2] || bounded[1] >= bounded[3]) return 0;
    FN(FW_CTX_INIT_141, void *(*)(void *))(context);
    FN(FW_LIST_SETUP_CTX_141, void (*)(void *, void *))(list, context);
    FN(FW_CTX_SET_SURFACE_CLIP_141, void (*)(void *, void *, const i32 *))(
        context, *(void **)SCREEN_SURFACE_PTR_141, bounded);
    i32 top = visible[0] - (i32)WORD(list, 0x58) + (height - 44) / 2;
    i32 left = visible[1] - (i32)WORD(list, 0x5c) + (width - 44) / 2;
    u32 black = 0, white = 0x00ffffff;
    FN(FW_CTX_SET_COLOR_141, void (*)(void *, const void *))(context, &black);
    ctx_fill_box(context, top, left, top + 44, left + 44);
    FN(FW_CTX_SET_COLOR_141, void (*)(void *, const void *))(context, &white);
    ctx_fill_box(context, top + 2, left + 2, top + 42, left + 42);
    FN(FW_CTX_SET_COLOR_141, void (*)(void *, const void *))(context, &black);
    *top_out = top;
    *left_out = left;
    return 1;
}

static const u8 glyphs[28][7] = {
    {14,17,17,31,17,17,17}, {30,17,17,30,17,17,30},
    {14,17,16,16,16,17,14}, {30,17,17,17,17,17,30},
    {31,16,16,30,16,16,31}, {31,16,16,30,16,16,16},
    {14,17,16,23,17,17,15}, {17,17,17,31,17,17,17},
    {14,4,4,4,4,4,14}, {7,2,2,2,18,18,12},
    {17,18,20,24,20,18,17}, {16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17}, {17,25,25,21,19,19,17},
    {14,17,17,17,17,17,14}, {30,17,17,30,16,16,16},
    {14,17,17,17,21,18,13}, {30,17,17,30,20,18,17},
    {15,16,16,14,1,1,30}, {31,4,4,4,4,4,4},
    {17,17,17,17,17,17,14}, {17,17,17,17,17,10,4},
    {17,17,17,21,21,27,17}, {17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4}, {31,1,2,4,8,16,31},
    {10,10,31,10,31,10,10}, {4,4,4,4,4,0,4}
};

void letters_draw(void *list, void *model, const i32 *clip) {
    LetterState *s = letters_state(list);
    if (s && (s->active || s->stroke_distance) &&
        WORD(list, 0) == VTABLE_LIST_141 && HALF(list, 0x1c) == 0x3301) {
        i32 current = letters_current_song(list);
        u32 number = 0;
        if (current < 0 || songs_fast_target(list, (u32)current, 0, &number) < 0) {
            letters_close(list, s, 1);
        } else if (s->active && s->letter != number) {
            s->letter = number;
            invalidate(list);
        }
    }
    if (s && s->active && now() - s->last_input >= LETTER_TIMEOUT_US)
        letters_close(list, s, 1);
    FN(FW_LIST_DRAW_141, void (*)(void *, void *, const i32 *))(list, model, clip);
    if (!s || !s->active || !FN(FW_LIST_IS_VISIBLE_141, u32 (*)(void *))(list))
        return;

    u32 context[17];
    i32 top, left;
    if (!letters_popup_begin(list, clip, context, &top, &left))
        return;

    u32 glyph = (s->letter >= 'A' && s->letter <= 'Z') ? (s->letter - 'A') :
                (s->letter == '!' ? 27 : 26);
    for (u32 y = 0; y < 7; ++y) {
        for (u32 x = 0; x < 5; ++x) {
            if (!(glyphs[glyph][y] & (16u >> x))) continue;
            u32 start = x;
            while (x + 1 < 5 && (glyphs[glyph][y] & (16u >> (x + 1)))) ++x;
            ctx_fill_box(context, top + 8 + 4 * (i32)y, left + 12 + 4 * (i32)start,
                         top + 12 + 4 * (i32)y, left + 16 + 4 * (i32)x);
        }
    }
    FN(FW_CTX_DESTROY_141, void (*)(void *, u32))(context, 0);
}
