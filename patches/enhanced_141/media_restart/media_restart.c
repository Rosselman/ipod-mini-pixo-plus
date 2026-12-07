/* Spoken-word Now Playing Instant Episode Restart (0:00 seek + mhit bookmark reset)
 * for iPod Mini 2G 1.4.1. Chains ahead of actions_artist on ScriptVM sel 0xE6 (0x1C7EBC).
 * Zero .bss, zero .data, zero .rodata.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned int u32;

#define WORD(p, o) (*(volatile u32 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

extern int actions_artist(u8 *ui, int row);

static int media_restart_track(u8 *ui) {
    u8 *query, *prefs, *audio, *queue, *item, *track;
    u32 transport, seekable, engine_state;
    void *req;

    if (!ui || !(query = (u8 *)WORD(ui, 0x1Cu)) ||
        !(prefs = (u8 *)WORD(query, 0x00u)))
        return 0;
    audio = (u8 *)WORD(prefs, 0x04u);
    queue = (u8 *)WORD(query, 0x44u);
    if (!audio || !queue || WORD(audio, 0x2A4u) != (u32)queue)
        return 0;
    item = (u8 *)WORD(audio, 0x2A8u);
    if (!item || WORD(item, 0x00u) != (u32)queue || (item[0x1Du] & 1u))
        return 0;
    track = (u8 *)WORD(item, 0x20u);
    if (!track)
        return 0;

    transport = WORD(audio, 0x2768u);
    if (transport != 1u && transport != 2u)
        return 0;

    if (ui[0x190Au])
        CALL(FW_A_0002DDB8, void (*)(u8 *))(ui);

    /* Reset persisted Podcast/Audiobook/bookmarked-track mhit bookmark to 0 ms.
     * Stock 0x0C4CBC returns immediately without dirtying DB when already 0. */
    CALL(FW_A_000C4CBC, void (*)(u8 *, u32))(item, 0u);

    seekable = CALL(FW_A_000A1DA4, u32 (*)(u8 *))(audio);
    req = CALL(FW_A_00061E20, void *(*)(u8 *))(audio);
    engine_state = *(volatile u8 *)FW_A_1039030C;

    if (transport == 1u &&
        (!seekable || (req != (void *)0 && engine_state != 0u && engine_state != 3u && engine_state != 4u))) {
        /* Non-seekable stream while playing, or decoder already at EOF/draining
         * (engine_state == 2 / gapless PHASE == 1): stop and cleanly restart at 0:00. */
        CALL(FW_A_000A410C, int (*)(u8 *, u32))(audio, 1u);
        CALL(FW_A_000A2EC0, int (*)(u8 *, u8 *, u32))(audio, item, 0u);
    } else {
        /* Seekable playing, active paused, sleep-suspended paused (req == NULL),
         * or non-seekable paused: seek to start_time_ms + 0 and preserve transport. */
        CALL(FW_A_000C3660, int (*)(u8 *, u32))(query, 0u);
    }

    ui[0x191Cu] = 0u;
    CALL(FW_A_000CAAE0, void (*)(u8 *))(ui);
    return 1;
}

int media_restart_artist(u8 *ui, int row) {
    if (row == -4)
        return media_restart_track(ui);
    return actions_artist(ui, row);
}
