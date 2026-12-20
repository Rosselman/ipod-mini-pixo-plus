/* IEM Audio Output Engine (WM8711LG R2/R3 + PP5022 COP Q15/Mono Stage)
 * for iPod Mini 2G (Pixo OS 1.4.1).
 *
 * Persists in prefs[0xB3A..0xB3B] (0x00, 0x00 default):
 *   prefs[0xB3A]: bit 0 = IEM Curve (0=Off, 1=On), bit 1 = Mono Mix (0=Off, 1=On)
 *   prefs[0xB3B]: L/R Balance (0=Center, 1..6=L 0.5..3.0 dB, 7..12=R 0.5..3.0 dB)
 *
 * Cross-core coherency: all shared state lives in uncached 0x1452xxxx .bss
 * (28 B .bss, 0 B .data) using single-writer 32-bit words (no CPSR/MRS/MSR,
 * no ROM division ABI calls, no narrow SDRAM pointer filter on COP PCM).
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef short s16;
typedef int s32;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(volatile u16 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

#define WM8711_DRV ((u8 *)FW_A_14503D54)

#ifdef IEM_WITH_VOLUME_LIMIT
extern volatile u32 g_vol_limit_cap;
#endif
#ifdef IEM_WITH_BT_ACC
extern u32 bt_acc_current_raw_vol(void);
extern void bt_acc_refresh_lo(u32 raw_vol);
#endif

/* Uncached 0x1452xxxx cross-core state (28 B .bss total). */
volatile u32 g_iem_desired_cfg;
volatile u32 g_iem_hp_plugged;
volatile u32 g_iem_prefs_raw;
volatile u32 g_iem_last_vol;
char g_iem_str_buf[12];

/* Q15 digital attenuation multipliers for 0..24 half-dB (0.0..-12.0 dB). */
#if defined(IEM_WITH_HW_TONE) || defined(IEM_WITH_BT_ACC)
const u16 k_iem_hdb_q15[25] = {
#define k_hdb_q15 k_iem_hdb_q15
#else
static const u16 k_hdb_q15[25] = {
#endif
    32768u, 30935u, 29205u, 27571u, 26029u,
    24573u, 23198u, 21900u, 20675u, 19519u,
    18427u, 17396u, 16423u, 15504u, 14637u,
    13818u, 13045u, 12315u, 11627u, 10976u,
    10362u, 9783u,  9235u,  8719u,  8231u,
};

static u32 iem_udiv(u32 num, u32 den) {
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

static int decode_bal_hdb(u32 enc) {
    if (enc == 0u || enc >= 13u)
        return 0;
    return (enc <= 6u) ? -(int)enc : (int)(enc - 6u);
}

static void decompose_channel(int target_hdb, u32 *out_reg, u32 *out_dig) {
    if (target_hdb >= 96) {
        u32 reg;
        if (target_hdb > 254)
            target_hdb = 254;
        reg = (u32)(target_hdb + 1) >> 1;
        *out_reg = reg;
        *out_dig = (reg << 1) - (u32)target_hdb;
    } else {
        int cut = 96 - target_hdb;
        if (cut > 24)
            cut = 24;
        *out_reg = 48u;
        *out_dig = (u32)cut;
    }
}

static int iem_audio_apply_locked(u8 *drv, u32 raw_vol) {
    u32 p = g_iem_prefs_raw;
    u32 curve = p & 1u;
    u32 mono = (p >> 1) & 1u;
    int bal_hdb = decode_bal_hdb((p >> 8) & 0xFFu);
    int trim = (int)(*(volatile s16 *)FW_A_10412A20);
    int base_hdb = 0;
    int muted = 0;
#ifdef IEM_WITH_VOLUME_LIMIT
    int max_hdb = 254;
    u32 cap_word = g_vol_limit_cap;
#endif
    u32 l_reg, r_reg, dig_l, dig_r;
    u32 reg_l, reg_r, sh_l;
    int err = 0;

#ifdef IEM_WITH_VOLUME_LIMIT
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
            } else if (curve == 0u) {
                u32 max_reg = iem_udiv(59u * raw_ceil, 121u) + 62u;
                if (max_reg > 127u)
                    max_reg = 127u;
                max_hdb = (int)(max_reg << 1);
            } else {
                u32 ceil_hdb = (raw_ceil <= 64u)
                    ? (83u + raw_ceil)
                    : (147u + iem_udiv(99u * (raw_ceil - 64u) + 31u, 63u));
                if (ceil_hdb > 254u)
                    ceil_hdb = 254u;
                max_hdb = (int)ceil_hdb;
            }
        }
    }
#endif

#ifdef IEM_WITH_VOLUME_LIMIT
    if (muted || raw_vol == 0u) {
#else
    if (raw_vol == 0u) {
#endif
        muted = 1;
    } else if (curve == 0u) {
        int stock_reg = (int)((iem_udiv(59u * raw_vol, 121u) + 62u) & 0xFFu) + trim;
        if (stock_reg > 127)
            stock_reg = 127;
        if (stock_reg <= 47)
            muted = 1;
        else
            base_hdb = stock_reg << 1;
    } else {
        u32 curve_hdb = (raw_vol <= 64u)
            ? (83u + raw_vol)
            : (147u + iem_udiv(99u * (raw_vol - 64u) + 31u, 63u));
        base_hdb = (int)curve_hdb + (trim << 1);
    }

#ifdef IEM_WITH_VOLUME_LIMIT
    if (!muted && base_hdb > max_hdb)
        base_hdb = max_hdb;
#endif

    if (muted) {
        l_reg = 47u;
        r_reg = 47u;
        g_iem_desired_cfg = 0u;
    } else {
        int bal_l_cut = (bal_hdb > 0) ? bal_hdb : 0;
        int bal_r_cut = (bal_hdb < 0) ? -bal_hdb : 0;
        decompose_channel(base_hdb - bal_l_cut, &l_reg, &dig_l);
        decompose_channel(base_hdb - bal_r_cut, &r_reg, &dig_r);
        g_iem_desired_cfg = (mono << 16) | ((dig_r & 0x1Fu) << 8) | (dig_l & 0x1Fu);
    }

    if (WORD(drv, 0x74u) == l_reg && WORD(drv, 0x78u) == r_reg)
        return 0;

    WORD(drv, 0x74u) = l_reg;
    WORD(drv, 0x78u) = r_reg;

    reg_l = drv[10];
    reg_r = drv[11];
    sh_l = HALF(drv, 0x4Cu + (reg_l << 1));

    if (l_reg == r_reg) {
        u32 val_l = (sh_l & ~0x7Fu) | l_reg | 0x180u;
        if (CALL(FW_A_00156E58, int (*)(u8 *, u32, u32))(drv, reg_l, val_l) != 0)
            err = 1;
    } else {
        u32 sh_r = HALF(drv, 0x4Cu + (reg_r << 1));
        u32 val_l = (sh_l & ~0x17Fu) | l_reg | 0x080u;
        u32 val_r = (sh_r & ~0x17Fu) | r_reg | 0x080u;
        if (CALL(FW_A_00156E58, int (*)(u8 *, u32, u32))(drv, reg_l, val_l) != 0)
            err = 1;
        if (CALL(FW_A_00156E58, int (*)(u8 *, u32, u32))(drv, reg_r, val_r) != 0)
            err = 1;
    }
    return err;
}

int iem_audio_wm8711_vol(u8 *drv, u32 raw_vol) {
    *(volatile u16 *)FW_A_10390514 = (u16)raw_vol;
    if (raw_vol > 127u)
        raw_vol = 127u;
    g_iem_last_vol = 0x80000000u | (raw_vol & 0x7Fu);
    return iem_audio_apply_locked(drv, raw_vol);
}

static void iem_audio_reapply_live(void) {
    u8 *drv = WM8711_DRV;
    u32 raw_vol;

#ifdef IEM_WITH_BT_ACC
    bt_acc_refresh_lo(bt_acc_current_raw_vol());
#endif
    if (CALL(FW_A_00105B9C, u32 (*)(void))() == 0u)
        return;
    if (WORD(drv, 0x60u) == 0u || WORD(drv, 0x18u) == 0u) {
        if (g_iem_prefs_raw == 0u)
            g_iem_desired_cfg = 0u;
        return;
    }

    raw_vol = (g_iem_last_vol & 0x80000000u)
        ? (g_iem_last_vol & 0x7Fu)
        : (u32)HALF((u8 *)FW_A_10390514, 0u);
    if (raw_vol > 127u)
        raw_vol = 127u;

    CALL(FW_A_00112544, void (*)(u8 *))(drv + 0x20u);
    iem_audio_apply_locked(drv, raw_vol);
    CALL(FW_A_00114D3C, void (*)(u8 *))(drv + 0x20u);
}

void iem_audio_on_hp_change(u32 plugged) {
    g_iem_hp_plugged = 0x80000000u | (plugged ? 1u : 0u);
}

void iem_audio_sync_prefs(u8 *prefs) {
    u32 b0 = prefs ? (prefs[0xB3Au] & 3u) : 0u;
    u32 b1 = prefs ? prefs[0xB3Bu] : 0u;
    if (b1 >= 13u)
        b1 = 0u;
    g_iem_prefs_raw = b0 | (b1 << 8);
    if ((g_iem_hp_plugged & 0x80000000u) == 0u) {
        u32 hp = CALL(FW_A_000831D4, u32 (*)(void))() ? 1u : 0u;
        if ((g_iem_hp_plugged & 0x80000000u) == 0u)
            g_iem_hp_plugged = hp;
    }
    iem_audio_reapply_live();
}

void iem_audio_reset_prefs(void) {
    g_iem_prefs_raw = 0u;
    g_iem_desired_cfg = 0u;
    iem_audio_reapply_live();
}

void iem_audio_process_pcm(u8 *queue, u32 bytes, u32 cfg) {
    u32 pcm_addr;
    u32 dig_l, dig_r, mono, frames;
    s16 *pcm;
    u32 i;

    if (!queue || bytes < 4u || (bytes & 3u) != 0u)
        return;
    if (queue[0x69u] != 0u || queue[0x95u] != 16u)
        return;
    if (queue[0x94u] != 1u && queue[0x94u] != 2u)
        return;

    pcm_addr = WORD(queue, 0xDCu);
    if (pcm_addr == 0u || (pcm_addr & 1u) != 0u)
        return;

    dig_l = cfg & 0x1Fu;
    dig_r = (cfg >> 8) & 0x1Fu;
    mono = (cfg >> 16) & 1u;
    if (dig_l > 24u)
        dig_l = 24u;
    if (dig_r > 24u)
        dig_r = 24u;
    if (mono == 0u && dig_l == 0u && dig_r == 0u)
        return;

    frames = bytes >> 2;
    pcm = (s16 *)pcm_addr;

    if (mono != 0u && dig_l == 0u && dig_r == 0u) {
        for (i = 0u; i < frames; ++i) {
            s16 m = (s16)(((int)pcm[0] + (int)pcm[1]) >> 1);
            pcm[0] = m;
            pcm[1] = m;
            pcm += 2;
        }
    } else if (mono != 0u) {
        int sl = (int)k_hdb_q15[dig_l];
        if (dig_l == dig_r) {
            for (i = 0u; i < frames; ++i) {
                int m = ((int)pcm[0] + (int)pcm[1]) >> 1;
                m = (m * sl + 16384) >> 15;
                pcm[0] = (s16)m;
                pcm[1] = (s16)m;
                pcm += 2;
            }
        } else {
            int sr = (int)k_hdb_q15[dig_r];
            for (i = 0u; i < frames; ++i) {
                int m = ((int)pcm[0] + (int)pcm[1]) >> 1;
                pcm[0] = (s16)((m * sl + 16384) >> 15);
                pcm[1] = (s16)((m * sr + 16384) >> 15);
                pcm += 2;
            }
        }
    } else if (dig_l == dig_r) {
        int s = (int)k_hdb_q15[dig_l];
        for (i = 0u; i < frames; ++i) {
            pcm[0] = (s16)(((int)pcm[0] * s + 16384) >> 15);
            pcm[1] = (s16)(((int)pcm[1] * s + 16384) >> 15);
            pcm += 2;
        }
    } else {
        int sl = (int)k_hdb_q15[dig_l];
        int sr = (int)k_hdb_q15[dig_r];
        for (i = 0u; i < frames; ++i) {
            if (dig_l != 0u)
                pcm[0] = (s16)(((int)pcm[0] * sl + 16384) >> 15);
            if (dig_r != 0u)
                pcm[1] = (s16)(((int)pcm[1] * sr + 16384) >> 15);
            pcm += 2;
        }
    }
}

static char locale_initial(u32 str_id, char fallback) {
    void *rm = CALL(FW_A_00069B2C, void *(*)(void))();
    const char *s = rm
        ? CALL(FW_A_00073898, const char *(*)(void *, int))(rm, (int)str_id)
        : (const char *)0;
    return (s && s[0]) ? s[0] : fallback;
}

static void fmt_bal(char *dst, u32 bal_enc, int with_unit) {
    char prefix;
    u32 hdb, whole, frac, pos = 0u;

    if (bal_enc >= 1u && bal_enc <= 6u) {
        prefix = locale_initial(0x6188u, 'L');
        hdb = bal_enc;
    } else {
        prefix = locale_initial(0x6189u, 'R');
        hdb = bal_enc - 6u;
    }
    whole = hdb >> 1;
    frac = (hdb & 1u) ? 5u : 0u;

    dst[pos++] = prefix;
    if (with_unit)
        dst[pos++] = ' ';
    dst[pos++] = (char)('0' + whole);
    dst[pos++] = '.';
    dst[pos++] = (char)('0' + frac);
    if (with_unit) {
        dst[pos++] = ' ';
        dst[pos++] = 'd';
        dst[pos++] = 'B';
    }
    dst[pos] = '\0';
}

u32 iem_audio_get(u8 *settings, u32 prop, u32 *out_prid, char **out_cstr) {
    u8 *bridge, *prefs;
    u32 b0 = 0u, b1 = 0u, curve, mono, bal;

    if (!settings || prop < 0x6182u || prop > 0x6185u)
        return 0u;

    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (prefs) {
        b0 = prefs[0xB3Au] & 3u;
        b1 = prefs[0xB3Bu];
        if (b1 >= 13u)
            b1 = 0u;
    }
    curve = b0 & 1u;
    mono = (b0 >> 1) & 1u;
    bal = b1;

    if (prop == 0x6182u) {
        u32 active = curve + mono + (bal != 0u ? 1u : 0u);
        if (active == 0u) {
            *out_prid = 0x27A2u;
            return 1u;
        }
        if (active >= 2u) {
            *out_prid = 0x27A1u;
            return 1u;
        }
        if (curve != 0u) {
            *out_prid = 0x618Au;
            return 1u;
        }
        if (mono != 0u) {
            *out_prid = 0x618Bu;
            return 1u;
        }
        fmt_bal(g_iem_str_buf, bal, 0);
        *out_prid = 0x27A1u;
        *out_cstr = g_iem_str_buf;
        return 2u;
    }
    if (prop == 0x6183u) {
        *out_prid = curve ? 0x27A1u : 0x27A2u;
        return 1u;
    }
    if (prop == 0x6184u) {
        *out_prid = mono ? 0x27A1u : 0x27A2u;
        return 1u;
    }
    if (bal == 0u) {
        *out_prid = 0x6187u;
        return 1u;
    }
    fmt_bal(g_iem_str_buf, bal, 1);
    *out_prid = 0x27A1u;
    *out_cstr = g_iem_str_buf;
    return 2u;
}

static void notify_settings_prop(u8 *settings, u32 prop) {
    u32 vt = WORD(settings, 0u);
    u32 rel;
    if (!vt)
        return;
    rel = WORD(vt, 0x48u);
    CALL(vt + rel, void (*)(u8 *, u32, u32))(settings, 0x2A2A2A2Au, prop);
}

static void invalidate_focused_view(void) {
    u8 *vm = CALL(FW_A_0006966C, u8 *(*)(void))();
    u8 *focus = vm ? (u8 *)WORD(vm, 0x24u) : (u8 *)0;
    if (focus)
        CALL(FW_A_0008C2DC, void (*)(u8 *))(focus);
}

u32 iem_audio_set(u8 *settings, u32 tag, u32 prop, const u16 *value) {
    u8 *bridge, *prefs;
    u32 b0_raw, b1_raw, b0_clean, b1_clean, b0_new, b1_new;

    if (!settings || tag != 0x70724944u || !value || *value != 0x283Fu)
        return 0u;
    if (prop < 0x6183u || prop > 0x6186u)
        return 0u;

    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0u;

    b0_raw = prefs[0xB3Au];
    b1_raw = prefs[0xB3Bu];
    b0_clean = b0_raw & 3u;
    b1_clean = (b1_raw < 13u) ? b1_raw : 0u;
    b0_new = b0_clean;
    b1_new = b1_clean;

    if (prop == 0x6183u) {
        b0_new = b0_clean ^ 1u;
    } else if (prop == 0x6184u) {
        b0_new = b0_clean ^ 2u;
    } else if (prop == 0x6185u) {
        b1_new = (b1_clean < 12u) ? (b1_clean + 1u) : 0u;
    } else {
        b0_new = 0u;
        b1_new = 0u;
    }

    if (b0_new != b0_raw || b1_new != b1_raw) {
        prefs[0xB3Au] = (u8)b0_new;
        prefs[0xB3Bu] = (u8)b1_new;
        g_iem_prefs_raw = b0_new | (b1_new << 8);
        iem_audio_reapply_live();
        CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
        notify_settings_prop(settings, 0x6182u);
        if (prop == 0x6186u) {
            notify_settings_prop(settings, 0x6183u);
            notify_settings_prop(settings, 0x6184u);
            notify_settings_prop(settings, 0x6185u);
            invalidate_focused_view();
        }
    }
    return 1u;
}
