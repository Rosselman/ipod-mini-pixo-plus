#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 1.4.1 mhit_import @ 0x0B05E8 (displaced: strb r0, [r4, #0xa6]).
 * Two-bit media_type (mhit + 0xD0) classification in track + 0xA6:
 *   bit 3 (0x08) = Audiobook (media_type & 0x08)
 *   bit 4 (0x10) = Podcast via media_type (media_type & 0x04)
 * Clears 0x18 before checking mhit_hlen >= 0xD4.
 */
.global media_mhit_flags_hook
.type media_mhit_flags_hook, %function
media_mhit_flags_hook:
    bic     r0, r0, #0x18
    ldr     r1, [sp, #0x428]
    cmp     r1, #0xd4
    blo     .Lmhit_flags_done
    ldrb    ip, [r7, #0x83]
    cmp     ip, #0
    ldrbeq  r1, [sp, #0x4f4]
    ldrbne  r1, [sp, #0x4f7]
    tst     r1, #0x08
    orrne   r0, r0, #0x08
    tst     r1, #0x04
    orrne   r0, r0, #0x10
.Lmhit_flags_done:
    strb    r0, [r4, #0xa6]
    ldr     pc, =FW_A_000B05EC
.ltorg
.size media_mhit_flags_hook, . - media_mhit_flags_hook

/* 1.4.1 track_set_path @ 0x0A69D4 (displaced: bl 0x08d590).
 * Classify .m4b / .aa paths at iTunesDB import time via stock strlen (0x00015774)
 * and stock is_audiobook_ext_str (0x0008CE88), setting bit 3 (0x08) in track[0xA6],
 * then tail-call stock Audible check (0x0008D590).
 */
.global media_path_hook
.type media_path_hook, %function
media_path_hook:
    push    {r0, r1, r4, lr}
    mov     r0, r1
    mov     lr, pc
    ldr     pc, =FW_A_00015774
    mov     r1, r0
    add     r0, r4, #0xb0
    mov     lr, pc
    ldr     pc, =FW_A_0008CE88
    cmp     r0, #0
    ldrbne  r0, [r4, #0xa6]
    orrne   r0, r0, #0x08
    strbne  r0, [r4, #0xa6]
    pop     {r0, r1, r4, lr}
    ldr     pc, =FW_A_0008D590
.ltorg
.size media_path_hook, . - media_path_hook

/* 1.4.1 audiobooks_playlist_builder @ 0x0482AC (displaced: bl 0x08cf08).
 * Expose media_type == 0x08 MP3/AAC audiobooks (bit 3) in Music -> Audiobooks
 * while rejecting media_type & 0x04 podcasts (bit 4); stock 0x0482BC rejects flag4 (bit 0).
 */
.global audiobooks_is_audiobook_hook
.type audiobooks_is_audiobook_hook, %function
audiobooks_is_audiobook_hook:
    ldr     r1, [r4, #0x20]
    cmp     r1, #0
    beq     .Laudiobooks_fallback
    ldrb    r1, [r1, #0xa6]
    tst     r1, #0x10
    movne   r0, #0
    movne   pc, lr
    tst     r1, #0x08
    movne   r0, #1
    movne   pc, lr
.Laudiobooks_fallback:
    ldr     pc, =FW_A_0008CF08
.ltorg
.size audiobooks_is_audiobook_hook, . - audiobooks_is_audiobook_hook

/* 1.4.1 named_index_builder @ 0x048E38 (displaced: add r2, sp, #8).
 * Exclude podcasts & audiobooks (track[0xA6] & 0x19) from Master Library Music
 * browse lists (Albums, Artists, Genres, Composers), preserving Podcasts (r11 == 5).
 * Chains symbolically to artists_filter_hook when MEDIA_FILTER_WITH_ARTISTS_COMP is active.
 */
.global named_index_filter_hook
.type named_index_filter_hook, %function
named_index_filter_hook:
    cmp     r11, #5
    beq     .Lnamed_pass
    mov     r0, r5
    mov     r1, r8
    mov     r2, r6
    bl      media_item_is_excluded
    cmp     r0, #0
    ldrne   pc, =FW_A_00048F44
.Lnamed_pass:
#ifdef MEDIA_FILTER_WITH_ARTISTS_COMP
    b       artists_filter_hook
#else
    add     r2, sp, #8
    ldr     pc, =FW_A_00048E3C
#endif
.ltorg
.size named_index_filter_hook, . - named_index_filter_hook

/* Shared leaf predicate: media_item_is_excluded(query=r0, src_pl=r1, item=r2) -> r0 (1=skip, 0=keep).
 * Filters exclusively when [query+0xAB5]==0, [query+0x40]==0, and src_pl==(*[query+0xA7C]).
 * Clobbers r0..r3 and CPSR only.
 */
.global media_item_is_excluded
.type media_item_is_excluded, %function
media_item_is_excluded:
    ldrb    r3, [r0, #0xab5]
    cmp     r3, #0
    bne     .Lkeep_item
    ldr     r3, [r0, #0x40]
    cmp     r3, #0
    bne     .Lkeep_item
    ldr     r3, [r0, #0xa7c]
    cmp     r3, #0
    beq     .Lkeep_item
    ldr     r3, [r3]
    cmp     r1, r3
    bne     .Lkeep_item
    ldr     r3, [r2, #0x20]
    cmp     r3, #0
    beq     .Lkeep_item
    ldrb    r3, [r3, #0xa6]
    tst     r3, #0x19
    movne   r0, #1
    moveq   r0, #0
    mov     pc, lr
.Lkeep_item:
    mov     r0, #0
    mov     pc, lr
.size media_item_is_excluded, . - media_item_is_excluded

/* 1.4.1 songs_index_builder @ 0x04A7BC (displaced: cmp r0, #0). */
.global songs_media_filter_hook
.type songs_media_filter_hook, %function
songs_media_filter_hook:
    cmp     r0, #0
    ldreq   pc, =FW_A_0004A7CC
    mov     r0, r4
    mov     r1, r7
    mov     r2, r6
    bl      media_item_is_excluded
    cmp     r0, #0
    ldrne   pc, =FW_A_0004A7CC
    mov     r0, #1
    cmp     r0, #0
    ldr     pc, =FW_A_0004A7C0
.ltorg
.size songs_media_filter_hook, . - songs_media_filter_hook

/* 1.4.1 playlist_copy_matching @ 0x047A54 (displaced: cmp r0, #0). */
.global queue_media_filter_hook
.type queue_media_filter_hook, %function
queue_media_filter_hook:
    cmp     r0, #0
    ldreq   pc, =FW_A_00047A70
    mov     r0, r6
    mov     r1, r9
    mov     r2, r4
    bl      media_item_is_excluded
    cmp     r0, #0
    ldrne   pc, =FW_A_00047A70
    mov     r0, #1
    cmp     r0, #0
    ldr     pc, =FW_A_00047A58
.ltorg
.size queue_media_filter_hook, . - queue_media_filter_hook

/* 1.4.1 playlist_copy_nth_matching @ 0x046454 (displaced: cmp r0, #0). */
.global otg_single_media_filter_hook
.type otg_single_media_filter_hook, %function
otg_single_media_filter_hook:
    cmp     r0, #0
    ldreq   pc, =FW_A_00046480
    mov     r0, r7
    mov     r1, r8
    mov     r2, r5
    bl      media_item_is_excluded
    cmp     r0, #0
    ldrne   pc, =FW_A_00046480
    mov     r0, #1
    cmp     r0, #0
    ldr     pc, =FW_A_00046458
.ltorg
.size otg_single_media_filter_hook, . - otg_single_media_filter_hook

/* 1.4.1 playlist_count_matching @ 0x04C4B4 (displaced: cmp r0, #0). */
.global count_media_filter_hook
.type count_media_filter_hook, %function
count_media_filter_hook:
    cmp     r0, #0
    ldreq   pc, =FW_A_0004C4E0
    mov     r0, r10
    mov     r1, r11
    mov     r2, r5
    bl      media_item_is_excluded
    cmp     r0, #0
    ldrne   pc, =FW_A_0004C4E0
    mov     r0, #1
    cmp     r0, #0
    ldr     pc, =FW_A_0004C4B8
.ltorg
.size count_media_filter_hook, . - count_media_filter_hook
