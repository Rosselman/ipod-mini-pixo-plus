#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 0x048F38: cache the accepted item's host sort initial or display-name group. */
.global letters_index_accept
.type letters_index_accept, %function
.global letters_index_accept_store
.type letters_index_accept_store, %function
letters_index_accept:
    push {r0-r3, r12, lr}
    add r0, sp, #24
    ldr r1, [r0, #8]
    ldr r0, [r0, #0x214]
    ldr r2, [r6, #0x20]
    mov r3, r11
    bl letters_track_group
letters_index_accept_store:
    ldr r1, [r8, #0x24]
    ldrh r1, [r1, #0x2e]
    add r1, r7, r1, lsl #2
    strb r0, [r1, r4]
    pop {r0-r3, r12, lr}
    mov r0, r4
    ldr pc, =FW_A_00048F3C
.size letters_index_accept, . - letters_index_accept

/* 0x0B0A20: unified mhod 23/27/28/30 sort-initial importer + default skip. */
.global letters_import_sort_hook
.type letters_import_sort_hook, %function
letters_import_sort_hook:
    push {r0-r3, r12, lr}
    add r12, sp, #24
    ldr r2, [r12, #0x418]
    ldr r3, [r12, #0x414]
    ldr r0, [r12, #0x410]
    sub r3, r3, r0
    mov r0, r6
    mov r1, r4
    bl letters_import_sort
    str r0, [sp]
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_000B0A34
.size letters_import_sort_hook, . - letters_import_sort_hook

/* 0x03CA9C: cache display title initial if host mhod 27 absent, then tail-call 0x08DF4C.
 * title_classifier @ 0x08DF4C returns via LDM pc (non-interworking ARMv4T), so keep ARM. */
.global songs_title_hook
.type songs_title_hook, %function
songs_title_hook:
    push {r0-r3, r12, lr}
    mov r2, r4
    bl songs_cache_title
    pop {r0-r3, r12, lr}
    ldr pc, =FW_A_0008DF4C
.size songs_title_hook, . - songs_title_hook

/* 0x048F54: compact group-letter tail from r7+4*cap to r7+4*r4 after index loop. */
.global letters_index_finish
.type letters_index_finish, %function
letters_index_finish:
    push {r0-r3, r12, lr}
    mov r0, r7
    ldr r1, [r8, #0x24]
    ldrh r1, [r1, #0x2e]
    mov r2, r4
    bl letters_index_compact
    pop {r0-r3, r12, lr}
    ldr r0, [r5, #0xa70]
    ldr pc, =FW_A_00048F58
.size letters_index_finish, . - letters_index_finish

/* 0x082494: allocate 128-byte LetterState accelerator with null guard. */
.global letters_alloc_hook
.type letters_alloc_hook, %function
letters_alloc_hook:
    bl letters_accel_create
    cmp r0, #0
    ldreq pc, =FW_A_0008255C
    ldr pc, =FW_A_00082498
.size letters_alloc_hook, . - letters_alloc_hook

/* 0x0824F0: quick-scroll wheel dispatcher (used directly when disc_headings is off). */
.global letters_wheel_hook
.type letters_wheel_hook, %function
letters_wheel_hook:
    mov r0, r4
    mov r1, r5
    bl letters_wheel
    cmp r0, #0
    ldrne pc, =FW_A_0008255C
    cmp r5, #0
    ldr pc, =FW_A_000824F4
.size letters_wheel_hook, . - letters_wheel_hook
.ltorg
