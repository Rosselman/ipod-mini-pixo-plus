/* Smart Headphone-Jack Auto-Resume & 3-State Settings Control (prefs[0xB3F])
 * for iPod Mini 2G 1.4.1.
 *   prefs[0xB3F] == 0: Pause  (stock default: pause on unplug, manual resume)
 *   prefs[0xB3F] == 1: Resume (pause on unplug + one-shot auto-resume on plug-in)
 *   prefs[0xB3F] == 2: Off    (ignore jack unplug for worn 3.5mm jacks)
 * 4B .bss (g_jack_paused), 0B .data, 0B .rodata.
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

volatile u32 g_jack_paused;

static u32 jr_get_mode(u8 *ui) {
    u8 *query, *prefs;
    u32 mode;
    if (!ui || !(query = (u8 *)WORD(ui, 0x1Cu)) ||
        !(prefs = (u8 *)WORD(query, 0x00u)))
        return 0u;
    mode = prefs[0xB3Fu];
    return (mode < 3u) ? mode : 0u;
}

void jack_resume_on_jack(u8 *ui, u32 inserted) {
    u32 mode = jr_get_mode(ui);

    if (inserted != 0u) {
        u32 should_resume = (mode == 1u && g_jack_paused != 0u) ? 1u : 0u;
        g_jack_paused = 0u;
        CALL(0x000C1300u, void (*)(u32))(0x33000012u);
        CALL(0x00094A28u, void (*)(u32))(1u);
        CALL(0x0005D010u, void (*)(void))();
        if (should_resume && ui &&
            CALL(0x0008DC64u, u32 (*)(u8 *))(ui) != 0u) {
            CALL(0x000D2488u, void (*)(u8 *))(ui);
        }
        return;
    }

    /* Headphone unplugged (inserted == 0). */
    if (mode == 2u) {
        g_jack_paused = 0u;
    } else if ((CALL(0x001056F4u, u32 (*)(void))() >> 16) != 4u) {
        if (ui && CALL(0x0008DC80u, u32 (*)(u8 *))(ui) != 0u) {
            CALL(0x000D2488u, void (*)(u8 *))(ui);
            if (mode == 1u && CALL(0x0008DC64u, u32 (*)(u8 *))(ui) != 0u) {
                g_jack_paused = 1u;
            }
        }
    }
    CALL(0x000C1300u, void (*)(u32))(0x33000013u);
}

u32 jack_resume_set(u8 *settings, u32 tag, const u16 *value) {
    u8 *bridge, *prefs;
    u32 cur, next, v;
    if (!settings || tag != 0x70724944u || !value)
        return 0u;
    bridge = (u8 *)WORD(settings, 0x58u);
    prefs = bridge ? (u8 *)WORD(bridge, 0x00u) : (u8 *)0;
    if (!prefs)
        return 0u;
    cur = prefs[0xB3Fu];
    if (cur >= 3u)
        cur = 0u;
    v = *value;
    if (v == 0x283Fu) {
        next = (cur < 2u) ? (cur + 1u) : 0u;
    } else if (v == 0x61D5u) {
        next = 0u;
    } else if (v == 0x61D6u) {
        next = 1u;
    } else if (v == 0x27A2u) {
        next = 2u;
    } else {
        return 0u;
    }
    if (prefs[0xB3Fu] != next) {
        prefs[0xB3Fu] = (u8)next;
        g_jack_paused = 0u;
        CALL(0x000992B0u, void (*)(u8 *))(prefs);
    }
    return 1u;
}
