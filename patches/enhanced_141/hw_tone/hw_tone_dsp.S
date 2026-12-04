.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* void hw_tone_biquad_ch(s16 *pcm, u32 frames, const s32 *b, s32 *st)
 * 2x unrolled Q2.30 Direct Form I biquad + 30-bit 1st-order error feedback
 * + branchless signed [-32768, +32767] saturation on one channel (stride +4B).
 * All SMLAL instructions place 16-bit samples in Rs (bits [11:8]) for m=2
 * ARM7TDMI Booth early termination and preserve Rd != Rm.
 */
.global hw_tone_biquad_ch
.type hw_tone_biquad_ch, %function
hw_tone_biquad_ch:
    cmp     r1, #0
    moveq   pc, lr
    push    {r4-r11, lr}
    add     r12, r0, r1, lsl #2     @ pcm_end
    bic     lr, r1, #1
    add     r1, r0, lr, lsl #2      @ pcm_end2
    push    {r1, r3, r12}           @ [sp]=pcm_end2, [sp,#4]=st, [sp,#8]=pcm_end

    ldmia   r2, {r4-r8}             @ r4=b0, r5=b1, r6=b2, r7=na1, r8=na2
    ldmia   r3, {r9-r12, lr}        @ r9=x1, r10=x2, r11=y1, r12=y2, lr=err
    ldr     r3, [sp]
    cmp     r0, r3
    beq     .Lbq_tail

.Lbq_loop2:
    ldrsh   r1, [r0]                @ sample 1: x0
    mov     r2, lr
    mov     r3, #0
    smlal   r2, r3, r4, r1          @ b0 * x0
    smlal   r2, r3, r5, r9          @ b1 * x1
    smlal   r2, r3, r6, r10         @ b2 * x2
    smlal   r2, r3, r7, r11         @ na1 * y1
    smlal   r2, r3, r8, r12         @ na2 * y2
    bic     lr, r2, #0xC0000000     @ new err = acc_lo & 0x3FFFFFFF
    mov     r2, r2, lsr #30
    orr     r10, r2, r3, lsl #2     @ y1_next = acc64 >> 30 (clobbers old x2)
    mov     r2, r10, asr #15
    cmp     r2, r10, asr #31
    movne   r10, #0x8000
    subgt   r10, r10, #1
    rsblt   r10, r10, #0
    strh    r10, [r0], #4

    ldrsh   r12, [r0]               @ sample 2: x0_2 (clobbers old y2)
    mov     r2, lr
    mov     r3, #0
    smlal   r2, r3, r4, r12         @ b0 * x0_2
    smlal   r2, r3, r5, r1          @ b1 * x0_1
    smlal   r2, r3, r6, r9          @ b2 * x1_1
    smlal   r2, r3, r7, r10         @ na1 * y_1
    smlal   r2, r3, r8, r11         @ na2 * y1_1
    bic     lr, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r11, r2, r3, lsl #2     @ y_2 (clobbers old y1_1)
    mov     r2, r11, asr #15
    cmp     r2, r11, asr #31
    movne   r11, #0x8000
    subgt   r11, r11, #1
    rsblt   r11, r11, #0
    strh    r11, [r0], #4

    mov     r9, r12                 @ x1 = x0_2
    mov     r12, r10                @ y2 = y_1
    mov     r10, r1                 @ x2 = x0_1
    ldr     r3, [sp]
    cmp     r0, r3
    bne     .Lbq_loop2

.Lbq_tail:
    ldr     r3, [sp, #8]
    cmp     r0, r3
    beq     .Lbq_done
    ldrsh   r1, [r0]
    mov     r2, lr
    mov     r3, #0
    smlal   r2, r3, r4, r1
    smlal   r2, r3, r5, r9
    smlal   r2, r3, r6, r10
    smlal   r2, r3, r7, r11
    smlal   r2, r3, r8, r12
    bic     lr, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r3, r2, r3, lsl #2
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0]
    mov     r10, r9
    mov     r9, r1
    mov     r12, r11
    mov     r11, r3

.Lbq_done:
    ldr     r3, [sp, #4]
    stmia   r3, {r9-r12, lr}
    add     sp, sp, #12
    pop     {r4-r11, pc}
.size hw_tone_biquad_ch, .-hw_tone_biquad_ch

/* void hw_tone_biquad_mono(s16 *pcm, u32 frames, const s32 *b, s32 *st)
 * Mono-before-biquad: mixes (L + R) >> 1 into single Q2.30 DFI biquad and
 * writes saturated output to both L and R.
 */
.global hw_tone_biquad_mono
.type hw_tone_biquad_mono, %function
hw_tone_biquad_mono:
    cmp     r1, #0
    moveq   pc, lr
    push    {r4-r11, lr}
    add     r12, r0, r1, lsl #2     @ pcm_end
    bic     lr, r1, #1
    add     r1, r0, lr, lsl #2      @ pcm_end2
    push    {r1, r3, r12}

    ldmia   r2, {r4-r8}
    ldmia   r3, {r9-r12, lr}
    ldr     r3, [sp]
    cmp     r0, r3
    beq     .Lbm_tail

.Lbm_loop2:
    ldrsh   r1, [r0]
    ldrsh   r2, [r0, #2]
    add     r1, r1, r2
    mov     r1, r1, asr #1
    mov     r2, lr
    mov     r3, #0
    smlal   r2, r3, r4, r1
    smlal   r2, r3, r5, r9
    smlal   r2, r3, r6, r10
    smlal   r2, r3, r7, r11
    smlal   r2, r3, r8, r12
    bic     lr, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r10, r2, r3, lsl #2
    mov     r2, r10, asr #15
    cmp     r2, r10, asr #31
    movne   r10, #0x8000
    subgt   r10, r10, #1
    rsblt   r10, r10, #0
    strh    r10, [r0], #2
    strh    r10, [r0], #2

    ldrsh   r12, [r0]
    ldrsh   r2, [r0, #2]
    add     r12, r12, r2
    mov     r12, r12, asr #1
    mov     r2, lr
    mov     r3, #0
    smlal   r2, r3, r4, r12
    smlal   r2, r3, r5, r1
    smlal   r2, r3, r6, r9
    smlal   r2, r3, r7, r10
    smlal   r2, r3, r8, r11
    bic     lr, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r11, r2, r3, lsl #2
    mov     r2, r11, asr #15
    cmp     r2, r11, asr #31
    movne   r11, #0x8000
    subgt   r11, r11, #1
    rsblt   r11, r11, #0
    strh    r11, [r0], #2
    strh    r11, [r0], #2

    mov     r9, r12
    mov     r12, r10
    mov     r10, r1
    ldr     r3, [sp]
    cmp     r0, r3
    bne     .Lbm_loop2

.Lbm_tail:
    ldr     r3, [sp, #8]
    cmp     r0, r3
    beq     .Lbm_done
    ldrsh   r1, [r0]
    ldrsh   r2, [r0, #2]
    add     r1, r1, r2
    mov     r1, r1, asr #1
    mov     r2, lr
    mov     r3, #0
    smlal   r2, r3, r4, r1
    smlal   r2, r3, r5, r9
    smlal   r2, r3, r6, r10
    smlal   r2, r3, r7, r11
    smlal   r2, r3, r8, r12
    bic     lr, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r3, r2, r3, lsl #2
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0]
    strh    r3, [r0, #2]
    mov     r10, r9
    mov     r9, r1
    mov     r12, r11
    mov     r11, r3

.Lbm_done:
    ldr     r3, [sp, #4]
    stmia   r3, {r9-r12, lr}
    add     sp, sp, #12
    pop     {r4-r11, pc}
.size hw_tone_biquad_mono, .-hw_tone_biquad_mono

/* void hw_tone_shelf1_ch(s16 *pcm, u32 frames, const s32 *b, s32 *st)
 * 2x unrolled 1st-order Q2.30 shelf (b0, b1, na1) + 30-bit error feedback
 * for Stereo Adaptive Treble Stage 1 (reads b[0,1,3], updates st[0,2,4]).
 */
.global hw_tone_shelf1_ch
.type hw_tone_shelf1_ch, %function
hw_tone_shelf1_ch:
    cmp     r1, #0
    moveq   pc, lr
    push    {r4-r11, lr}
    add     r11, r0, r1, lsl #2     @ pcm_end
    bic     r12, r1, #1
    add     r10, r0, r12, lsl #2    @ pcm_end2
    ldr     r4, [r2, #0]            @ b0
    ldr     r5, [r2, #4]            @ b1
    ldr     r6, [r2, #12]           @ na1
    ldr     r7, [r3, #0]            @ x1
    ldr     r8, [r3, #8]            @ y1
    ldr     r9, [r3, #16]           @ err
    mov     r12, r3                 @ st
    cmp     r0, r10
    beq     .Ls1_tail

.Ls1_loop2:
    ldrsh   r1, [r0]
    mov     r2, r9
    mov     r3, #0
    smlal   r2, r3, r4, r1
    smlal   r2, r3, r5, r7
    smlal   r2, r3, r6, r8
    bic     r9, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r8, r2, r3, lsl #2
    mov     r2, r8, asr #15
    cmp     r2, r8, asr #31
    movne   r8, #0x8000
    subgt   r8, r8, #1
    rsblt   r8, r8, #0
    strh    r8, [r0], #4

    ldrsh   r7, [r0]
    mov     r2, r9
    mov     r3, #0
    smlal   r2, r3, r4, r7
    smlal   r2, r3, r5, r1
    smlal   r2, r3, r6, r8
    bic     r9, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r8, r2, r3, lsl #2
    mov     r2, r8, asr #15
    cmp     r2, r8, asr #31
    movne   r8, #0x8000
    subgt   r8, r8, #1
    rsblt   r8, r8, #0
    strh    r8, [r0], #4

    cmp     r0, r10
    bne     .Ls1_loop2

.Ls1_tail:
    cmp     r0, r11
    beq     .Ls1_done
    ldrsh   r1, [r0]
    mov     r2, r9
    mov     r3, #0
    smlal   r2, r3, r4, r1
    smlal   r2, r3, r5, r7
    smlal   r2, r3, r6, r8
    bic     r9, r2, #0xC0000000
    mov     r2, r2, lsr #30
    orr     r8, r2, r3, lsl #2
    mov     r2, r8, asr #15
    cmp     r2, r8, asr #31
    movne   r8, #0x8000
    subgt   r8, r8, #1
    rsblt   r8, r8, #0
    strh    r8, [r0]
    mov     r7, r1

.Ls1_done:
    str     r7, [r12, #0]
    str     r8, [r12, #8]
    str     r9, [r12, #16]
    pop     {r4-r11, pc}
.size hw_tone_shelf1_ch, .-hw_tone_shelf1_ch

/* void hw_tone_adaptive_ch(s16 *pcm, u32 frames, u32 k_lp1, u32 alpha_q14, s32 *lp_st)
 * 2x unrolled Q15.16 130 Hz passive LP1 + alpha_q14 boost + signed saturation.
 * Strictly obeys Rd != Rm on every MLA/MUL and places 12-bit/15-bit scalars in Rs.
 */
.global hw_tone_adaptive_ch
.type hw_tone_adaptive_ch, %function
hw_tone_adaptive_ch:
    cmp     r1, #0
    moveq   pc, lr
    ldr     r12, [sp]
    push    {r4-r11, lr}
    mov     r4, r12                 @ lp_st
    add     r5, r0, r1, lsl #2      @ pcm_end
    bic     r12, r1, #1
    add     r6, r0, r12, lsl #2     @ pcm_end2
    mov     r7, r2                  @ k_lp1 (<= 3186, 12-bit)
    mov     lr, r3                  @ alpha_q14 (<= 29792, 15-bit)
    ldr     r8, [r4, #0]            @ x1
    ldr     r9, [r4, #4]            @ w_q16
    cmp     r0, r6
    beq     .Lad_tail

.Lad_loop2:
    ldrsh   r1, [r0]
    add     r2, r1, r8
    sub     r2, r2, r9, asr #15
    mla     r9, r2, r7, r9          @ Rd=r9 != Rm=r2
    mov     r2, r9, asr #16
    mul     r3, r2, lr              @ Rd=r3 != Rm=r2
    add     r3, r3, #8192
    add     r3, r1, r3, asr #14
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0], #4

    ldrsh   r8, [r0]
    add     r2, r8, r1
    sub     r2, r2, r9, asr #15
    mla     r9, r2, r7, r9          @ Rd=r9 != Rm=r2
    mov     r2, r9, asr #16
    mul     r3, r2, lr              @ Rd=r3 != Rm=r2
    add     r3, r3, #8192
    add     r3, r8, r3, asr #14
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0], #4

    cmp     r0, r6
    bne     .Lad_loop2

.Lad_tail:
    cmp     r0, r5
    beq     .Lad_done
    ldrsh   r1, [r0]
    add     r2, r1, r8
    sub     r2, r2, r9, asr #15
    mla     r9, r2, r7, r9
    mov     r2, r9, asr #16
    mul     r3, r2, lr
    add     r3, r3, #8192
    add     r3, r1, r3, asr #14
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0]
    mov     r8, r1

.Lad_done:
    str     r8, [r4, #0]
    str     r9, [r4, #4]
    pop     {r4-r11, pc}
.size hw_tone_adaptive_ch, .-hw_tone_adaptive_ch

/* void hw_tone_adaptive_mono(s16 *pcm, u32 frames, u32 k_lp1, u32 alpha_q14, s32 *lp_st)
 * Reads pre-mixed mono sample from pcm[0], applies LP1 + alpha_q14 boost + saturation,
 * and writes identical s16 output to both L and R. Strictly obeys Rd != Rm.
 */
.global hw_tone_adaptive_mono
.type hw_tone_adaptive_mono, %function
hw_tone_adaptive_mono:
    cmp     r1, #0
    moveq   pc, lr
    ldr     r12, [sp]
    push    {r4-r11, lr}
    mov     r4, r12
    add     r5, r0, r1, lsl #2
    bic     r12, r1, #1
    add     r6, r0, r12, lsl #2
    mov     r7, r2
    mov     lr, r3
    ldr     r8, [r4, #0]
    ldr     r9, [r4, #4]
    cmp     r0, r6
    beq     .Lam_tail

.Lam_loop2:
    ldrsh   r1, [r0]
    add     r2, r1, r8
    sub     r2, r2, r9, asr #15
    mla     r9, r2, r7, r9
    mov     r2, r9, asr #16
    mul     r3, r2, lr
    add     r3, r3, #8192
    add     r3, r1, r3, asr #14
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0], #2
    strh    r3, [r0], #2

    ldrsh   r8, [r0]
    add     r2, r8, r1
    sub     r2, r2, r9, asr #15
    mla     r9, r2, r7, r9
    mov     r2, r9, asr #16
    mul     r3, r2, lr
    add     r3, r3, #8192
    add     r3, r8, r3, asr #14
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0], #2
    strh    r3, [r0], #2

    cmp     r0, r6
    bne     .Lam_loop2

.Lam_tail:
    cmp     r0, r5
    beq     .Lam_done
    ldrsh   r1, [r0]
    add     r2, r1, r8
    sub     r2, r2, r9, asr #15
    mla     r9, r2, r7, r9
    mov     r2, r9, asr #16
    mul     r3, r2, lr
    add     r3, r3, #8192
    add     r3, r1, r3, asr #14
    mov     r2, r3, asr #15
    cmp     r2, r3, asr #31
    movne   r3, #0x8000
    subgt   r3, r3, #1
    rsblt   r3, r3, #0
    strh    r3, [r0]
    strh    r3, [r0, #2]
    mov     r8, r1

.Lam_done:
    str     r8, [r4, #0]
    str     r9, [r4, #4]
    pop     {r4-r11, pc}
.size hw_tone_adaptive_mono, .-hw_tone_adaptive_mono
