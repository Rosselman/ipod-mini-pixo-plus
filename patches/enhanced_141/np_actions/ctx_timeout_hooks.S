#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Hook: stock renderer ui_event entry (0x07C954 2G / 0x07C620 1G, orig: push {r3, r4, r5, lr}).
 * Live: r0 = owner, r1 = event. Fast-path clobbers r12 + CPSR only when BIT_NP_CTX == 0.
 * Consumes only the Now Playing context-menu idle timer; everything else replays stock prologue.
 */
    .global np_ctx_ui_event_hook
    .type np_ctx_ui_event_hook, %function
np_ctx_ui_event_hook:
    ldr     r12, =g_active_modal_mask
    ldrb    r12, [r12]
    tst     r12, #BIT_NP_CTX
    pusheq  {r3, r4, r5, lr}
    ldreq   pc, =FW_A_0007C958
    push    {r0-r3, r12, lr}
    bl      np_ctx_ui_event
    cmp     r0, #0
    pop     {r0-r3, r12, lr}
    movne   r0, #1
    bxne    lr
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_0007C958
    .ltorg
    .size np_ctx_ui_event_hook, .-np_ctx_ui_event_hook

#if !defined(NP_CTX_WITH_SCREEN_LOCK) && !defined(NP_CTX_WITH_SCREENSAVER)
/* Standalone hook: BacklightFilter::on_event (0x0A9658 2G / 0x0A9324 1G, orig: push {r3, r4, r5, lr}).
 * Live: r0 = filter, r1 = app, r2 = event. Fast-path clobbers r12 + CPSR only when BIT_NP_CTX == 0.
 * With screen_lock, screen_lock_input_hook owns this site and calls np_ctx_note_input.
 */
    .global np_ctx_input_hook
    .type np_ctx_input_hook, %function
np_ctx_input_hook:
    ldr     r12, =g_active_modal_mask
    ldrb    r12, [r12]
    tst     r12, #BIT_NP_CTX
    pusheq  {r3, r4, r5, lr}
    ldreq   pc, =FW_A_000A965C
    push    {r0-r3, r12, lr}
    mov     r0, r2
    bl      np_ctx_note_input
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_000A965C
    .ltorg
    .size np_ctx_input_hook, .-np_ctx_input_hook

#ifndef NP_CTX_WITH_BT_ACCESSORY
/* Standalone hook: MediaUI::wake_from_sleep (0x0CC330 2G / 0x0CC198 1G, orig: bl 0x00099D4C). */
    .global np_ctx_wake_hook
    .type np_ctx_wake_hook, %function
np_ctx_wake_hook:
    push    {r0-r3, r12, lr}
    bl      npc_reset
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_00099D4C
    .ltorg
    .size np_ctx_wake_hook, .-np_ctx_wake_hook
#endif
#endif
