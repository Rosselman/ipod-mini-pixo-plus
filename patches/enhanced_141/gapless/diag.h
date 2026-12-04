/* Hardware diagnostics definitions for Mini 2G 1.4.1 gapless patch.
 * Active only with -DGAPLESS_DIAG; otherwise macros expand to no-ops.
 */
#ifndef IPOD_141_GAPLESS_DIAG_H
#define IPOD_141_GAPLESS_DIAG_H

#include "fw_141.h"

#define DG_START      0
#define DG_READY      1
#define DG_READY_OK   2
#define DG_READY_BAIL 3
#define DG_GEOM       4
#define DG_GEOM_HIT   5
#define DG_SUBMIT     6
#define DG_SUB_NATIVE 7
#define DG_SUB_DROP   8
#define DG_SUB_SPAN   9
#define DG_DRV_FAIL  10
#define DG_DRV_LAST  11
#define DG_RELEASE   12
#define DG_REL11     13
#define DG_RESET     14
#define DG_RESET_NO  15
#define DG_RETRY     16
#define DG_FLUSH     17
#define DG_CANCEL    18
#define DG_BIND      19
#define DG_AAC_OPEN  20
#define DG_MP3_PROBE 21
#define DG_CONFIG    22
#define DG_SLOTS     23
#define DG_LOCK_MAX  24
#define DG_MATCH     25
#define DG_EOF       26
#define DG_OUTPTR    27
#define DG_CORES     28
#define DG_POLL_SLOW 29
#define DG_MONITOR   30
#define DG_STAGE     31
#define DG_COLD      32
#define DG_CONT      33
#define DG_BYPASS    34
#define DG_FILL      35
#define DG_OUT_LAST  36
#define DG_FIFO      37
#define DG_T_DELAY   38
#define DG_T_SAMPLES 39
#define DG_HELD      40
#define DG_REUSE     41
#define DG_DRAINED   42
#define DG_DRAIN_PH  43
#define DG_UNDERRUN  44
#define DG_TRAIL     45
#define DG_SITE      46
#define DG_D_TRAIL   47
#define DG_D_SITE    48
#define DG_D_GEN     49
#define DG_D_PUB     50
#define DG_D_EXP     51
#define DG_D_SEL     52
#define DG_STAGE_CK  53
#define DG_T_EOF     54
#define DG_EOF_WAKE  55
#define DG_EOF_QUEUED 56
#define DG_T_STAGE   57
#define DG_T_NOTE    58
#define DG_T_BIND    59
#define DG_T_MATCH   60
#define DG_T_DRAIN   61
#define DG_NOTE_CK   62
#define DG_WAITS     63
#define DG_FRESH     64
#define DG_EV_COUNT  65
#define DG_EV        66
#define DG_PEAK      74
#define DG_PEAK_POS  78
#define DG_PEAK_LO   82
#define DG_SEEKS     86
#define DG_SEEK_T    87
#define DG_SEEK_POS  88
#define DG_SEEK_SRC  89
#define DG_RESYNC_D  90
#define DG_DERIVED   91
#define DG_RESYNC    92
#define DG_SCANS     93
#define DG_WHY       94
#define DG_SKIPPED   95
#define DG_TAIL      96
#define DG_DROPPED   97
#define DG_LOGS      98
#define DG_LOG_ERR   99
#define DG_UNSILENCED 100
#define DG_QUIET_DISPOSE 101
#define DG_PAGE      102
#define DG_LAST_SHOW 103
#define DG_WORDS     104

#define DGC_START   0
#define DGC_READY   1
#define DGC_GEOM    2
#define DGC_SUBMIT  3
#define DGC_RELEASE 4
#define DGC_RESET   5
#define DGC_CONFIG  6
#define DGC_BIND    7

#ifdef __ASSEMBLER__

.macro DIAG_INC index
#ifdef GAPLESS_DIAG
    push {r0, r1}
    mrs r0, cpsr
    push {r0}
    ldr r0, =gapless_diag + 4 * (\index)
    ldr r1, [r0]
    add r1, r1, #1
    str r1, [r0]
    pop {r0}
    msr cpsr_f, r0
    pop {r0, r1}
#endif
.endm

.macro DIAG_STORE index, value
#ifdef GAPLESS_DIAG
    push {r0, r1}
    mrs r0, cpsr
    push {r0}
    ldr r0, =gapless_diag + 4 * (\index)
    mov r1, #(\value)
    str r1, [r0]
    pop {r0}
    msr cpsr_f, r0
    pop {r0, r1}
#endif
.endm

.macro DIAG_TIME index
#ifdef GAPLESS_DIAG
    push {r0, r1}
    ldr r0, =FW_USEC_TIMER
    ldr r1, [r0]
    ldr r0, =gapless_diag + 4 * (\index)
    str r1, [r0]
    pop {r0, r1}
#endif
.endm

.macro DIAG_EV code
#ifdef GAPLESS_DIAG
    push {r0-r3, r12, lr}
    mrs r0, cpsr
    push {r0}
    mov r0, #(\code)
    bl gapless_ev
    pop {r0}
    msr cpsr_f, r0
    pop {r0-r3, r12, lr}
#endif
.endm
.macro TRAIL value
    DIAG_STORE DG_TRAIL, \value
.endm
.macro SITE value
    DIAG_STORE DG_SITE, \value
.endm

#else

#include <stdint.h>

#ifdef GAPLESS_DIAG
extern volatile uint32_t gapless_diag[DG_WORDS];
#define DIAG_INC(i) ((void)(gapless_diag[(i)]++))
#define DIAG_SET(i, v) ((void)(gapless_diag[(i)] = (uint32_t)(v)))
#define DIAG_MAX(i, v) do { uint32_t v_ = (uint32_t)(v); \
    if (v_ > gapless_diag[(i)]) gapless_diag[(i)] = v_; } while (0)
#define DIAG_CORE(e) ((void)(gapless_diag[DG_CORES] |= \
    1u << ((e) * 2 + (*(volatile const uint8_t *)FW_PROC_ID >> 7))))
void gapless_ev(uint32_t code);
#define DIAG_EV(c) gapless_ev(c)
void gapless_trace(uint32_t code, uint32_t a, uint32_t b, uint32_t c);
#define TRACE(code, a, b, c) gapless_trace((code), (uint32_t)(a), (uint32_t)(b), (uint32_t)(c))
#else
#define TRACE(code, a, b, c) ((void)0)
#define DIAG_EV(c) ((void)0)
#define DIAG_INC(i) ((void)0)
#define DIAG_SET(i, v) ((void)0)
#define DIAG_MAX(i, v) ((void)0)
#define DIAG_CORE(e) ((void)0)
#endif

#endif
#endif
