#include "fw_141.h"

.syntax unified
.arch armv4t
.arm
.text
.balign 4

.global gapless_mp3_probe_hook
.type gapless_mp3_probe_hook,%function
gapless_mp3_probe_hook:
    /* At 0xD3E10 in 1.4.1, r8 is the first 2048-byte read buffer at the
       selected audio offset. r0 is the count actually copied by FSbuf +8. */
    push {r0-r3, r12, lr}
    mov r1, r0
    mov r0, r8
    bl gapless_mp3_probe
    pop {r0-r3, r12, lr}
    mov r1, r8
    mov r0, r7
    ldr lr, =FW_MP3_PROBE_RET
    ldr pc, =FW_MP3_XING_PROBE      @ original Xing probe and return value
.size gapless_mp3_probe_hook, . - gapless_mp3_probe_hook
