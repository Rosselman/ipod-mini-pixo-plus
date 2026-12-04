/* Verified Pixo OS 1.4.1 (iPod Mini 2G / PP5022) firmware addresses.
 * Compatible with both C and GNU ARM assembler (.S). Do not add 'u' suffixes.
 */
#ifndef ENHANCED_141_FW_141_H
#define ENHANCED_141_FW_141_H

/* Memory map & bounds */
#define FW_TEXT_BASE            0x0033EC3C
#define FW_TEXT_LIMIT           0x00390000
#define FW_BSS_BASE             0x1452E670
#define FW_IRAM_BASE            0x40000000
#define FW_IRAM_END             0x40020000  /* PP5022 has 128 KiB IRAM */

/* Hardware MMIO */
#define FW_PROC_ID              0x60000000
#define FW_USEC_TIMER           0x60005010

/* SDRAM globals */
#define FW_ENGINE_GLOBAL        0x144A8858
#define FW_ENGINE_FILE_INFO     0x144AB694  /* engine_global + 0x2E3C */
#define FW_WIRE_BYTES           0x144B1948
#define FW_TPLY_TIMER_BASE      0x103C9948
#define FW_TMR_WHEEL_MUTEX      0x103CEC30
#define FW_MEDIA_UI_PTR         0x1041E7B4

/* Vtables & static decoder objects */
#define FW_VTABLE_DRV_PRI       0x00022224
#define FW_VTABLE_DRV_SEC       0x000222AC
#define FW_VTABLE_I2S           0x00023A4C
#define FW_VTABLE_AAC           0x0002398C
#define FW_AAC_DECODER_OBJ      0x4000C68C
#define FW_VTABLE_ALAC          0x00024460
#define FW_VTABLE_MEDIA_UI      0x00026318
#define FW_VTABLE_CONVERTER     0x00028CAC

/* IRAM (SRAM) overlay targets & veneers */
#define FW_SRAM_PUMP_START      0x4001B914
#define FW_SRAM_PUBLISH         0x4001B4F0
#define FW_SRAM_PUBLISH_RESUME  0x4001BA80
#define FW_SRAM_MAILBOX         0x4001B4BC
#define FW_SRAM_RESERVE_SLOT    0x4001DA50  /* +0x20 internal shift inside overlay [1] */
#define FW_RING_RELEASE_FN      0x00020C58
#define FW_REGISTRY_LOOKUP      0x00020C20

/* Stock functions & return addresses */
#define FW_MEMCPY               0x000000EC
#define FW_PM_SET_TIMEOUT       0x0004BB8C
#define FW_PM_HOLD_AWAKE        0x0004BC5C
#define FW_HDD_IS_SPINNING      0x0006B470
#define FW_MALLOC               0x000966D4
#define FW_TMR_MUTEX_LOCK       0x0009A21C
#define FW_TMR_MUTEX_UNLOCK     0x0009A85C
#define FW_REQUEST_ALLOC_ERR    0x000A21C4
#define FW_STAGE_RET_1          0x000A2FD0
#define FW_STAGE_RET_2          0x000A2CC4
#define FW_STAGE_RET_3          0x000A22DC
#define FW_STAGE_AFTER_BL       0x000A20FC
#define FW_STAGE_TAIL           0x000D4CB8
#define FW_FILE_APPEND_CALLEE   0x000FDBAC
#define FW_NODE_ALLOC           0x000FB7B0
#define FW_NODE_INIT            0x000E9110
#define FW_TMR_SET_PERIOD       0x000C6DB4
#define FW_TMR_START            0x000CBA30
#define FW_TPLY_ELAPSED_MS      0x000D51C0
#define FW_TPLY_DISPOSE         0x000D5504
#define FW_TPLY_TIMER_FN        0x0011A278
#define FW_TPLY_RELEASE_FN      0x0009642C
#define FW_ITEM_RANK            0x0006EC8C
#define FW_ITEM_AT              0x0006B614
#define FW_ITEM_ELIG            0x000A4D28
#define FW_EARLY_WAKE           0x00085498
#define FW_DECODER_CMD          0x0010D654
#define FW_DECODER_CMD_READ_RET 0x0010D674
#define FW_MIXED_CLOSE          0x0010CE6C
#define FW_IDLE_CLEANUP         0x0010DCE0
#define FW_IDLE_CLEANUP_CONT    0x0010DCE4
#define FW_OUTPTR_CALLER        0x0010CF04
#define FW_OUTPTR_SKIP_RET      0x0010A05C
#define FW_RESET_OUTPTRS_CALLEE 0x0013B504
#define FW_OUTPUT_MODE_INIT     0x00109F8C
#define FW_RING_CALLER          0x0010D308
#define FW_RING_INNER           0x00144AEC
#define FW_RING_INNER_RET       0x00144B54
#define FW_RING_OUTER_AFTER_BL  0x00143D0C
#define FW_LIMIT_SLOTS_RESUME   0x00141744
#define FW_RESET_DEC_OUT        0x001207D4
#define FW_RESET_DEC_OUT_CONT   0x001207E0
#define FW_EOF_DRAIN            0x0010DD90
#define FW_EOF_DRAIN_CONT       0x0010DD94
#define FW_QUEUE_EMPTY_CHECK    0x001238D0
#define FW_SELECT_FILE_HOOK_CONT 0x0010DCA0
#define FW_SELECT_FILE_HELPER   0x00146048
#define FW_SET_ENGINE_STATE     0x0014575C
#define FW_ENGINE_WAKEUP        0x0013B5C4
#define FW_OUTPUT_STOP          0x0014E8B8
#define FW_OUTPUT_STOP_CONT     0x0014E8BC
#define FW_TXMODE_CONT          0x00129FEC
#define FW_STATECAST_CONT       0x0014DDC4
#define FW_SUBMIT_RESUME        0x0012A4C4
#define FW_ACCOUNT_CALLEE       0x001204F8
#define FW_MP3_PROBE_RET        0x000D3E1C
#define FW_MP3_XING_PROBE       0x00076278
#define FW_MHIT_LOOP_TEST       0x000B0A44

/* Phase 23.6B/23.9 gapless CF-to-SD pre-wake, Queue-5 tail poll & EOF handoff window */
#define GAPLESS_EOF_TIMEOUT_US      900000
#define GAPLESS_PREWAKE_MS          3500
#define GAPLESS_PREWAKE_REARM_MS    8000
#define GAPLESS_PREWAKE_HOLD_MS     6000
#define GAPLESS_FAST_POLL_WINDOW_MS 2200
#define GAPLESS_FAST_POLL_MS        40
#define GAPLESS_IDLE_POLL_MS        500

#endif
