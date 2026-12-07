/* ASM trampolines for np_spoken_meta (iPod Mini 2G 1.4.1, ARMv4T).
 *
 * Hook sites:
 *   0x0714C8 (orig 0xE2851E40: add r1, r5, #0x400) -> np_meta_line2_hook
 *   0x0714D8 (orig 0xE2851E40: add r1, r5, #0x400) -> np_meta_line3_hook
 *   0x07154C (orig 0xEBFFE176: bl  0x069B2C)       -> np_meta_counter_hook
 *   0x0CAAE0 (orig 0xE92D4038: push {r3,r4,r5,lr}) -> np_meta_refresh_hook
 */
#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

.extern np_meta_fill_line2
.extern np_meta_fill_line3
.extern np_meta_fill_counter
.extern np_meta_on_refresh

.global np_meta_line2_hook
.type np_meta_line2_hook, %function
np_meta_line2_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r5
    mov     r1, r6
    bl      np_meta_fill_line2
    cmp     r0, #0
    pop     {r0-r3, r12, lr}
    bne     .Lnp_line_handled
    cmp     r4, #0
    ldreq   pc, =FW_A_00071714
    add     r1, r5, #0x400
    ldr     pc, =FW_A_000714CC
.Lnp_line_handled:
    cmp     r4, #0
    strne   r6, [r4]
    ldr     pc, =FW_A_00071714
.size np_meta_line2_hook, .-np_meta_line2_hook
.ltorg

.global np_meta_line3_hook
.type np_meta_line3_hook, %function
np_meta_line3_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r5
    mov     r1, r6
    bl      np_meta_fill_line3
    cmp     r0, #0
    pop     {r0-r3, r12, lr}
    bne     .Lnp_line_handled
    cmp     r4, #0
    ldreq   pc, =FW_A_00071714
    add     r1, r5, #0x400
    ldr     pc, =FW_A_000714DC
.size np_meta_line3_hook, .-np_meta_line3_hook
.ltorg

.global np_meta_counter_hook
.type np_meta_counter_hook, %function
np_meta_counter_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r5
    add     r1, r5, #0x1480
    bl      np_meta_fill_counter
    cmp     r0, #0
    pop     {r0-r3, r12, lr}
    bne     .Lnp_counter_handled
    cmp     r4, #0
    ldreq   pc, =FW_A_00071714
    ldr     lr, =FW_A_00071550
    ldr     pc, =FW_A_00069B2C
.Lnp_counter_handled:
    add     r0, r5, #0x1480
    cmp     r4, #0
    strne   r0, [r4]
    ldr     pc, =FW_A_00071714
.size np_meta_counter_hook, .-np_meta_counter_hook
.ltorg

.global np_meta_refresh_hook
.type np_meta_refresh_hook, %function
np_meta_refresh_hook:
    push    {r4, lr}
    mov     r4, r0
    bl      .Lnp_stock_caae0
    mov     r0, r4
    bl      np_meta_on_refresh
    pop     {r4, pc}
.Lnp_stock_caae0:
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_000CAAE4
.size np_meta_refresh_hook, .-np_meta_refresh_hook
.ltorg
