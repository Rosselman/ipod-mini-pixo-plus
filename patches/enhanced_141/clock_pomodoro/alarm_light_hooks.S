#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Native Settings getter default: r5=Settings, r4=out, r6=scratch.
 * Reuse its own prID/Str result paths and localized On/Off resources. */
.global alarm_get_hook
.type alarm_get_hook, %function
alarm_get_hook:
    ldr r12, =0x6150
    cmp r2, r12
    bne .Lunknown_get
    ldr r12, [r5, #0x58]
    cmp r12, #0
    beq .Lunknown_get
    ldr r12, [r12]
    cmp r12, #0
    beq .Lunknown_get
    ldr r12, [r12, #0xB34]
    tst r12, #0x01000000
    ldr r11, =0x27A1
    addne r11, r11, #1
    ldr r12, =0x70724944
    cmp r1, r12
    ldreq pc, =FW_A_00070440
    ldr r12, =0x53747220
    cmp r1, r12
    ldreq pc, =FW_A_000709DC
    ldr pc, =FW_A_00070A28
.Lunknown_get:
#ifdef ALARM_LIGHT_NEXT_VOLUME_LIMIT
    b volume_settings_get_hook
#else
    mov r0, #0
    ldr pc, =FW_A_00070A34
#endif
.size alarm_get_hook, .-alarm_get_hook
.ltorg

/* Native Settings setter default: r4=Settings, r5=value, r6=key.
 * Retain all unrelated unhandled properties and the native return epilogue. */
.global alarm_set_hook
.type alarm_set_hook, %function
alarm_set_hook:
    ldr r12, =0x6150
    cmp r6, r12
    bne .Lunknown_set
    push {r0-r3, r12, lr}
    mov r0, r4
    mov r2, r5
    bl alarm_set
    mov r8, r0
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_000C5EAC
.Lunknown_set:
#ifdef ALARM_LIGHT_NEXT_VOLUME_LIMIT
    b volume_settings_set_hook
#else
    mov r8, #0
    ldr pc, =FW_A_000C5EAC
#endif
.size alarm_set_hook, .-alarm_set_hook
.ltorg
