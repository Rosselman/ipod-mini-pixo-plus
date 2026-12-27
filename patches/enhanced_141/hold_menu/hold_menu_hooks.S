#include "../common/fw_addrs.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Hook 1: Preferences::load sole epilogue (0x0AF228 2G / 0x0AEF14 1G).
 * Live: r4 = prefs base. Syncs g_hold_menu_mode from prefs[0xB43] bit 1 without modifying prefs.
 */
    .global hold_menu_prefs_load_hook
    .type hold_menu_prefs_load_hook, %function
hold_menu_prefs_load_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r4
    bl      hold_menu_sync_prefs
    pop     {r0-r3, r12, lr}
#if defined(HM_NEXT_PREFS_SCREEN_LOCK)
    b       screen_lock_prefs_load_hook
#elif defined(HM_NEXT_PREFS_SCREENSAVER)
    b       screensaver_prefs_load_hook
#elif defined(HM_NEXT_PREFS_DISPLAY_OPTS)
    b       display_opts_prefs_load_hook
#elif defined(HM_NEXT_PREFS_BT_ACC)
    b       bt_acc_prefs_load_hook
#elif defined(HM_NEXT_PREFS_IEM_AUDIO)
    b       iem_audio_prefs_load_hook
#elif defined(HM_NEXT_PREFS_HW_TONE)
    b       hw_tone_prefs_load_hook
#elif defined(HM_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_load_hook
#elif defined(HM_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_load_hook
#else
    mov     r0, #1
    pop     {r4, r5, r6, pc}
#endif
    .ltorg
    .size hold_menu_prefs_load_hook, .-hold_menu_prefs_load_hook

/* Hook 2: Preferences::reset_defaults epilogue (0x088CCC 2G / 0x088998 1G).
 * Live: r4 = prefs + 8 -> [r4, #0xB3B] == prefs[0xB43]. Clears bit 1 (0x02), preserving bit 0.
 */
    .global hold_menu_prefs_reset_hook
    .type hold_menu_prefs_reset_hook, %function
hold_menu_prefs_reset_hook:
    ldrb    r12, [r4, #0xB3B]
    bic     r12, r12, #2
    strb    r12, [r4, #0xB3B]
    push    {r0-r3, r12, lr}
    bl      hold_menu_reset_prefs
    pop     {r0-r3, r12, lr}
#if defined(HM_NEXT_PREFS_SCREEN_LOCK)
    b       screen_lock_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_SCREENSAVER)
    b       screensaver_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_DISPLAY_OPTS)
    b       display_opts_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_BT_ACC)
    b       bt_acc_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_IEM_AUDIO)
    b       iem_audio_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_HW_TONE)
    b       hw_tone_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_reset_hook
#elif defined(HM_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_reset_hook
#else
    pop     {r3, r4, r5, pc}
#endif
    .ltorg
    .size hold_menu_prefs_reset_hook, .-hold_menu_prefs_reset_hook

/* Hook 3: Settings::get_property default exit (0x070A30 2G / 0x0706FC 1G).
 * Live: r5=settings, r1=tag, r2=prop_id, r4=out. Non-match touches only r12.
 */
    .global hold_menu_settings_get_hook
    .type hold_menu_settings_get_hook, %function
hold_menu_settings_get_hook:
    ldr     r12, =0x0000610B
    cmp     r2, r12
    bne     .Lhm_sget_next
    push    {r0-r3, r12, lr}
    mov     r0, r5
    bl      hold_menu_get
    mov     r11, r0
    pop     {r0-r3, r12, lr}
    ldr     r12, =0x70724944
    cmp     r1, r12
    ldreq   pc, =FW_A_00070440
    ldr     r12, =0x53747220
    cmp     r1, r12
    ldreq   pc, =FW_A_000709DC
    ldr     pc, =FW_A_00070A28
.Lhm_sget_next:
#if defined(HM_NEXT_SCREEN_LOCK)
    b       screen_lock_settings_get_hook
#elif defined(HM_NEXT_SCREENSAVER)
    b       screensaver_settings_get_hook
#elif defined(HM_NEXT_STOPWATCH)
    b       stopwatch_settings_get_hook
#elif defined(HM_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_get_hook
#elif defined(HM_NEXT_BT_ACC)
    b       bt_acc_settings_get_hook
#elif defined(HM_NEXT_IEM_AUDIO)
    b       iem_audio_settings_get_hook
#elif defined(HM_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_get_hook
#elif defined(HM_NEXT_HW_TONE)
    b       hw_tone_settings_get_hook
#elif defined(HM_NEXT_JACK_RESUME)
    b       jack_resume_settings_get_hook
#elif defined(HM_NEXT_HEADER_BATTERY)
    b       header_battery_settings_get_hook
#elif defined(HM_NEXT_SKIP_GUARD)
    b       skip_guard_get_hook
#elif defined(HM_NEXT_MEDIA_ACTIONS)
    b       repeat_one_get_hook
#elif defined(HM_NEXT_ALARM_LIGHT)
    b       alarm_get_hook
#elif defined(HM_NEXT_VOLUME_LIMIT)
    b       volume_settings_get_hook
#else
    mov     r0, #0
    ldr     pc, =FW_A_00070A34
#endif
    .ltorg
    .size hold_menu_settings_get_hook, .-hold_menu_settings_get_hook

/* Hook 4: Settings::set_property default exit (0x0C5EA8 2G / 0x0C5D10 1G).
 * Live: r4=settings, r1=tag, r5=val_ptr, r6=prop_id, r8=ret. Non-match touches only r12.
 */
    .global hold_menu_settings_set_hook
    .type hold_menu_settings_set_hook, %function
hold_menu_settings_set_hook:
    ldr     r12, =0x0000610B
    cmp     r6, r12
    bne     .Lhm_sset_next
    push    {r0-r3, r12, lr}
    mov     r0, r4
    mov     r2, r5
    bl      hold_menu_set
    mov     r8, r0
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_000C5EAC
.Lhm_sset_next:
#if defined(HM_NEXT_SCREEN_LOCK)
    b       screen_lock_settings_set_hook
#elif defined(HM_NEXT_SCREENSAVER)
    b       screensaver_settings_set_hook
#elif defined(HM_NEXT_STOPWATCH)
    b       stopwatch_settings_set_hook
#elif defined(HM_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_set_hook
#elif defined(HM_NEXT_BT_ACC)
    b       bt_acc_settings_set_hook
#elif defined(HM_NEXT_IEM_AUDIO)
    b       iem_audio_settings_set_hook
#elif defined(HM_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_set_hook
#elif defined(HM_NEXT_HW_TONE)
    b       hw_tone_settings_set_hook
#elif defined(HM_NEXT_JACK_RESUME)
    b       jack_resume_settings_set_hook
#elif defined(HM_NEXT_HEADER_BATTERY)
    b       header_battery_settings_set_hook
#elif defined(HM_NEXT_SKIP_GUARD)
    b       skip_guard_set_hook
#elif defined(HM_NEXT_MEDIA_ACTIONS)
    b       repeat_one_set_hook
#elif defined(HM_NEXT_ALARM_LIGHT)
    b       alarm_set_hook
#elif defined(HM_NEXT_VOLUME_LIMIT)
    b       volume_settings_set_hook
#else
    mov     r8, #0
    ldr     pc, =FW_A_000C5EAC
#endif
    .ltorg
    .size hold_menu_settings_set_hook, .-hold_menu_settings_set_hook
