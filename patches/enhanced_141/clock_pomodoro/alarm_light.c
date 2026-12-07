/* Shared native alarm illumination and one persisted preference. No new state,
 * timers, files or audio path. The only wake callers are the two RTC sites. */
#include "../common/fw_addrs.h"
typedef unsigned int u32;
typedef unsigned char u8;
#define FN(a, t) ((t)(a))
#define WORD(p, n) (*(u32 *)((u8 *)(p) + (n)))
#define PTR(p, n) (*(void **)((u8 *)(p) + (n)))
#define DISABLED 0x01000000u

void alarm_wake(u32 wake) {
    /* Retain every native wake side effect, including LCD restoration. Stock
     * wake can leave an already-awake LCD's timed-out backlight off. */
    FN(FW_A_00094A28, void (*)(u32))(wake);
    if (!wake) return;
    void *app = FN(FW_A_0006D27C, void *(*)(void))();
    void *prefs = app ? PTR(app, 0x124) : (void *)0;
    if (prefs && !(WORD(prefs, 0xB34) & DISABLED))
        FN(FW_A_00033D28, void (*)(void *, void *))((u8 *)app + 0x11C, app);
}

/* Called from the native Settings property's existing default branch. */
u32 alarm_set(void *settings, u32 tag, const unsigned short *value) {
    if (tag != 0x70724944u || !value) return 0; /* prID */
    void *bridge = PTR(settings, 0x58);
    void *prefs = bridge ? PTR(bridge, 0) : (void *)0;
    if (!prefs) return 0;
    u32 mask = WORD(prefs, 0xB34);
    switch (*value) {
    case 0x27A1: mask &= ~DISABLED; break; /* On */
    case 0x27A2: mask |= DISABLED; break;  /* Off */
    case 0x283F: mask ^= DISABLED; break; /* native cycle/toggle operation */
    default: return 0;
    }
    FN(FW_A_000C4358, void (*)(void *, u32))(bridge, mask);
    return 1;
}

void alarm_home_reset(void *settings) {
    void *bridge = PTR(settings, 0x58);
    void *prefs = bridge ? PTR(bridge, 0) : (void *)0;
    if (prefs)
        FN(FW_A_000C4358, void (*)(void *, u32))(
            bridge, 0x81201u | (WORD(prefs, 0xB34) & DISABLED));
}
