/* Mini 2G 1.4.1 multi-disc quick scroll & numeric popup chaining directly to letters_wheel / letters_draw. */
#include "quick_scroll.h"

extern i32 discs_fast_target(void *list, u32 row, i32 direction, u32 *number);
extern u32 discs_fast_number(void *list, u32 row);

static int heading_is_aligned(void *list, i32 row) {
    if (WORD(list, 0xa4) || (WORD(list, 0xb0) & 1)) return 0;
    void *parent = PTR(list, 0x10);
    void *item = PTR(list, 0x90);
    if (!parent || WORD(parent, 0) != VTABLE_VIEWPORT_141 ||
        !(WORD(parent, 0x20) & 2) || !item || row <= 0)
        return 0;
    i32 top = (i32)WORD(parent, 0x58);
    i32 viewport = (i32)WORD(parent, 0x60) - top;
    i32 height = (i32)WORD(item, 0x60) - (i32)WORD(item, 0x58);
    /* Mini 2G 138x110 LCD height sanity cap (tightened from 4G's 128). */
    if (height <= 0 || viewport > 110 || height > (viewport >> 1)) return 0;
    return (i32)WORD(item, 0x58) + (row - 1) * height == top &&
           (i32)WORD(item, 0x5c) >= (i32)WORD(parent, 0x5c) &&
           (i32)WORD(item, 0x64) <= (i32)WORD(parent, 0x64);
}

u32 discs_fast_wheel(void *list, i32 delta) {
    i32 current = letters_current_song(list);
    i32 direction = delta < 0 ? -1 : 1;
    u32 number = 0;
    i32 target = current >= 0 ? discs_fast_target(list, (u32)current, direction, &number) : -1;
    if (target < 0)
        return letters_wheel(list, delta);

    LetterState *s = letters_state(list);
    if (!s) return 0;
    u32 time = FN(FW_NOW_US_141, u32 (*)(void))();
    i32 distance = letters_wheel_distance(s);
    if (s->active && time - s->last_input >= LETTER_TIMEOUT_US)
        letters_close(list, s, 1);

    if (!s->active) {
        if (delta > 0 && target <= current) {
            s->stroke_distance = 0;
            return 0;
        }
        if (distance) {
            if (!s->stroke_distance || time - s->stroke_start >= STROKE_WINDOW_US ||
                time - s->stroke_last >= STROKE_PAUSE_US ||
                (distance < 0) != (s->stroke_distance < 0)) {
                s->stroke_start = time;
                s->stroke_distance = 0;
            }
            s->stroke_last = time;
            s->stroke_distance += distance;
        }
        if (s->stroke_distance < STROKE_DISTANCE && s->stroke_distance > -STROKE_DISTANCE &&
            delta < 16 && delta > -16)
            return 0;
    }
    if (!delta) return s->active;

    u32 entering = !s->active;
    s->last_input = time;
    letters_arm_timeout(list, s);
    if (!entering && direction == s->direction && time - s->last_step < LETTER_STEP_US)
        return 1;

    s->active = 1;
    s->direction = direction;
    s->last_step = time;
    u32 previous = s->letter;
    s->letter = number;

    u32 moving = target > current || (target < current && direction < 0);
    if (moving) {
        WORD(list, 0xa4) = (u32)direction;
        FN(FW_LIST_SELECT_141, void (*)(void *, u32))(list, (u32)target);
        FN(FW_CLICKER_CLICK_141, void (*)(u32))(1);
    } else if (target == current && !heading_is_aligned(list, current)) {
        FN(FW_LIST_REVEAL_SELECTED_141, void (*)(void *))(list);
    }
    if (entering || moving || previous != s->letter)
        FN(FW_LIST_INVALIDATE_141, void (*)(void *))(list);
    return 1;
}

static const u8 digits[10][7] = {
    {14,17,19,21,25,17,14}, {4,12,4,4,4,4,14},
    {14,17,1,2,4,8,31},    {30,1,1,14,1,1,30},
    {2,6,10,18,31,2,2},    {31,16,16,30,1,1,30},
    {14,16,16,30,17,17,14},{31,1,2,4,8,8,8},
    {14,17,17,14,17,17,14},{14,17,17,15,1,1,14}
};

void discs_fast_draw(void *list, void *model, const i32 *clip) {
    LetterState *s = letters_state(list);
    if (!s || (!s->active && !s->stroke_distance)) {
        letters_draw(list, model, clip);
        return;
    }
    i32 current = letters_current_song(list);
    u32 number = current >= 0 ? discs_fast_number(list, (u32)current) : 0;
    if (!number) {
        letters_draw(list, model, clip);
        return;
    }
    if (s->active && FN(FW_NOW_US_141, u32 (*)(void))() - s->last_input >= LETTER_TIMEOUT_US)
        letters_close(list, s, 1);
    FN(FW_LIST_DRAW_141, void (*)(void *, void *, const i32 *))(list, model, clip);
    if (!s->active || !FN(FW_LIST_IS_VISIBLE_141, u32 (*)(void *))(list))
        return;

    static const u32 powers[5] = {10000, 1000, 100, 10, 1};
    u8 text[5];
    u32 count = 0;
    for (u32 i = 0; i < 5; ++i) {
        u32 digit = 0;
        while (number >= powers[i]) {
            number -= powers[i];
            ++digit;
        }
        if (digit || count || i == 4) text[count++] = (u8)digit;
    }
    u32 scale = 4;
    while ((6 * count - 1) * scale > 36) --scale;

    u32 context[17];
    i32 top, left;
    if (!letters_popup_begin(list, clip, context, &top, &left))
        return;

    i32 y0 = top + (44 - 7 * (i32)scale) / 2;
    i32 x0 = left + (44 - (6 * (i32)count - 1) * (i32)scale) / 2;
    for (u32 n = 0; n < count; ++n) {
        for (u32 y = 0; y < 7; ++y) {
            for (u32 x = 0; x < 5; ++x) {
                if (!(digits[text[n]][y] & (16u >> x))) continue;
                u32 start = x;
                while (x + 1 < 5 && (digits[text[n]][y] & (16u >> (x + 1)))) ++x;
                ctx_fill_box(context, y0 + (i32)(y * scale), x0 + (i32)((6 * n + start) * scale),
                             y0 + (i32)((y + 1) * scale), x0 + (i32)((6 * n + x + 1) * scale));
            }
        }
    }
    FN(FW_CTX_DESTROY_141, void (*)(void *, u32))(context, 0);
}
