/* Single .bss definition for the shared hot-path modal bitmask.
 * Explicit 4-byte alignment guarantees a deterministic +4 B .bss footprint.
 */
#include "modal_mask.h"

volatile unsigned char g_active_modal_mask __attribute__((aligned(4)));
