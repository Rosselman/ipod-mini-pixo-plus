.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 0x048F38: fast path for Albums (r11 == 6) with host Sort Album or immediate ASCII initial.
 * Uses symbolic branches to letters_index_accept / letters_index_accept_store. */
.global album_index_accept
.type album_index_accept, %function
album_index_accept:
    cmp r11, #6
    bne letters_index_accept
    push {r0-r3, r12, lr}
    ldr r0, [r6, #0x20]
    ldrb r0, [r0, #0xfd]
    cmp r0, #0
    bne letters_index_accept_store
    ldr r1, [sp, #32]       /* original sp+8: name length */
    cmp r1, #0
    beq 3f
    ldr r0, [sp, #0x22c]    /* original sp+0x214: UTF-16 name ptr */
    ldrh r0, [r0]
    orr r1, r0, #32
    sub r1, r1, #97
    cmp r1, #25
    bhi 3f
    bic r0, r0, #32
    b letters_index_accept_store
3:
    pop {r0-r3, r12, lr}
    b letters_index_accept
.size album_index_accept, . - album_index_accept
