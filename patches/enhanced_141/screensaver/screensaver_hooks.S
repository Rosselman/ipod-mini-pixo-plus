#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Hook 1: Preferences::load sole epilogue (0x0AF228 2G / 0x0AEF14 1G).
 * Live: r4 = prefs base. Read-only sync of timer_mode (0xB22 bits 4..5) & style (0xB43 bit 2).
 */
    .global screensaver_prefs_load_hook
    .type screensaver_prefs_load_hook, %function
screensaver_prefs_load_hook:
    push    {r0-r3, r12, lr}
    mov     r0, r4
    bl      screensaver_sync_prefs
    pop     {r0-r3, r12, lr}
#if defined(SCREENSAVER_NEXT_PREFS_DISPLAY_OPTS)
    b       display_opts_prefs_load_hook
#elif defined(SCREENSAVER_NEXT_PREFS_BT_ACC)
    b       bt_acc_prefs_load_hook
#elif defined(SCREENSAVER_NEXT_PREFS_IEM_AUDIO)
    b       iem_audio_prefs_load_hook
#elif defined(SCREENSAVER_NEXT_PREFS_HW_TONE)
    b       hw_tone_prefs_load_hook
#elif defined(SCREENSAVER_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_load_hook
#elif defined(SCREENSAVER_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_load_hook
#else
    mov     r0, #1
    pop     {r4, r5, r6, pc}
#endif
    .ltorg
    .size screensaver_prefs_load_hook, .-screensaver_prefs_load_hook

/* Hook 2: Preferences::reset_defaults epilogue (0x088CCC 2G / 0x088998 1G).
 * Live: r4 = prefs + 8 -> [r4, #0xB1A] == prefs[0xB22], [r4, #0xB3B] == prefs[0xB43].
 * Clears Timer (bits 4..5 of 0xB22) and Style (bit 2 = 0x04 of 0xB43 ONLY, preserving bits 0..1!).
 */
    .global screensaver_prefs_reset_hook
    .type screensaver_prefs_reset_hook, %function
screensaver_prefs_reset_hook:
    ldrb    r12, [r4, #0xB1A]
    bic     r12, r12, #0x30
    strb    r12, [r4, #0xB1A]
    ldrb    r12, [r4, #0xB3B]
    bic     r12, r12, #0x04
    strb    r12, [r4, #0xB3B]
    push    {r0-r3, r12, lr}
    bl      screensaver_reset_prefs
    pop     {r0-r3, r12, lr}
#if defined(SCREENSAVER_NEXT_PREFS_DISPLAY_OPTS)
    b       display_opts_prefs_reset_hook
#elif defined(SCREENSAVER_NEXT_PREFS_BT_ACC)
    b       bt_acc_prefs_reset_hook
#elif defined(SCREENSAVER_NEXT_PREFS_IEM_AUDIO)
    b       iem_audio_prefs_reset_hook
#elif defined(SCREENSAVER_NEXT_PREFS_HW_TONE)
    b       hw_tone_prefs_reset_hook
#elif defined(SCREENSAVER_NEXT_PREFS_ARTIST_CHRONO)
    b       artist_chrono_prefs_reset_hook
#elif defined(SCREENSAVER_NEXT_PREFS_VOLUME_LIMIT)
    b       volume_prefs_reset_hook
#else
    pop     {r3, r4, r5, pc}
#endif
    .ltorg
    .size screensaver_prefs_reset_hook, .-screensaver_prefs_reset_hook

/* Hook 3: Settings::get_property default exit (0x070A30 2G / 0x0706FC 1G).
 * Handles 0x6211 (Timer) and 0x6212 (Style); 0x620F chevron row falls through.
 */
    .global screensaver_settings_get_hook
    .type screensaver_settings_get_hook, %function
screensaver_settings_get_hook:
    ldr     r12, =0x00006211
    sub     r12, r2, r12
    cmp     r12, #1
    bhi     .Lss_sget_next
    push    {r0-r3, r12, lr}
    mov     r0, r5
    mov     r1, r2
    bl      screensaver_get
    mov     r11, r0
    pop     {r0-r3, r12, lr}
    ldr     r12, =0x70724944
    cmp     r1, r12
    ldreq   pc, =FW_A_00070440
    ldr     r12, =0x53747220
    cmp     r1, r12
    ldreq   pc, =FW_A_000709DC
    ldr     pc, =FW_A_00070A28
.Lss_sget_next:
#if defined(SCREENSAVER_NEXT_STOPWATCH)
    b       stopwatch_settings_get_hook
#elif defined(SCREENSAVER_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_get_hook
#elif defined(SCREENSAVER_NEXT_BT_ACC)
    b       bt_acc_settings_get_hook
#elif defined(SCREENSAVER_NEXT_IEM_AUDIO)
    b       iem_audio_settings_get_hook
#elif defined(SCREENSAVER_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_get_hook
#elif defined(SCREENSAVER_NEXT_HW_TONE)
    b       hw_tone_settings_get_hook
#elif defined(SCREENSAVER_NEXT_JACK_RESUME)
    b       jack_resume_settings_get_hook
#elif defined(SCREENSAVER_NEXT_HEADER_BATTERY)
    b       header_battery_settings_get_hook
#elif defined(SCREENSAVER_NEXT_SKIP_GUARD)
    b       skip_guard_get_hook
#elif defined(SCREENSAVER_NEXT_MEDIA_ACTIONS)
    b       repeat_one_get_hook
#elif defined(SCREENSAVER_NEXT_ALARM_LIGHT)
    b       alarm_get_hook
#elif defined(SCREENSAVER_NEXT_VOLUME_LIMIT)
    b       volume_settings_get_hook
#else
    mov     r0, #0
    ldr     pc, =FW_A_00070A34
#endif
    .ltorg
    .size screensaver_settings_get_hook, .-screensaver_settings_get_hook

/* Hook 4: Settings::set_property default exit (0x0C5EA8 2G / 0x0C5D10 1G).
 * Handles 0x6211 (Timer) and 0x6212 (Style), else chains downstream.
 */
    .global screensaver_settings_set_hook
    .type screensaver_settings_set_hook, %function
screensaver_settings_set_hook:
    ldr     r12, =0x00006211
    sub     r12, r6, r12
    cmp     r12, #1
    bhi     .Lss_sset_next
    push    {r0-r3, r12, lr}
    mov     r0, r4
    mov     r2, r6
    mov     r3, r5
    bl      screensaver_set
    mov     r8, r0
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_000C5EAC
.Lss_sset_next:
#if defined(SCREENSAVER_NEXT_STOPWATCH)
    b       stopwatch_settings_set_hook
#elif defined(SCREENSAVER_NEXT_DISPLAY_OPTS)
    b       display_opts_settings_set_hook
#elif defined(SCREENSAVER_NEXT_BT_ACC)
    b       bt_acc_settings_set_hook
#elif defined(SCREENSAVER_NEXT_IEM_AUDIO)
    b       iem_audio_settings_set_hook
#elif defined(SCREENSAVER_NEXT_ARTIST_CHRONO)
    b       artist_chrono_settings_set_hook
#elif defined(SCREENSAVER_NEXT_HW_TONE)
    b       hw_tone_settings_set_hook
#elif defined(SCREENSAVER_NEXT_JACK_RESUME)
    b       jack_resume_settings_set_hook
#elif defined(SCREENSAVER_NEXT_HEADER_BATTERY)
    b       header_battery_settings_set_hook
#elif defined(SCREENSAVER_NEXT_SKIP_GUARD)
    b       skip_guard_set_hook
#elif defined(SCREENSAVER_NEXT_MEDIA_ACTIONS)
    b       repeat_one_set_hook
#elif defined(SCREENSAVER_NEXT_ALARM_LIGHT)
    b       alarm_set_hook
#elif defined(SCREENSAVER_NEXT_VOLUME_LIMIT)
    b       volume_settings_set_hook
#else
    mov     r8, #0
    ldr     pc, =FW_A_000C5EAC
#endif
    .ltorg
    .size screensaver_settings_set_hook, .-screensaver_settings_set_hook

#ifndef SCREENSAVER_WITH_SCREEN_LOCK
/* Standalone Hook 5: BacklightFilter::on_event (0x0A9658 2G / 0x0A9324 1G, orig: push {r3, r4, r5, lr}).
 * Fast-path clobbers r12 + CPSR only when g_modal_gate_bytes == 0.
 */
    .global screensaver_input_hook
    .type screensaver_input_hook, %function
screensaver_input_hook:
    ldr     r12, =g_active_modal_mask
    ldrh    r12, [r12]
    cmp     r12, #0
    pusheq  {r3, r4, r5, lr}
    ldreq   pc, =FW_A_000A965C
    push    {r0-r3, r12, lr}
#ifdef SCREENSAVER_WITH_NP_CTX_TIMEOUT
    tst     r12, #BIT_NP_CTX
    beq     .Lss_skip_np_ctx
    mov     r0, r2
    bl      np_ctx_note_input
    ldmia   sp, {r0-r3}
    ldr     r12, =g_active_modal_mask
    ldrh    r12, [r12]
.Lss_skip_np_ctx:
#endif
    tst     r12, #GATE_SCREENSAVER
    beq     .Lss_input_pass
    bl      screensaver_on_event
    cmp     r0, #0
    bne     .Lss_input_consumed
.Lss_input_pass:
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_000A965C
.Lss_input_consumed:
    pop     {r0-r3, r12, lr}
    mov     r0, #1
    bx      lr
    .ltorg
    .size screensaver_input_hook, .-screensaver_input_hook

/* Standalone Hook: MusicQuery::load_itunesdb epilogue (0x0CC2CC 2G / 0x0CC134 1G). */
    .global screensaver_restore_hook
    .type screensaver_restore_hook, %function
screensaver_restore_hook:
    push    {r0-r3, r12, lr}
    bl      screensaver_on_db_loaded
    pop     {r0-r3, r12, lr}
    ldr     r1, =0x00003A98
    ldr     pc, =FW_A_000CC2D0
    .ltorg
    .size screensaver_restore_hook, .-screensaver_restore_hook
#endif

/* Hook 6: Window::draw_dirty_rects (0x0DB9E0 2G / 0x0DB880 1G, orig: push {r4, r5, r6, r7, lr}).
 * Suppresses 1 Hz Now Playing / marquee LCD flushes while g_screensaver_active != 0.
 */
    .global screensaver_window_draw_hook
    .type screensaver_window_draw_hook, %function
screensaver_window_draw_hook:
    ldr     r12, =g_screensaver_active
    ldr     r12, [r12]
    cmp     r12, #0
    bne     .Lss_win_suppress
    ldr     r12, =g_ss
    ldrb    r12, [r12, #0x5E]
    cmp     r12, #0
    bne     .Lss_win_pass
    ldr     r12, =g_ss
    ldr     r12, [r12, #0x00]
    cmp     r12, #0
    beq     .Lss_win_pass
    push    {r0-r3, r12, lr}
    bl      screensaver_maybe_arm_boot_timer
    pop     {r0-r3, r12, lr}
.Lss_win_pass:
#ifdef SCREENSAVER_WITH_SCREEN_LOCK
    b       screen_lock_window_draw_hook
#else
    push    {r4, r5, r6, r7, lr}
    ldr     pc, =FW_A_000DB9E4
#endif
.Lss_win_suppress:
    push    {r0-r3, r12, lr}
    bl      screensaver_on_window_draw
    pop     {r0-r3, r12, lr}
    bx      lr
    .ltorg
    .size screensaver_window_draw_hook, .-screensaver_window_draw_hook

#ifndef SCREENSAVER_SLEEP_PIGGYBACK
/* Standalone Hook: hal_deep_sleep entry (0x0CA2B4 2G / 0x0CA11C 1G, orig: push {r4, r5, lr}). */
    .global screensaver_deep_sleep_hook
    .type screensaver_deep_sleep_hook, %function
screensaver_deep_sleep_hook:
    push    {r0-r3, r12, lr}
    bl      screensaver_on_sleep
    pop     {r0-r3, r12, lr}
    push    {r4, r5, lr}
    ldr     pc, =FW_A_000CA2B8
    .ltorg
    .size screensaver_deep_sleep_hook, .-screensaver_deep_sleep_hook
#endif

#ifndef SCREENSAVER_DOSLEEP_PIGGYBACK
/* Standalone Hook: App::do_sleep_expire (0x0CA444 2G / 0x0CA2AC 1G, orig: push {r4, lr}). */
    .global screensaver_do_sleep_hook
    .type screensaver_do_sleep_hook, %function
screensaver_do_sleep_hook:
    push    {r0-r3, r12, lr}
    bl      screensaver_on_sleep
    pop     {r0-r3, r12, lr}
    push    {r4, lr}
    ldr     pc, =FW_A_000CA448
    .ltorg
    .size screensaver_do_sleep_hook, .-screensaver_do_sleep_hook
#endif

#ifndef SCREENSAVER_WAKE_PIGGYBACK
/* Standalone Hook: MediaUI::wake_from_sleep (0x0CC330 2G / 0x0CC198 1G, orig: bl 0x00099D4C). */
    .global screensaver_wake_hook
    .type screensaver_wake_hook, %function
screensaver_wake_hook:
    push    {r0-r3, r12, lr}
    bl      screensaver_on_wake
#ifdef SCREENSAVER_WITH_NP_CTX_TIMEOUT
    bl      npc_reset
#endif
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_00099D4C
    .ltorg
    .size screensaver_wake_hook, .-screensaver_wake_hook
#endif

#ifndef SCREENSAVER_UNMOUNT_PIGGYBACK
/* Standalone Hook: MusicQuery::clear_all / Disk Mode (0x0CC988 2G / 0x0CC7F0 1G). */
    .global screensaver_unmount_hook
    .type screensaver_unmount_hook, %function
screensaver_unmount_hook:
    push    {r0-r3, r12, lr}
    bl      screensaver_on_usb_mount
#ifdef SCREENSAVER_WITH_STOPWATCH
    bl      stopwatch_on_disk_mode
#endif
#ifdef SCREENSAVER_WITH_NP_ACTIONS
    bl      npc_reset
#endif
    ldr     r12, =g_active_modal_mask
    mov     r0, #0
    strh    r0, [r12]
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, r6, r7, lr}
    ldr     pc, =FW_A_000CC98C
    .ltorg
    .size screensaver_unmount_hook, .-screensaver_unmount_hook
#endif
