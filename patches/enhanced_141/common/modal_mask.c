/* Single .bss definition for the shared hot-path modal bitmask & Screensaver idle gate.
 * Explicit 4-byte alignment (.balign 4) guarantees ARMv4T `ldrh` halfword alignment and
 * an unchanged +4 B .bss footprint across full builds and modular slices.
 */
#include "modal_mask.h"

__asm__(
    ".bss\n\t"
    ".balign 4\n\t"
    ".global g_modal_gate_bytes\n\t"
    ".type g_modal_gate_bytes, %object\n\t"
    ".size g_modal_gate_bytes, 2\n\t"
    ".global g_active_modal_mask\n\t"
    ".type g_active_modal_mask, %object\n\t"
    ".size g_active_modal_mask, 1\n"
    "g_modal_gate_bytes:\n"
    "g_active_modal_mask:\n\t"
    ".space 1\n\t"
    ".global g_ss_idle_armed\n\t"
    ".type g_ss_idle_armed, %object\n\t"
    ".size g_ss_idle_armed, 1\n"
    "g_ss_idle_armed:\n\t"
    ".space 1\n\t"
    ".space 2\n\t"
    ".text\n"
);
