#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Hook 1: WM8711::set_analog_out_vol entry (0x146440, orig: push {r2-r6, lr}).
 * Live: r0=drv (0x14503D54), r1=mode, r2=left, r3=right, lr=ret.
 * mode == 2 dispatches to iem_audio_wm8711_vol(drv, left); modes 0/1 pass through.
 */
.global iem_audio_wm8711_vol_hook
.type iem_audio_wm8711_vol_hook, %function
iem_audio_wm8711_vol_hook:
    cmp r1, #2
    beq .Liem_vol_mode2
    push {r2, r3, r4, r5, r6, lr}
    ldr pc, =FW_A_00146444
.Liem_vol_mode2:
    mov r1, r2
    b iem_audio_wm8711_vol
.ltorg
.size iem_audio_wm8711_vol_hook, .-iem_audio_wm8711_vol_hook

#ifndef IEM_WITH_HW_TONE
/* Hook 2: PP5022 COP PCM Post-Convert stage (0x151424, orig: bl 0x00020C90).
 * Live: r0=r4=queue, r5=bytes (post-gapless, post-EQ, post-0x10AB08 stereo expansion).
 * Lock-free fast path exits in 4/8 insns to 0x00020C90 when desired==0 or HP unplugged.
 */
.global iem_audio_pcm_hook
.type iem_audio_pcm_hook, %function
iem_audio_pcm_hook:
#ifdef IEM_WITH_BT_ACC
    ldr r3, =g_iem_hp_plugged
    ldr r3, [r3]
    tst r3, #1
    beq .Liem_pcm_bt
    ldr r12, =g_iem_desired_cfg
    ldr r12, [r12]
    cmp r12, #0
    ldreq pc, =FW_A_00020C90
    push {r0-r3, r12, lr}
    mov r1, r5
    mov r2, r12
    bl iem_audio_process_pcm
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_00020C90
.Liem_pcm_bt:
    ldr r12, =g_bt_lo_cfg
    ldr r12, [r12]
    cmp r12, #0
    ldreq pc, =FW_A_00020C90
    push {r0-r3, r12, lr}
    mov r1, r5
    mov r2, r12
    bl bt_acc_process_pcm
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_00020C90
#else
    ldr r12, =g_iem_desired_cfg
    ldr r12, [r12]
    cmp r12, #0
    ldreq pc, =FW_A_00020C90
    ldr r3, =g_iem_hp_plugged
    ldr r3, [r3]
    tst r3, #1
    ldreq pc, =FW_A_00020C90
    push {r0-r3, r12, lr}
    mov r1, r5
    mov r2, r12
    bl iem_audio_process_pcm
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_00020C90
#endif
.ltorg
.size iem_audio_pcm_hook, .-iem_audio_pcm_hook
#endif

/* Hook 3: Debounced headphone detect cold-boot init (0x14FD78, orig: str r0, [r5, #4]).
 * Live: r0=hp_plugged (0|1), r5=0x10419760. Latches uncached g_iem_hp_plugged.
 */
.global iem_audio_hp_init_hook
.type iem_audio_hp_init_hook, %function
iem_audio_hp_init_hook:
    str r0, [r5, #4]
    push {r0-r3, r12, lr}
    bl iem_audio_on_hp_change
    pop {r0-r3, r12, pc}
.size iem_audio_hp_init_hook, .-iem_audio_hp_init_hook

/* Hook 4: Debounced headphone detect state change (0x14FDC0, orig: str r4, [r5, #4]).
 * Live: r4=hp_plugged (0|1), r5=0x10419760. Keeps COP Dock Line-Out auto-bypass synchronized.
 */
.global iem_audio_hp_change_hook
.type iem_audio_hp_change_hook, %function
iem_audio_hp_change_hook:
    str r4, [r5, #4]
    push {r0-r3, r12, lr}
    mov r0, r4
    bl iem_audio_on_hp_change
    pop {r0-r3, r12, pc}
.size iem_audio_hp_change_hook, .-iem_audio_hp_change_hook

/* Hook 5: Preferences::load sole epilogue (0x0AF228, orig: pop {r4, r5, r6, pc}).
 * Live: r4=prefs. Syncs prefs[0xB3A..0xB3B], initializes unlatched HP state, reapplies live.
 */
.global iem_audio_prefs_load_hook
.type iem_audio_prefs_load_hook, %function
iem_audio_prefs_load_hook:
    push {r0-r3, r12, lr}
    mov r0, r4
    bl iem_audio_sync_prefs
    pop {r0-r3, r12, lr}
#ifdef IEM_NEXT_HW_TONE_PREFS
    b hw_tone_prefs_load_hook
#elif defined(IEM_NEXT_PREFS_ARTIST_CHRONO)
    b artist_chrono_prefs_load_hook
#elif defined(IEM_NEXT_PREFS_VOLUME_LIMIT)
    b volume_prefs_load_hook
#else
    mov r0, #1
    pop {r4, r5, r6, pc}
#endif
.size iem_audio_prefs_load_hook, .-iem_audio_prefs_load_hook

/* Hook 6: Preferences::reset_defaults epilogue (0x088CCC, orig: pop {r3, r4, r5, pc}).
 * Live: r4=prefs+8. Zeroes prefs[0xB3A..0xB3B] at [r4, #0xB32..0xB33] and resets live state.
 */
.global iem_audio_prefs_reset_hook
.type iem_audio_prefs_reset_hook, %function
iem_audio_prefs_reset_hook:
    mov r12, #0
    strb r12, [r4, #0xB32]
    strb r12, [r4, #0xB33]
    push {r0-r3, r12, lr}
    bl iem_audio_reset_prefs
    pop {r0-r3, r12, lr}
#ifdef IEM_NEXT_HW_TONE_PREFS
    b hw_tone_prefs_reset_hook
#elif defined(IEM_NEXT_PREFS_ARTIST_CHRONO)
    b artist_chrono_prefs_reset_hook
#elif defined(IEM_NEXT_PREFS_VOLUME_LIMIT)
    b volume_prefs_reset_hook
#else
    pop {r3, r4, r5, pc}
#endif
.size iem_audio_prefs_reset_hook, .-iem_audio_prefs_reset_hook

/* Hook 7: Settings::get_property default exit (0x070A30, orig: mov r0, #0).
 * Live: r5=settings, r1=tag, r2=prop_id, r4=out. Non-match touches only r12 and CPSR.
 */
.global iem_audio_settings_get_hook
.type iem_audio_settings_get_hook, %function
iem_audio_settings_get_hook:
    ldr r12, =0x00006182
    sub r12, r2, r12
    cmp r12, #3
    bhi .Liem_sget_next
    sub sp, sp, #8
    push {r0-r3, r11, lr}
    mov r0, r5
    mov r1, r2
    add r2, sp, #24
    add r3, sp, #28
    bl iem_audio_get
    mov r12, r0
    pop {r0-r3, r11, lr}
    ldr r11, [sp]
    ldr r2, [sp, #4]
    add sp, sp, #8
    cmp r12, #2
    beq .Liem_sget_dyn
    ldr r12, =0x70724944
    cmp r1, r12
    ldreq pc, =FW_A_00070440
    ldr r12, =0x53747220
    cmp r1, r12
    ldreq pc, =FW_A_000709DC
    ldr pc, =FW_A_00070A28
.Liem_sget_dyn:
    ldr r12, =0x53747220
    cmp r1, r12
    bne .Liem_sget_prid
    mov r0, r2
    ldr pc, =FW_A_00070A20
.Liem_sget_prid:
    ldr r12, =0x70724944
    cmp r1, r12
    ldreq pc, =FW_A_00070440
    ldr pc, =FW_A_00070A28
.Liem_sget_next:
#if defined(IEM_NEXT_ARTIST_CHRONO)
    b artist_chrono_settings_get_hook
#elif defined(IEM_NEXT_HW_TONE)
    b hw_tone_settings_get_hook
#elif defined(IEM_NEXT_JACK_RESUME)
    b jack_resume_settings_get_hook
#elif defined(IEM_NEXT_HEADER_BATTERY)
    b header_battery_settings_get_hook
#elif defined(IEM_NEXT_SKIP_GUARD)
    b skip_guard_get_hook
#elif defined(IEM_NEXT_MEDIA_ACTIONS)
    b repeat_one_get_hook
#elif defined(IEM_NEXT_ALARM_LIGHT)
    b alarm_get_hook
#elif defined(IEM_NEXT_VOLUME_LIMIT)
    b volume_settings_get_hook
#else
    mov r0, #0
    ldr pc, =FW_A_00070A34
#endif
.ltorg
.size iem_audio_settings_get_hook, .-iem_audio_settings_get_hook

/* Hook 8: Settings::set_property default exit (0x0C5EA8, orig: mov r8, #0).
 * Live: r4=settings, r1=tag, r5=val_ptr, r6=prop_id, r8=ret. Non-match touches only r12 and CPSR.
 */
.global iem_audio_settings_set_hook
.type iem_audio_settings_set_hook, %function
iem_audio_settings_set_hook:
    ldr r12, =0x00006183
    sub r12, r6, r12
    cmp r12, #3
    bhi .Liem_sset_next
    push {r0-r3, r12, lr}
    mov r0, r4
    mov r2, r6
    mov r3, r5
    bl iem_audio_set
    mov r8, r0
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_000C5EAC
.Liem_sset_next:
#if defined(IEM_NEXT_ARTIST_CHRONO)
    b artist_chrono_settings_set_hook
#elif defined(IEM_NEXT_HW_TONE)
    b hw_tone_settings_set_hook
#elif defined(IEM_NEXT_JACK_RESUME)
    b jack_resume_settings_set_hook
#elif defined(IEM_NEXT_HEADER_BATTERY)
    b header_battery_settings_set_hook
#elif defined(IEM_NEXT_SKIP_GUARD)
    b skip_guard_set_hook
#elif defined(IEM_NEXT_MEDIA_ACTIONS)
    b repeat_one_set_hook
#elif defined(IEM_NEXT_ALARM_LIGHT)
    b alarm_set_hook
#elif defined(IEM_NEXT_VOLUME_LIMIT)
    b volume_settings_set_hook
#else
    mov r8, #0
    ldr pc, =FW_A_000C5EAC
#endif
.ltorg
.size iem_audio_settings_set_hook, .-iem_audio_settings_set_hook
