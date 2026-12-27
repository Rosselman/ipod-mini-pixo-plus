#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"
    .syntax unified
    .arch armv4t
    .arm
    .text
    .balign 4

/* Hook 1: Settings::get_property default exit (0x070A30 2G / 0x0706FC 1G).
 * Live: r5=settings, r1=tag, r2=prop_id, r4=out. Non-match touches only r12.
 */
    .global lyrics_settings_get_hook
    .type lyrics_settings_get_hook, %function
lyrics_settings_get_hook:
    ldr     r12, =0x00006169
    cmp     r2, r12
    beq     .Llyr_sget_pref
    add     r12, r12, #2                /* 0x0000616B: ScriptVM lyrics_try_prepare probe */
    cmp     r2, r12
    beq     .Llyr_sget_probe
    add     r12, r12, #2                /* 0x0000616D: ScriptVM Atom 1855 lyrics_wake_keep */
    cmp     r2, r12
    bne     .Llyr_sget_next
    push    {r0-r3, r12, lr}
    mov     r0, r5
    bl      lyrics_wake_keep
    b       .Llyr_sget_probe_ret
.Llyr_sget_probe:
    push    {r0-r3, r12, lr}
    mov     r0, r5
    bl      lyrics_try_prepare
.Llyr_sget_probe_ret:
    mov     r11, r0
    pop     {r0-r3, r12, lr}
    ldr     r12, =0x70724944             /* 'prID' */
    cmp     r1, r12
    ldreq   pc, =FW_A_00070440
    ldr     pc, =FW_A_00070A28
.Llyr_sget_pref:
    push    {r0-r3, r12, lr}
    mov     r0, r5
    bl      lyrics_settings_get
    mov     r11, r0
    pop     {r0-r3, r12, lr}
    ldr     r12, =0x70724944             /* 'prID' */
    cmp     r1, r12
    ldreq   pc, =FW_A_00070440
    ldr     r12, =0x53747220             /* 'Str ' */
    cmp     r1, r12
    ldreq   pc, =FW_A_000709DC
    ldr     pc, =FW_A_00070A28
.Llyr_sget_next:
#if defined(LYRICS_NEXT_SETTINGS_HOLD_MENU)
    b       hold_menu_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_SCREEN_LOCK)
    b       screen_lock_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_SCREENSAVER)
    b       screensaver_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_STOPWATCH)
    b       stopwatch_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_DISPLAY_OPTS)
    b       display_opts_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_BT_ACC)
    b       bt_acc_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_IEM_AUDIO)
    b       iem_audio_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_ARTIST_CHRONO)
    b       artist_chrono_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_HW_TONE)
    b       hw_tone_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_JACK_RESUME)
    b       jack_resume_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_HEADER_BATTERY)
    b       header_battery_settings_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_SKIP_GUARD)
    b       skip_guard_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_MEDIA_ACTIONS)
    b       repeat_one_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_ALARM_LIGHT)
    b       alarm_get_hook
#elif defined(LYRICS_NEXT_SETTINGS_VOLUME_LIMIT)
    b       volume_settings_get_hook
#else
    mov     r0, #0
    ldr     pc, =FW_A_00070A34
#endif
    .ltorg
    .size lyrics_settings_get_hook, .-lyrics_settings_get_hook

/* Hook 2: Settings::set_property default exit (0x0C5EA8 2G / 0x0C5D10 1G).
 * Live: r4=settings, r1=tag, r5=val_ptr, r6=prop_id, r8=ret. Non-match touches only r12.
 */
    .global lyrics_settings_set_hook
    .type lyrics_settings_set_hook, %function
lyrics_settings_set_hook:
    ldr     r12, =0x00006169
    cmp     r6, r12
    bne     .Llyr_sset_next
    push    {r0-r3, r12, lr}
    mov     r0, r4
    mov     r2, r5
    bl      lyrics_settings_set
    mov     r8, r0
    pop     {r0-r3, r12, lr}
    ldr     pc, =FW_A_000C5EAC
.Llyr_sset_next:
#if defined(LYRICS_NEXT_SETTINGS_HOLD_MENU)
    b       hold_menu_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_SCREEN_LOCK)
    b       screen_lock_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_SCREENSAVER)
    b       screensaver_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_STOPWATCH)
    b       stopwatch_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_DISPLAY_OPTS)
    b       display_opts_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_BT_ACC)
    b       bt_acc_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_IEM_AUDIO)
    b       iem_audio_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_ARTIST_CHRONO)
    b       artist_chrono_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_HW_TONE)
    b       hw_tone_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_JACK_RESUME)
    b       jack_resume_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_HEADER_BATTERY)
    b       header_battery_settings_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_SKIP_GUARD)
    b       skip_guard_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_MEDIA_ACTIONS)
    b       repeat_one_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_ALARM_LIGHT)
    b       alarm_set_hook
#elif defined(LYRICS_NEXT_SETTINGS_VOLUME_LIMIT)
    b       volume_settings_set_hook
#else
    mov     r8, #0
    ldr     pc, =FW_A_000C5EAC
#endif
    .ltorg
    .size lyrics_settings_set_hook, .-lyrics_settings_set_hook

/* Hook 3: BitmapView::paint RelVtableEdit hook (vt 0x021260 + 0x64 = 0x0212C4 2G / 0x020E44 1G).
 * Routes BitmapView 0x616C (inside View 0x616A) to lyrics_paint(view); chains cleanly.
 */
    .global lyrics_bmpview_paint_hook
    .type lyrics_bmpview_paint_hook, %function
lyrics_bmpview_paint_hook:
    ldrh    r12, [r0, #0x1C]
    sub     r12, r12, #0x6100
    cmp     r12, #0x6C
    beq     lyrics_paint
#if defined(LYRICS_NEXT_PAINT_STOPWATCH)
    b       stopwatch_bmpview_paint_hook
#elif defined(LYRICS_NEXT_PAINT_SCREEN_LOCK)
    b       screen_lock_bmpview_paint_hook
#else
    ldr     pc, =FW_A_000585B4
#endif
    .ltorg
    .size lyrics_bmpview_paint_hook, .-lyrics_bmpview_paint_hook

/* Hook 4: MediaUI::progress_tick (0x0CFBD8 2G / 0x0CFA40 1G, orig: push {r3, r4, r5, lr}).
 * Live: r0 = MediaUI *. Fast-path clobbers r12 + CPSR only when BIT_LYRICS == 0
 * (0 C calls, 0 VFS, 0 db_lock).
 */
    .global lyrics_progress_tick_hook
    .type lyrics_progress_tick_hook, %function
lyrics_progress_tick_hook:
    ldr     r12, =g_active_modal_mask
    ldrb    r12, [r12]
    tst     r12, #BIT_LYRICS
    pusheq  {r3, r4, r5, lr}
    ldreq   pc, =FW_A_000CFBDC
    push    {r0-r3, r12, lr}
    bl      lyrics_on_progress_tick
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, lr}
    ldr     pc, =FW_A_000CFBDC
    .ltorg
    .size lyrics_progress_tick_hook, .-lyrics_progress_tick_hook

#if !defined(LYRICS_WITH_BROWSE_BACKSTACK) && !defined(LYRICS_WITH_SCREEN_LOCK) && !defined(LYRICS_WITH_SEARCH)
/* Standalone Hook 5: MusicQuery::unmount_for_disk_mode (0x0CC988 2G / 0x0CC7F0 1G). */
    .global lyrics_unmount_hook
    .type lyrics_unmount_hook, %function
lyrics_unmount_hook:
    push    {r0-r3, r12, lr}
    bl      lyrics_on_disk_mode
#ifdef LYRICS_WITH_SCREENSAVER
    bl      screensaver_on_usb_mount
#endif
#ifdef LYRICS_WITH_STOPWATCH
    bl      stopwatch_on_disk_mode
#endif
#ifdef LYRICS_WITH_NP_ACTIONS
    bl      npc_reset
#endif
    ldr     r12, =g_active_modal_mask
    mov     r0, #0
    strh    r0, [r12]
    pop     {r0-r3, r12, lr}
    push    {r3, r4, r5, r6, r7, lr}
    ldr     pc, =FW_A_000CC98C
    .ltorg
    .size lyrics_unmount_hook, .-lyrics_unmount_hook
#endif

#if !defined(LYRICS_WITH_BT_ACCESSORY) && !defined(LYRICS_WITH_SLEEP_EOT) && !defined(LYRICS_WITH_UP_NEXT)
/* Standalone Hook 6: App::do_sleep_expire (0x0CA444 2G / 0x0CA2AC 1G, orig: push {r4, lr}). */
    .global lyrics_do_sleep_hook
    .type lyrics_do_sleep_hook, %function
lyrics_do_sleep_hook:
    push    {r0-r3, r12, lr}
#ifdef LYRICS_WITH_SCREENSAVER
    bl      screensaver_on_sleep
#endif
    bl      lyrics_on_sleep
    pop     {r0-r3, r12, lr}
    push    {r4, lr}
    ldr     pc, =FW_A_000CA448
    .ltorg
    .size lyrics_do_sleep_hook, .-lyrics_do_sleep_hook
#endif
