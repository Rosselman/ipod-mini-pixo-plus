/* Inline replacement block at 1.4.1 OSOS 0x0B0690..0x0B06F4 (25 words = 100 bytes).
 * Replaces precomputation of 12 child field addresses (which are folded inline at
 * CHILD_FIELDS sites) to import mhit+0xB8/+0xBC/+0xC0/+0xC8 into track+0xEC..+0xFB.
 * Assembled at VMA 0x0B0690 with --defsym FW_MHIT_LOOP_TEST=0x000B0A44.
 */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

    mov     r9, #0                  /* child index for stock loop */
    ldr     r0, [sp, #0x428]        /* normalized header length */
    cmp     r0, #0xcc
    blo     .Ldone                  /* zero-initialized track */
    add     r12, sp, #0x400         /* table offsets index stack */
    add     r2, r4, #0xec           /* first new track field */
    adr     r3, .Lorder
    ldrb    lr, [r7, #0x83]         /* stock DB byte-order flag */
    cmp     lr, #0
    addne   r3, r3, #4              /* BE sample count high first */
.Lloop:
    ldrb    r0, [r3], #1
    ldr     r0, [r12, r0]
    cmp     lr, #0
    eorne   r1, r0, r0, ror #16     /* reverse BE word on ARMv4T */
    bicne   r1, r1, #0xff0000
    rorne   r0, r0, #8
    eorne   r0, r0, r1, lsr #8
    str     r0, [r2], #4
    add     r9, r9, #1
    cmp     r9, #4
    bne     .Lloop
    mov     r9, #0                  /* restore stock child index */
.Ldone:
    b       FW_MHIT_LOOP_TEST       /* stock child-loop test @ 0x0B0A44 */
.Lorder:
    .byte   0xdc, 0xe0, 0xe4, 0xec
    .byte   0xdc, 0xe4, 0xe0, 0xec
