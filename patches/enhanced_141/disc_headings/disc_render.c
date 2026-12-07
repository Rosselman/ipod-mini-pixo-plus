/* Mini 2G 1.4.1 disc divider renderer using Type 0x257A (Espy Sans 9 Bold). */
#include "../common/fw_addrs.h"
#include "quick_scroll.h"

void discs_header_draw(void *list, const int *clip, const int *rect, unsigned disc) {
    if (!list || !clip || !rect || !disc || disc > 65535 ||
        rect[2] - rect[0] < 13 || rect[3] - rect[1] < 9 ||
        !FN(FW_LIST_IS_VISIBLE_141, u32 (*)(void *))(list))
        return;

    const int *visible = (const int *)((u8 *)list + 0x78);
    int bounded[4];
    for (u32 i = 0; i < 4; ++i) {
        int v = rect[i];
        if (i < 2) {
            if (clip[i] > v) v = clip[i];
            if (visible[i] > v) v = visible[i];
        } else {
            if (clip[i] < v) v = clip[i];
            if (visible[i] < v) v = visible[i];
        }
        bounded[i] = v;
    }
    if (bounded[0] >= bounded[2] || bounded[1] >= bounded[3]) return;

#ifdef ENABLE_I18N
    char text[32];
    const char *prefix = FN(FW_A_0006F6A0, const char *(*)(u32, u32))(0x53747220u, 0x6170u);
    if (!prefix || !prefix[0]) prefix = "Disc ";
    u32 length = 0;
    while (length < 25u && prefix[length]) {
        text[length] = prefix[length];
        ++length;
    }
    u32 prefix_len = length;
    static const u32 powers[5] = {10000, 1000, 100, 10, 1};
    for (u32 i = 0; i < 5; ++i) {
        unsigned digit = 0;
        while (disc >= powers[i]) {
            disc -= powers[i];
            ++digit;
        }
        if (digit || length > prefix_len || i == 4)
            text[length++] = (char)('0' + digit);
    }
    text[length] = 0;
#else
    char text[11];
    text[0] = 'D';
    text[1] = 'i';
    text[2] = 's';
    text[3] = 'c';
    text[4] = ' ';
    static const u32 powers[5] = {10000, 1000, 100, 10, 1};
    u32 length = 5;
    for (u32 i = 0; i < 5; ++i) {
        unsigned digit = 0;
        while (disc >= powers[i]) {
            disc -= powers[i];
            ++digit;
        }
        if (digit || length > 5 || i == 4)
            text[length++] = (char)('0' + digit);
    }
    text[length] = 0;
#endif

    u32 context[17];
    static const u32 style[4] = {0x252f, 9, 0, 1}; /* Type 0x257A (Espy Sans 9 Bold) */
    u8 alignment;
    FN(FW_CTX_INIT_141, void *(*)(void *))(context);
    FN(FW_LIST_SETUP_CTX_141, void (*)(void *, void *))(list, context);
    FN(FW_CTX_SET_SURFACE_CLIP_141, void (*)(void *, void *, const int *))(
        context, *(void **)SCREEN_SURFACE_PTR_141, bounded);
    FN(FW_CTX_SET_STYLE_141, void (*)(void *, const void *, void *, void *))(
        list, style, context, &alignment);

    int top = rect[0] - (int)WORD(list, 0x58);
    int left = rect[1] - (int)WORD(list, 0x5c);
    int height = rect[2] - rect[0];
    int width = rect[3] - rect[1];
    u32 white = 0x00ffffff, black = 0;
    FN(FW_CTX_SET_COLOR_141, void (*)(void *, const void *))(context, &white);
    ctx_fill_box(context, top, left, top + height, left + width);
    FN(FW_CTX_SET_COLOR_141, void (*)(void *, const void *))(context, &black);

    int text_width = FN(FW_CTX_MEASURE_TEXT_141, int (*)(void *, const char *))(context, text);
    int x = left + (width - text_width) / 2;
    if (x < left + 4) x = left + 4;
    int baseline = top + (height - 13) / 2 + 10;
    FN(FW_CTX_MOVE_TO_141, void (*)(void *, int, int))(context, x, baseline);
    FN(FW_CTX_DRAW_TEXT_141, void (*)(void *, const char *, int, u32))(
        context, text, left + width - 4 - x, alignment);
    int line = top + height / 2 - 1;
    ctx_fill_box(context, line, left + 4, line + 1, x - 4);
    ctx_fill_box(context, line, x + text_width + 4, line + 1, left + width - 4);
    FN(FW_CTX_DESTROY_141, void (*)(void *, u32))(context, 0);
}
