#ifndef ENHANCED_141_SCREENSAVER_GLYPHS_H
#define ENHANCED_141_SCREENSAVER_GLYPHS_H

/* Proportionally scaled 14x18 2bpp anti-aliased Apple Classic padlock (Pixo BMap format):
 *   - 28-byte Pixo BMap header (h=18, w=14, rowbytes=4, bpp=2, data_bytes=72)
 *   - 8-row rounded 2px anti-aliased shackle arch (y=0..7, 8px outer cols 3..10, 4px white opening)
 *   - 10-row clean 14x10 padlock body (y=8..17, shade-2 1px rounded corner softening)
 * Replaces Play/Pause in-place in Classic mode's left status slot (@ y=63..80) when Hold is ON.
 */
typedef struct {
    u32 hdr[7];
    u8  pix[72];
} SsBmap14x18;

static const SsBmap14x18 k_ss_lock_14x18_bmap = {
    { 0u, 0u, 18u, 14u, 0x00020004u, 0u, 72u },
    {
        0x00u, 0x7Fu, 0xD0u, 0x00u, /* y= 0:     .####.     */
        0x02u, 0xFFu, 0xF8u, 0x00u, /* y= 1:    :######:    */
        0x03u, 0xE5u, 0xBCu, 0x00u, /* y= 2:    ##:..:##    */
        0x03u, 0xD0u, 0x7Cu, 0x00u, /* y= 3:    ##.  .##    */
        0x03u, 0xC0u, 0x3Cu, 0x00u, /* y= 4:    ##    ##    */
        0x03u, 0xC0u, 0x3Cu, 0x00u, /* y= 5:    ##    ##    */
        0x03u, 0xC0u, 0x3Cu, 0x00u, /* y= 6:    ##    ##    */
        0x03u, 0xC0u, 0x3Cu, 0x00u, /* y= 7:    ##    ##    */
        0xBFu, 0xFFu, 0xFFu, 0xE0u, /* y= 8: :############: */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y= 9: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=10: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=11: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=12: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=13: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=14: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=15: ############## */
        0xFFu, 0xFFu, 0xFFu, 0xF0u, /* y=16: ############## */
        0xBFu, 0xFFu, 0xFFu, 0xE0u, /* y=17: :############: */
    }
};

static const u16 k_ss_12_bolt[12] = { 0x0E00u, 0x1C00u, 0x3800u, 0x7000u, 0xFF80u, 0xFF00u, 0x0700u, 0x0E00u, 0x1C00u, 0x3800u, 0x3000u, 0x2000u };
static const u8  k_ss_9_bolt[9]   = { 0x18u, 0x30u, 0x60u, 0xFCu, 0xF8u, 0x18u, 0x30u, 0x60u, 0x40u };

#endif
