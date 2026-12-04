/* Shared linker script for iPod Mini 2G (Pixo OS 1.4.1) modular enhancements.
 * The original 4-byte OSOS end marker at 0x0033EC3C moves after .text + .rodata.
 */
SECTIONS
{
    .text 0x0033EC3C : {
        *(.text .text.*)
        . = ALIGN(4);
        __enhanced_text_end = .;
        *(.rodata .rodata.*)
        . = ALIGN(4);
    }
    /* Same uncached SDRAM alias used by the stock PCM engine and I2S globals.
     * The builder extends the stock startup zero-fill (0x04B0) and scatter entry [5] (0x207A8).
     */
    .bss 0x1452E670 (NOLOAD) : {
        *(.bss .bss.* COMMON)
        . = ALIGN(4);
    }
    .data : { *(.data .data.*) }
    /DISCARD/ : { *(.ARM.exidx* .ARM.extab* .comment .note* .eh_frame* .ARM.attributes) }
}
gapless_fw_base = 0;
ASSERT(SIZEOF(.data) == 0, "initialized RAM requires a startup copy")
ASSERT(ADDR(.text) + SIZEOF(.text) + 4 <= 0x00390000, "OSOS collides with initialized RAM")
