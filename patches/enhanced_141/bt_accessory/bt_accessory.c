/* 30-Pin Bluetooth Adapter Support (Pin 18 3.3V Power & Digital Line-Out Vol)
 * for iPod Mini 2G (Pixo OS 1.4.1).
 *
 * Persists in prefs[0xB39] (0x00 default):
 *   bit 0: Pin 18 (3.3V) Accessory Power (0=Off, 1=On -> PCF50606 D2REGC1 0xF8)
 *   bit 1: Click Wheel Digital Line-Out Volume (0=Off, 1=On -> COP Q15 scale)
 *
 * Cross-core coherency: shared state lives in uncached 0x1452xxxx .bss
 * (8 B when iem_audio enabled, 12 B standalone; 0 B .data).
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef signed short s16;
typedef unsigned int u32;
typedef signed int s32;

#define BT_PROP_SUMMARY     0x61B9u
#define BT_PROP_PIN18       0x61BAu
#define BT_PROP_WHEEL_VOL   0x61BBu
#define BT_STR_3V3          0x61BCu
#define BT_STR_VOL          0x61BDu
#define STOCK_STR_ON        0x27A1u
#define STOCK_STR_OFF       0x27A2u
#define STOCK_CMD_TOGGLE    0x283Fu

#define TAG_PRID            0x70724944u
#define TAG_WILDCARD        0x2A2A2A2Au

#define ADDR_RAW_VOL        FW_A_10390514
#define ADDR_SC_TRIM        FW_A_10412A20
#define ADDR_HP_DETECT      FW_A_10419764
#define ADDR_ACC_MGR_PTR    FW_A_104195E4

#define WORD(base, off) (*(volatile u32 *)((u32)(base) + (off)))
#define CALL(addr, type) ((type)(addr))

/* Uncached .bss (8 B when iem_audio enabled, 12 B standalone):
 * g_bt_flags[0]: Pin 18 3.3V enabled (0/1)
 * g_bt_flags[1]: Click Wheel Line-Out Vol enabled (0/1)
 * g_bt_flags[2]: Deep-sleep active gate (0=awake, 1=asleep -> forces state=1 OFF)
 * g_bt_flags[3]: Uncached CPU/COP coherent raw_vol mirror (0=unlatched, else 0x80|vol)
 * g_bt_lo_cfg:   0 = unity bypass; 0x80000000 | scale_q15 (0..32767) = active COP atten
 */
volatile u8 g_bt_flags[4];
volatile u32 g_bt_lo_cfg;
#ifndef BT_ACC_WITH_IEM_AUDIO
volatile u32 g_bt_hp_plugged;
#else
extern volatile u32 g_iem_hp_plugged;
extern volatile u32 g_iem_prefs_raw;
extern const u16 k_iem_hdb_q15[25];
#endif

#ifdef BT_ACC_WITH_VOLUME_LIMIT
extern volatile u32 g_vol_limit_cap;
#endif

#ifndef BT_ACC_WITH_IEM_AUDIO
/* Exact parity with k_iem_hdb_q15[25] (0.0..-12.0 dB in 0.5 dB steps). */
static const u16 k_bt_hdb_q15[25] = {
    32768u, 30935u, 29205u, 27571u, 26029u,
    24573u, 23198u, 21900u, 20675u, 19519u,
    18427u, 17396u, 16423u, 15504u, 14637u,
    13818u, 13045u, 12315u, 11627u, 10976u,
    10362u,  9783u,  9235u,  8719u,  8231u
};
#define BT_HDB_TABLE k_bt_hdb_q15
#else
#define BT_HDB_TABLE k_iem_hdb_q15
#endif

static u32 bt_udiv(u32 num, u32 den) {
    u32 quot = 0u, rem = 0u;
    int bit;
    for (bit = 15; bit >= 0; --bit) {
        rem = (rem << 1) | ((num >> bit) & 1u);
        if (rem >= den) {
            rem -= den;
            quot |= (1u << bit);
        }
    }
    return quot;
}

static int bt_curve_hdb(u32 v, u32 iem_curve) {
    if (v >= 127u) return 0;
    if (iem_curve != 0u) {
        if (v <= 64u) return -146 + (int)(v - 1u);
        return -83 + (int)bt_udiv(83u * (v - 64u) + 31u, 63u);
    }
    return -118 + (int)bt_udiv(118u * (v - 1u) + 63u, 126u);
}

static u32 bt_compute_lo_cfg(u32 raw_vol, u32 iem_curve) {
    s32 trim;
    int gain_hdb;
    u32 atten, q;
#ifdef BT_ACC_WITH_VOLUME_LIMIT
    u32 cap_word = g_vol_limit_cap;
    int ceil_enabled = 0, ceil_hdb = 0;
#endif
    if (raw_vol > 127u) raw_vol = 127u;
#ifdef BT_ACC_WITH_VOLUME_LIMIT
    if ((cap_word & 0x80000000u) != 0u) {
        u32 cap_256 = cap_word & 0x1FFu;
        if (cap_256 < 256u) {
            u32 raw_ceil = cap_256 >> 1;
            if (raw_ceil > 127u) raw_ceil = 127u;
            if (raw_ceil == 0u) return 0x80000000u;
            if (raw_vol > raw_ceil) raw_vol = raw_ceil;
            ceil_enabled = 1;
            ceil_hdb = bt_curve_hdb(raw_ceil, iem_curve);
        }
    }
#endif
    if (raw_vol == 0u) return 0x80000000u;
    gain_hdb = bt_curve_hdb(raw_vol, iem_curve);
    trim = (s32)(*(volatile s16 *)ADDR_SC_TRIM);
    if (trim < -40) trim = -40;
    if (trim > 40) trim = 40;
    gain_hdb += (int)(trim * 2);
#ifdef BT_ACC_WITH_VOLUME_LIMIT
    if (ceil_enabled && gain_hdb > ceil_hdb) gain_hdb = ceil_hdb;
#endif
    if (gain_hdb >= 0) return 0u;
    atten = (u32)(-gain_hdb);
    q = 32768u;
    while (atten >= 24u) {
        q = (q * 8231u + 16384u) >> 15;
        atten -= 24u;
    }
    if (atten > 0u)
        q = (q * (u32)BT_HDB_TABLE[atten] + 16384u) >> 15;
    if (q >= 32768u) return 0u;
    if (q == 0u) q = 1u;
    return 0x80000000u | q;
}

static u32 bt_current_iem_curve(void) {
#ifdef BT_ACC_WITH_IEM_AUDIO
    return g_iem_prefs_raw & 1u;
#else
    return 0u;
#endif
}

static void bt_refresh_lo_cfg(u32 raw_vol, u32 iem_curve) {
    g_bt_lo_cfg = (g_bt_flags[1] == 0u) ? 0u : bt_compute_lo_cfg(raw_vol, iem_curve);
}

static void bt_restore_stock_power(void) {
    void *mgr = *(void * volatile *)ADDR_ACC_MGR_PTR;
    if (mgr != (void *)0)
        CALL(FW_A_000C6BCC, void (*)(void *))(mgr);
    else
        (void)CALL(FW_A_001054D8, int (*)(int))(2);
}

static void notify_settings_prop(u8 *settings, u32 prop) {
    u32 vt = WORD(settings, 0u);
    if (!vt) return;
    CALL(vt + WORD(vt, 0x48u), void (*)(u8 *, u32, u32))(settings, TAG_WILDCARD, prop);
}

u32 bt_acc_current_raw_vol(void) {
    u32 cached = (u32)g_bt_flags[3];
    if ((cached & 0x80u) != 0u)
        return cached & 0x7Fu;
    return (u32)(*(volatile u16 *)ADDR_RAW_VOL & 0xFFu);
}

void bt_acc_on_vol_change(u32 raw_vol) {
    u32 v = (raw_vol > 127u) ? 127u : raw_vol;
    g_bt_flags[3] = (u8)(0x80u | v);
    bt_refresh_lo_cfg(v, bt_current_iem_curve());
}

void bt_acc_refresh_lo(u32 raw_vol) {
    bt_refresh_lo_cfg(raw_vol, bt_current_iem_curve());
}

#ifndef BT_ACC_WITH_IEM_AUDIO
void bt_acc_on_hp_change(u32 plugged) {
    g_bt_hp_plugged = 0x80000000u | ((plugged != 0u) ? 1u : 0u);
}
#endif

void bt_acc_sync_prefs(u8 *prefs) {
    u32 raw = prefs ? ((u32)prefs[0xB39u] & 3u) : 0u;
    u32 iem_curve = 0u;
    if (prefs) prefs[0xB39u] = (u8)raw;
#ifdef BT_ACC_WITH_IEM_AUDIO
    if (prefs) iem_curve = (u32)prefs[0xB3Au] & 1u;
#else
    if ((g_bt_hp_plugged & 0x80000000u) == 0u)
        g_bt_hp_plugged = (*(volatile u32 *)ADDR_HP_DETECT != 0u) ? 1u : 0u;
#endif
    g_bt_flags[0] = (u8)(raw & 1u);
    g_bt_flags[1] = (u8)((raw >> 1) & 1u);
    g_bt_flags[2] = 0u;
    bt_refresh_lo_cfg(bt_acc_current_raw_vol(), iem_curve);
    if (g_bt_flags[0] != 0u)
        (void)CALL(FW_A_001054D8, int (*)(int))(3);
}

void bt_acc_reset_prefs(void) {
    u32 was_pin18 = (u32)g_bt_flags[0];
    g_bt_flags[0] = 0u;
    g_bt_flags[1] = 0u;
    g_bt_flags[2] = 0u;
    g_bt_flags[3] = 0u;
    g_bt_lo_cfg = 0u;
    if (was_pin18 != 0u)
        bt_restore_stock_power();
}

void bt_acc_on_sleep(void) {
    if (g_bt_flags[0] != 0u && g_bt_flags[2] == 0u) {
        g_bt_flags[2] = 1u;
        (void)CALL(FW_A_001054D8, int (*)(int))(1);
    }
}

void bt_acc_on_wake(void) {
    g_bt_flags[2] = 0u;
    if (g_bt_flags[0] != 0u)
        (void)CALL(FW_A_001054D8, int (*)(int))(3);
}

u32 bt_acc_get(u8 *settings, u32 prop_id) {
    u8 *bridge = settings ? (u8 *)WORD(settings, 0x58u) : (u8 *)0;
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    u32 bits = prefs ? ((u32)prefs[0xB39u] & 3u) : 0u;
    if (prop_id == BT_PROP_SUMMARY)
        return (bits == 0u) ? STOCK_STR_OFF : (bits == 1u) ? BT_STR_3V3 : (bits == 2u) ? BT_STR_VOL : STOCK_STR_ON;
    if (prop_id == BT_PROP_PIN18)
        return (bits & 1u) ? STOCK_STR_ON : STOCK_STR_OFF;
    return (bits & 2u) ? STOCK_STR_ON : STOCK_STR_OFF;
}

int bt_acc_set(u8 *settings, u32 tag, u32 prop_id, const u16 *val_ptr) {
    u8 *bridge, *prefs;
    u32 val, mask, old_raw, old_bits, new_bits;
    if (!settings || tag != TAG_PRID || !val_ptr) return 0;
    if (prop_id != BT_PROP_PIN18 && prop_id != BT_PROP_WHEEL_VOL) return 0;
    val = (u32)(*val_ptr);
    if (val != STOCK_CMD_TOGGLE && val != STOCK_STR_ON && val != STOCK_STR_OFF) return 0;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs) return 0;
    mask = (prop_id == BT_PROP_PIN18) ? 1u : 2u;
    old_raw = (u32)prefs[0xB39u];
    old_bits = old_raw & 3u;
    new_bits = (val == STOCK_CMD_TOGGLE) ? (old_bits ^ mask)
             : (val == STOCK_STR_ON)     ? (old_bits | mask)
                                         : (old_bits & ~mask);
    if (new_bits != old_raw) {
        prefs[0xB39u] = (u8)new_bits;
        g_bt_flags[0] = (u8)(new_bits & 1u);
        g_bt_flags[1] = (u8)((new_bits >> 1) & 1u);
        if (prop_id == BT_PROP_PIN18) {
            if ((new_bits & 1u) != 0u) {
                g_bt_flags[2] = 0u;
                (void)CALL(FW_A_001054D8, int (*)(int))(3);
            } else if ((old_bits & 1u) != 0u) {
                bt_restore_stock_power();
            }
        } else {
            bt_refresh_lo_cfg(bt_acc_current_raw_vol(), bt_current_iem_curve());
        }
        CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
        notify_settings_prop(settings, prop_id);
        notify_settings_prop(settings, BT_PROP_SUMMARY);
    }
    return 1;
}

void bt_acc_process_pcm(u8 *queue, u32 bytes, u32 lo_cfg) {
    u32 pcm_addr, frames, scale, i;
    s16 *pcm;
    if ((lo_cfg & 0x80000000u) == 0u || !queue || bytes < 4u || (bytes & 3u) != 0u) return;
    if (queue[0x69u] != 0u || queue[0x95u] != 16u || (queue[0x94u] != 1u && queue[0x94u] != 2u)) return;
    pcm_addr = WORD(queue, 0xDCu);
    if (pcm_addr == 0u || (pcm_addr & 1u) != 0u) return;
    scale = lo_cfg & 0xFFFFu;
    if (scale >= 32768u) return;
    frames = bytes >> 2;
    pcm = (s16 *)pcm_addr;
    if (scale == 0u) {
        if ((pcm_addr & 3u) == 0u) {
            u32 *wp = (u32 *)pcm_addr;
            for (i = 0u; i < frames; ++i) wp[i] = 0u;
        } else {
            u32 samples = frames << 1;
            for (i = 0u; i < samples; ++i) pcm[i] = 0;
        }
        return;
    }
    {
        u32 samples = frames << 1;
        s32 q = (s32)scale;
        for (i = 0u; i < samples; ++i)
            pcm[i] = (s16)((((s32)pcm[i]) * q + 16384) >> 15);
    }
}
