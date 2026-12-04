/* Shared definitions and verified 1.4.1 Pixo OS constants for Phase 5.1 quick scroll & disc headings. */
#ifndef ENHANCED_141_QUICK_SCROLL_H
#define ENHANCED_141_QUICK_SCROLL_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef signed int i32;

#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(u16 *)((u8 *)(p) + (o)))
#define PTR(p, o) (*(void **)((u8 *)(p) + (o)))
#define FN(a, t) ((t)(a))

/* Verified 1.4.1 Pixo OS vtables and global screen surface pointer. */
#define VTABLE_LIST_141       0x00028E24u
#define VTABLE_MODEL_141      0x00023334u
#define VTABLE_UI_141         0x00026318u
#define VTABLE_VIEWPORT_141   0x00022AD0u
#define SCREEN_SURFACE_PTR_141 0x103CDC68u

/* Verified 1.4.1 native callee addresses. */
#define FW_SDIV_141                 0x00000348u /* (denom, num) */
#define FW_UDIV_141                 0x00014DCCu /* (denom, num) */
#define FW_STREAM_SKIP_141          0x0003134Cu
#define FW_READER_READ_141          0x0004B8D8u
#define FW_LIST_DRAW_ROW_141        0x000576B4u
#define FW_CTX_DRAW_TEXT_141        0x00058C18u
#define FW_LIST_DRAW_141            0x0005AB04u
#define FW_CLICKER_CLICK_141        0x0006019Cu
#define FW_RENDERER_FLASH_SONG_141  0x00064284u
#define FW_LIST_SETUP_CTX_141       0x00064848u
#define FW_NOW_MS_141               0x00069604u
#define FW_UI_INDEXED_PROP_141      0x0006C708u
#define FW_MODEL_GET_PROP_141       0x0006FD6Cu
#define FW_UI_SONGS_COUNT_141       0x00072D58u
#define FW_LIST_KEY_141             0x0007B278u
#define FW_LIST_EVENT_141           0x0007D4C8u
#define FW_NOW_US_141               0x0008385Cu
#define FW_TIMER_INIT_141           0x00087184u
#define FW_LIST_INVALIDATE_141      0x0008C2DCu
#define FW_TITLE_CLASSIFIER_141     0x0008DF4Cu
#define FW_LIST_GET_SELECTED_141    0x00092018u
#define FW_CTX_MEASURE_TEXT_141     0x000962A0u
#define FW_DB_MALLOC_141            0x000966CCu
#define FW_CTX_MOVE_TO_141          0x000978A0u
#define FW_CTX_FILL_RECT_141        0x0009F054u
#define FW_LIST_VISIBILITY_141      0x0009F39Cu
#define FW_LIST_REVEAL_TOP_141      0x000A5804u
#define FW_LIST_REVEAL_SELECTED_141 0x000B92E4u
#define FW_CTX_SET_SURFACE_CLIP_141 0x000C3B40u
#define FW_CTX_SET_COLOR_141        0x000C3DA4u
#define FW_CTX_SET_STYLE_141        0x000C3DACu
#define FW_TIMER_SET_INTERVAL_141   0x000C6DB4u
#define FW_LIST_SELECT_141          0x000C9F98u
#define FW_LIST_SELECT_NOTIFY_141   0x000C9FB0u
#define FW_TIMER_START_141          0x000CBA30u
#define FW_TIMER_STOP_141           0x000CC7F4u
#define FW_UI_MALLOC_141            0x000D254Cu
#define FW_LIST_IS_VISIBLE_141      0x000DC470u
#define FW_ACCEL_INIT_141           0x000E9FF4u
#define FW_CTX_INIT_141             0x000EEF50u
#define FW_ACCEL_DESTROY_141        0x000F6F84u
#define FW_CTX_DESTROY_141          0x000F98A4u

#define LETTER_STATE_MAGIC 0x4C545234u
#define LETTER_TIMEOUT_US  1000000u
#define LETTER_STEP_US     150000u
#define STROKE_WINDOW_US   500000u
#define STROKE_PAUSE_US    200000u
#define STROKE_DISTANCE    64

/* Extended 128-byte wheel accelerator owned by List (+0xE4). */
typedef struct {
    u32 native[11];
    u32 magic;
    u32 timer[10];
    u32 ready;
    u32 active;
    u32 letter; /* Letter char ('A'..'Z','#','!') or disc number in disc mode. */
    u32 last_input;
    u32 last_step;
    i32 direction;
    u32 stroke_start;
    u32 stroke_last;
    i32 stroke_distance;
    u32 previous_native_tick;
} LetterState;

_Static_assert(sizeof(LetterState) == 128, "LetterState must be 128 bytes");

static inline LetterState *letters_state(void *list) {
    LetterState *s = PTR(list, 0xE4);
    return s && s->magic == LETTER_STATE_MAGIC ? s : (LetterState *)0;
}

static inline u32 list_row_method(void *row, u32 slot) {
    u32 table = WORD(row, 0);
    return FN(table + WORD((void *)table, slot), u32 (*)(void *))(row);
}

static inline void ctx_fill_box(void *context, i32 top, i32 left, i32 bottom, i32 right) {
    if (top >= bottom || left >= right) return;
    i32 rect[4] = {top, left, bottom, right};
    FN(FW_CTX_FILL_RECT_141, void (*)(void *, const i32 *))(context, rect);
}

u32 letters_group(const u16 *name, u32 length);
u32 letters_first_group(const u8 *p, u32 bytes, u32 encoding, u32 big);
void letters_close(void *list, LetterState *s, u32 repaint);
i32 letters_current_song(void *list);
i32 letters_wheel_distance(LetterState *s);
void letters_arm_timeout(void *list, LetterState *s);
u32 letters_popup_begin(void *list, const i32 *clip, u32 *context, i32 *top_out, i32 *left_out);
u32 letters_wheel(void *list, i32 delta);
void letters_draw(void *list, void *model, const i32 *clip);
void songs_reveal_top(void *list);
i32 songs_fast_target(void *list, u32 row, i32 direction, u32 *letter);

#endif
