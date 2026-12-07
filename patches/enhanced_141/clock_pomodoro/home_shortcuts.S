#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* These four formerly vacant Main Menu slots use independent persisted bits.
 * The native table supplies its index in r0; each leaf returns only its mask.
 */
.global pomo_home_mask
.type pomo_home_mask, %function
pomo_home_mask:
    mov r0, #0x4000
    mov pc, lr
.size pomo_home_mask, .-pomo_home_mask

.global pomo_home_alarm_mask
.type pomo_home_alarm_mask, %function
pomo_home_alarm_mask:
    mov r0, #0x100000
    mov pc, lr
.size pomo_home_alarm_mask, .-pomo_home_alarm_mask

.global pomo_home_sleep_mask
.type pomo_home_sleep_mask, %function
pomo_home_sleep_mask:
    mov r0, #0x200000
    mov pc, lr
.size pomo_home_sleep_mask, .-pomo_home_sleep_mask

.global pomo_home_date_mask
.type pomo_home_date_mask, %function
pomo_home_date_mask:
    mov r0, #0x800000
    mov pc, lr
.size pomo_home_date_mask, .-pomo_home_date_mask

/* Entered only when the stock 0x06FFE0 BNE would reject this property key.
 * Preserve all arguments/locals and route just 0x2607..0x2609 to the stock
 * boolean getter (0x07099C). Every other key resumes 0x070A30 (which may be
 * patched by alarm_light to alarm_get_hook).
 */
.global pomo_home_getter
.type pomo_home_getter, %function
pomo_home_getter:
    sub r12, r2, #0x2600
    sub r12, r12, #7
    cmp r12, #2
    ldrls pc, =FW_A_0007099C
    ldr pc, =FW_A_00070A30
.size pomo_home_getter, .-pomo_home_getter
.ltorg
