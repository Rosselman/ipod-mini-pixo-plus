#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Settings::get_property default (0x070A30). r5=Settings r1=tag r2=prop r4=out.
 * Non-match uses only r12 and leaves r0..r11/sp/lr intact for chained hooks. */
.global skip_guard_get_hook
.type skip_guard_get_hook, %function
skip_guard_get_hook:
    ldr r12, =0x6178
    sub r12, r2, r12
    cmp r12, #1
    bhi .Lskip_get_next
    /* r12 = 0 (Skip Back, 0xB41) or 1 (Skip Forward, 0xB42) */
    ldr r0, [r5, #0x58]
    mov r11, #0
    cmp r0, #0
    ldrne r0, [r0]
    cmpne r0, #0
    beq .Lskip_get_idx
    add r0, r0, r12
    ldr r3, =0xB41
    ldrb r11, [r0, r3]
    cmp r11, #5
    movcs r11, #0
.Lskip_get_idx:
    cmp r11, #0
    ldreq r11, =0x27A2
    ldrne r12, =0x6179
    addne r11, r11, r12
    ldr r12, =0x70724944
    cmp r1, r12
    ldreq pc, =FW_A_00070440
    ldr r12, =0x53747220
    cmp r1, r12
    ldreq pc, =FW_A_000709DC
    ldr pc, =FW_A_00070A28
.Lskip_get_next:
#if defined(SKIP_GUARD_NEXT_MEDIA_ACTIONS)
    b repeat_one_get_hook
#elif defined(SKIP_GUARD_NEXT_ALARM_LIGHT)
    b alarm_get_hook
#elif defined(SKIP_GUARD_NEXT_VOLUME_LIMIT)
    b volume_settings_get_hook
#else
    mov r0, #0
    ldr pc, =FW_A_00070A34
#endif
.size skip_guard_get_hook, .-skip_guard_get_hook
.ltorg

/* Settings::set_property default (0x0C5EA8). r4=Settings r5=value r6=prop r1=tag. */
.global skip_guard_set_hook
.type skip_guard_set_hook, %function
skip_guard_set_hook:
    ldr r12, =0x6178
    sub r12, r6, r12
    cmp r12, #1
    bhi .Lskip_set_next
    push {r0-r3, r12, lr}
    mov r0, r4
    mov r2, r6
    mov r3, r5
    bl skip_guard_set
    mov r8, r0
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_000C5EAC
.Lskip_set_next:
#if defined(SKIP_GUARD_NEXT_MEDIA_ACTIONS)
    b repeat_one_set_hook
#elif defined(SKIP_GUARD_NEXT_ALARM_LIGHT)
    b alarm_set_hook
#elif defined(SKIP_GUARD_NEXT_VOLUME_LIMIT)
    b volume_settings_set_hook
#else
    mov r8, #0
    ldr pc, =FW_A_000C5EAC
#endif
.size skip_guard_set_hook, .-skip_guard_set_hook
.ltorg
