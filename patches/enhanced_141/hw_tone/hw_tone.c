/* PP5022 COP Shelving Biquad Tone Engine (Q2.30 DFI + 30-Bit Error Feedback
 * + Q15.16 Adaptive LP1) for iPod Mini 2G (Pixo OS 1.4.1).
 * Replaces stock clipping Settings -> EQ (Menu 0x278D[9]) in-place.
 * Persists in prefs[0xB3D..0xB3E] (0x00 = Flat 0 dB / Off). 136 B .bss, 0 B .data.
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

typedef struct {
    s32 b0, b1, b2, na1, na2;
    u32 k_lp1_q16;
    u32 flags;
} ToneCoeffBank;

typedef struct {
    s32 st_l[5];
    s32 st_r[5];
    s32 lp_l[2];
    s32 lp_r[2];
    u32 p_env;
    u32 alpha_cur;
    u32 reset_seq;
    u32 rate_mode;
    s32 eq_st_l[3][5];
    s32 eq_st_r[3][5];
    s16 xf_buf[128];
    u32 active_preset;
} ToneCopState;

/* Uncached 0x1452xxxx shared + COP state (56 + 4 + 4 + 452 = 516 B .bss, 0 B .data). */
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

/* 9 rates: 8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000 Hz (292 B .rodata total). */
static const u32 k_tan_bass[2][9] = {
    {13715784u, 9948400u, 9139440u, 6853422u, 4972493u, 4568396u, 3426153u, 2486033u, 2284033u},
    {21126329u, 15314813u, 14068106u, 10546858u, 7651185u, 7029230u, 5271395u, 3824816u, 3514013u},
};

static const u32 k_tan_treb[2][9] = {
    {1045487074u, 1045487074u, 1045487074u, 1045487074u, 583784850u, 464943848u, 268435456u, 172022114u, 154981283u},
    {1045487074u, 583784850u, 464943848u, 268435456u, 172022114u, 154981283u, 111189606u, 78630966u, 71927064u},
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

/* 8 curated headroom-compensated RBJ 3-stage Q2.30 EQ presets (480 B .rodata).
 * Order: Rock, Acoustic, Jazz, Classical, Electronic, Bass Booster,
 *        Vocal Booster, Treble Booster. Each stage tuple: { b0, b1, b2, na1, na2 }.
 */
static const s32 k_eq_presets[8][3][5] = {
    /* 1: Rock */
    { {   606539199, -1161377555,   559836484,  2029894321,  -964888390 },
      {  1077006424, -2125363572,  1048695386,  2125431953, -1051891605 },
      {  1468413669, -1737309161,   613055551,  1104048622,  -374466857 } },
    /* 2: Acoustic */
    { {   726718208, -1425604191,   700368937,  2096519777, -1024958813 },
      {  1075347218, -2126724633,  1051602397,  2126752768, -1053179656 },
      {  1371029929, -1246185011,   402307735,   805252848,  -258663676 } },
    /* 3: Jazz */
    { {   750646375, -1219592638,   531412784,  1793555392,  -811677986 },
      {  1076176902, -2121618349,  1045810035,  2121672173, -1048191289 },
      {  1263926529,  -808993942,   266731497,   547242005,  -195164265 } },
    /* 4: Classical */
    { {   744615023, -1461315228,   717863797,  2100119029, -1028049453 },
      {  1075093918, -2130001994,  1055067862,  2130021976, -1056399974 },
      {  1330372381,  -982866016,   316191820,   620577809,  -210534170 } },
    /* 5: Electronic */
    { {   542634748, -1053805790,   513340657,  2066619774,  -997132784 },
      {  1076747605, -2131314428,  1054781344,  2131364745, -1057736807 },
      {  1473981069, -1269651912,   422525499,   685428145,  -238540977 } },
    /* 6: Bass Booster */
    { {   515192168, -1011423833,   497156276,  2101034496, -1029213369 },
      {  1077316885, -2130115472,  1053045975,  2130177172, -1056559336 },
      {  1091107052, -1716572730,   771743782,  1716572730,  -789109010 } },
    /* 7: Vocal Booster */
    { {   650608233, -1284275928,   633853071,  2114268451, -1040957717 },
      {   971075716,  -272160141,   142595528,   402776293,  -170545571 },
      {  1154693929, -1762371562,   715979848,  1762371562,  -796931953 } },
    /* 8: Treble Booster */
    { {   545776223, -1061246960,   517196484,  2081212661, -1010855201 },
      {  1115825212, -1636270759,   706596575,  1636270759,  -748679963 },
      {  1682571874, -1648939145,   553745426,   737622027,  -251258358 } },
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

static void hw_tone_synth_bank(ToneCoeffBank *out, u32 fs_idx, u32 b_raw, u32 t_raw) {
    u32 b_mode = (b_raw >> 4) & 3u;
    u32 t_freq = (t_raw >> 4) & 1u;
    int b_step = decode_step(b_raw & 0x0Fu);
    int t_step = decode_step(t_raw & 0x0Fu);
    u32 adap, has_b, has_t, alpha_max;
    int eff_b, pos;
    u32 g_pre;
    s32 B0, B1, A1, gT0, gT1, C1;

    if (b_mode >= 3u)
        b_mode = 0u;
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
    out->flags = has_t | (has_b << 1) | (adap << 2) | (fs_idx << 4) | (alpha_max << 16);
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
    u32 s, i;
    for (s = 0u; s < 3u; ++s) {
        for (i = 0u; i < 5u; ++i) {
            g_tone_state.eq_st_l[s][i] = 0;
            g_tone_state.eq_st_r[s][i] = 0;
        }
    }
}

__attribute__((noinline)) static void mirror_eq_preset_lr(void) {
    u32 s, i;
    for (s = 0u; s < 3u; ++s) {
        for (i = 0u; i < 5u; ++i)
            g_tone_state.eq_st_r[s][i] = g_tone_state.eq_st_l[s][i];
    }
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

__attribute__((noinline)) static void fold_preset_stage2(s32 *dst, const s32 *src, u32 q15) {
    s64 q = (s64)q15;
    dst[0] = (s32)(((s64)src[0] * q + 16384LL) >> 15);
    dst[1] = (s32)(((s64)src[1] * q + 16384LL) >> 15);
    dst[2] = (s32)(((s64)src[2] * q + 16384LL) >> 15);
    dst[3] = src[3];
    dst[4] = src[4];
}

__attribute__((noinline)) static void run_preset_3stage(
    s16 *buf,
    u32 n,
    u32 pid,
    u32 mono,
    u32 fold_q15,
    u32 bt_lo,
    u32 dl,
    u32 dr
) {
    const s32 (*p)[5] = k_eq_presets[pid - 1u];
    u32 ql = 32768u;
    u32 qr = 32768u;
    s32 c2_l[5], c2_r[5];
    const s32 *p2_l = p[2];
    const s32 *p2_r = p[2];
    u32 s;

    if (n == 0u || pid == 0u || pid >= 9u)
        return;

    if (fold_q15) {
#ifdef HW_TONE_WITH_BT_ACC
        if (bt_lo != 0u) {
            ql = bt_lo & 0xFFFFu;
            qr = ql;
        }
#else
        (void)bt_lo;
#endif
#ifdef HW_TONE_WITH_IEM_AUDIO
        if (ql == 32768u && (dl != 0u || dr != 0u)) {
            ql = (u32)k_iem_hdb_q15[(dl <= 24u) ? dl : 24u];
            qr = (u32)k_iem_hdb_q15[(dr <= 24u) ? dr : 24u];
        }
#else
        (void)dl;
        (void)dr;
#endif
        if (mono) {
            if (ql == qr && ql < 32768u) {
                fold_preset_stage2(c2_l, p[2], ql);
                p2_l = c2_l;
            }
        } else if (ql < 32768u || qr < 32768u) {
            fold_preset_stage2(c2_l, p[2], ql);
            p2_l = c2_l;
            if (qr == ql) {
                p2_r = c2_l;
            } else {
                fold_preset_stage2(c2_r, p[2], qr);
                p2_r = c2_r;
            }
        }
    }

    if (mono) {
        for (s = 0u; s < 2u; ++s)
            hw_tone_biquad_mono(buf, n, (const ToneCoeffBank *)p[s], g_tone_state.eq_st_l[s]);
        hw_tone_biquad_mono(buf, n, (const ToneCoeffBank *)p2_l, g_tone_state.eq_st_l[2]);
        mirror_eq_preset_lr();
        if (fold_q15 && ql != qr)
            apply_q15_buf(buf, n, bt_lo, dl, dr);
        return;
    }

    for (s = 0u; s < 2u; ++s) {
        hw_tone_biquad_ch(buf, n, (const ToneCoeffBank *)p[s], g_tone_state.eq_st_l[s]);
        hw_tone_biquad_ch(buf + 1, n, (const ToneCoeffBank *)p[s], g_tone_state.eq_st_r[s]);
    }
    hw_tone_biquad_ch(buf, n, (const ToneCoeffBank *)p2_l, g_tone_state.eq_st_l[2]);
    hw_tone_biquad_ch(buf + 1, n, (const ToneCoeffBank *)p2_r, g_tone_state.eq_st_r[2]);
}

void hw_tone_sync_prefs(u8 *prefs) {
    u32 b_raw = prefs ? (u32)prefs[0xB3Du] : 0u;
    u32 t_raw = prefs ? (u32)prefs[0xB3Eu] : 0u;
    u32 preset = prefs ? (u32)prefs[0xB17u] : 0u;
    u32 b_mode = (b_raw >> 4) & 3u;
    u32 t_freq = (t_raw >> 4) & 1u;
    int b_step = decode_step(b_raw & 0x0Fu);
    int t_step = decode_step(t_raw & 0x0Fu);
    u32 b_enc = (b_step == 0) ? 0u : (b_raw & 0x0Fu);
    u32 t_enc = (t_step == 0) ? 0u : (t_raw & 0x0Fu);
    u32 manual_on = (b_step != 0 || t_step != 0) ? 1u : 0u;
    u32 b_clean, t_clean, fs_idx, old_cfg, old_preset, next_idx, gen;

    if (preset >= 9u) {
        preset = 0u;
        if (prefs)
            prefs[0xB17u] = 0u;
    }
    if (b_mode >= 3u)
        b_mode = 0u;
    b_clean = (b_mode << 4) | b_enc;
    t_clean = (t_freq << 4) | t_enc;

    old_cfg = g_tone_cfg;
    old_preset = (old_cfg >> 4) & 0x0Fu;
    if (g_tone_state.active_preset > 0u && g_tone_state.active_preset < 9u && old_preset == 0u)
        old_preset = g_tone_state.active_preset;

    if (!manual_on && preset == 0u) {
        if (prefs != 0 && old_preset != 0u) {
            gen = ((old_cfg >> 24) + 1u) & 0xFFu;
            g_tone_cfg = (gen << 24) | 0x08u;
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
        hw_tone_synth_bank(&tmp, fs_idx, b_clean, t_clean);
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
    g_tone_cfg = (gen << 24) | (t_clean << 16) | (b_clean << 8) | (preset << 4) | (next_idx << 1) | manual_on;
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

void hw_tone_process_pcm(u8 *queue, u32 bytes, u32 tone_cfg, u32 eff_iem_cfg) {
    u32 pcm_addr, fs, fs_idx, cfg2, cur_seq, prev_rm, adap, frames, use_mono;
    u32 cur_preset, fade_out, manual_on, stream_reset, prev_preset;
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

    cur_preset = (cfg2 >> 4) & 0x0Fu;
    if (cur_preset >= 9u)
        cur_preset = 0u;
    fade_out = (cfg2 >> 3) & 1u;
    manual_on = cfg2 & 1u;

    bank.flags = 0u;
    bank.k_lp1_q16 = 0u;
    bank.b0 = 0; bank.b1 = 0; bank.b2 = 0; bank.na1 = 0; bank.na2 = 0;
    if (manual_on != 0u) {
        src = &g_tone_bank[(cfg2 >> 1) & 1u];
        bank.b0 = src->b0;
        bank.b1 = src->b1;
        bank.b2 = src->b2;
        bank.na1 = src->na1;
        bank.na2 = src->na2;
        bank.k_lp1_q16 = src->k_lp1_q16;
        bank.flags = src->flags;
        __asm__ volatile("" ::: "memory");
        if (cfg2 != tone_cfg || ((bank.flags >> 4) & 0x0Fu) != fs_idx) {
            hw_tone_synth_bank(&bank, fs_idx, (cfg2 >> 8) & 0xFFu, (cfg2 >> 16) & 0xFFu);
        }
        if ((bank.flags & 7u) == 0u)
            manual_on = 0u;
    }

    if (!manual_on && cur_preset == 0u && !fade_out) {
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
        g_tone_state.active_preset = cur_preset;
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
    adap = manual_on ? ((bank.flags >> 2) & 1u) : 0u;
    stream_reset = ((prev_rm & 0x40u) == 0u ||
        cur_seq != g_tone_state.reset_seq ||
        (prev_rm & 0x0Fu) != fs_idx ||
        ((prev_rm >> 5) & 1u) != use_mono) ? 1u : 0u;

    if (stream_reset) {
        zero_eq_preset_state();
        g_tone_state.active_preset = cur_preset;
    }
    if (stream_reset || ((prev_rm >> 4) & 1u) != adap) {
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

    /* Option 2: 3-stage RBJ Q2.30 EQ preset cascade ahead of manual hw_tone
     * with click-free 64-frame linear crossfade on live preset transitions.
     */
    prev_preset = g_tone_state.active_preset;
    if (prev_preset >= 9u)
        prev_preset = 0u;

    if (prev_preset == cur_preset) {
        if (cur_preset != 0u) {
            if (!manual_on) {
                run_preset_3stage(pcm, frames, cur_preset, use_mono, 1u, bt_lo_arg, dl_arg, dr_arg);
                return;
            }
            run_preset_3stage(pcm, frames, cur_preset, use_mono, 0u, 0u, 0u, 0u);
        } else if (!manual_on) {
            if (fade_out && g_tone_cfg == cfg2)
                g_tone_cfg = 0u;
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
    } else {
        u32 n_xf = (frames < 64u) ? frames : 64u;
        u32 rem = frames - n_xf;
        u32 i;
        for (i = 0u; i < (n_xf << 1); ++i)
            g_tone_state.xf_buf[i] = pcm[i];
        if (prev_preset != 0u)
            run_preset_3stage(g_tone_state.xf_buf, n_xf, prev_preset, use_mono, 0u, 0u, 0u, 0u);
        else if (use_mono)
            mix_mono_inplace(g_tone_state.xf_buf, n_xf);

        zero_eq_preset_state();
        g_tone_state.active_preset = cur_preset;

        if (cur_preset != 0u)
            run_preset_3stage(pcm, n_xf, cur_preset, use_mono, 0u, 0u, 0u, 0u);
        else if (use_mono)
            mix_mono_inplace(pcm, n_xf);

        for (i = 0u; i < n_xf; ++i) {
            s32 w_new = (s32)i;
            s32 w_old = (s32)(64u - i);
            u32 j = i << 1;
            pcm[j] = (s16)(((s32)g_tone_state.xf_buf[j] * w_old + (s32)pcm[j] * w_new + 32) >> 6);
            pcm[j + 1u] = (s16)(((s32)g_tone_state.xf_buf[j + 1u] * w_old + (s32)pcm[j + 1u] * w_new + 32) >> 6);
        }

        if (!manual_on) {
            s16 *pcm_rem = pcm + (n_xf << 1);
            apply_q15_buf(pcm, n_xf, bt_lo_arg, dl_arg, dr_arg);
            if (rem != 0u) {
                if (cur_preset != 0u) {
                    run_preset_3stage(pcm_rem, rem, cur_preset, use_mono, 1u, bt_lo_arg, dl_arg, dr_arg);
                } else {
                    if (use_mono)
                        mix_mono_inplace(pcm_rem, rem);
                    apply_q15_buf(pcm_rem, rem, bt_lo_arg, dl_arg, dr_arg);
                }
            }
            if (cur_preset == 0u && g_tone_cfg == cfg2)
                g_tone_cfg = 0u;
            return;
        }
        if (cur_preset != 0u && rem != 0u)
            run_preset_3stage(pcm + (n_xf << 1), rem, cur_preset, use_mono, 0u, 0u, 0u, 0u);
    }

    if (adap == 0u) {
#ifdef HW_TONE_WITH_BT_ACC
        if (bt_lo != 0u)
            fold_scale_q15(&bank, bt_lo & 0xFFFFu);
#endif
        if (use_mono) {
#ifdef HW_TONE_WITH_IEM_AUDIO
            if (dig_l == dig_r) {
                fold_bank_q15(&bank, dig_l);
                hw_tone_biquad_mono(pcm, frames, &bank, g_tone_state.st_l);
            } else {
                hw_tone_biquad_mono(pcm, frames, &bank, g_tone_state.st_l);
                iem_audio_process_pcm(queue, bytes, iem_cfg & 0xFFFFu);
            }
#else
            hw_tone_biquad_mono(pcm, frames, &bank, g_tone_state.st_l);
#endif
            mirror_lr_state(0u);
        } else {
#ifdef HW_TONE_WITH_IEM_AUDIO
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
#else
            hw_tone_biquad_ch(pcm, frames, &bank, g_tone_state.st_l);
            hw_tone_biquad_ch(pcm + 1, frames, &bank, g_tone_state.st_r);
#endif
        }
        return;
    }

    /* Adaptive Bass (b_mode == 0 && b_step > 0): run un-attenuated Stage 1 +
     * 16-frame peak contour + Stage 2 LP1 + saturation, then apply Q15 last!
     */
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
#ifdef HW_TONE_WITH_IEM_AUDIO
        if ((iem_cfg & 0x1F1Fu) != 0u)
            iem_audio_process_pcm(queue, bytes, iem_cfg & 0xFFFFu);
#endif
#ifdef HW_TONE_WITH_BT_ACC
        if (bt_lo != 0u)
            bt_acc_process_pcm(queue, bytes, bt_lo);
#endif
    }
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

static char locale_initial(u32 str_id, char fallback) {
    void *rm = CALL(FW_A_00069B2C, void *(*)(void))();
    const char *s = rm ? CALL(FW_A_00073898, const char *(*)(void *, int))(rm, (int)str_id) : (const char *)0;
    return (s && s[0]) ? s[0] : fallback;
}

u32 hw_tone_get(u8 *settings, u32 prop, u32 *out_prid, char **out_cstr) {
    u8 *bridge, *prefs;
    u32 b_raw = 0u, t_raw = 0u;
    int b_step, t_step;

    if (prop < 0x61E0u || prop > 0x61E4u || !settings)
        return 0u;

    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (prefs) {
        b_raw = prefs[0xB3Du];
        t_raw = prefs[0xB3Eu];
    }
    b_step = decode_step(b_raw & 0x0Fu);
    t_step = decode_step(t_raw & 0x0Fu);

    if (prop == 0x61E0u) {
        char *buf;
        u32 n;
        if (b_step == 0 && t_step == 0) {
            *out_prid = 0x27E4u;
            return 1u;
        }
        buf = (char *)(settings + 0x6Cu);
        buf[0] = locale_initial(0x61E1u, 'B');
        n = 1u + fmt_step_db(buf + 1, b_step, 0);
        buf[n++] = ' ';
        buf[n++] = locale_initial(0x61E2u, 'T');
        fmt_step_db(buf + n, t_step, 0);
        *out_prid = 0x27A1u;
        *out_cstr = buf;
        return 2u;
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
    *out_prid = (((t_raw >> 4) & 1u) == 0u) ? 0x61E9u : 0x61EAu;
    return 1u;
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

static u32 read_active_preset(u8 *settings) {
    u8 *bridge = settings ? (u8 *)WORD(settings, 0x58u) : (u8 *)0;
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    u32 active = prefs ? (u32)prefs[0xB17u] : 0u;
    return (active < 9u) ? active : 0u;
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
    u8 b_old, t_old, b_new, t_new;

    if (!settings || tag != 0x70724944u || !value)
        return 0u;
    if (prop >= 0x6206u && prop <= 0x620Eu) {
        u32 new_p, old_p;
        if (*value != 0x283Fu && *value != 0x27A1u)
            return 0u;
        bridge = (u8 *)WORD(settings, 0x58u);
        prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
        if (!prefs)
            return 0u;
        new_p = prop - 0x6206u;
        old_p = (u32)prefs[0xB17u];
        if (old_p >= 9u)
            old_p = 0u;
        if (new_p != old_p || prefs[0xB17u] != (u8)new_p) {
            prefs[0xB17u] = (u8)new_p;
            hw_tone_sync_prefs(prefs);
            CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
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

    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0u;

    b_old = prefs[0xB3Du];
    t_old = prefs[0xB3Eu];
    b_new = b_old;
    t_new = t_old;

    if (prop == 0x61E1u) {
        u32 enc = b_old & 0x0Fu;
        u32 mode = (b_old >> 4) & 3u;
        if (mode >= 3u) mode = 0u;
        enc = (enc < 10u) ? (enc + 1u) : 0u;
        b_new = (u8)((mode << 4) | enc);
    } else if (prop == 0x61E2u) {
        u32 enc = t_old & 0x0Fu;
        u32 tf = (t_old >> 4) & 1u;
        enc = (enc < 10u) ? (enc + 1u) : 0u;
        t_new = (u8)((tf << 4) | enc);
    } else if (prop == 0x61E3u) {
        u32 enc = b_old & 0x0Fu;
        u32 mode = (b_old >> 4) & 3u;
        if (enc >= 11u) enc = 0u;
        mode = (mode < 2u) ? (mode + 1u) : 0u;
        b_new = (u8)((mode << 4) | enc);
    } else if (prop == 0x61E4u) {
        u32 enc = t_old & 0x0Fu;
        u32 tf = ((t_old >> 4) & 1u) ^ 1u;
        if (enc >= 11u) enc = 0u;
        t_new = (u8)((tf << 4) | enc);
    } else {
        b_new = 0u;
        t_new = 0u;
    }

    if (b_new != b_old || t_new != t_old) {
        prefs[0xB3Du] = b_new;
        prefs[0xB3Eu] = t_new;
        hw_tone_sync_prefs(prefs);
        CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
        notify_settings_prop(settings, 0x61E0u);
        if (prop == 0x61E5u) {
            notify_settings_prop(settings, 0x61E1u);
            notify_settings_prop(settings, 0x61E2u);
            notify_settings_prop(settings, 0x61E3u);
            notify_settings_prop(settings, 0x61E4u);
            invalidate_focused_view();
        }
    }
    return 1u;
}
