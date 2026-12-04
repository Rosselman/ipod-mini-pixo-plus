/* Mini 2G 1.4.1 wheel post and UI-queue rejection recovery.
 * Drains stale wheel notifications via 0x0601e4 on raw-ring failure
 * or rejected 'Weel' UI queue events.
 */
typedef unsigned int u32;
#define FN(a, t) ((t)(a))

u32 wheel_post(void *event, u32 synchronous) {
    u32 accepted = FN(0x000a5ea4, u32 (*)(void *, u32))(event, synchronous);
    if (!accepted)
        FN(0x000601e4, u32 (*)(void))();
    return accepted;
}

void wheel_reject(void *message) {
    if (((u32 *)message)[1] == 0x5765656c)
        FN(0x000601e4, u32 (*)(void))();
    FN(0x000ab500, void (*)(void *))(message);
}
