.syntax unified
.arch armv4t
.arm
.text
.balign 4

.macro trampoline name, instruction, resume
.global \name
.type \name, %function
\name:
    \instruction
    ldr pc, 1f
1:  .word \resume
.size \name, . - \name
.endm

/* Keep 0x0BD464/0x0BD468's two-instruction batched/no-I/O return entirely native. */
trampoline lcd_redraw_native, "push {r4, r5, r6, r7, r8, r9, r10, lr}", 0x0BD470
trampoline lcd_init_native, "push {r3, r4, r5, r6, r7, lr}", 0x14B47C
trampoline lcd_contrast_native, "push {r4, r5, r6, lr}", 0x14B8E8

/* Relocate PC-relative first instructions, retaining the native destination. */
.macro relocated name, reg, resume
.global \name
.type \name, %function
\name:
    ldr \reg, 1f
    ldr pc, 2f
1:  .word 0x104194A8
2:  .word \resume
.size \name, . - \name
.endm
relocated lcd_display_mode_native, r0, 0x14B69C
relocated lcd_suspend_native, r0, 0x14B75C
relocated lcd_power_native, r1, 0x14B78C
