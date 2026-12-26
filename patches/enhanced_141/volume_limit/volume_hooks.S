#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

#ifndef VOL_LIMIT_WITH_IEM_AUDIO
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
#endif

/* Tail Hook: Preferences::load sole epilogue (0x0AF228 2G / 0x0AEF14 1G).
 * Live: r4 = prefs wrapper base. Syncs prefs[0xB16] EU Volume Cap & refreshes codec.
 */
.global volume_prefs_load_hook
.type volume_prefs_load_hook, %function
volume_prefs_load_hook:
    push {r0-r3, r12, lr}
    mov r0, r4
    bl volume_sync_prefs
    pop {r0-r3, r12, lr}
    mov r0, #1
    pop {r4, r5, r6, pc}
.ltorg
.size volume_prefs_load_hook, .-volume_prefs_load_hook

/* Tail Hook: Preferences::reset_defaults epilogue (0x088CCC 2G / 0x088998 1G).
 * Live: r4 = prefs + 8 -> [r4, #0xB0E] == prefs[0xB16]. Re-seeds from SysCfg.
 */
.global volume_prefs_reset_hook
.type volume_prefs_reset_hook, %function
volume_prefs_reset_hook:
    push {r0-r3, r12, lr}
    mov r0, r4
    bl volume_reset_prefs
    pop {r0-r3, r12, lr}
    pop {r3, r4, r5, pc}
.ltorg
.size volume_prefs_reset_hook, .-volume_prefs_reset_hook

/* Tail Hook: Settings::get_property default exit (0x070A30 2G / 0x0706FC 1G).
 * Handles 0x6201 (EU Volume Cap -> On 0x27A1 / Off 0x27A2).
 */
.global volume_settings_get_hook
.type volume_settings_get_hook, %function
volume_settings_get_hook:
    ldr r12, =0x00006201
    cmp r2, r12
    bne .Lvol_sget_end
    push {r0-r3, r12, lr}
    mov r0, r5
    bl volume_get
    mov r11, r0
    pop {r0-r3, r12, lr}
    ldr r12, =0x70724944
    cmp r1, r12
    ldreq pc, =FW_A_00070440
    ldr r12, =0x53747220
    cmp r1, r12
    ldreq pc, =FW_A_000709DC
    ldr pc, =FW_A_00070A28
.Lvol_sget_end:
    mov r0, #0
    ldr pc, =FW_A_00070A34
.ltorg
.size volume_settings_get_hook, .-volume_settings_get_hook

/* Tail Hook: Settings::set_property default exit (0x0C5EA8 2G / 0x0C5D10 1G).
 * Handles 0x6201 (EU Volume Cap toggle / explicit On/Off).
 */
.global volume_settings_set_hook
.type volume_settings_set_hook, %function
volume_settings_set_hook:
    ldr r12, =0x00006201
    cmp r6, r12
    bne .Lvol_sset_end
    push {r0-r3, r12, lr}
    mov r0, r4
    mov r2, r6
    mov r3, r5
    bl volume_set
    mov r8, r0
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_000C5EAC
.Lvol_sset_end:
    mov r8, #0
    ldr pc, =FW_A_000C5EAC
.ltorg
.size volume_settings_set_hook, .-volume_settings_set_hook
