#ifndef ENHANCED_141_SCREENSAVER_GLYPHS_H
#define ENHANCED_141_SCREENSAVER_GLYPHS_H

/* Proportionally scaled 11x15 2bpp anti-aliased Apple Classic padlock (Pixo BMap format):
 *   - 28-byte Pixo BMap header (h=15, w=11, rowbytes=4, bpp=2, data_bytes=60)
 *   - 7-row rounded 2px anti-aliased shackle (y=0..6, shades 0/1/2/3)
 *   - 8-row clean 11x8 padlock body (y=7..14, subtle shade-2 corner bevels)
 * Replaces Play/Pause in-place in Classic mode's left status slot when Hold is ON.
 */
typedef struct {
    u32 hdr[7];
    u8  pix[60];
} SsBmap11x15;

static const SsBmap11x15 k_ss_lock_11x15_bmap = {
    { 0u, 0u, 15u, 11u, 0x00020004u, 0u, 60u },
    {
        0x02u, 0xFEu, 0x00u, 0x00u, /* y= 0: . . . * # # # * . . . */
        0x0Bu, 0xDFu, 0x80u, 0x00u, /* y= 1: . . * # # + # # * . . */
        0x0Fu, 0x47u, 0xC0u, 0x00u, /* y= 2: . . # # + . + # # . . */
        0x0Fu, 0x03u, 0xC0u, 0x00u, /* y= 3: . . # # . . . # # . . */
        0x0Fu, 0x03u, 0xC0u, 0x00u, /* y= 4: . . # # . . . # # . . */
        0x0Fu, 0x03u, 0xC0u, 0x00u, /* y= 5: . . # # . . . # # . . */
        0x0Fu, 0x03u, 0xC0u, 0x00u, /* y= 6: . . # # . . . # # . . */
        0xBFu, 0xFFu, 0xF8u, 0x00u, /* y= 7: * # # # # # # # # # * */
        0xFFu, 0xFFu, 0xFCu, 0x00u, /* y= 8: # # # # # # # # # # # */
        0xFFu, 0xFFu, 0xFCu, 0x00u, /* y= 9: # # # # # # # # # # # */
        0xFFu, 0xFFu, 0xFCu, 0x00u, /* y=10: # # # # # # # # # # # */
        0xFFu, 0xFFu, 0xFCu, 0x00u, /* y=11: # # # # # # # # # # # */
        0xFFu, 0xFFu, 0xFCu, 0x00u, /* y=12: # # # # # # # # # # # */
        0xFFu, 0xFFu, 0xFCu, 0x00u, /* y=13: # # # # # # # # # # # */
        0xBFu, 0xFFu, 0xF8u, 0x00u, /* y=14: * # # # # # # # # # * */
    }
};

static const u16 k_ss_12_bolt[12] = { 0x0E00u, 0x1C00u, 0x3800u, 0x7000u, 0xFF80u, 0xFF00u, 0x0700u, 0x0E00u, 0x1C00u, 0x3800u, 0x3000u, 0x2000u };
static const u8  k_ss_9_bolt[9]   = { 0x18u, 0x30u, 0x60u, 0xFCu, 0xF8u, 0x18u, 0x30u, 0x60u, 0x40u };

#endif
