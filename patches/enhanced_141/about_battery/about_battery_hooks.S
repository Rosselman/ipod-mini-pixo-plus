#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* MediaUI::get_property default not-found exit (0x071710, orig: mov r7, #0).
 * Live: lr=prop_id, r1=tag, r4=out, r5=ui, r6=ui+0x1520, r7=1.
 * Non-match touches only r12 before executing displaced mov r7, #0 -> 0x071714.
 */
.global about_battery_get_prop_hook
.type about_battery_get_prop_hook, %function
about_battery_get_prop_hook:
    ldr r12, =0x00006181
    cmp lr, r12
    ldreq r12, =0x53747220
    cmpeq r1, r12
    bne .Labout_batt_miss
    mov r0, r5
    mov r1, r6
    bl about_battery_format
    cmp r4, #0
    strne r6, [r4]
    ldr pc, =FW_A_00071714
.Labout_batt_miss:
    mov r7, #0
    ldr pc, =FW_A_00071714
.size about_battery_get_prop_hook, .-about_battery_get_prop_hook
.ltorg

/* MediaUI::notify_battery_props tail-call (0x099DB8, orig: b 0x0D8C88).
 * Live: r0=ui, lr=caller return address. Broadcasts ('Str ', 0x6181) via vtable[+0x48].
 */
.global about_battery_notify_hook
.type about_battery_notify_hook, %function
about_battery_notify_hook:
    push {r4, lr}
    mov r4, r0
#if !defined(ABOUT_BATTERY_WITH_HEADER_BATTERY)
    mov r1, #0
    bl batt_pct_poll_sample
    mov r0, r4
#endif
    ldr r1, [r0]
    ldr r2, [r1, #0x48]
    add r3, r2, r1
    ldr r1, =0x53747220
    ldr r2, =0x00006181
    mov lr, pc
    mov pc, r3
    mov r0, r4
    pop {r4, lr}
    ldr pc, =FW_A_000D8C88
.size about_battery_notify_hook, .-about_battery_notify_hook
.ltorg
