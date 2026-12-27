/* Shared active-modal bitmask & Screensaver idle-armed gate for zero-cost hot-path dormancy
 * (Mini 2G / Mini 1G 1.4.1). Compatible with C and preprocessed GNU ARM assembler (.S).
 * ARM7TDMI (ARMv4T) has no cpsid/cpsie; RMW helpers mask IRQ via mrs/msr cpsr_c.
 *
 * Layout in .bss (.balign 4, 4 B total):
 *   byte +0: g_active_modal_mask (g_modal_gate_bytes[0])
 *   byte +1: g_ss_idle_armed     (g_modal_gate_bytes[1], 0 when Screensaver omitted/Off)
 * Read together in 1 instruction via `ldrh r12, [r12]` at 0x0A9658 & 0x0257D0.
 */
#ifndef ENHANCED_141_COMMON_MODAL_MASK_H
#define ENHANCED_141_COMMON_MODAL_MASK_H

#ifdef __ASSEMBLER__
#define BIT_SCREEN_LOCK  0x01
#define BIT_SEARCH       0x02
#define BIT_STOPWATCH    0x04
#define BIT_LYRICS       0x08
#define BIT_NP_CTX       0x10
#define BIT_SCREENSAVER  0x20
#define BIT_BALANCE      0x40
#define GATE_SCREENSAVER 0x120
#else
#define BIT_SCREEN_LOCK  0x01u
#define BIT_SEARCH       0x02u
#define BIT_STOPWATCH    0x04u
#define BIT_LYRICS       0x08u
#define BIT_NP_CTX       0x10u
#define BIT_SCREENSAVER  0x20u
#define BIT_BALANCE      0x40u

extern volatile unsigned char g_modal_gate_bytes[2];
extern volatile unsigned char g_active_modal_mask;
extern volatile unsigned char g_ss_idle_armed;

static inline unsigned int modal_mask_irq_save(void) {
    unsigned int saved, masked;
    __asm__ volatile("mrs %0, cpsr\n\torr %1, %0, #0x80\n\tmsr cpsr_c, %1"
                     : "=&r"(saved), "=&r"(masked)
                     :
                     : "memory", "cc");
    return saved;
}

static inline void modal_mask_irq_restore(unsigned int saved) {
    __asm__ volatile("msr cpsr_c, %0" : : "r"(saved) : "memory", "cc");
}

static inline void modal_mask_set(unsigned char bit) {
    unsigned int saved = modal_mask_irq_save();
    g_active_modal_mask = (unsigned char)(g_active_modal_mask | bit);
    modal_mask_irq_restore(saved);
}

static inline void modal_mask_clear(unsigned char bit) {
    unsigned int saved = modal_mask_irq_save();
    g_active_modal_mask = (unsigned char)(g_active_modal_mask & (unsigned char)(~bit));
    modal_mask_irq_restore(saved);
}

static inline void modal_mask_set_ss_armed(unsigned char armed) {
    unsigned int saved = modal_mask_irq_save();
    g_ss_idle_armed = armed;
    modal_mask_irq_restore(saved);
}

static inline void modal_mask_reset_all(void) {
    unsigned int saved = modal_mask_irq_save();
    g_active_modal_mask = 0u;
    g_ss_idle_armed = 0u;
    modal_mask_irq_restore(saved);
}
#endif

#endif /* ENHANCED_141_COMMON_MODAL_MASK_H */
