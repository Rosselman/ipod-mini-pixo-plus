#include "../common/fw_addrs.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Extensible Settings::home_mask default exit (0x068840 2G / 0x0684F4 1G).
 * Entry: r0 = key - 0x25F1 (unhandled by stock 0..27 switch).
 * Clobbers only r12; returns bitmask in r0 or tail-branches to return 0.
 */
    .global home_mask_ext_hook
    .type home_mask_ext_hook, %function
home_mask_ext_hook:
    add     r12, r0, #0x2500
    add     r12, r12, #0xF1
    sub     r12, r12, #0x6100
    cmp     r12, #0x33                  /* Phase 32A: Stopwatch (0x6133 -> bit 25) */
    moveq   r0, #0x02000000
    moveq   pc, lr
#ifdef STOPWATCH_WITH_SCREEN_LOCK
    cmp     r12, #0x51                  /* Phase 33: Screen Lock (0x6151 -> bit 26) */
    moveq   r0, #0x04000000
    moveq   pc, lr
#endif
#ifdef STOPWATCH_WITH_SEARCH
    cmp     r12, #0x24                  /* Phase 35: Search (0x6124 -> bit 27) */
    moveq   r0, #0x08000000
    moveq   pc, lr
#endif
    ldr     pc, =FW_A_00068954
    .ltorg
    .size home_mask_ext_hook, .-home_mask_ext_hook

/* Settings::get_property default exit (0x070A30 2G / 0x0706FC 1G).
 * Handles Main Menu pin property 0x613E (and 0x6133), routing to stock
 * Settings::get_property_home_bool (0x07099C 2G / 0x070668 1G).
 */
    .global stopwatch_settings_get_hook
    .type stopwatch_settings_get_hook, %function
stopwatch_settings_get_hook:
    ldr     r12, =0x0000613E
    cmp     r2, r12
    ldrne   r12, =0x00006133
    cmpne   r2, r12
    bne     .Lsw_sget_next
    ldr     r2, =0x00006133
    ldr     r0, =0x70724944             /* 'prID' */
    ldr     r3, =0x53747220             /* 'Str ' */
    ldr     r11, =0x000027A2            /* 'Off' fallback */
    ldr     pc, =FW_A_0007099C
.Lsw_sget_next:
#if defined(STOPWATCH_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_get_hook
#elif defined(STOPWATCH_NEXT_BT_ACC)
    b       bt_acc_settings_get_hook
#elif defined(STOPWATCH_NEXT_IEM_AUDIO)
    b       iem_audio_settings_get_hook
#elif defined(STOPWATCH_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_get_hook
#elif defined(STOPWATCH_NEXT_HW_TONE)
    b       hw_tone_settings_get_hook
#elif defined(STOPWATCH_NEXT_JACK_RESUME)
    b       jack_resume_settings_get_hook
#elif defined(STOPWATCH_NEXT_HEADER_BATTERY)
    b       header_battery_settings_get_hook
#elif defined(STOPWATCH_NEXT_SKIP_GUARD)
    b       skip_guard_get_hook
#elif defined(STOPWATCH_NEXT_MEDIA_ACTIONS)
    b       repeat_one_get_hook
#elif defined(STOPWATCH_NEXT_ALARM_LIGHT)
    b       alarm_get_hook
#elif defined(STOPWATCH_NEXT_VOLUME_LIMIT)
    b       volume_settings_get_hook
#else
    mov     r0, #0
    ldr     pc, =FW_A_00070A34
#endif
    .ltorg
    .size stopwatch_settings_get_hook, .-stopwatch_settings_get_hook

/* Settings::set_property default exit (0x0C5EA8 2G / 0x0C5D10 1G).
 * Handles Main Menu pin property 0x613E (and 0x6133), routing to stock
 * Settings::set_property_home_bool (0x0C5E40 2G / 0x0C5CA8 1G).
 */
    .global stopwatch_settings_set_hook
    .type stopwatch_settings_set_hook, %function
stopwatch_settings_set_hook:
    ldr     r12, =0x0000613E
    cmp     r6, r12
    ldrne   r12, =0x00006133
    cmpne   r6, r12
    bne     .Lsw_sset_next
    cmp     r5, #0
    moveq   r8, #0
    ldreq   pc, =FW_A_000C5EAC
    ldr     r6, =0x00006133
    mov     r8, #1
    ldr     pc, =FW_A_000C5E40
.Lsw_sset_next:
#if defined(STOPWATCH_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_set_hook
#elif defined(STOPWATCH_NEXT_BT_ACC)
    b       bt_acc_settings_set_hook
#elif defined(STOPWATCH_NEXT_IEM_AUDIO)
    b       iem_audio_settings_set_hook
#elif defined(STOPWATCH_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_set_hook
#elif defined(STOPWATCH_NEXT_HW_TONE)
    b       hw_tone_settings_set_hook
#elif defined(STOPWATCH_NEXT_JACK_RESUME)
    b       jack_resume_settings_set_hook
#elif defined(STOPWATCH_NEXT_HEADER_BATTERY)
    b       header_battery_settings_set_hook
#elif defined(STOPWATCH_NEXT_SKIP_GUARD)
    b       skip_guard_set_hook
#elif defined(STOPWATCH_NEXT_MEDIA_ACTIONS)
    b       repeat_one_set_hook
#elif defined(STOPWATCH_NEXT_ALARM_LIGHT)
    b       alarm_set_hook
#elif defined(STOPWATCH_NEXT_VOLUME_LIMIT)
    b       volume_settings_set_hook
#else
    mov     r8, #0
    ldr     pc, =FW_A_000C5EAC
#endif
    .ltorg
    .size stopwatch_settings_set_hook, .-stopwatch_settings_set_hook

/* BitmapView::paint RelVtableEdit hook (vt 0x021260 + 0x64 = 0x0212C4 2G / 0x020E44 1G).
 * Routes View 0x613F to stopwatch_paint(view); all other BitmapViews fall straight
 * through to stock BitmapView::paint (0x0585B4 2G / 0x058268 1G).
 */
    .global stopwatch_bmpview_paint_hook
    .type stopwatch_bmpview_paint_hook, %function
stopwatch_bmpview_paint_hook:
    ldrh    r12, [r0, #0x1C]
    sub     r12, r12, #0x6100
    cmp     r12, #0x3F
    beq     stopwatch_paint
#ifdef STOPWATCH_WITH_SCREEN_LOCK
    cmp     r12, #0x5B
    beq     screen_lock_paint
#endif
    ldr     pc, =FW_A_000585B4
    .ltorg
    .size stopwatch_bmpview_paint_hook, .-stopwatch_bmpview_paint_hook
