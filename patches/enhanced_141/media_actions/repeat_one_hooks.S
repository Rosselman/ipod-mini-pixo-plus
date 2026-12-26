#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Native Settings getter default (0x070A30): r5=Settings, r1=tag, r2=prop, r4=out, r6=settings+0x48, r8=0.
 * Intercepts prop 0x6168 (Repeat One) reading u8 [settings + 0x1D] == 1 -> On (0x27A1) / Off (0x27A2).
 */
.global repeat_one_get_hook
.type repeat_one_get_hook, %function
repeat_one_get_hook:
    ldr r12, =0x6168
    cmp r2, r12
    bne .Lunknown_repeat_get
    ldrb r12, [r5, #0x1D]
    cmp r12, #1
    ldr r11, =0x27A1
    addne r11, r11, #1
    ldr r12, =0x70724944
    cmp r1, r12
    ldreq pc, =FW_A_00070440
    ldr r12, =0x53747220
    cmp r1, r12
    ldreq pc, =FW_A_000709DC
    ldr pc, =FW_A_00070A28
.Lunknown_repeat_get:
#ifdef MEDIA_ACTIONS_WITH_ALARM_LIGHT
    b alarm_get_hook
#elif defined(MEDIA_ACTIONS_NEXT_VOLUME_LIMIT)
    b volume_settings_get_hook
#else
    mov r0, #0
    ldr pc, =FW_A_00070A34
#endif
.size repeat_one_get_hook, .-repeat_one_get_hook
.ltorg

/* Native Settings setter default (0x0C5EA8): r4=Settings, r5=value, r6=prop, r1=tag.
 * Intercepts prop 0x6168 (Repeat One) via repeat_one_set(settings, tag, value).
 */
.global repeat_one_set_hook
.type repeat_one_set_hook, %function
repeat_one_set_hook:
    ldr r12, =0x6168
    cmp r6, r12
    bne .Lunknown_repeat_set
    push {r0-r3, r12, lr}
    mov r0, r4
    mov r2, r5
    bl repeat_one_set
    mov r8, r0
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_000C5EAC
.Lunknown_repeat_set:
#ifdef MEDIA_ACTIONS_WITH_ALARM_LIGHT
    b alarm_set_hook
#elif defined(MEDIA_ACTIONS_NEXT_VOLUME_LIMIT)
    b volume_settings_set_hook
#else
    mov r8, #0
    ldr pc, =FW_A_000C5EAC
#endif
.size repeat_one_set_hook, .-repeat_one_set_hook
.ltorg
