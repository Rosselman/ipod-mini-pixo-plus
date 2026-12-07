/* Shared linker script for iPod Mini 2G/1G (Pixo OS 1.4.1) modular enhancements.
 * Preprocessed via arm-none-eabi-gcc -E -P -x c with TARGET_MINI2G or TARGET_MINI1G.
 * The original 4-byte OSOS end marker at FW_TEXT_BASE moves after .text + .rodata.
 */
#include "common/fw_addrs.h"

SECTIONS
{
    .text FW_TEXT_BASE : {
        *(.text .text.*)
        . = ALIGN(4);
        __enhanced_text_end = .;
        *(.rodata .rodata.*)
        . = ALIGN(4);
    }
    /* Same uncached SDRAM alias used by the stock PCM engine and I2S globals.
     * The builder extends the stock startup zero-fill (0x04B0) and its scatter BSS entry.
     */
    .bss FW_BSS_BASE (NOLOAD) : {
        *(.bss .bss.* COMMON)
        . = ALIGN(4);
    }
    .data : { *(.data .data.*) }
    /DISCARD/ : { *(.ARM.exidx* .ARM.extab* .comment .note* .eh_frame* .ARM.attributes) }
}
gapless_fw_base = 0;
ASSERT(SIZEOF(.data) == 0, "initialized RAM requires a startup copy")
ASSERT(ADDR(.text) + SIZEOF(.text) + 4 <= FW_TEXT_LIMIT, "OSOS collides with initialized RAM")
