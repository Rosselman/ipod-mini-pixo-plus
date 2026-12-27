#include "../common/fw_addrs.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Hook 1: hal_set_dock_3v3_mode entry (0x1054D8, orig: push {r3, r4, r5, lr}).
 * Live: r0 = state (1=OFF, 2=ECO, 3=ON). Overrides to 3 while Pin 18 On & awake,
 * or 1 while asleep, defeating stock probe-timeout auto-downgrades.
 */
    .global bt_acc_power_hook
    .type bt_acc_power_hook, %function
bt_acc_power_hook:
    ldr     r12, =g_bt_flags
    ldrb    r1, [r12, #0]
    cmp     r1, #0
    beq     .Lbt_pwr_pass
    ldrb    r1, [r12, #2]
    cmp     r1, #0
    movne   r0, #1
    moveq   r0, #3
.Lbt_pwr_pass:
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_001054DC
    .ltorg
    .size bt_acc_power_hook, .-bt_acc_power_hook

/* Hook 2: App::do_sleep_expire (0x0CA444, orig: push {r4, lr}).
 * Forces Pin 18 3.3V OFF before sleep teardown and chains to sleep_eot if enabled.
 */
    .global bt_acc_do_sleep_hook
    .type bt_acc_do_sleep_hook, %function
bt_acc_do_sleep_hook:
    push    {r0-r3, r12, lr}
    bl      bt_acc_on_sleep
#ifdef BT_ACC_WITH_SCREENSAVER
    bl      screensaver_on_sleep
#endif
#ifdef BT_ACC_WITH_UP_NEXT
    bl      up_next_on_sleep
#endif
#ifdef BT_ACC_WITH_LYRICS
    bl      lyrics_on_sleep
#endif
    pop     {r0-r3, r12, lr}
#ifdef BT_ACC_WITH_SLEEP_EOT
    b       sleep_eot_do_sleep_hook
#else
    push    {r4, lr}
    ldr     pc, =FW_A_000CA448
#endif
    .ltorg
    .size bt_acc_do_sleep_hook, .-bt_acc_do_sleep_hook

/* Hook 3: hal_deep_sleep (0x0CA2B4, orig: push {r4, r5, lr}).
 * Catches 2-minute paused/idle auto-sleep (0x0CA49C -> 0x0CA2B4) bypassing 0x0CA444.
 */
    .global bt_acc_deep_sleep_hook
    .type bt_acc_deep_sleep_hook, %function
bt_acc_deep_sleep_hook:
    push    {r0-r3, r12, lr}
    bl      bt_acc_on_sleep
#ifdef BT_ACC_WITH_SCREENSAVER
    bl      screensaver_on_sleep
#endif
    pop     {r0-r3, r12, lr}
    push    {r4, r5, lr}
    ldr     pc, =FW_A_000CA2B8
    .ltorg
    .size bt_acc_deep_sleep_hook, .-bt_acc_deep_sleep_hook

/* Hook 4: MediaUI::wake_from_sleep (0x0CC330, orig: bl 0x00099D4C).
 * Clears deep-sleep gate, re-energizes Pin 18 3.3V if enabled, tail-branches to 0x00099D4C.
 */
    .global bt_acc_wake_hook
    .type bt_acc_wake_hook, %function
bt_acc_wake_hook:
    push    {r0-r3, r12, lr}
    bl      bt_acc_on_wake
#ifdef BT_ACC_WITH_SCREEN_LOCK
    bl      screen_lock_on_wake
#endif
#ifdef BT_ACC_WITH_SCREENSAVER
    bl      screensaver_on_wake
#endif
#ifdef BT_ACC_WITH_NP_ACTIONS
    bl      npc_reset
#endif
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_00099D4C
    .ltorg
    .size bt_acc_wake_hook, .-bt_acc_wake_hook

/* Hook 5: WM8711::set_analog_out_vol entry (0x146440, orig: push {r2-r6, lr}).
 * Intercepts mode == 2 (raw_vol in r2) -> bt_acc_on_vol_change, then chains to iem_audio / volume_limit / ROM.
 */
    .global bt_acc_wm8711_vol_hook
    .type bt_acc_wm8711_vol_hook, %function
bt_acc_wm8711_vol_hook:
    cmp     r1, #2
    bne     .Lbt_vol_next
    push    {r0-r3, r12, lr}
    mov     r0, r2
    bl      bt_acc_on_vol_change
    pop     {r0-r3, r12, lr}
.Lbt_vol_next:
#if defined(BT_ACC_WITH_IEM_AUDIO)
    b       iem_audio_wm8711_vol_hook
#elif defined(BT_ACC_WITH_VOLUME_LIMIT)
    b       volume_wm8711_vol_hook
#else
    push    {r2, r3, r4, r5, r6, lr}
    ldr     pc, =FW_A_00146444
#endif
    .ltorg
    .size bt_acc_wm8711_vol_hook, .-bt_acc_wm8711_vol_hook

#if !defined(BT_ACC_WITH_HW_TONE) && !defined(BT_ACC_WITH_IEM_AUDIO)
/* Hook 6 (standalone): PP5022 COP PCM stage (0x151424, orig: bl 0x00020C90). */
    .global bt_acc_pcm_hook
    .type bt_acc_pcm_hook, %function
bt_acc_pcm_hook:
    ldr     r12, =g_bt_lo_cfg
    ldr     r12, [r12]
    cmp     r12, #0
    ldreq   pc, =FW_A_00020C90
    ldr     r3, =g_bt_hp_plugged
    ldr     r3, [r3]
    tst     r3, #1
    ldrne   pc, =FW_A_00020C90
    push    {r0-r3, r12, lr}
    mov     r1, r5
    mov     r2, r12
    bl      bt_acc_process_pcm
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_00020C90
    .ltorg
    .size bt_acc_pcm_hook, .-bt_acc_pcm_hook
#endif

#ifndef BT_ACC_WITH_IEM_AUDIO
/* Hooks 7 & 8 (without iem_audio): Debounced HP detect init/change (0x14FD78 / 0x14FDC0). */
    .global bt_acc_hp_init_hook
    .type bt_acc_hp_init_hook, %function
bt_acc_hp_init_hook:
    str     r0, [r5, #4]
    push    {r0-r3, r12, lr}
    bl      bt_acc_on_hp_change
    pop     {r0-r3, r12, pc}
    .size bt_acc_hp_init_hook, .-bt_acc_hp_init_hook

    .global bt_acc_hp_change_hook
    .type bt_acc_hp_change_hook, %function
bt_acc_hp_change_hook:
    str     r4, [r5, #4]
    push    {r0-r3, r12, lr}
    mov     r0, r4
    bl      bt_acc_on_hp_change
    pop     {r0-r3, r12, pc}
    .size bt_acc_hp_change_hook, .-bt_acc_hp_change_hook
#endif

/* Hook 9: Preferences::load sole epilogue (0x0AF228, orig: pop {r4, r5, r6, pc}). */
    .global bt_acc_prefs_load_hook
    .type bt_acc_prefs_load_hook, %function
bt_acc_prefs_load_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r4
    bl      bt_acc_sync_prefs
    pop     {r0-r3, r12, lr}
#if defined(BT_ACC_WITH_IEM_AUDIO)
    b       iem_audio_prefs_load_hook
#elif defined(BT_ACC_WITH_HW_TONE)
    b       hw_tone_prefs_load_hook
#elif defined(BT_ACC_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_load_hook
#elif defined(BT_ACC_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_load_hook
#else
    mov     r0, #1
    pop     {r4, r5, r6, pc}
#endif
    .ltorg
    .size bt_acc_prefs_load_hook, .-bt_acc_prefs_load_hook

/* Hook 10: Preferences::reset_defaults epilogue (0x088CCC, orig: pop {r3, r4, r5, pc}).
 * Live: r4=prefs+8 -> [r4, #0xB31] == prefs[0xB39].
 */
    .global bt_acc_prefs_reset_hook
    .type bt_acc_prefs_reset_hook, %function
bt_acc_prefs_reset_hook:
    mov     r12, #0
    strb    r12, [r4, #0xB31]
    push    {r0-r3, r12, lr}
    bl      bt_acc_reset_prefs
    pop     {r0-r3, r12, lr}
#if defined(BT_ACC_WITH_IEM_AUDIO)
    b       iem_audio_prefs_reset_hook
#elif defined(BT_ACC_WITH_HW_TONE)
    b       hw_tone_prefs_reset_hook
#elif defined(BT_ACC_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_reset_hook
#elif defined(BT_ACC_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_reset_hook
#else
    pop     {r3, r4, r5, pc}
#endif
    .ltorg
    .size bt_acc_prefs_reset_hook, .-bt_acc_prefs_reset_hook

/* Hook 11: Settings::get_property default exit (0x070A30, orig: mov r0, #0). */
    .global bt_acc_settings_get_hook
    .type bt_acc_settings_get_hook, %function
bt_acc_settings_get_hook:
    ldr     r12, =0x000061B9
    sub     r12, r2, r12
    cmp     r12, #2
    bhi     .Lbt_sget_next
    push    {r0-r3, r12, lr}
    mov     r0, r5
    mov     r1, r2
    bl      bt_acc_get
    mov     r11, r0
    pop     {r0-r3, r12, lr}
    ldr     r12, =0x70724944
    cmp     r1, r12
    ldreq   pc, =FW_A_00070440
    ldr     r12, =0x53747220
    cmp     r1, r12
    ldreq   pc, =FW_A_000709DC
    ldr     pc, =FW_A_00070A28
.Lbt_sget_next:
#if defined(BT_ACC_NEXT_IEM_AUDIO)
    b       iem_audio_settings_get_hook
#elif defined(BT_ACC_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_get_hook
#elif defined(BT_ACC_NEXT_HW_TONE)
    b       hw_tone_settings_get_hook
#elif defined(BT_ACC_NEXT_JACK_RESUME)
    b       jack_resume_settings_get_hook
#elif defined(BT_ACC_NEXT_HEADER_BATTERY)
    b       header_battery_settings_get_hook
#elif defined(BT_ACC_NEXT_SKIP_GUARD)
    b       skip_guard_get_hook
#elif defined(BT_ACC_NEXT_MEDIA_ACTIONS)
    b       repeat_one_get_hook
#elif defined(BT_ACC_NEXT_ALARM_LIGHT)
    b       alarm_get_hook
#elif defined(BT_ACC_NEXT_VOLUME_LIMIT)
    b       volume_settings_get_hook
#else
    mov     r0, #0
    ldr     pc, =FW_A_00070A34
#endif
    .ltorg
    .size bt_acc_settings_get_hook, .-bt_acc_settings_get_hook

/* Hook 12: Settings::set_property default exit (0x0C5EA8, orig: mov r8, #0). */
    .global bt_acc_settings_set_hook
    .type bt_acc_settings_set_hook, %function
bt_acc_settings_set_hook:
    ldr     r12, =0x000061BA
    sub     r12, r6, r12
    cmp     r12, #1
    bhi     .Lbt_sset_next
    push    {r0-r3, r12, lr}
    mov     r0, r4
    mov     r2, r6
    mov     r3, r5
    bl      bt_acc_set
    mov     r8, r0
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_000C5EAC
.Lbt_sset_next:
#if defined(BT_ACC_NEXT_IEM_AUDIO)
    b       iem_audio_settings_set_hook
#elif defined(BT_ACC_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_set_hook
#elif defined(BT_ACC_NEXT_HW_TONE)
    b       hw_tone_settings_set_hook
#elif defined(BT_ACC_NEXT_JACK_RESUME)
    b       jack_resume_settings_set_hook
#elif defined(BT_ACC_NEXT_HEADER_BATTERY)
    b       header_battery_settings_set_hook
#elif defined(BT_ACC_NEXT_SKIP_GUARD)
    b       skip_guard_set_hook
#elif defined(BT_ACC_NEXT_MEDIA_ACTIONS)
    b       repeat_one_set_hook
#elif defined(BT_ACC_NEXT_ALARM_LIGHT)
    b       alarm_set_hook
#elif defined(BT_ACC_NEXT_VOLUME_LIMIT)
    b       volume_settings_set_hook
#else
    mov     r8, #0
    ldr     pc, =FW_A_000C5EAC
#endif
    .ltorg
    .size bt_acc_settings_set_hook, .-bt_acc_settings_set_hook
