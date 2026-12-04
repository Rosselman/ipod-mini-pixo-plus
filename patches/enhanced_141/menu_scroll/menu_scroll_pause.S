.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* 1.4.1 marquee timer scheduler @ 0x0CB938 calls div10(3 * dwell) for
 * intermediate segment pauses only (initial/wrap pauses bypass it).
 * Override menu profile (3 * 1250 = 3750) to 840 ms (6 * 140 ms ticks),
 * keeping Now Playing (3 * 5000 = 15000 -> 1500 ms) stock.
 */
.global menu_scroll_pause
.type menu_scroll_pause, %function
menu_scroll_pause:
    ldr r1, =3750
    cmp r0, r1
    moveq r0, #840
    bxeq lr
    ldr pc, =0x00014e8c
.ltorg
.size menu_scroll_pause, .-menu_scroll_pause
