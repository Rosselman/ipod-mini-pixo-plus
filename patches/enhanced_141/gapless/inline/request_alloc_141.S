/* Inline replacement block at 1.4.1 OSOS 0x0A2074..0x0A20D0 (23 words = 92 bytes).
 * Expands music request allocation from 700 to 720 bytes and copies 4 imported
 * track timing words into request+700, calling gapless_store_request_timing at 0x0A209C.
 * Assembled at VMA 0x0A2074 with --defsym for FW_MALLOC, FW_REQUEST_ALLOC_ERR,
 * and gapless_store_request_timing.
 */
.syntax unified
.arch armv4t
.arm
.text
.balign 4

    cmp     r8, r6
    movhi   r8, r6
    mov     r0, #720                /* 700 legacy request + 16B timing + 4B cookie */
    bl      FW_MALLOC
    movs    r4, r0
    mvneq   r6, #107
    beq     FW_REQUEST_ALLOC_ERR    /* retain allocation error path @ 0x0A21C4 */
    add     r0, r5, #0xec           /* four imported track words */
    ldm     r0, {r0-r3}
    add     r12, r4, #700
    bl      gapless_store_request_timing
    ldr     r3, [sp, #0x30]
    tst     r3, #4
    moveq   r3, #1
    movne   r3, #0
    ldr     r0, [sp, #0x244]
    str     r0, [r4, #0x29c]
    add     r2, r4, #620
    ldrb    r0, [r5, #0x11]
    tst     r0, #4
    ldrne   r1, [pc, #0x108]        /* PC=0x0A20CC + 0x108 = 0x0A21D4 (literal 30000) */
    add     r0, sp, #20
    moveq   r1, #0
