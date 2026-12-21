/* Now Playing Hold-Center context menu idle auto-dismiss (Mini 2G / Mini 1G 1.4.1).
 *
 * Runs on the UI thread only:
 *   - np_ctx_note_input(): BacklightFilter::on_event (0x0A9658 2G / 0x0A9324 1G),
 *     sees every key/wheel event before stock dispatch. Never consumes events.
 *   - np_ctx_ui_event(): stock renderer ui_event entry (0x07C954 2G / 0x07C620 1G),
 *     the shared tail of every patched ui_event chain; consumes only our own 'time'.
 *
 * State machine (single one-shot 300 ms UI timer owned by renderer 0x2500):
 *   IDLE  --np_ctx_on_enter()-->   ARMED (or PROBE if focus pending), BIT_NP_CTX=1
 *   PROBE --menu list focused-->   ARMED (ticks = 0, remembers HistNode head)
 *   ARMED --key/wheel-->           ticks = 0 (deadline reset)
 *   ARMED --menu gone / new head-> IDLE + BIT_NP_CTX=0 (manual MENU / SELECT / navigate away)
 *   ARMED --20 idle ticks (6 s)--> IDLE + BIT_NP_CTX=0 + App::pop_screen back to Now Playing
 *
 * No heap allocation, no HistNode ownership; the stock pop releases the node exactly
 * like a MENU press. Audio playback is never touched.
 */
#include "../common/fw_addrs.h"
#include "../common/modal_mask.h"

typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
typedef int i32;

#define WORD(p, o)  (*(volatile u32 *)((u8 *)(p) + (o)))
#define SWORD(p, o) (*(volatile i32 *)((u8 *)(p) + (o)))
#define HALF(p, o)  (*(volatile u16 *)((u8 *)(p) + (o)))
#define CALL(a, t)  ((t)(a))

#define APP_SINGLETON_PTR  FW_A_10419D18
#define FW_DYNAMIC_CAST    CALL(FW_A_0005B224, u8 *(*)(u8 *, u32))
#define FW_OBJ_LOOKUP      CALL(FW_A_000623FC, void *(*)(u32))
#define FW_GET_VIEW_MGR    CALL(FW_A_0006966C, u8 *(*)(void))
#define FW_TIMER_INIT      CALL(FW_A_00087184, void (*)(void *, void *, u32))
#define FW_SEND_CMD        CALL(FW_A_0008C664, int (*)(u32, void *))
#define FW_TIMER_SET_MS    CALL(FW_A_000C6DB4, void (*)(void *, u32))
#define FW_TIMER_START     CALL(FW_A_000CBA30, void (*)(void *))
#define FW_TIMER_STOP      CALL(FW_A_000CC7F4, void (*)(void *))

#define CMD_ATOM_1712      0x1AC2u /* Atom 1712 (1712 * 4 + 2): native MENU pop */

#define TAG_TIME  0x74696D65u /* 'time' */
#define TAG_WHEEL 0x5765656Cu /* 'Weel' */
#define TAG_KDWN  0x6B44776Eu /* 'kDwn' */
#define TAG_KUP   0x6B557020u /* 'kUp ' */
#define TAG_KAUT  0x6B417574u /* 'kAut' */
#define TAG_KHLD  0x6B486C64u /* 'kHld' */
#define TAG_KPH   0x6B502648u /* 'kP&H' */

/* Focused MenuView (0x1800/0x1700) IDs created by _add_menu_screen_views():
 *   (0x6100, 0x6101, 0x6102), (0x6107, 0x6108, 0x6109),
 *   (0x6160, 0x6161, 0x6162), (0x6163, 0x6164, 0x6165). */
#define NPC_LIST_NP        0x6102u
#define NPC_LIST_OTG       0x6109u
#define NPC_LIST_PODCAST   0x6162u
#define NPC_LIST_AUDIOBOOK 0x6165u

#define NPC_TICK_MS        300u
#define NPC_PROBE_TICKS    3u
#define NPC_TIMEOUT_TICKS  20u  /* 20 x 300 ms = 6 s of inactivity */

enum { NPC_IDLE = 0u, NPC_PROBE = 1u, NPC_ARMED = 2u };

typedef struct {
    u32 timer[10];  /* must stay first: 'time' event +8 == &g_np_ctx */
    u32 ready;
    u32 state;
    u32 ticks;
    u32 node;
    u32 dismissals;
} NpCtxTimeout;

_Static_assert(sizeof(NpCtxTimeout) == 60, "NpCtxTimeout must be 60 bytes");

NpCtxTimeout g_np_ctx;

static u32 npc_active_list_id(void) {
    u8 *vm = FW_GET_VIEW_MGR();
    if (!vm)
        return 0u;
    u8 *cur = (u8 *)WORD(vm, 0x24u);
    for (u32 hop = 0u; hop < 8u && cur; ++hop) {
        u8 *lv = FW_DYNAMIC_CAST(cur, 0x1700u);
        if (lv)
            return (u32)HALF(lv, 0x1Cu);
        u8 *cont = FW_DYNAMIC_CAST(cur, 0x1100u);
        if (!cont)
            break;
        u32 c_vt = WORD(cont, 0x00u);
        if (!c_vt)
            break;
        i32 child_off = SWORD((u8 *)c_vt, 0xE4u);
        cur = CALL(c_vt + (u32)child_off, u8 *(*)(u8 *, int, int))(cont, 1, 1);
    }
    return 0u;
}

static int npc_is_ctx_list(u32 id) {
    return id == NPC_LIST_NP || id == NPC_LIST_OTG ||
           id == NPC_LIST_PODCAST || id == NPC_LIST_AUDIOBOOK;
}

static u8 *npc_app(void) {
    return (u8 *)(*(volatile u32 *)APP_SINGLETON_PTR);
}

void npc_reset(void) {
    if (g_np_ctx.ready)
        FW_TIMER_STOP(g_np_ctx.timer);
    g_np_ctx.state = NPC_IDLE;
    g_np_ctx.ticks = 0u;
    g_np_ctx.node = 0u;
    modal_mask_clear(BIT_NP_CTX);
}

static int npc_start(void) {
    void *owner = FW_OBJ_LOOKUP(0x2500u);
    if (!owner)
        return 0;
    if (!g_np_ctx.ready || g_np_ctx.timer[8] != (u32)owner) {
        if (g_np_ctx.ready)
            FW_TIMER_STOP(g_np_ctx.timer);
        FW_TIMER_INIT(owner, g_np_ctx.timer, 0u);
        FW_TIMER_SET_MS(g_np_ctx.timer, NPC_TICK_MS);
        g_np_ctx.ready = 1u;
    }
    FW_TIMER_START(g_np_ctx.timer);
    return 1;
}

void np_ctx_on_enter(void) {
    u8 *app = npc_app();
    u32 head = app ? WORD(app, 0x104u) : 0u;
    int ctx = head && npc_is_ctx_list(npc_active_list_id());
    g_np_ctx.ticks = 0u;
    if (ctx) {
        g_np_ctx.state = NPC_ARMED;
        g_np_ctx.node = head;
    } else {
        g_np_ctx.state = NPC_PROBE;
        g_np_ctx.node = 0u;
    }
    if (npc_start())
        modal_mask_set(BIT_NP_CTX);
    else
        npc_reset();
}

void np_ctx_note_input(void *ev) {
    if ((g_active_modal_mask & BIT_NP_CTX) == 0u || !ev)
        return;
    u32 tag = WORD(ev, 4u);
    int key = (tag == TAG_KDWN || tag == TAG_KUP || tag == TAG_KAUT ||
               tag == TAG_KHLD || tag == TAG_KPH);
    if (!key && tag != TAG_WHEEL)
        return;
    if (g_np_ctx.state == NPC_ARMED)
        g_np_ctx.ticks = 0u;
}

void np_ctx_on_timer(void) {
    u8 *app = npc_app();
    u32 head = app ? WORD(app, 0x104u) : 0u;
    int ctx = head && npc_is_ctx_list(npc_active_list_id());

    if (g_np_ctx.state == NPC_PROBE) {
        if (ctx) {
            g_np_ctx.state = NPC_ARMED;
            g_np_ctx.ticks = 0u;
            g_np_ctx.node = head;
            FW_TIMER_START(g_np_ctx.timer);
        } else if (++g_np_ctx.ticks < NPC_PROBE_TICKS) {
            FW_TIMER_START(g_np_ctx.timer);
        } else {
            npc_reset();
        }
        return;
    }
    if (g_np_ctx.state == NPC_ARMED) {
        if (!ctx || head != g_np_ctx.node) {
            npc_reset();
            return;
        }
        if (++g_np_ctx.ticks < NPC_TIMEOUT_TICKS) {
            FW_TIMER_START(g_np_ctx.timer);
            return;
        }
        u8 *parent = (u8 *)WORD((u8 *)head, 0x04u);
        npc_reset();
        if (!parent)
            return;
        ++g_np_ctx.dismissals;
        (void)FW_SEND_CMD(CMD_ATOM_1712, (void *)0);
        return;
    }
    npc_reset();
}

int np_ctx_ui_event(void *owner, void *event) {
    (void)owner;
    if (event && WORD(event, 4u) == TAG_TIME && WORD(event, 8u) == (u32)g_np_ctx.timer) {
        np_ctx_on_timer();
        return 1;
    }
    return 0;
}
