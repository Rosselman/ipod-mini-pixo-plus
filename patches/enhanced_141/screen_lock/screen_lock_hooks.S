#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Hook 1: Preferences::load sole epilogue (0x0AF228 2G / 0x0AEF14 1G).
 * Live: r4 = prefs base. Sanitizes prefs[0xB22] bit 7 & BCD digits 0xB23/0xB29.
 */
    .global screen_lock_prefs_load_hook
    .type screen_lock_prefs_load_hook, %function
screen_lock_prefs_load_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r4
    bl      screen_lock_sync_prefs
    pop     {r0-r3, r12, lr}
#if defined(SL_NEXT_PREFS_SCREENSAVER)
    b       screensaver_prefs_load_hook
#elif defined(SL_NEXT_PREFS_DISPLAY_OPTS)
    b       display_opts_prefs_load_hook
#elif defined(SL_NEXT_PREFS_BT_ACC)
    b       bt_acc_prefs_load_hook
#elif defined(SL_NEXT_PREFS_IEM_AUDIO)
    b       iem_audio_prefs_load_hook
#elif defined(SL_NEXT_PREFS_HW_TONE)
    b       hw_tone_prefs_load_hook
#elif defined(SL_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_load_hook
#elif defined(SL_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_load_hook
#else
    mov     r0, #1
    pop     {r4, r5, r6, pc}
#endif
    .ltorg
    .size screen_lock_prefs_load_hook, .-screen_lock_prefs_load_hook

/* Hook 2: Preferences::reset_defaults epilogue (0x088CCC 2G / 0x088998 1G).
 * Live: r4 = prefs + 8 -> [r4, #0xB1A]=prefs[0xB22], [r4, #0xB1B]=0xB23, [r4, #0xB21]=0xB29.
 * Clears pin_set (bit 7) + BCD digits 0xB23/0xB29 and resets runtime lock state.
 */
    .global screen_lock_prefs_reset_hook
    .type screen_lock_prefs_reset_hook, %function
screen_lock_prefs_reset_hook:
    ldrb    r12, [r4, #0xB1A]
    bic     r12, r12, #0x80
    strb    r12, [r4, #0xB1A]
    mov     r12, #0
    strb    r12, [r4, #0xB1B]
    strb    r12, [r4, #0xB21]
    push    {r0-r3, r12, lr}
    bl      screen_lock_reset_prefs
    pop     {r0-r3, r12, lr}
#if defined(SL_NEXT_PREFS_SCREENSAVER)
    b       screensaver_prefs_reset_hook
#elif defined(SL_NEXT_PREFS_DISPLAY_OPTS)
    b       display_opts_prefs_reset_hook
#elif defined(SL_NEXT_PREFS_BT_ACC)
    b       bt_acc_prefs_reset_hook
#elif defined(SL_NEXT_PREFS_IEM_AUDIO)
    b       iem_audio_prefs_reset_hook
#elif defined(SL_NEXT_PREFS_HW_TONE)
    b       hw_tone_prefs_reset_hook
#elif defined(SL_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_reset_hook
#elif defined(SL_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_reset_hook
#else
    pop     {r3, r4, r5, pc}
#endif
    .ltorg
    .size screen_lock_prefs_reset_hook, .-screen_lock_prefs_reset_hook

/* Hook 3: Settings::get_property default exit (0x070A30 2G / 0x0706FC 1G).
 * Handles Main Menu pin property 0x6159 (and 0x6151), routing to stock
 * Settings::get_property_home_bool (0x07099C 2G / 0x070668 1G).
 */
    .global screen_lock_settings_get_hook
    .type screen_lock_settings_get_hook, %function
screen_lock_settings_get_hook:
    ldr     r12, =0x00006159
    cmp     r2, r12
    ldrne   r12, =0x00006151
    cmpne   r2, r12
    bne     .Lsl_sget_next
    ldr     r2, =0x00006151
    ldr     r0, =0x70724944             /* 'prID' */
    ldr     r3, =0x53747220             /* 'Str ' */
    ldr     r11, =0x000027A2            /* 'Off' fallback */
    ldr     pc, =FW_A_0007099C
.Lsl_sget_next:
#if defined(SL_NEXT_SCREENSAVER)
    b       screensaver_settings_get_hook
#elif defined(SL_NEXT_STOPWATCH)
    b       stopwatch_settings_get_hook
#elif defined(SL_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_get_hook
#elif defined(SL_NEXT_BT_ACC)
    b       bt_acc_settings_get_hook
#elif defined(SL_NEXT_IEM_AUDIO)
    b       iem_audio_settings_get_hook
#elif defined(SL_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_get_hook
#elif defined(SL_NEXT_HW_TONE)
    b       hw_tone_settings_get_hook
#elif defined(SL_NEXT_JACK_RESUME)
    b       jack_resume_settings_get_hook
#elif defined(SL_NEXT_HEADER_BATTERY)
    b       header_battery_settings_get_hook
#elif defined(SL_NEXT_SKIP_GUARD)
    b       skip_guard_get_hook
#elif defined(SL_NEXT_MEDIA_ACTIONS)
    b       repeat_one_get_hook
#elif defined(SL_NEXT_ALARM_LIGHT)
    b       alarm_get_hook
#elif defined(SL_NEXT_VOLUME_LIMIT)
    b       volume_settings_get_hook
#else
    mov     r0, #0
    ldr     pc, =FW_A_00070A34
#endif
    .ltorg
    .size screen_lock_settings_get_hook, .-screen_lock_settings_get_hook

/* Hook 4: Settings::set_property default exit (0x0C5EA8 2G / 0x0C5D10 1G).
 * Handles Main Menu pin property 0x6159 (and 0x6151), routing to stock
 * Settings::set_property_home_bool (0x0C5E40 2G / 0x0C5CA8 1G).
 */
    .global screen_lock_settings_set_hook
    .type screen_lock_settings_set_hook, %function
screen_lock_settings_set_hook:
    ldr     r12, =0x00006159
    cmp     r6, r12
    ldrne   r12, =0x00006151
    cmpne   r6, r12
    bne     .Lsl_sset_next
    cmp     r5, #0
    moveq   r8, #0
    ldreq   pc, =FW_A_000C5EAC
    ldr     r6, =0x00006151
    mov     r8, #1
    ldr     pc, =FW_A_000C5E40
.Lsl_sset_next:
#if defined(SL_NEXT_SCREENSAVER)
    b       screensaver_settings_set_hook
#elif defined(SL_NEXT_STOPWATCH)
    b       stopwatch_settings_set_hook
#elif defined(SL_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_set_hook
#elif defined(SL_NEXT_BT_ACC)
    b       bt_acc_settings_set_hook
#elif defined(SL_NEXT_IEM_AUDIO)
    b       iem_audio_settings_set_hook
#elif defined(SL_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_set_hook
#elif defined(SL_NEXT_HW_TONE)
    b       hw_tone_settings_set_hook
#elif defined(SL_NEXT_JACK_RESUME)
    b       jack_resume_settings_set_hook
#elif defined(SL_NEXT_HEADER_BATTERY)
    b       header_battery_settings_set_hook
#elif defined(SL_NEXT_SKIP_GUARD)
    b       skip_guard_set_hook
#elif defined(SL_NEXT_MEDIA_ACTIONS)
    b       repeat_one_set_hook
#elif defined(SL_NEXT_ALARM_LIGHT)
    b       alarm_set_hook
#elif defined(SL_NEXT_VOLUME_LIMIT)
    b       volume_settings_set_hook
#else
    mov     r8, #0
    ldr     pc, =FW_A_000C5EAC
#endif
    .ltorg
    .size screen_lock_settings_set_hook, .-screen_lock_settings_set_hook

/* Hook 5: BacklightFilter::on_event (0x0A9658 2G / 0x0A9324 1G, orig: push {r3, r4, r5, lr}).
 * Fast-path clobbers r12 + CPSR only when g_active_modal_mask == 0.
 * Confines inputs while locked ('F' Hold bypassed at top), then chains to stock.
 */
    .global screen_lock_input_hook
    .type screen_lock_input_hook, %function
screen_lock_input_hook:
    ldr     r12, =g_active_modal_mask
    ldrh    r12, [r12]
    cmp     r12, #0
    pusheq  {r3, r4, r5, lr}
    ldreq   pc, =FW_A_000A965C
    push    {r0-r3, r12, lr}
#ifdef SL_WITH_NP_CTX_TIMEOUT
    tst     r12, #BIT_NP_CTX
    beq     .Lsl_skip_np_ctx
    mov     r0, r2
    bl      np_ctx_note_input           /* observe-only: Now Playing menu idle reset */
    ldmia   sp, {r0-r3}
    ldr     r12, =g_active_modal_mask
    ldrh    r12, [r12]
.Lsl_skip_np_ctx:
#endif
#ifdef SL_WITH_SCREENSAVER
    tst     r12, #GATE_SCREENSAVER
    beq     .Lsl_skip_ss
    bl      screensaver_on_event
    cmp     r0, #0
    bne     .Lsl_input_consumed
    ldmia   sp, {r0-r3}
    ldr     r12, =g_active_modal_mask
    ldrb    r12, [r12]
.Lsl_skip_ss:
#endif
    tst     r12, #BIT_SCREEN_LOCK
    beq     .Lsl_input_pass
    bl      screen_lock_on_event
    cmp     r0, #0
    bne     .Lsl_input_consumed
.Lsl_input_pass:
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_000A965C
.Lsl_input_consumed:
    pop     {r0-r3, r12, lr}
    mov     r0, #1
    bx      lr
    .ltorg
    .size screen_lock_input_hook, .-screen_lock_input_hook

#ifndef SL_WITH_STOPWATCH
/* Standalone Hook: Settings::home_mask default exit (0x068840 2G / 0x0684F4 1G). */
    .global screen_lock_home_mask_hook
    .type screen_lock_home_mask_hook, %function
screen_lock_home_mask_hook:
    add     r12, r0, #0x2500
    add     r12, r12, #0xF1
    sub     r12, r12, #0x6100
    cmp     r12, #0x51                  /* Phase 33: Screen Lock (0x6151 -> bit 26) */
    moveq   r0, #0x04000000
    moveq   pc, lr
#ifdef SL_WITH_SEARCH
    cmp     r12, #0x24                  /* Phase 35: Search (0x6124 -> bit 27) */
    moveq   r0, #0x08000000
    moveq   pc, lr
#endif
    ldr     pc, =FW_A_00068954
    .ltorg
    .size screen_lock_home_mask_hook, .-screen_lock_home_mask_hook

/* Standalone Hook: BitmapView::paint RelVtableEdit hook (0x0212C4 2G / 0x020E44 1G). */
    .global screen_lock_bmpview_paint_hook
    .type screen_lock_bmpview_paint_hook, %function
screen_lock_bmpview_paint_hook:
    ldrh    r12, [r0, #0x1C]
    sub     r12, r12, #0x6100
    cmp     r12, #0x5B
    beq     screen_lock_paint
    ldr     pc, =FW_A_000585B4
    .ltorg
    .size screen_lock_bmpview_paint_hook, .-screen_lock_bmpview_paint_hook
#endif

/* Standalone Hook: Window::draw_dirty_rects (0x0DB9E0 2G / 0x0DB880 1G, orig: push {r4-r7, lr}). */
    .global screen_lock_window_draw_hook
    .type screen_lock_window_draw_hook, %function
screen_lock_window_draw_hook:
    ldr     r12, =g_sl
    ldr     r12, [r12, #0x04]
    cmp     r12, #0
    beq     .Lsl_win_pass
    push    {r0-r3, r12, lr}
    bl      screen_lock_maybe_arm_boot_timer
    pop     {r0-r3, r12, lr}
.Lsl_win_pass:
    push    {r4, r5, r6, r7, lr}
    ldr     pc, =FW_A_000DB9E4
    .ltorg
    .size screen_lock_window_draw_hook, .-screen_lock_window_draw_hook

/* Standalone Hook: MusicQuery::load_itunesdb epilogue (0x0CC2CC 2G / 0x0CC134 1G). */
    .global screen_lock_restore_hook
    .type screen_lock_restore_hook, %function
screen_lock_restore_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r4
    mov     r1, r5
    bl      screen_lock_on_db_loaded
#ifdef SL_WITH_SCREENSAVER
    bl      screensaver_on_db_loaded
#endif
    pop     {r0-r3, r12, lr}
    ldr     r1, =0x00003A98
    ldr     pc, =FW_A_000CC2D0
    .ltorg
    .size screen_lock_restore_hook, .-screen_lock_restore_hook

#ifndef SL_WITH_BT_ACCESSORY
/* Standalone Hook: MediaUI::wake_from_sleep (0x0CC330 2G / 0x0CC198 1G, orig: bl 0x00099D4C). */
    .global screen_lock_wake_hook
    .type screen_lock_wake_hook, %function
screen_lock_wake_hook:
    push    {r0-r3, r12, lr}
    bl      screen_lock_on_wake
#ifdef SL_WITH_SCREENSAVER
    bl      screensaver_on_wake
#endif
#ifdef SL_WITH_NP_CTX_TIMEOUT
    bl      npc_reset
#endif
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_00099D4C
    .ltorg
    .size screen_lock_wake_hook, .-screen_lock_wake_hook
#endif

#if !defined(SL_WITH_BROWSE_BACKSTACK)
/* Standalone Hook: MusicQuery::unmount_for_disk_mode (0x0CC988 2G / 0x0CC7F0 1G). */
    .global screen_lock_unmount_hook
    .type screen_lock_unmount_hook, %function
screen_lock_unmount_hook:
    push    {r0-r3, r12, lr}
    bl      screen_lock_on_disk_mode
#ifdef SL_WITH_SCREENSAVER
    bl      screensaver_on_usb_mount
#endif
#ifdef SL_WITH_SEARCH
    bl      search_on_disk_mode
#endif
#ifdef SL_WITH_LYRICS
    bl      lyrics_on_disk_mode
#endif
#ifdef SL_WITH_STOPWATCH
    bl      stopwatch_on_disk_mode
#endif
#ifdef SL_WITH_NP_CTX_TIMEOUT
    bl      npc_reset
#endif
    ldr     r12, =g_active_modal_mask
    mov     r0, #0
    strh    r0, [r12]
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, r6, r7, lr}
    ldr     pc, =FW_A_000CC98C
    .ltorg
    .size screen_lock_unmount_hook, .-screen_lock_unmount_hook
#endif
