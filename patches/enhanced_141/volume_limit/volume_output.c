/* WM8711LG Post-trim Hardware Ceiling for Mini 2G 1.4.1.
 * Hooked at 0x146440 (mode == 2) when iem_audio is disabled.
 * Reads uncached g_vol_limit_cap (4B .bss), clamps both pre-curve raw_vol
 * and post-Sound-Check-trim register value, and enforces strict mute (47)
 * when raw_vol == 0 or raw_ceil == 0 even under positive trim.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef short s16;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(volatile u16 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

extern volatile u32 g_vol_limit_cap;
#ifdef VOL_LIMIT_WITH_BT_ACC
extern u32 bt_acc_current_raw_vol(void);
extern void bt_acc_refresh_lo(u32 raw_vol);
#endif

#define WM8711_DRV ((u8 *)FW_A_14503D54)

static u32 vol_udiv(u32 num, u32 den) {
    u32 q = 0u;
    u32 bit = 1u;
    if (den == 0u || num < den)
        return 0u;
    while ((den & 0x80000000u) == 0u && (den << 1) <= num) {
        den <<= 1;
        bit <<= 1;
    }
    while (bit != 0u) {
        if (num >= den) {
            num -= den;
            q |= bit;
        }
        den >>= 1;
        bit >>= 1;
    }
    return q;
}

int volume_wm8711_vol(u8 *drv, u32 raw_vol) {
    u32 cap_word = g_vol_limit_cap;
    int trim = (int)(*(volatile s16 *)FW_A_10412A20);
    u32 max_reg = 127u;
    int muted = 0;
    u32 reg, reg_l, sh_l, val_l;

    *(volatile u16 *)FW_A_10390514 = (u16)raw_vol;
    if (raw_vol > 127u)
        raw_vol = 127u;

    if ((cap_word & 0x80000000u) != 0u) {
        u32 cap_256 = cap_word & 0x1FFu;
        if (cap_256 < 256u) {
            u32 raw_ceil = cap_256 >> 1;
            if (raw_ceil > 127u)
                raw_ceil = 127u;
            if (raw_vol > raw_ceil)
                raw_vol = raw_ceil;
            if (raw_ceil == 0u) {
                muted = 1;
            } else {
                max_reg = vol_udiv(59u * raw_ceil, 121u) + 62u;
                if (max_reg > 127u)
                    max_reg = 127u;
            }
        }
    }

    if (muted || raw_vol == 0u) {
        reg = 47u;
    } else {
        int stock_reg = (int)(vol_udiv(59u * raw_vol, 121u) + 62u) + trim;
        if (stock_reg > (int)max_reg)
            stock_reg = (int)max_reg;
        reg = (stock_reg <= 47) ? 47u : (u32)stock_reg;
    }

    if (WORD(drv, 0x74u) == reg && WORD(drv, 0x78u) == reg)
        return 0;

    WORD(drv, 0x74u) = reg;
    WORD(drv, 0x78u) = reg;

    reg_l = drv[10];
    sh_l = HALF(drv, 0x4Cu + (reg_l << 1));
    val_l = (sh_l & ~0x7Fu) | reg | 0x180u;
    return CALL(FW_A_00156E58, int (*)(u8 *, u32, u32))(drv, reg_l, val_l) != 0 ? 1 : 0;
}

void volume_reapply_live(void) {
    u8 *drv = WM8711_DRV;
    u32 raw_vol;

#ifdef VOL_LIMIT_WITH_BT_ACC
    bt_acc_refresh_lo(bt_acc_current_raw_vol());
#endif
    if (CALL(FW_A_00105B9C, u32 (*)(void))() == 0u)
        return;
    if (WORD(drv, 0x60u) == 0u || WORD(drv, 0x18u) == 0u)
        return;

    raw_vol = (u32)HALF((u8 *)FW_A_10390514, 0u);
    if (raw_vol > 127u)
        raw_vol = 127u;

    CALL(FW_A_00112544, void (*)(u8 *))(drv + 0x20u);
    volume_wm8711_vol(drv, raw_vol);
    CALL(FW_A_00114D3C, void (*)(u8 *))(drv + 0x20u);
}
