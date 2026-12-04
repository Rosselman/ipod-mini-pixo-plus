#ifndef ENHANCED_141_BATTERY_PCT_H
#define ENHANCED_141_BATTERY_PCT_H

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(u16 *)((u8 *)(p) + (o)))
#define BYTE(p, o) (*((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

typedef struct {
    u16 ema_adc_q4;
    u16 last_sig;
    u8  seeded;
    u8  disp_pct;
    u8  last_ext;
    u8  flags_holdoff;
} BattPctState;

extern BattPctState g_batt_state;

u32 batt_adc_q4_to_pct(u32 adc_q4);
void batt_pct_get_state(void *ui, u32 *out_ext_or_chg, u32 *out_charge_st);
u32 batt_pct_poll_sample(void *ui, u32 *out_ext);
u32 batt_pct_get_current(void *ui);
void batt_pct_mark_skip_adc_once(void);
void batt_pct_format_buf(u32 pct, char *buf);
void batt_pct_format_current(void *ui, char *buf);

#endif
