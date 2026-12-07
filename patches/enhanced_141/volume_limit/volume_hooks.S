#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Hook: WM8711::set_analog_out_vol entry (0x146440, orig: push {r2-r6, lr}).
 * Live: r0=drv (0x14503D54), r1=mode, r2=left, r3=right, lr=ret.
 * mode == 2 dispatches to volume_wm8711_vol(drv, left); modes 0/1 pass through.
 */
.global volume_wm8711_vol_hook
.type volume_wm8711_vol_hook, %function
volume_wm8711_vol_hook:
    cmp r1, #2
    beq .Lvol_mode2
    push {r2, r3, r4, r5, r6, lr}
    ldr pc, =FW_A_00146444
.Lvol_mode2:
    mov r1, r2
    b volume_wm8711_vol
.ltorg
.size volume_wm8711_vol_hook, .-volume_wm8711_vol_hook
