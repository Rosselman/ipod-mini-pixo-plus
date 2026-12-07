#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 0x04A7E0: compute multi-disc heading table before publishing Songs index. */
.global discs_publish_hook
.type discs_publish_hook, %function
discs_publish_hook:
    push {r0-r3, ip, lr}
    mov r0, r4
    mov r1, r9
    mov r2, r8
    bl discs_index_finish
    pop {r0-r3, ip, lr}
    str r9, [r4, #0xaac]!
    ldr pc, =FW_A_0004A7E4
.size discs_publish_hook, . - discs_publish_hook

/* 0x071288: add disc heading count for 0x3301 (Songs view) only, guarding 0x330B. */
.global discs_count_hook
.type discs_count_hook, %function
discs_count_hook:
    mov r0, r5
    mov r1, lr
    bl discs_visible_count
    ldr pc, =FW_A_000716DC
.size discs_count_hook, . - discs_count_hook

/* 0x0976F4: clamp list_previous minimum row to 1 when disc headings active. */
.global discs_previous_min_hook
.type discs_previous_min_hook, %function
discs_previous_min_hook:
    push {r0-r3, ip, lr}
    mov r0, r4
    bl discs_previous_min
    str r0, [sp, #8]
    pop {r0-r3, ip, lr}
    ldr pc, =FW_A_000976F8
.size discs_previous_min_hook, . - discs_previous_min_hook

/* 0x0B9374: include preceding disc heading in reveal rect before viewport clamp. */
.global discs_reveal_hook
.type discs_reveal_hook, %function
discs_reveal_hook:
    push {r0-r3, ip, lr}
    mov r0, r4
    add r1, sp, #28
    bl discs_reveal_rect
    pop {r0-r3, ip, lr}
    add r1, sp, #4
    ldr pc, =FW_A_000B9378
.size discs_reveal_hook, . - discs_reveal_hook

/* 0x0824F0: unified quick-scroll dispatcher (disc_headings -> Main Songs -> named lists). */
.global discs_fast_wheel_hook
.type discs_fast_wheel_hook, %function
discs_fast_wheel_hook:
    mov r0, r4
    mov r1, r5
    bl discs_fast_wheel
    cmp r0, #0
    ldrne pc, =FW_A_0008255C
    cmp r5, #0
    ldr pc, =FW_A_000824F4
.size discs_fast_wheel_hook, . - discs_fast_wheel_hook
.ltorg
