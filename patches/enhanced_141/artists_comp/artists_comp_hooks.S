#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 1.4.1 Artist index builder @ 0x048E38 (displaced: add r2, sp, #8).
 * Exclude compilation tracks (track + 0x11 & 2) only when index mask == 4.
 */
.global artists_filter_hook
.type artists_filter_hook, %function
artists_filter_hook:
    ldr r0, [sp, #0x218]
    cmp r0, #4
    bne .Lartists_resume
    ldr r0, [r6, #0x20]
    ldrb r0, [r0, #0x11]
    tst r0, #2
    ldrne pc, =FW_A_00048F44
.Lartists_resume:
    add r2, sp, #8
    ldr pc, =FW_A_00048E3C
.ltorg
.size artists_filter_hook, .-artists_filter_hook

/* 1.4.1 Artists All-row zero-artist guard @ 0x0BEB30 (entered when Z == 1).
 * Allow row 0 (All) when [query + 0xA8C] artist index cache is non-null.
 */
.global artists_all_guard
.type artists_all_guard, %function
artists_all_guard:
    cmp r6, #0
    ldrne pc, =FW_A_000BEB6C
    ldr r0, [r5, #0x1c]
    ldr r0, [r0, #0xa8c]
    cmp r0, #0
    ldreq pc, =FW_A_000BEB6C
    ldr pc, =FW_A_000BEB34
.ltorg
.size artists_all_guard, .-artists_all_guard
