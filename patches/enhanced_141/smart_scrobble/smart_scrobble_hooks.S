#include "../common/fw_addrs.h"
.syntax unified
.arch armv4t
.arm
.text
.balign 4

/* Hook 1: AudioPlayer::service (0x085154, orig: bleq 0x000DAAE8).
 * Live in: r0=audio, r1=0, r4..r11, sp, lr (0x085158).
 * 0x000DAAE8(r0, r1) updates audio[0x2778] and clobbers r0..r3, r12, lr.
 * Save audio in r4; r0..r3, r12, CPSR are dead at 0x085158.
 */
.global smart_scrobble_tick_hook
.type smart_scrobble_tick_hook, %function
smart_scrobble_tick_hook:
    push {r4, lr}
    mov r4, r0
    ldr r12, =FW_A_000DAAE8
    mov lr, pc
    bx r12
    mov r0, r4
    bl smart_scrobble_on_tick
    pop {r4, pc}
.size smart_scrobble_tick_hook, .-smart_scrobble_tick_hook

/* Hook 2a: AudioPlayer::on_eof entry (0x0A2220, orig: push {r3, r4, r5, r6, r7, lr}).
 * Preserves r0..r3, r12, lr and restores exact sp BEFORE displaced push so
 * gapless_stage_successor FW_STAGE_RET_1/2/3 stack offsets retain a 0-byte frame delta.
 */
.global smart_scrobble_eof_entry_hook
.type smart_scrobble_eof_entry_hook, %function
smart_scrobble_eof_entry_hook:
    push {r0, r1, r2, r3, r12, lr}
    bl smart_scrobble_on_eof_pre
    pop {r0, r1, r2, r3, r12, lr}
    push {r3, r4, r5, r6, r7, lr}
    ldr pc, =FW_A_000A2224
.size smart_scrobble_eof_entry_hook, .-smart_scrobble_eof_entry_hook

/* Hook 2b: AudioPlayer::on_eof tail (0x0A22EC, orig: cmp r0, #0).
 * Live in: r0=is_live_stream(r6), r6=Track*, sp (0x0A2220 frame).
 * Dead: r1, r2, r3, r12, CPSR.
 * Reads and clears g_smart_scrobble.eof_suppress (+0x15):
 *   - non-zero -> mov r0, #0 and jump to 0x000A2300 (pop & return; skip 0x047F0C)
 *   - zero     -> preserve r0, run displaced cmp r0, #0, jump to 0x000A22F0.
 */
.global smart_scrobble_eof_tail_hook
.type smart_scrobble_eof_tail_hook, %function
smart_scrobble_eof_tail_hook:
    ldr r12, =g_smart_scrobble
    ldrb r1, [r12, #0x15]
    mov r2, #0
    strb r2, [r12, #0x15]
    cmp r1, #0
    movne r0, #0
    ldrne pc, =FW_A_000A2300
    cmp r0, #0
    ldr pc, =FW_A_000A22F0
.size smart_scrobble_eof_tail_hook, .-smart_scrobble_eof_tail_hook

/* Hook 3: AudioPlayer::seek_ms epilogue (0x0A3FC8, orig: mov r0, r5).
 * Live in: r4=audio, r5=seek_status (0=ok), sp (+16B + {r4-r8, lr}).
 * Dead: r0..r3, r12, lr, CPSR.
 */
.global smart_scrobble_seek_hook
.type smart_scrobble_seek_hook, %function
smart_scrobble_seek_hook:
    mov r0, r4
    mov r1, r5
    bl smart_scrobble_on_seek
    mov r0, r5
    ldr pc, =FW_A_000A3FCC
.size smart_scrobble_seek_hook, .-smart_scrobble_seek_hook

/* Hook 4: AudioPlayer::play_item (0x0A2FF0, orig: ldr r1, [r0, #0x26c]).
 * Live in: r0=req (MUST preserve), r4=audio, r5=audio+0x2000, r6=item, r7..r11, sp.
 * Dead: r1, r2, r3, r12, lr, CPSR.
 */
.global smart_scrobble_play_hook
.type smart_scrobble_play_hook, %function
smart_scrobble_play_hook:
    push {r0, lr}
    mov r0, r4
    mov r1, r6
    bl smart_scrobble_on_play_start
    pop {r0, lr}
    ldr r1, [r0, #0x26c]
    ldr pc, =FW_A_000A2FF4
.size smart_scrobble_play_hook, .-smart_scrobble_play_hook
.ltorg
