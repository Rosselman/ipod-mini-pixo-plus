#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Hook 1: MusicUI::get_property (0x070FA8, orig: push {r4, r5, r6, r7, r8, r9, lr}).
 * Live inputs: r0=ui, r1=fourcc, r2=prop_id, r3=out_ptr. r12(ip) & CPSR dead.
 */
.global up_next_get_prop_hook
.type up_next_get_prop_hook, %function
up_next_get_prop_hook:
    ldr     ip, =0x000061F5
    cmp     r2, ip
    beq     up_next_get_prop
    push    {r4, r5, r6, r7, r8, r9, lr}
    ldr     pc, =FW_A_00070FAC
.size up_next_get_prop_hook, .-up_next_get_prop_hook

/* Hook 2: MusicUI::get_indexed_property (0x06C350, orig: push {r4, r5, r6, r7, r8, lr}).
 * Live inputs: r0=ui, r1=fourcc, r2=prop_id, r3=row_idx, [sp,#0]=out_ptr.
 * Zero stack touch before branch so [sp,#0] remains 5th AAPCS arg for C callee.
 */
.global up_next_get_indexed_prop_hook
.type up_next_get_indexed_prop_hook, %function
up_next_get_indexed_prop_hook:
    sub     ip, r2, #0x6100
    subs    ip, ip, #0xF6
    cmp     ip, #1
    bls     up_next_get_indexed_prop
    push    {r4, r5, r6, r7, r8, lr}
    ldr     pc, =FW_A_0006C354
.size up_next_get_indexed_prop_hook, .-up_next_get_indexed_prop_hook

/* Hook 3: MusicUI::on_track_changed tail (0x0D96CC, orig: mov r0, r4).
 * Live: r4=ui. r0..r3, ip, lr, CPSR dead after virtual notify at 0x0D96C8.
 */
.global up_next_ui_refresh_hook
.type up_next_ui_refresh_hook, %function
up_next_ui_refresh_hook:
    mov     r0, r4
    bl      up_next_on_track_changed
    mov     r0, r4
    ldr     pc, =FW_A_000D96D0
.size up_next_ui_refresh_hook, .-up_next_ui_refresh_hook
.ltorg
