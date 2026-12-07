#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

.global pomo_boot_hook
.type pomo_boot_hook, %function
pomo_boot_hook:
    push {r0-r3, r12, lr}
    bl pomo_boot
    pop {r0-r3, r12, lr}
    mov r0, #0x124
    bx lr
.size pomo_boot_hook, .-pomo_boot_hook

.global pomo_background_hook
.type pomo_background_hook, %function
pomo_background_hook:
    push {r0-r3, r12, lr}
    bl pomo_background
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_00150458
.size pomo_background_hook, .-pomo_background_hook

.global pomo_original_set_clock
.type pomo_original_set_clock, %function
pomo_original_set_clock:
    push {r4, r5, lr}
    ldr pc, =FW_A_000C61E8
.size pomo_original_set_clock, .-pomo_original_set_clock

.global pomo_original_set_zone
.type pomo_original_set_zone, %function
pomo_original_set_zone:
    push {r1-r7, lr}
    ldr pc, =FW_A_000DA850
.size pomo_original_set_zone, .-pomo_original_set_zone
.ltorg
