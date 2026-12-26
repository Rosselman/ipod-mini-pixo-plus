/* PP5022/PP5020 COP Unified 2-Stage EQ & Shelving Tone Engine (Q2.30 DFI +
 * 30-Bit Error Feedback + Q15.16 Adaptive LP1) for Pixo OS 1.4.1.
 * Unifies Settings -> Sound -> EQ (Menu 0x61E0 -> Preset Menu 0x6202 + Bass /
 * Treble / Mode / Treble Freq / Reset). Persists preset ID in prefs[0xB17]
 * (0=Off, 1..8=Presets, 9=Custom) and shelves in prefs[0xB3D..0xB3E].
 * 436 B .bss, 0 B .data, 0 B IRAM.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef unsigned long long u64;
typedef short s16;
typedef int s32;
typedef long long s64;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

/* Pre-attenuation for Custom (prefs[0xB17] == 9) manual shelves:
 * 10^(-0.3505 / 20) in Q30 so worst-case manual shelf |H(e^jw)|_inf <= -0.3505 dB.
 */
#define K_CUSTOM_PRE_Q30 1031275903u

typedef struct {
    s32 b0, b1, b2, na1, na2;
    u32 k_lp1_q16;
    u32 flags;
} ToneCoeffBank;

typedef struct {
    s32 st_l[5];        /* +0:  Stage 1 shelf state L */
    s32 st_r[5];        /* +20: Stage 1 shelf state R */
    s32 lp_l[2];        /* +40: Adaptive LP1 state L */
    s32 lp_r[2];        /* +48: Adaptive LP1 state R */
    u32 p_env;          /* +56 */
    u32 alpha_cur;      /* +60 */
    u32 reset_seq;      /* +64 */
    u32 rate_mode;      /* +68 */
    s32 eq_st_l[5];     /* +72: Stage 0 midrange peaking biquad state L */
    s32 eq_st_r[5];     /* +92: Stage 0 midrange peaking biquad state R */
    s16 xf_buf[128];    /* +112: 64 stereo frames crossfade scratch */
    u32 active_preset;  /* +368: active COP state tag (bit7=custom_on | mid_pid) */
} ToneCopState;

_Static_assert(sizeof(ToneCopState) == 372u, "ToneCopState must be 372 bytes");

/* Uncached 0x1452xxxx shared + COP state (56 + 4 + 4 + 372 = 436 B .bss, 0 B .data). */
volatile ToneCoeffBank g_tone_bank[2];
volatile u32 g_tone_cfg;
volatile u32 g_tone_reset_seq;
ToneCopState g_tone_state;

extern void hw_tone_biquad_ch(s16 *pcm, u32 frames, const ToneCoeffBank *bank, s32 *st);
extern void hw_tone_biquad_mono(s16 *pcm, u32 frames, const ToneCoeffBank *bank, s32 *st);
extern void hw_tone_shelf1_ch(s16 *pcm, u32 frames, const ToneCoeffBank *bank, s32 *st);
extern void hw_tone_adaptive_ch(s16 *pcm, u32 frames, u32 k_lp1, u32 alpha_q14, s32 *lp_st);
extern void hw_tone_adaptive_mono(s16 *pcm, u32 frames, u32 k_lp1, u32 alpha_q14, s32 *lp_st);

#ifdef HW_TONE_WITH_IEM_AUDIO
extern const u16 k_iem_hdb_q15[25];
extern void iem_audio_process_pcm(u8 *queue, u32 bytes, u32 cfg);
#endif
#ifdef HW_TONE_WITH_BT_ACC
extern void bt_acc_process_pcm(u8 *queue, u32 bytes, u32 lo_cfg);
#endif

/* 9 rates: 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000 Hz. */
static const u32 k_tan_bass[2][9] = {
    {13715784u, 9948400u, 9139440u, 6853422u, 4972493u, 4568396u, 3426153u, 2486033u, 2284033u},
    {21126329u, 15314813u, 14068106u, 10546858u, 7651185u, 7029230u, 5271395u, 3824816u, 3514013u},
};

/* Scale-invariant Q28 round(tan(pi * min(fc, 0.42 * fs) / fs) * 2^28) for fc = {8000, 4000, 10000} Hz. */
static const u32 k_tan_treb[3][9] = {
    /* 0: 8 kHz */
    {1045487074u, 1045487074u, 1045487074u, 1045487074u, 583784850u, 464943848u, 268435456u, 172022114u, 154981283u},
    /* 1: 4 kHz */
    {1045487074u, 583784850u, 464943848u, 268435456u, 172022114u, 154981283u, 111189606u, 78630966u, 71927064u},
    /* 2: 10 kHz */
    {1045487074u, 1045487074u, 1045487074u, 1045487074u, 1045487074u, 1001814760u, 401742050u, 231840786u, 205977770u},
};

static const u32 k_gain_A[11] = {
    190037749u, 207176207u, 225860289u, 246229384u, 268435456u, 292644171u,
    319036137u, 347808249u, 379175160u, 413370879u, 450650522u,
};

static const u32 k_gain_invA[11] = {
    379175160u, 347808249u, 319036137u, 292644171u, 268435456u, 246229384u,
    225860289u, 207176207u, 190037749u, 174317054u, 159896839u,
};

static const u32 k_pre_q30[7] = {
    1073741824u, 903441152u, 760150995u, 639587354u, 538145692u, 452793170u, 380977973u,
};

static const u16 k_adap_alpha_q14[6] = {
    3088u, 6759u, 11122u, 16306u, 22469u, 29792u,
};

static const u16 k_lp1_130_q16[9] = {
    3186u, 2342u, 2158u, 1632u, 1192u, 1097u, 826u, 601u, 553u,
};

/* Stock Str IDs for presets 0..8 (Off, Rock, Acoustic, Jazz, Classical,
 * Electronic, Bass Booster, Vocal Booster, Treble Booster).
 */
static const u16 k_preset_sids[9] = {
    0x27E4u, 0x2851u, 0x2841u, 0x284Au, 0x2844u, 0x2847u, 0x2842u, 0x2856u, 0x2854u,
};

/* Canonical shelf assignments written into prefs[0xB3D..0xB3E] for presets 1..8 (16 B .rodata). */
static const struct {
    u8 b_enc; /* prefs[0xB3D] low nibble (preserves high nibble Bass Mode) */
    u8 t_raw; /* prefs[0xB3E]: (tf_idx << 4) | t_enc */
} k_preset_shelves[8] = {
    { 3u, 0x12u }, /* 1 Rock:           Bass +4.5 dB, Treble +3.0 dB @  4 kHz */
    { 2u, 0x02u }, /* 2 Acoustic:       Bass +3.0 dB, Treble +3.0 dB @  8 kHz */
    { 2u, 0x01u }, /* 3 Jazz:           Bass +3.0 dB, Treble +1.5 dB @  8 kHz */
    { 2u, 0x22u }, /* 4 Classical:      Bass +3.0 dB, Treble +3.0 dB @ 10 kHz */
    { 4u, 0x03u }, /* 5 Electronic:     Bass +6.0 dB, Treble +4.5 dB @  8 kHz */
    { 4u, 0x00u }, /* 6 Bass Booster:   Bass +6.0 dB, Treble  0.0 dB @  8 kHz */
    { 9u, 0x2Au }, /* 7 Vocal Booster:  Bass -3.0 dB, Treble -1.5 dB @ 10 kHz */
    { 0u, 0x14u }, /* 8 Treble Booster: Bass  0.0 dB, Treble +6.0 dB @  4 kHz */
};

/* 1-stage Q2.30 RBJ midrange peaking biquad {b0, b1, b2, na1, na2} (160 B .rodata).
 * Headroom pre-attenuation is baked into {b0, b1, b2} so composite Stage 0 * Stage 1
 * satisfies |H(e^jw)|_inf <= -0.3505 dB across all 9 sample rates & Bass Modes.
 */
static const s32 k_eq_mid_presets[8][5] = {
    /* 1 Rock:           650 Hz, -2.5 dB, Q=1.00, pre=-0.351 dB */
    { 1018142907, -1949500250,  939747251,  2029894321,  -964888390 },
    /* 2 Acoustic:       320 Hz, -2.0 dB, Q=1.10, pre=-0.351 dB */
    { 1026398478, -2013487422,  989183432,  2096519777, -1024958813 },
    /* 3 Jazz:          2200 Hz, +1.8 dB, Q=1.00, pre=-2.151 dB */
    {  861758165, -1400118548,  610073293,  1793555392,  -811677986 },
    /* 4 Classical:      280 Hz, -1.5 dB, Q=1.00, pre=-0.351 dB */
    { 1027736410, -2016944084,  990813693,  2100119029, -1028049453 },
    /* 5 Electronic:     450 Hz, -2.5 dB, Q=1.00, pre=-0.351 dB */
    { 1022015628, -1984771508,  966842202,  2066619774,  -997132784 },
    /* 6 Bass Booster:   300 Hz, -1.5 dB, Q=1.10, pre=-0.351 dB */
    { 1027825030, -2017823243,  991842842,  2101034496, -1029213369 },
    /* 7 Vocal Booster: 2400 Hz, +4.0 dB, Q=0.90, pre=-4.351 dB */
    {  699708073, -1067941537,  433861188,  1762371562,  -796931953 },
    /* 8 Treble Booster: 400 Hz, -1.5 dB, Q=1.00, pre=-0.351 dB */
    { 1026291343, -1997079027,  974035235,  2079434527, -1009074176 },
};

static int decode_step(u32 enc) {
    if (enc == 0u || enc >= 11u)
        return 0;
    return (enc <= 6u) ? (int)enc : ((int)enc - 11);
}

static u32 tone_udiv32(u32 num, u32 den) {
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

static u32 tone_udiv64_32(u64 num, u32 den) {
    u64 d = (u64)den;
    u64 q = 0ULL;
    u64 bit = 1ULL;
    if (den == 0u || num < d)
        return 0u;
    while ((d & 0x8000000000000000ULL) == 0ULL && (d << 1) <= num) {
        d <<= 1;
        bit <<= 1;
    }
    while (bit != 0ULL) {
        if (num >= d) {
            num -= d;
            q |= bit;
        }
        d >>= 1;
        bit >>= 1;
    }
    return (u32)q;
}

static s32 tone_sdiv64_32_round(s64 num, u32 den) {
    u64 half = (u64)den >> 1;
    if (num >= 0)
        return (s32)tone_udiv64_32((u64)num + half, den);
    return -(s32)tone_udiv64_32((u64)(-num) + half, den);
}

static u32 map_fs_idx(u32 fs) {
    if (fs <= 9512u) return 0u;
    if (fs <= 11512u) return 1u;
    if (fs <= 14000u) return 2u;
    if (fs <= 19025u) return 3u;
    if (fs <= 23025u) return 4u;
    if (fs <= 28000u) return 5u;
    if (fs <= 38050u) return 6u;
    if (fs <= 46050u) return 7u;
    return 8u;
}

static void hw_tone_synth_bank(ToneCoeffBank *out, u32 fs_idx, u32 b_raw, u32 t_raw, u32 custom_pre) {
    u32 b_mode = (b_raw >> 4) & 3u;
    u32 t_freq = (t_raw >> 4) & 3u;
    int b_step = decode_step(b_raw & 0x0Fu);
    int t_step = decode_step(t_raw & 0x0Fu);
    u32 adap, has_b, has_t, alpha_max;
    int eff_b, pos;
    u32 g_pre;
    s32 B0, B1, A1, gT0, gT1, C1;

    if (b_mode >= 3u)
        b_mode = 0u;
    if (t_freq >= 3u)
        t_freq = 0u;
    adap = (b_mode == 0u && b_step > 0) ? 1u : 0u;
    eff_b = adap ? 0 : b_step;
    has_b = (eff_b != 0) ? 1u : 0u;
    has_t = (t_step != 0) ? 1u : 0u;

    pos = 0;
    if (eff_b > pos)
        pos = eff_b;
    if (t_step > pos)
        pos = t_step;
    g_pre = k_pre_q30[pos];
    if (custom_pre)
        g_pre = (u32)(((u64)g_pre * (u64)K_CUSTOM_PRE_Q30 + (1ULL << 29)) >> 30);

    if (has_b) {
        u32 b_fidx = (b_mode == 2u) ? 1u : 0u;
        u32 Kb = k_tan_bass[b_fidx][fs_idx];
        u32 Ab = k_gain_A[eff_b + 4];
        u32 iAb = k_gain_invA[eff_b + 4];
        u32 KA = (u32)(((u64)Kb * (u64)Ab + (1ULL << 27)) >> 28);
        u32 KiA = (u32)(((u64)Kb * (u64)iAb + (1ULL << 27)) >> 28);
        u32 one = 1u << 28;
        u32 den_b = one + KiA;
        B0 = tone_sdiv64_32_round((s64)(one + KA) << 30, den_b);
        B1 = tone_sdiv64_32_round(((s64)KA - (s64)one) << 30, den_b);
        A1 = tone_sdiv64_32_round(((s64)KiA - (s64)one) << 30, den_b);
    } else {
        B0 = (s32)(1u << 30);
        B1 = 0;
        A1 = 0;
    }

    if (has_t) {
        u32 Kt = k_tan_treb[t_freq][fs_idx];
        u32 At = k_gain_A[t_step + 4];
        u32 iAt = k_gain_invA[t_step + 4];
        u32 den_t = iAt + Kt;
        gT0 = tone_sdiv64_32_round((s64)(At + Kt) * (s64)g_pre, den_t);
        gT1 = tone_sdiv64_32_round(((s64)Kt - (s64)At) * (s64)g_pre, den_t);
        C1 = tone_sdiv64_32_round(((s64)Kt - (s64)iAt) << 30, den_t);
    } else {
        gT0 = (s32)g_pre;
        gT1 = 0;
        C1 = 0;
    }

    out->b0 = (s32)(((s64)B0 * (s64)gT0 + (1LL << 29)) >> 30);
    out->b1 = (s32)(((s64)B0 * (s64)gT1 + (s64)B1 * (s64)gT0 + (1LL << 29)) >> 30);
    out->b2 = (s32)(((s64)B1 * (s64)gT1 + (1LL << 29)) >> 30);
    out->na1 = -(A1 + C1);
    out->na2 = -(s32)(((s64)A1 * (s64)C1 + (1LL << 29)) >> 30);
    out->k_lp1_q16 = (u32)k_lp1_130_q16[fs_idx];
    alpha_max = adap ? (u32)k_adap_alpha_q14[b_step - 1] : 0u;
    out->flags = has_t | (has_b << 1) | (adap << 2) | ((custom_pre & 1u) << 3) | (fs_idx << 4) | (alpha_max << 16);
}

#ifdef HW_TONE_WITH_IEM_AUDIO
static void fold_bank_q15(ToneCoeffBank *b, u32 dig) {
    if (dig != 0u) {
        s64 q = (s64)k_iem_hdb_q15[(dig <= 24u) ? dig : 24u];
        b->b0 = (s32)(((s64)b->b0 * q + 16384LL) >> 15);
        b->b1 = (s32)(((s64)b->b1 * q + 16384LL) >> 15);
        b->b2 = (s32)(((s64)b->b2 * q + 16384LL) >> 15);
    }
}
#endif
#ifdef HW_TONE_WITH_BT_ACC
static void fold_scale_q15(ToneCoeffBank *b, u32 q15) {
    if (q15 < 32768u) {
        s64 q = (s64)q15;
        b->b0 = (s32)(((s64)b->b0 * q + 16384LL) >> 15);
        b->b1 = (s32)(((s64)b->b1 * q + 16384LL) >> 15);
        b->b2 = (s32)(((s64)b->b2 * q + 16384LL) >> 15);
    }
}
#endif

__attribute__((noinline)) static void zero_eq_preset_state(void) {
    u32 i;
    for (i = 0u; i < 5u; ++i) {
        g_tone_state.eq_st_l[i] = 0;
        g_tone_state.eq_st_r[i] = 0;
    }
}

__attribute__((noinline)) static void mirror_eq_preset_lr(void) {
    u32 i;
    for (i = 0u; i < 5u; ++i)
        g_tone_state.eq_st_r[i] = g_tone_state.eq_st_l[i];
}

__attribute__((noinline)) static void mix_mono_inplace(s16 *buf, u32 frames) {
    u32 i;
    for (i = 0u; i < frames; ++i) {
        s16 m = (s16)(((s32)buf[i << 1] + (s32)buf[(i << 1) + 1u]) >> 1);
        buf[i << 1] = m;
        buf[(i << 1) + 1u] = m;
    }
}

__attribute__((noinline)) static void apply_q15_buf(s16 *buf, u32 frames, u32 bt_lo, u32 dl, u32 dr) {
#if defined(HW_TONE_WITH_BT_ACC) || defined(HW_TONE_WITH_IEM_AUDIO)
    u32 i;
    s32 ql = 32768;
    s32 qr = 32768;
#ifdef HW_TONE_WITH_BT_ACC
    if (bt_lo != 0u) {
        ql = (s32)(bt_lo & 0xFFFFu);
        qr = ql;
    }
#else
    (void)bt_lo;
#endif
#ifdef HW_TONE_WITH_IEM_AUDIO
    if (ql == 32768 && (dl != 0u || dr != 0u)) {
        ql = (s32)k_iem_hdb_q15[(dl <= 24u) ? dl : 24u];
        qr = (s32)k_iem_hdb_q15[(dr <= 24u) ? dr : 24u];
    }
#else
    (void)dl;
    (void)dr;
#endif
    if (ql >= 32768 && qr >= 32768)
        return;
    for (i = 0u; i < frames; ++i) {
        s32 l = ((s32)buf[i << 1] * ql + 16384) >> 15;
        s32 r = ((s32)buf[(i << 1) + 1u] * qr + 16384) >> 15;
        buf[i << 1] = (s16)l;
        buf[(i << 1) + 1u] = (s16)r;
    }
#else
    (void)buf;
    (void)frames;
    (void)bt_lo;
    (void)dl;
    (void)dr;
#endif
}

__attribute__((noinline)) static void run_preset_mid1(s16 *buf, u32 n, u32 pid, u32 mono) {
    const ToneCoeffBank *mid;
    if (n == 0u || pid == 0u || pid >= 9u)
        return;
    mid = (const ToneCoeffBank *)k_eq_mid_presets[pid - 1u];
    if (mono) {
        hw_tone_biquad_mono(buf, n, mid, g_tone_state.eq_st_l);
        mirror_eq_preset_lr();
        return;
    }
    hw_tone_biquad_ch(buf, n, mid, g_tone_state.eq_st_l);
    hw_tone_biquad_ch(buf + 1, n, mid, g_tone_state.eq_st_r);
}

static void mirror_lr_state(u32 include_lp) {
    u32 i;
    for (i = 0u; i < 5u; ++i)
        g_tone_state.st_r[i] = g_tone_state.st_l[i];
    if (include_lp) {
        g_tone_state.lp_r[0] = g_tone_state.lp_l[0];
        g_tone_state.lp_r[1] = g_tone_state.lp_l[1];
    }
}

__attribute__((noinline)) static void run_shelf_stage(
    s16 *pcm,
    u32 frames,
    const ToneCoeffBank *bank_in,
    u32 use_mono,
    u32 fold_q15,
    u32 bt_lo,
    u32 dig_l,
    u32 dig_r
) {
    ToneCoeffBank bank = *bank_in;
    u32 adap = (bank.flags >> 2) & 1u;
    if (frames == 0u)
        return;

    if (adap == 0u) {
        if (fold_q15) {
#ifdef HW_TONE_WITH_BT_ACC
            if (bt_lo != 0u)
                fold_scale_q15(&bank, bt_lo & 0xFFFFu);
#else
            (void)bt_lo;
#endif
        }
        if (use_mono) {
#ifdef HW_TONE_WITH_IEM_AUDIO
            if (fold_q15 && bt_lo == 0u && dig_l == dig_r) {
                fold_bank_q15(&bank, dig_l);
                hw_tone_biquad_mono(pcm, frames, &bank, g_tone_state.st_l);
            } else {
                hw_tone_biquad_mono(pcm, frames, &bank, g_tone_state.st_l);
                if (fold_q15 && bt_lo == 0u && (dig_l != 0u || dig_r != 0u))
                    apply_q15_buf(pcm, frames, 0u, dig_l, dig_r);
            }
#else
            (void)dig_l;
            (void)dig_r;
            hw_tone_biquad_mono(pcm, frames, &bank, g_tone_state.st_l);
#endif
            mirror_lr_state(0u);
        } else {
#ifdef HW_TONE_WITH_IEM_AUDIO
            if (fold_q15 && bt_lo == 0u) {
                ToneCoeffBank bank_l = bank;
                fold_bank_q15(&bank_l, dig_l);
                hw_tone_biquad_ch(pcm, frames, &bank_l, g_tone_state.st_l);
                if (dig_r == dig_l) {
                    hw_tone_biquad_ch(pcm + 1, frames, &bank_l, g_tone_state.st_r);
                } else {
                    ToneCoeffBank bank_r = bank;
                    fold_bank_q15(&bank_r, dig_r);
                    hw_tone_biquad_ch(pcm + 1, frames, &bank_r, g_tone_state.st_r);
                }
            } else {
                hw_tone_biquad_ch(pcm, frames, &bank, g_tone_state.st_l);
                hw_tone_biquad_ch(pcm + 1, frames, &bank, g_tone_state.st_r);
            }
#else
            hw_tone_biquad_ch(pcm, frames, &bank, g_tone_state.st_l);
            hw_tone_biquad_ch(pcm + 1, frames, &bank, g_tone_state.st_r);
#endif
        }
        return;
    }

    /* Adaptive Bass (b_mode == 0 && b_step > 0) */
    {
        u32 pos = 0u;
        u32 p_env = g_tone_state.p_env;
        u32 alpha_cur = g_tone_state.alpha_cur;
        u32 alpha_max = bank.flags >> 16;
        u32 k_lp1 = bank.k_lp1_q16;
        u32 has_t = bank.flags & 1u;

        if (!has_t) {
            g_tone_state.st_l[0] = 0;
            g_tone_state.st_l[2] = 0;
            g_tone_state.st_l[4] = 0;
            g_tone_state.st_r[0] = 0;
            g_tone_state.st_r[2] = 0;
            g_tone_state.st_r[4] = 0;
        }

        while (pos < frames) {
            u32 n = frames - pos;
            if (n > 16u)
                n = 16u;
            s16 *sub = pcm + (pos << 1);
            u32 p_sub = 0u;
            u32 k;

            if (use_mono) {
                s32 wq = g_tone_state.lp_l[1] >> 16;
                p_sub = (u32)(wq < 0 ? -wq : wq);
                if (has_t) {
                    hw_tone_biquad_mono(sub, n, &bank, g_tone_state.st_l);
                    for (k = 0u; k < n; ++k) {
                        s32 v = (s32)sub[k << 1];
                        u32 av = (u32)(v < 0 ? -v : v);
                        if (av > p_sub)
                            p_sub = av;
                    }
                } else {
                    for (k = 0u; k < n; ++k) {
                        s32 m = ((s32)sub[k << 1] + (s32)sub[(k << 1) + 1]) >> 1;
                        u32 am = (u32)(m < 0 ? -m : m);
                        sub[k << 1] = (s16)m;
                        if (am > p_sub)
                            p_sub = am;
                    }
                }
            } else {
                if (has_t) {
                    hw_tone_shelf1_ch(sub, n, &bank, g_tone_state.st_l);
                    hw_tone_shelf1_ch(sub + 1, n, &bank, g_tone_state.st_r);
                }
                {
                    s32 wl = g_tone_state.lp_l[1] >> 16;
                    s32 wr = g_tone_state.lp_r[1] >> 16;
                    u32 al = (u32)(wl < 0 ? -wl : wl);
                    u32 ar = (u32)(wr < 0 ? -wr : wr);
                    p_sub = (al > ar) ? al : ar;
                }
                for (k = 0u; k < (n << 1); ++k) {
                    s32 v = (s32)sub[k];
                    u32 av = (u32)(v < 0 ? -v : v);
                    if (av > p_sub)
                        p_sub = av;
                }
            }

            if (p_sub >= p_env) {
                p_env = p_sub;
            } else {
                p_env -= (p_env - p_sub) >> 8;
            }

            {
                u32 alpha_tgt;
                if (p_env == 0u) {
                    alpha_tgt = alpha_max;
                } else if (p_env >= 32760u) {
                    alpha_tgt = 0u;
                } else {
                    u32 numerator = (32760u - p_env) << 14;
                    if (numerator >= p_env * alpha_max) {
                        alpha_tgt = alpha_max;
                    } else {
                        alpha_tgt = tone_udiv32(numerator, p_env);
                    }
                }
                if (alpha_tgt <= alpha_cur) {
                    alpha_cur = alpha_tgt;
                } else {
                    alpha_cur += (alpha_tgt - alpha_cur + 31u) >> 5;
                }
            }

            if (use_mono) {
                hw_tone_adaptive_mono(sub, n, k_lp1, alpha_cur, g_tone_state.lp_l);
            } else {
                hw_tone_adaptive_ch(sub, n, k_lp1, alpha_cur, g_tone_state.lp_l);
                hw_tone_adaptive_ch(sub + 1, n, k_lp1, alpha_cur, g_tone_state.lp_r);
            }
            pos += n;
        }
        g_tone_state.p_env = p_env;
        g_tone_state.alpha_cur = alpha_cur;
        if (use_mono)
            mirror_lr_state(1u);
        if (fold_q15)
            apply_q15_buf(pcm, frames, bt_lo, dig_l, dig_r);
    }
}

void hw_tone_sync_prefs(u8 *prefs) {
    u32 b_raw = prefs ? (u32)prefs[0xB3Du] : 0u;
    u32 t_raw = prefs ? (u32)prefs[0xB3Eu] : 0u;
    u32 raw_preset = prefs ? (u32)prefs[0xB17u] : 0u;
    u32 b_mode = (b_raw >> 4) & 3u;
    u32 t_freq, mid_pid, custom_pre;
    int b_step, t_step;
    u32 b_enc, t_enc, manual_on, b_clean, t_clean, fs_idx, old_cfg, old_mid, old_cust, next_idx, gen;

    if (b_mode >= 3u)
        b_mode = 0u;
    if (raw_preset >= 10u) {
        raw_preset = 0u;
        if (prefs)
            prefs[0xB17u] = 0u;
    }

    /* Presets 1..8 enforce their canonical Bass / Treble / Treble Freq shelves
     * (including seamless migration from Phase 40B flash where 0xB3D..0xB3E were 0)
     * while preserving the user's chosen Bass Mode (Adaptive / 130 Hz / 200 Hz).
     */
    if (raw_preset >= 1u && raw_preset <= 8u) {
        b_raw = (b_mode << 4) | (u32)k_preset_shelves[raw_preset - 1u].b_enc;
        t_raw = (u32)k_preset_shelves[raw_preset - 1u].t_raw;
        if (prefs) {
            prefs[0xB3Du] = (u8)b_raw;
            prefs[0xB3Eu] = (u8)t_raw;
        }
        mid_pid = raw_preset;
        custom_pre = 0u;
    } else {
        mid_pid = 0u;
        custom_pre = (raw_preset == 9u) ? 1u : 0u;
    }

    t_freq = (t_raw >> 4) & 3u;
    if (t_freq >= 3u)
        t_freq = 0u;
    b_step = decode_step(b_raw & 0x0Fu);
    t_step = decode_step(t_raw & 0x0Fu);
    b_enc = (b_step == 0) ? 0u : (b_raw & 0x0Fu);
    t_enc = (t_step == 0) ? 0u : (t_raw & 0x0Fu);
    manual_on = (b_step != 0 || t_step != 0) ? 1u : 0u;

    if (raw_preset == 9u && !manual_on) {
        raw_preset = 0u;
        custom_pre = 0u;
        if (prefs)
            prefs[0xB17u] = 0u;
    }

    b_clean = (b_mode << 4) | b_enc;
    t_clean = (t_freq << 4) | t_enc;

    old_cfg = g_tone_cfg;
    old_mid = (old_cfg >> 4) & 0x0Fu;
    old_cust = (old_cfg >> 2) & 1u;
    if ((g_tone_state.active_preset & 0x0Fu) > 0u && (g_tone_state.active_preset & 0x0Fu) < 9u && old_mid == 0u)
        old_mid = g_tone_state.active_preset & 0x0Fu;
    if ((g_tone_state.active_preset & 0x80u) != 0u)
        old_cust = 1u;

    if (!manual_on && mid_pid == 0u) {
        if (prefs != 0 && (old_mid != 0u || old_cust != 0u)) {
            gen = ((old_cfg >> 24) + 1u) & 0xFFu;
            /* Preserve old shelf bank slot & bytes in bits 23..8/2..1 for 64-frame fade-out */
            g_tone_cfg = (gen << 24) | (old_cfg & 0x00FFFF06u) | 0x08u;
        } else {
            if (!prefs)
                g_tone_state.active_preset = 0u;
            g_tone_cfg = 0u;
        }
        return;
    }

    if (manual_on) {
        ToneCoeffBank tmp;
        fs_idx = (g_tone_state.rate_mode & 0x40u)
            ? (g_tone_state.rate_mode & 0x0Fu)
            : 7u;
        if (fs_idx >= 9u)
            fs_idx = 7u;
        hw_tone_synth_bank(&tmp, fs_idx, b_clean, t_clean, custom_pre);
        next_idx = ((old_cfg >> 1) & 1u) ^ 1u;
        g_tone_bank[next_idx].b0 = tmp.b0;
        g_tone_bank[next_idx].b1 = tmp.b1;
        g_tone_bank[next_idx].b2 = tmp.b2;
        g_tone_bank[next_idx].na1 = tmp.na1;
        g_tone_bank[next_idx].na2 = tmp.na2;
        g_tone_bank[next_idx].k_lp1_q16 = tmp.k_lp1_q16;
        g_tone_bank[next_idx].flags = tmp.flags;
        __asm__ volatile("" ::: "memory");
    } else {
        next_idx = (old_cfg >> 1) & 1u;
    }

    gen = ((old_cfg >> 24) + 1u) & 0xFFu;
    g_tone_cfg = (gen << 24) | (t_clean << 16) | (b_clean << 8) | (mid_pid << 4) | (custom_pre << 2) | (next_idx << 1) | manual_on;
}

void hw_tone_process_pcm(u8 *queue, u32 bytes, u32 tone_cfg, u32 eff_iem_cfg) {
    u32 pcm_addr, fs, fs_idx, cfg2, cur_seq, prev_rm, adap, frames, use_mono;
    u32 cur_mid, custom_pre, fade_out, manual_on, stream_reset, prev_tag, prev_mid, cur_tag;
    const volatile ToneCoeffBank *src;
    ToneCoeffBank bank;
    s16 *pcm;
#ifdef HW_TONE_WITH_BT_ACC
    u32 bt_lo = ((eff_iem_cfg & 0x80000000u) != 0u) ? eff_iem_cfg : 0u;
#ifdef HW_TONE_WITH_IEM_AUDIO
    u32 iem_cfg = (bt_lo != 0u) ? 0u : eff_iem_cfg;
#endif
#elif defined(HW_TONE_WITH_IEM_AUDIO)
    u32 iem_cfg = eff_iem_cfg;
#endif
#ifdef HW_TONE_WITH_IEM_AUDIO
    u32 dig_l = iem_cfg & 0x1Fu;
    u32 dig_r = (iem_cfg >> 8) & 0x1Fu;
    u32 iem_mono = (iem_cfg >> 16) & 1u;
#elif !defined(HW_TONE_WITH_BT_ACC)
    (void)eff_iem_cfg;
#endif
    u32 bt_lo_arg = 0u;
    u32 dl_arg = 0u;
    u32 dr_arg = 0u;
#ifdef HW_TONE_WITH_BT_ACC
    bt_lo_arg = bt_lo;
#endif
#ifdef HW_TONE_WITH_IEM_AUDIO
    dl_arg = dig_l;
    dr_arg = dig_r;
#endif

    if (!queue || bytes < 4u || (bytes & 3u) != 0u)
        return;
    if (queue[0x69u] != 0u || queue[0x95u] != 16u)
        return;
    if (queue[0x94u] != 1u && queue[0x94u] != 2u)
        return;

    pcm_addr = WORD(queue, 0xDCu);
    if (pcm_addr == 0u || (pcm_addr & 1u) != 0u)
        return;

    fs = WORD(queue, 0x8Cu);
    if (fs == 0u) {
#ifdef HW_TONE_WITH_IEM_AUDIO
        if (iem_cfg != 0u)
            iem_audio_process_pcm(queue, bytes, iem_cfg);
#endif
#ifdef HW_TONE_WITH_BT_ACC
        if (bt_lo != 0u)
            bt_acc_process_pcm(queue, bytes, bt_lo);
#endif
        return;
    }

    fs_idx = map_fs_idx(fs);
    cfg2 = g_tone_cfg;
    if (cfg2 == 0u) {
#ifdef HW_TONE_WITH_IEM_AUDIO
        if (iem_cfg != 0u)
            iem_audio_process_pcm(queue, bytes, iem_cfg);
#endif
#ifdef HW_TONE_WITH_BT_ACC
        if (bt_lo != 0u)
            bt_acc_process_pcm(queue, bytes, bt_lo);
#endif
        return;
    }

    cur_mid = (cfg2 >> 4) & 0x0Fu;
    if (cur_mid >= 9u)
        cur_mid = 0u;
    fade_out = (cfg2 >> 3) & 1u;
    custom_pre = (cfg2 >> 2) & 1u;
    manual_on = cfg2 & 1u;
    if (fade_out) {
        cur_mid = 0u;
        manual_on = 0u;
    }
    cur_tag = ((custom_pre & manual_on) ? 0x80u : 0u) | cur_mid;

    bank.flags = 0u;
    bank.k_lp1_q16 = 0u;
    bank.b0 = 0; bank.b1 = 0; bank.b2 = 0; bank.na1 = 0; bank.na2 = 0;
    if (manual_on != 0u || fade_out != 0u) {
        src = &g_tone_bank[(cfg2 >> 1) & 1u];
        bank.b0 = src->b0;
        bank.b1 = src->b1;
        bank.b2 = src->b2;
        bank.na1 = src->na1;
        bank.na2 = src->na2;
        bank.k_lp1_q16 = src->k_lp1_q16;
        bank.flags = src->flags;
        __asm__ volatile("" ::: "memory");
        if (cfg2 != tone_cfg || ((bank.flags >> 4) & 0x0Fu) != fs_idx || (((bank.flags >> 3) & 1u) != custom_pre)) {
            hw_tone_synth_bank(&bank, fs_idx, (cfg2 >> 8) & 0xFFu, (cfg2 >> 16) & 0xFFu, custom_pre);
        }
        if (manual_on != 0u && (bank.flags & 7u) == 0u)
            manual_on = 0u;
    }

    if (!manual_on && cur_mid == 0u && !fade_out) {
#ifdef HW_TONE_WITH_IEM_AUDIO
        if (iem_cfg != 0u)
            iem_audio_process_pcm(queue, bytes, iem_cfg);
#endif
#ifdef HW_TONE_WITH_BT_ACC
        if (bt_lo != 0u)
            bt_acc_process_pcm(queue, bytes, bt_lo);
#endif
        return;
    }

#ifdef HW_TONE_WITH_BT_ACC
    if (bt_lo != 0u && (bt_lo & 0xFFFFu) == 0u) {
        u32 idx;
        for (idx = 0u; idx < 5u; ++idx) {
            g_tone_state.st_l[idx] = 0;
            g_tone_state.st_r[idx] = 0;
        }
        g_tone_state.lp_l[0] = 0;
        g_tone_state.lp_l[1] = 0;
        g_tone_state.lp_r[0] = 0;
        g_tone_state.lp_r[1] = 0;
        g_tone_state.p_env = 0u;
        g_tone_state.alpha_cur = 0u;
        zero_eq_preset_state();
        g_tone_state.active_preset = cur_tag;
        bt_acc_process_pcm(queue, bytes, bt_lo);
        return;
    }
#endif

    frames = bytes >> 2;
    pcm = (s16 *)pcm_addr;
    use_mono = (queue[0x94u] == 1u)
#ifdef HW_TONE_WITH_IEM_AUDIO
        || (iem_mono != 0u)
#endif
        ? 1u : 0u;

    cur_seq = g_tone_reset_seq;
    prev_rm = g_tone_state.rate_mode;
    adap = (manual_on || fade_out) ? ((bank.flags >> 2) & 1u) : 0u;
    stream_reset = ((prev_rm & 0x40u) == 0u ||
        cur_seq != g_tone_state.reset_seq ||
        (prev_rm & 0x0Fu) != fs_idx ||
        ((prev_rm >> 5) & 1u) != use_mono) ? 1u : 0u;

    if (stream_reset) {
        zero_eq_preset_state();
        g_tone_state.active_preset = cur_tag;
    }
    if (stream_reset || (!fade_out && ((prev_rm >> 4) & 1u) != adap)) {
        u32 idx;
        for (idx = 0u; idx < 5u; ++idx) {
            g_tone_state.st_l[idx] = 0;
            g_tone_state.st_r[idx] = 0;
        }
        g_tone_state.lp_l[0] = 0;
        g_tone_state.lp_l[1] = 0;
        g_tone_state.lp_r[0] = 0;
        g_tone_state.lp_r[1] = 0;
        g_tone_state.p_env = 0u;
        g_tone_state.alpha_cur = 0u;
        g_tone_state.reset_seq = cur_seq;
    }
    g_tone_state.rate_mode = 0x40u | (use_mono << 5) | (adap << 4) | fs_idx;

    prev_tag = g_tone_state.active_preset;
    prev_mid = prev_tag & 0x0Fu;
    if (prev_mid >= 9u)
        prev_mid = 0u;

    /* 64-frame click-free fade-out when transitioning from Preset 1..8 or Custom 9 to Off */
    if (fade_out) {
        u32 n_xf = (frames < 64u) ? frames : 64u;
        u32 rem = frames - n_xf;
        u32 i;
        if (prev_tag != 0u) {
            for (i = 0u; i < (n_xf << 1); ++i)
                g_tone_state.xf_buf[i] = pcm[i];
            if (prev_mid != 0u)
                run_preset_mid1(g_tone_state.xf_buf, n_xf, prev_mid, use_mono);
            if ((bank.flags & 7u) != 0u)
                run_shelf_stage(g_tone_state.xf_buf, n_xf, &bank, use_mono, 0u, 0u, 0u, 0u);
            else if (use_mono && prev_mid == 0u)
                mix_mono_inplace(g_tone_state.xf_buf, n_xf);

            if (use_mono)
                mix_mono_inplace(pcm, n_xf);

            for (i = 0u; i < n_xf; ++i) {
                s32 w_new = (s32)i;
                s32 w_old = (s32)(64u - i);
                u32 j = i << 1;
                pcm[j] = (s16)(((s32)g_tone_state.xf_buf[j] * w_old + (s32)pcm[j] * w_new + 32) >> 6);
                pcm[j + 1u] = (s16)(((s32)g_tone_state.xf_buf[j + 1u] * w_old + (s32)pcm[j + 1u] * w_new + 32) >> 6);
            }
            if (rem != 0u && use_mono)
                mix_mono_inplace(pcm + (n_xf << 1), rem);
            apply_q15_buf(pcm, frames, bt_lo_arg, dl_arg, dr_arg);
        } else {
            if (use_mono)
                mix_mono_inplace(pcm, frames);
            apply_q15_buf(pcm, frames, bt_lo_arg, dl_arg, dr_arg);
        }
        zero_eq_preset_state();
        for (i = 0u; i < 5u; ++i) {
            g_tone_state.st_l[i] = 0;
            g_tone_state.st_r[i] = 0;
        }
        g_tone_state.lp_l[0] = 0;
        g_tone_state.lp_l[1] = 0;
        g_tone_state.lp_r[0] = 0;
        g_tone_state.lp_r[1] = 0;
        g_tone_state.p_env = 0u;
        g_tone_state.alpha_cur = 0u;
        g_tone_state.active_preset = 0u;
        if (g_tone_cfg == cfg2)
            g_tone_cfg = 0u;
        return;
    }

    /* Stage 0: 1-stage Q2.30 midrange peaking biquad with 64-frame crossfade on midrange change */
    if (prev_mid == cur_mid) {
        if (cur_mid != 0u)
            run_preset_mid1(pcm, frames, cur_mid, use_mono);
    } else {
        u32 n_xf = (frames < 64u) ? frames : 64u;
        u32 rem = frames - n_xf;
        u32 i;
        for (i = 0u; i < (n_xf << 1); ++i)
            g_tone_state.xf_buf[i] = pcm[i];
        if (prev_mid != 0u)
            run_preset_mid1(g_tone_state.xf_buf, n_xf, prev_mid, use_mono);
        else if (use_mono)
            mix_mono_inplace(g_tone_state.xf_buf, n_xf);

        zero_eq_preset_state();

        if (cur_mid != 0u)
            run_preset_mid1(pcm, n_xf, cur_mid, use_mono);
        else if (use_mono)
            mix_mono_inplace(pcm, n_xf);

        for (i = 0u; i < n_xf; ++i) {
            s32 w_new = (s32)i;
            s32 w_old = (s32)(64u - i);
            u32 j = i << 1;
            pcm[j] = (s16)(((s32)g_tone_state.xf_buf[j] * w_old + (s32)pcm[j] * w_new + 32) >> 6);
            pcm[j + 1u] = (s16)(((s32)g_tone_state.xf_buf[j + 1u] * w_old + (s32)pcm[j + 1u] * w_new + 32) >> 6);
        }
        if (cur_mid != 0u && rem != 0u)
            run_preset_mid1(pcm + (n_xf << 1), rem, cur_mid, use_mono);
    }
    g_tone_state.active_preset = cur_tag;

    if (!manual_on) {
        if (cur_mid == 0u && use_mono)
            mix_mono_inplace(pcm, frames);
        apply_q15_buf(pcm, frames, bt_lo_arg, dl_arg, dr_arg);
        return;
    }

    /* Stage 1: Synthesized shelving biquad (or Adaptive contour) + Q15 folding */
    run_shelf_stage(pcm, frames, &bank, use_mono, 1u, bt_lo_arg, dl_arg, dr_arg);
}

static u32 fmt_step_db(char *dst, int step, int with_unit) {
    u32 mag10, whole, frac, pos = 0u;
    if (step > 0) {
        dst[pos++] = '+';
        mag10 = (u32)step * 15u;
    } else if (step < 0) {
        dst[pos++] = '-';
        mag10 = (u32)(-step) * 15u;
    } else {
        if (with_unit) {
            dst[pos++] = '0';
            dst[pos++] = '.';
            dst[pos++] = '0';
            dst[pos++] = ' ';
            dst[pos++] = 'd';
            dst[pos++] = 'B';
            dst[pos] = '\0';
            return pos;
        }
        dst[pos++] = '0';
        dst[pos] = '\0';
        return pos;
    }
    whole = (mag10 * 205u) >> 11;
    frac = mag10 - whole * 10u;
    dst[pos++] = (char)('0' + whole);
    if (frac != 0u || with_unit) {
        dst[pos++] = '.';
        dst[pos++] = (char)('0' + frac);
    }
    if (with_unit) {
        dst[pos++] = ' ';
        dst[pos++] = 'd';
        dst[pos++] = 'B';
    }
    dst[pos] = '\0';
    return pos;
}

static const char *lookup_loc_str(u32 str_id) {
    void *rm = CALL(FW_A_00069B2C, void *(*)(void))();
    const char *s = rm ? CALL(FW_A_00073898, const char *(*)(void *, int))(rm, (int)str_id) : (const char *)0;
    return (s && s[0]) ? s : (const char *)0;
}

/* Trim UTF-8 string > 11 codepoints to 10 codepoints + '.' into dst (<= 111 px in 2-col Row 0).
 * Returns 1 if trimmed into dst, 0 if s fits untruncated (<= 11 codepoints or unavailable).
 */
static u32 trim_row0_utf8(char *dst, const char *s) {
    u32 cp = 0u, idx = 0u, cut_byte = 0u;
    if (!s || !s[0])
        return 0u;
    while (s[idx] != '\0') {
        u8 c = (u8)s[idx];
        if ((c & 0xC0u) != 0x80u) {
            if (cp == 10u)
                cut_byte = idx;
            ++cp;
        }
        ++idx;
    }
    if (cp <= 11u)
        return 0u;
    while (cut_byte > 0u && s[cut_byte - 1u] == ' ')
        --cut_byte;
    for (idx = 0u; idx < cut_byte; ++idx)
        dst[idx] = s[idx];
    dst[cut_byte] = '.';
    dst[cut_byte + 1u] = '\0';
    return 1u;
}

static u32 active_summary_sid(u32 preset, int b_step, int t_step) {
    if (preset >= 1u && preset <= 8u)
        return (u32)k_preset_sids[preset];
    if (preset == 9u || b_step != 0 || t_step != 0)
        return 0x61ECu; /* Custom */
    return 0x27E4u;     /* Off */
}

u32 hw_tone_get(u8 *settings, u32 prop, u32 *out_prid, char **out_cstr) {
    u8 *bridge, *prefs;
    u32 b_raw = 0u, t_raw = 0u, preset = 0u;
    int b_step, t_step;

    if (!settings || !out_prid || !out_cstr)
        return 0u;
    if (prop != 0x6202u && (prop < 0x61E0u || prop > 0x61E4u))
        return 0u;

    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (prefs) {
        preset = (u32)prefs[0xB17u];
        b_raw = (u32)prefs[0xB3Du];
        t_raw = (u32)prefs[0xB3Eu];
    }
    if (preset >= 10u)
        preset = 0u;
    if (preset >= 1u && preset <= 8u) {
        b_step = decode_step(k_preset_shelves[preset - 1u].b_enc);
        t_step = decode_step(k_preset_shelves[preset - 1u].t_raw & 0x0Fu);
        t_raw = k_preset_shelves[preset - 1u].t_raw;
    } else {
        b_step = decode_step(b_raw & 0x0Fu);
        t_step = decode_step(t_raw & 0x0Fu);
    }

    if (prop == 0x61E0u) {
        *out_prid = active_summary_sid(preset, b_step, t_step);
        return 1u;
    }
    if (prop == 0x6202u) {
        u32 sid = active_summary_sid(preset, b_step, t_step);
        char *buf = (char *)(settings + 0x6Cu);
        *out_prid = sid;
        if (trim_row0_utf8(buf, lookup_loc_str(sid))) {
            *out_cstr = buf;
            return 2u;
        }
        return 1u;
    }
    if (prop == 0x61E1u) {
        char *buf = (char *)(settings + 0x7Cu);
        fmt_step_db(buf, b_step, 1);
        *out_prid = (b_step == 0) ? 0x27E4u : 0x27A1u;
        *out_cstr = buf;
        return 2u;
    }
    if (prop == 0x61E2u) {
        char *buf = (char *)(settings + 0x88u);
        fmt_step_db(buf, t_step, 1);
        *out_prid = (t_step == 0) ? 0x27E4u : 0x27A1u;
        *out_cstr = buf;
        return 2u;
    }
    if (prop == 0x61E3u) {
        u32 mode = (b_raw >> 4) & 3u;
        if (mode >= 3u)
            mode = 0u;
        *out_prid = 0x61E6u + mode;
        return 1u;
    }
    {
        u32 tf = (t_raw >> 4) & 3u;
        if (tf >= 3u)
            tf = 0u;
        *out_prid = (tf == 0u) ? 0x61E9u : ((tf == 1u) ? 0x61EAu : 0x61EEu);
        return 1u;
    }
}

static void notify_settings_prop(u8 *settings, u32 prop) {
    u32 vt = WORD(settings, 0u);
    if (!vt)
        return;
    u32 rel = WORD(vt, 0x48u);
    CALL(vt + rel, void (*)(u8 *, u32, u32))(settings, 0x2A2A2A2Au, prop);
}

static void invalidate_focused_view(void) {
    u8 *vm = CALL(FW_A_0006966C, u8 *(*)(void))();
    u8 *focus = vm ? (u8 *)WORD(vm, 0x24u) : (u8 *)0;
    if (focus)
        CALL(FW_A_0008C2DC, void (*)(u8 *))(focus);
}

/* Returns 0..8 when Off or a preset is active, or 9 when Custom is active (0 radio checkmarks lit). */
static u32 read_active_preset(u8 *settings) {
    u8 *bridge = settings ? (u8 *)WORD(settings, 0x58u) : (u8 *)0;
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    u32 active = prefs ? (u32)prefs[0xB17u] : 0u;
    if (active >= 10u)
        return 0u;
    if (active == 0u && prefs) {
        if (decode_step(prefs[0xB3Du] & 0x0Fu) != 0 || decode_step(prefs[0xB3Eu] & 0x0Fu) != 0)
            return 9u;
    }
    return active;
}

void *hw_tone_get_preset_bmap(u8 *settings, u32 prop) {
    void *rm;
    if (!settings || prop < 0x6206u || prop > 0x620Eu)
        return (void *)0;
    if ((prop - 0x6206u) != read_active_preset(settings))
        return (void *)0;
    rm = CALL(FW_A_00069B2C, void *(*)(void))();
    return rm ? CALL(FW_A_000671F0, void *(*)(void *, int))(rm, 0x6205) : (void *)0;
}

u32 hw_tone_is_preset_active(u8 *settings, u32 prop) {
    if (!settings || prop < 0x6206u || prop > 0x620Eu)
        return 0u;
    return ((prop - 0x6206u) == read_active_preset(settings)) ? 0x6205u : 0u;
}

u32 hw_tone_set(u8 *settings, u32 tag, u32 prop, const u16 *value) {
    u8 *bridge, *prefs;
    u8 b_old, t_old, b_new, t_new, p_old, p_new;

    if (!settings || tag != 0x70724944u || !value)
        return 0u;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0u;

    if (prop >= 0x6206u && prop <= 0x620Eu) {
        u32 new_p, old_p, mode;
        if (*value != 0x283Fu && *value != 0x27A1u)
            return 0u;
        new_p = prop - 0x6206u;
        old_p = (u32)prefs[0xB17u];
        if (old_p >= 10u)
            old_p = 0u;
        mode = (prefs[0xB3Du] >> 4) & 3u;
        if (mode >= 3u)
            mode = 0u;
        if (new_p == 0u) {
            b_new = (u8)(mode << 4);
            t_new = 0u;
        } else {
            b_new = (u8)((mode << 4) | k_preset_shelves[new_p - 1u].b_enc);
            t_new = k_preset_shelves[new_p - 1u].t_raw;
        }
        if (new_p != old_p || prefs[0xB17u] != (u8)new_p || prefs[0xB3Du] != b_new || prefs[0xB3Eu] != t_new) {
            prefs[0xB17u] = (u8)new_p;
            prefs[0xB3Du] = b_new;
            prefs[0xB3Eu] = t_new;
            hw_tone_sync_prefs(prefs);
            CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
            notify_settings_prop(settings, 0x61E0u);
            notify_settings_prop(settings, 0x61E1u);
            notify_settings_prop(settings, 0x61E2u);
            notify_settings_prop(settings, 0x61E4u);
            notify_settings_prop(settings, 0x6202u);
            if (old_p <= 8u)
                notify_settings_prop(settings, 0x6206u + old_p);
            notify_settings_prop(settings, prop);
        }
        invalidate_focused_view();
        return 1u;
    }

    if (*value != 0x283Fu)
        return 0u;
    if (prop < 0x61E1u || prop > 0x61E5u)
        return 0u;

    p_old = prefs[0xB17u];
    if (p_old >= 10u)
        p_old = 0u;
    b_old = prefs[0xB3Du];
    t_old = prefs[0xB3Eu];
    if (p_old >= 1u && p_old <= 8u) {
        u32 mode = (b_old >> 4) & 3u;
        if (mode >= 3u)
            mode = 0u;
        b_old = (u8)((mode << 4) | k_preset_shelves[p_old - 1u].b_enc);
        t_old = k_preset_shelves[p_old - 1u].t_raw;
    }
    b_new = b_old;
    t_new = t_old;
    p_new = p_old;

    if (prop == 0x61E1u) {
        u32 enc = b_old & 0x0Fu;
        u32 mode = (b_old >> 4) & 3u;
        if (mode >= 3u) mode = 0u;
        enc = (enc < 10u) ? (enc + 1u) : 0u;
        b_new = (u8)((mode << 4) | enc);
        p_new = (decode_step(b_new & 0x0Fu) == 0 && decode_step(t_new & 0x0Fu) == 0) ? 0u : 9u;
    } else if (prop == 0x61E2u) {
        u32 enc = t_old & 0x0Fu;
        u32 tf = (t_old >> 4) & 3u;
        if (tf >= 3u) tf = 0u;
        enc = (enc < 10u) ? (enc + 1u) : 0u;
        t_new = (u8)((tf << 4) | enc);
        p_new = (decode_step(b_new & 0x0Fu) == 0 && decode_step(t_new & 0x0Fu) == 0) ? 0u : 9u;
    } else if (prop == 0x61E3u) {
        u32 enc = b_old & 0x0Fu;
        u32 mode = (b_old >> 4) & 3u;
        if (enc >= 11u) enc = 0u;
        mode = (mode < 2u) ? (mode + 1u) : 0u;
        b_new = (u8)((mode << 4) | enc);
    } else if (prop == 0x61E4u) {
        u32 enc = t_old & 0x0Fu;
        u32 tf = (t_old >> 4) & 3u;
        if (enc >= 11u) enc = 0u;
        tf = (tf < 2u) ? (tf + 1u) : 0u;
        t_new = (u8)((tf << 4) | enc);
        p_new = (decode_step(b_new & 0x0Fu) == 0 && decode_step(t_new & 0x0Fu) == 0) ? 0u : 9u;
    } else {
        b_new = 0u;
        t_new = 0u;
        p_new = 0u;
    }

    if (b_new != prefs[0xB3Du] || t_new != prefs[0xB3Eu] || p_new != prefs[0xB17u]) {
        prefs[0xB17u] = p_new;
        prefs[0xB3Du] = b_new;
        prefs[0xB3Eu] = t_new;
        hw_tone_sync_prefs(prefs);
        CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
        notify_settings_prop(settings, 0x61E0u);
        notify_settings_prop(settings, 0x6202u);
        if (p_new != p_old) {
            if (p_old <= 8u)
                notify_settings_prop(settings, 0x6206u + p_old);
            if (p_new <= 8u)
                notify_settings_prop(settings, 0x6206u + p_new);
        }
        if (prop == 0x61E5u || p_new != p_old) {
            notify_settings_prop(settings, 0x61E1u);
            notify_settings_prop(settings, 0x61E2u);
            notify_settings_prop(settings, 0x61E3u);
            notify_settings_prop(settings, 0x61E4u);
            invalidate_focused_view();
        }
    }
    return 1u;
}
