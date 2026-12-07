#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define BYTE(p, o) (*(volatile u8 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

#define SLEEP_EOT_PRID 0x61C0u
#define SLEEP_EOT_IDX  6u

#ifdef SLEEP_EOT_WITH_GAPLESS
extern volatile u32 gapless_handoff_state[];
#endif

volatile u32 g_sleep_eot_armed;

void sleep_eot_settings_set(u8 *settings, const u16 *val_ptr) {
    u32 prid;
    if (!settings || !val_ptr)
        return;
    prid = *val_ptr;
    if (prid == SLEEP_EOT_PRID) {
        u8 *app = CALL(FW_A_0006D27C, u8 *(*)(void))();
        g_sleep_eot_armed = 1u;
        BYTE(settings, 49u) = (u8)SLEEP_EOT_IDX;
        if (app) {
            u8 *ui = (u8 *)WORD(app, 0x18u);
            WORD(app, 0xB54u) = 0u;
            if (ui) {
                CALL(FW_A_000CC7F4, void (*)(u8 *))(ui + 0x1874u);
                WORD(ui, 0x1870u) = 0u;
            }
        }
#ifdef SLEEP_EOT_WITH_GAPLESS
        gapless_handoff_state[44 / 4] = 0u;
        gapless_handoff_state[48 / 4] = 0u;
        gapless_handoff_state[52 / 4] = 0u;
#endif
    } else {
        g_sleep_eot_armed = 0u;
        BYTE(settings, 49u) = (u8)(prid + 0x26u);
    }
}

void sleep_eot_on_natural_eof(u8 *audio) {
    u8 *app;
    u32 old_flags;
    u8 *item;

    g_sleep_eot_armed = 0u;
    if (audio) {
        old_flags = WORD(audio, 0x29B4u);
        WORD(audio, 0x29B4u) = old_flags | 0x200u;
        CALL(FW_A_000A2220, void (*)(u8 *))(audio);
        WORD(audio, 0x29B4u) = (WORD(audio, 0x29B4u) & ~0x200u) | (old_flags & 0x200u);

        item = (u8 *)WORD(audio, 0x2A8u);
        if (item && (WORD(audio, 0x2994u) & 0x40u) != 0u) {
            u32 end_pos = WORD(audio, 0x12C4u);
            CALL(FW_A_000C4CBC, void (*)(u8 *, u32))(item, end_pos);
            CALL(FW_A_000A3F0C, void (*)(u8 *, u32))(audio, end_pos);
        }
    }

    app = CALL(FW_A_0006D27C, u8 *(*)(void))();
    if (app) {
        BYTE(app, 0x98u) = 0u;
        CALL(FW_A_00078A44, void (*)(u8 *))(app);
    }
}
