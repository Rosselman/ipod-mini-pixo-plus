/* UI-thread Now Playing OTG actions for Mini 2G 1.4.1. No saved pointers or writable globals.
 * -5 chooses the contextual view; -6 adds; -7 removes. Other selector inputs
 * chain directly to actions_album() via C symbol. Menu labels cannot reverse a stale operation.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define HALF(p, o) (*(u16 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

extern int actions_album(u8 *ui, int row);

struct context { u8 *query, *prefs, *otg, *item; int playing_otg; };

static int current(u8 *ui, struct context *c) {
    if (!ui || !(c->query = (u8 *)WORD(ui, 0x1c)) ||
        !(c->prefs = (u8 *)WORD(c->query, 0)))
        return 0;
    u8 *audio = (u8 *)WORD(c->prefs, 4);
    u8 *queue = (u8 *)WORD(c->query, 0x44);
    c->otg = (u8 *)WORD(c->query, 0x48);
    if (!audio || !queue || !c->otg ||
        WORD(queue, 4) != 0x706c7374 || WORD(c->otg, 4) != 0x706c7374 ||
        WORD(queue, 0xc) != WORD(c->otg, 0xc) || !WORD(c->otg, 0x24) ||
        WORD(audio, 0x2a4) != (u32)queue)
        return 0;
    c->item = (u8 *)WORD(audio, 0x2a8);
    if (!c->item || WORD(c->item, 0) != (u32)queue ||
        !WORD(c->item, 0x10) || !WORD(c->item, 0x20) || (c->item[0x1d] & 1))
        return 0;
    c->playing_otg = queue == c->otg;
    return 1;
}

int otg_album(u8 *ui, int operation) {
    if (operation != -5 && operation != -6 && operation != -7)
        return actions_album(ui, operation);
    struct context c;
    int valid = current(ui, &c);
    if (operation == -5)
        return valid && c.playing_otg ? 0x6107 : 0x6100;
    if (!valid || c.playing_otg != (operation == -7))
        return 0;
    if (operation == -6) {
        u8 *lock = (u8 *)WORD(c.query, 0xa70);
        if (!lock)
            return 0;
        /* Same lock and append primitive as native 0x0463F8; reread the live
         * selection after acquiring it. Allocation failure must not mark dirty.
         */
        CALL(FW_A_00093A78, void (*)(u8 *))(lock);
        int success = 0;
        if (current(ui, &c) && !c.playing_otg && WORD(c.query, 0xa70) == (u32)lock &&
            HALF((u8 *)WORD(c.otg, 0x24), 0x2e) < 1000 &&
            CALL(FW_A_00046FAC, u8 *(*)(u8 *, u8 *, int, int))(c.item, c.otg, 0, 0)) {
            c.prefs[0xb46] = 1;
            success = 1;
        }
        CALL(FW_A_000D8170, void (*)(u8 *))(lock);
        if (success)
            CALL(FW_A_000D9478, void (*)(u8 *))(ui);
        return success;
    }
    /* Exact wrapper identity matters when the same song occurs twice.
     * Native 0x04F610 dispatches dpli BEFORE unlink/free. The audio observer stops
     * and detaches the current item. Never dereference c.item after this call.
     * These are the remaining native 0x04EF28 / 0x0B6D40 refresh operations.
     */
    if (CALL(FW_A_0004F610, int (*)(u8 *))(c.item))
        return 0;
    CALL(FW_A_000A4768, void (*)(u8 *))(c.otg);
    CALL(FW_A_0008C4FC, void (*)(u8 *))(c.query);
    CALL(FW_A_0008C524, void (*)(u8 *))(c.query);
    c.prefs[0xb46] = 1;
    CALL(FW_A_000DB3D4, void (*)(u8 *))(ui);
    return 1;
}
