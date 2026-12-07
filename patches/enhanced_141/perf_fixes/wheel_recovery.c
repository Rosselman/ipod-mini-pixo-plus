/* Mini 2G 1.4.1 wheel post and UI-queue rejection recovery.
 * Drains stale wheel notifications via 0x0601e4 on raw-ring failure
 * or rejected 'Weel' UI queue events.
 */
#include "../common/fw_addrs.h"
typedef unsigned int u32;
#define FN(a, t) ((t)(a))

u32 wheel_post(void *event, u32 synchronous) {
    u32 accepted = FN(FW_A_000A5EA4, u32 (*)(void *, u32))(event, synchronous);
    if (!accepted)
        FN(FW_A_000601E4, u32 (*)(void))();
    return accepted;
}

void wheel_reject(void *message) {
    if (((u32 *)message)[1] == 0x5765656c)
        FN(FW_A_000601E4, u32 (*)(void))();
    FN(FW_A_000AB500, void (*)(void *))(message);
}
