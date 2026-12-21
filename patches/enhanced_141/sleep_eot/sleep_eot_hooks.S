#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Hook 1: Settings::get_property 0x27D9 (0x0705AC, orig: cmp r1, r0).
 * Live: r0='prID', r1=tag, r4=out_ptr, r5=settings, lr='BMap' (MUST preserve).
 */
.global sleep_eot_settings_get_hook
.type sleep_eot_settings_get_hook, %function
sleep_eot_settings_get_hook:
    cmp r1, r0
    ldrne pc, =FW_A_000705C0
    ldrsb r0, [r5, #49]
    cmp r0, #6
    ldreq r0, =0x000061C0
    addne r0, r0, #0x2700
    addne r0, r0, #0xDA
    ldr pc, =FW_A_00070A00
.size sleep_eot_settings_get_hook, .-sleep_eot_settings_get_hook

/* Hook 2: Settings::set_property 0x27D9 (0x0C5A40, orig: ldrh r0, [r5]).
 * Live: r4=settings, r5=val_ptr, r8=1 (ret).
 */
.global sleep_eot_settings_set_hook
.type sleep_eot_settings_set_hook, %function
sleep_eot_settings_set_hook:
    mov r0, r4
    mov r1, r5
    bl sleep_eot_settings_set
    mov r0, r4
    ldr r12, =FW_A_000C1560
    mov lr, pc
    bx r12
    ldr pc, =FW_A_000C5EAC
.size sleep_eot_settings_set_hook, .-sleep_eot_settings_set_hook

/* Hook 3: App::do_sleep_expire (0x0CA444, orig: push {r4, lr}).
 * Live: r0=app. Disarms sleep_eot on every sleep entry (EOT, timer, idle, manual).
 */
.global sleep_eot_do_sleep_hook
.type sleep_eot_do_sleep_hook, %function
sleep_eot_do_sleep_hook:
    ldr r12, =g_sleep_eot_armed
    mov r2, #0
    str r2, [r12]
#if defined(SLEEP_EOT_WITH_UP_NEXT) || defined(SLEEP_EOT_WITH_LYRICS)
    push {r0-r3, r12, lr}
#ifdef SLEEP_EOT_WITH_UP_NEXT
    bl up_next_on_sleep
#endif
#ifdef SLEEP_EOT_WITH_LYRICS
    bl lyrics_on_sleep
#endif
    pop {r0-r3, r12, lr}
#endif
    push {r4, lr}
    ldr pc, =FW_A_000CA448
.size sleep_eot_do_sleep_hook, .-sleep_eot_do_sleep_hook

#if defined(SLEEP_EOT_WITH_GAPLESS)
/* Hook 4: AudioPlayer::monitor_request (0x085330, orig: mov r0, r6).
 * Chains ahead of gapless_monitor_request; suppresses next-track pre-queue while armed.
 */
.global sleep_eot_monitor_hook
.type sleep_eot_monitor_hook, %function
sleep_eot_monitor_hook:
    ldr r12, =g_sleep_eot_armed
    ldr r1, [r12]
    cmp r1, #0
    beq gapless_monitor_request
    ldr r12, =gapless_handoff_state
    mov r1, #0
    str r1, [r12, #44]
    str r1, [r12, #48]
    str r1, [r12, #52]
    mov r0, r6
    bx lr
.size sleep_eot_monitor_hook, .-sleep_eot_monitor_hook
#endif

/* Hook 5: Early <=500ms / FW_EARLY_WAKE advance (0x08549C, orig: bl 0x0A2220). */
.global sleep_eot_early_advance_hook
.type sleep_eot_early_advance_hook, %function
sleep_eot_early_advance_hook:
#if defined(SLEEP_EOT_WITH_GAPLESS)
    /* Stale outgoing request already superseded by a gapless handoff or stale shared clock: no-op. */
    push {r0-r3, r12, lr}
    mov r1, #1
    bl gapless_advance_is_stale
    cmp r0, #0
    pop {r0-r3, r12, lr}
    bxne lr
#endif
    ldr r12, =g_sleep_eot_armed
    ldr r12, [r12]
    cmp r12, #0
    ldreq pc, =FW_A_000A2220
    bx lr
.size sleep_eot_early_advance_hook, .-sleep_eot_early_advance_hook

/* Hook 6: True hardware-drained r8==0 EOF advance (0x0854DC, orig: bl 0x0A2220). */
.global sleep_eot_eof_advance_hook
.type sleep_eot_eof_advance_hook, %function
sleep_eot_eof_advance_hook:
#if defined(SLEEP_EOT_WITH_GAPLESS)
    /* Stale request: neither advance nor fire an armed End-of-Track sleep (r1=0: allow unplayable EOF). */
    push {r0-r3, r12, lr}
    mov r1, #0
    bl gapless_advance_is_stale
    cmp r0, #0
    pop {r0-r3, r12, lr}
    bxne lr
#endif
    ldr r12, =g_sleep_eot_armed
    ldr r12, [r12]
    cmp r12, #0
    ldreq pc, =FW_A_000A2220
    b sleep_eot_on_natural_eof
.size sleep_eot_eof_advance_hook, .-sleep_eot_eof_advance_hook
.ltorg
