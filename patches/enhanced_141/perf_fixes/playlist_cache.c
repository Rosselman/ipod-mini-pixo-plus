/* Mini 2G 1.4.1 (0x0511b4): preserve Apple's ascending cleanup order and
 * ownership releases, skipping only empty ordinary sort-cache slots.
 */
#include "../common/fw_addrs.h"
typedef unsigned int u32;
#define INVALIDATE ((u32 (*)(volatile u32 *, u32))FW_A_00051AB8)

static inline void ordinary(volatile u32 *queue, u32 first, u32 end)
{
    for (u32 index = first; index < end; ++index) {
        volatile u32 *slot = queue + index;
        if (slot[0x12c / 4] | slot[0x1c8 / 4] |
            slot[0x264 / 4] | slot[0x300 / 4])
            INVALIDATE(queue, index);
    }
}

u32 ipod141_playlist_invalidate(volatile u32 *queue)
{
    ordinary(queue, 1, 6);
    INVALIDATE(queue, 6);
    INVALIDATE(queue, 7);
    ordinary(queue, 8, 9);
    INVALIDATE(queue, 9);
    ordinary(queue, 10, 24);
    INVALIDATE(queue, 24);
    ordinary(queue, 25, 38);
    /* Last native call supplies the caller-visible return value. */
    return INVALIDATE(queue, 38);
}
