/* Veneers for trim.c on Pixo OS 1.4.1 (Mini 2G). All addresses via fw_141.h. */
#include "fw_141.h"
#include "diag.h"

.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* BL at 0x10D39C (originally 0x20C28 veneer to SRAM pump start 0x4001B914). */
.global gapless_trim_start_hook
.type gapless_trim_start_hook,%function
gapless_trim_start_hook:
    push {r0-r3, r12, lr}
    bl gapless_trim_start
    pop {r0-r3, r12, lr}
    ldr pc, =FW_SRAM_PUMP_START
.size gapless_trim_start_hook, . - gapless_trim_start_hook

/* BL at 0x11AEF8, replacing "bl 0x123DC8". */
.global gapless_trim_state_hook
.type gapless_trim_state_hook,%function
gapless_trim_state_hook:
    push {r1-r3, r12, lr}
    bl gapless_trim_state_is
    pop {r1-r3, r12, lr}
    bx lr
.size gapless_trim_state_hook, . - gapless_trim_state_hook

/* Literal jump from SRAM 0x4001BA78 (OSOS 0x32E19C). */
.global gapless_trim_publish_hook
.type gapless_trim_publish_hook,%function
gapless_trim_publish_hook:
    mov r0, r6
    mov r1, r8                       /* the decoder object */
    bl gapless_trim_publish
    ldr r0, [r4, #0xe80]
    ldr lr, =FW_SRAM_PUBLISH_RESUME
    ldr pc, =FW_SRAM_PUBLISH
.size gapless_trim_publish_hook, . - gapless_trim_publish_hook

/* Literal jumps from SRAM seek message (0x32DE3C/0x32DE94) and timer (0x32E114). */
.global gapless_trim_seek_message_hook, gapless_trim_seek_timer_hook
.type gapless_trim_seek_message_hook,%function
.type gapless_trim_seek_timer_hook,%function
gapless_trim_seek_message_hook:
    ldr r1, [r5, #0x31c]
    push {r0-r3, r12, lr}
    mov r0, r1                       /* seek target */
    mov r1, #1
    b 1f
gapless_trim_seek_timer_hook:
    ldr r1, [r4, #0x9c0]
    push {r0-r3, r12, lr}
    mov r0, r1
    mov r1, #2
1:  bl gapless_trim_seek
    pop {r0-r3, r12, lr}
    mov pc, r2
.size gapless_trim_seek_message_hook, . - gapless_trim_seek_message_hook
.size gapless_trim_seek_timer_hook, . - gapless_trim_seek_timer_hook

/* BL at 0x151364 in output worker, replacing "mov r5, r0". */
.global gapless_trim_worker_hook
.type gapless_trim_worker_hook,%function
gapless_trim_worker_hook:
    push {r1-r3, r12, lr}
    mov r1, r4
    bl gapless_trim_output
    pop {r1-r3, r12, lr}
    mov r5, r0
    bx lr
.size gapless_trim_worker_hook, . - gapless_trim_worker_hook

/* B at 0x12A4C0, replacing primary adapter's "mov r2, r7". */
.global gapless_trim_submit_hook
.type gapless_trim_submit_hook,%function
gapless_trim_submit_hook:
    cmp r7, #0
    bne 1f
    push {r0-r3, r12, lr}
    mov r0, r4
    mov r1, r7
    bl gapless_trim_skip_submit
    cmp r0, #0
    pop {r0-r3, r12, lr}
    bxne lr
1:  mov r2, r7
    ldr pc, =FW_SUBMIT_RESUME
.size gapless_trim_submit_hook, . - gapless_trim_submit_hook

/* BL at 0x12AB60. Same arguments and result as stock ring release. */
.global gapless_trim_release_hook
.type gapless_trim_release_hook,%function
gapless_trim_release_hook:
    b gapless_trim_release
.size gapless_trim_release_hook, . - gapless_trim_release_hook

/* B at 0x10DD90, before stock drain prologue. */
.global gapless_trim_finish_hook
.type gapless_trim_finish_hook,%function
gapless_trim_finish_hook:
    push {r0-r3, r12, lr}
    bl gapless_trim_finish_begin
    pop {r0-r3, r12, lr}
    push {r4, lr}
    ldr pc, =FW_EOF_DRAIN_CONT
.size gapless_trim_finish_hook, . - gapless_trim_finish_hook

/* BL at 0x10DDA4, replacing native queue-empty check. */
.global gapless_trim_finish_poll_hook
.type gapless_trim_finish_poll_hook,%function
gapless_trim_finish_poll_hook:
    b gapless_trim_finish_poll
.size gapless_trim_finish_poll_hook, . - gapless_trim_finish_poll_hook

/* BL at 0x151468. Drain slots have no source samples to account for. */
.global gapless_trim_account_hook
.type gapless_trim_account_hook,%function
gapless_trim_account_hook:
    push {r0-r3, r12, lr}
    mov r0, r1
    bl gapless_trim_account
    str r0, [sp, #4]
    pop {r0-r3, r12, lr}
    ldr pc, =FW_ACCOUNT_CALLEE
.size gapless_trim_account_hook, . - gapless_trim_account_hook

/* B at 0x10DC9C, replacing "push {r4, lr}". */
.global gapless_trim_select_hook
.type gapless_trim_select_hook,%function
gapless_trim_select_hook:
    push {r0-r3, r12, lr}
    bl gapless_trim_soft_select
    cmp r0, #0
    pop {r0-r3, r12, lr}
    bxne lr
    push {r4, lr}
    ldr pc, =FW_SELECT_FILE_HOOK_CONT
.size gapless_trim_select_hook, . - gapless_trim_select_hook

#ifdef GAPLESS_DIAG
.global gapless_ev_stop_hook, gapless_ev_cleanup_hook, gapless_ev_command_hook
gapless_ev_stop_hook:
    DIAG_EV 0x01
    push {r4, r5, r6, lr}
    ldr pc, =FW_OUTPUT_STOP_CONT
gapless_ev_cleanup_hook:
    push {r0-r3, r12, lr}
    mov r1, lr
    bl gapless_cleanup_note
    pop {r0-r3, r12, lr}
    DIAG_EV 0x02
    push {r4, lr}
    ldr pc, =FW_IDLE_CLEANUP_CONT
.global gapless_ev_txmode_hook, gapless_ev_statecast_hook
gapless_ev_txmode_hook:
    push {r0-r3, r12, lr}
    ldrb r0, [sp, #24]
    mov r1, r4
    bl gapless_txmode
    pop {r0-r3, r12, lr}
    ldrb r0, [sp]
    ldr pc, =FW_TXMODE_CONT
gapless_ev_statecast_hook:
    push {r0-r3, r12, lr}
    mov r1, lr
    bl gapless_statecast
    pop {r0-r3, r12, lr}
    push {r4, r5, lr}
    ldr pc, =FW_STATECAST_CONT
gapless_ev_command_hook:
    push {r1-r3, r12, lr}
    ldrb r0, [r4, #0x314]
    orr r0, r0, #0x40
    bl gapless_ev
    pop {r1-r3, r12, lr}
    ldrb r0, [r4, #0x314]
    bx lr
#endif
.ltorg
