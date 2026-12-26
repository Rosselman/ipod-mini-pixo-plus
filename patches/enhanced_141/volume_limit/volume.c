/* Volume Limit & EU Volume Cap for Mini 2G/1G 1.4.1: the visible native slider
 * owns the Volume Limit draft; prefs[0xB16] persists EU Volume Cap (0xA0 Off /
 * 0xA1 On, seeded from hardware SysCfg[+0x138] & 1); prefs+0xb48 owns the
 * effective runtime ceiling = min(regional_max, user_vol_limit). Two checked
 * Device records retain the preceding valid Volume Limit across a short write.
 * Uncached mirror words g_vol_limit_cap & g_eu_cap_state synchronize CPU prefs
 * to COP/CPU codec hooks.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;
#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

/* Uncached 0x1452xxxx mirrors (8 B .bss total):
 *   g_vol_limit_cap: 0 = uninitialized, else 0x80000000 | effective_cap_256.
 *   g_eu_cap_state:  bit 31 = init, bits [16:8] = user_vol_limit (0..256), bit 0 = eu_on.
 */
volatile u32 g_vol_limit_cap;
volatile u32 g_eu_cap_state;

#ifdef VOL_LIMIT_WITH_BT_ACC
extern u32 bt_acc_current_raw_vol(void);
extern void bt_acc_refresh_lo(u32 raw_vol);
#endif
#ifdef VOL_LIMIT_WITH_IEM_AUDIO
extern void iem_audio_reapply_live(void);
#else
extern void volume_reapply_live(void);
#endif

static u32 resolve_eu_on(u8 *prefs) {
    if (prefs) {
        u8 raw = prefs[0xB16u];
        if ((raw & 0xFEu) != 0xA0u) {
            u32 hw = CALL(FW_A_00075EFC, int (*)(void))() ? 1u : 0u;
            prefs[0xB16u] = (u8)(0xA0u | hw);
            return hw;
        }
        return (u32)(raw & 1u);
    }
    if ((g_eu_cap_state & 0x80000000u) != 0u)
        return g_eu_cap_state & 1u;
    return CALL(FW_A_00075EFC, int (*)(void))() ? 1u : 0u;
}

static u32 current_user_limit(void) {
    if ((g_eu_cap_state & 0x80000000u) != 0u) {
        u32 cap = (g_eu_cap_state >> 8) & 0x1FFu;
        return (cap <= 256u) ? cap : 256u;
    }
    return 256u;
}

static u32 calc_eff_cap(u32 eu_on, u32 user_cap) {
    u32 rmax = eu_on ? 216u : 256u;
    return (user_cap < rmax) ? user_cap : rmax;
}

static void refresh_live_output(void) {
#ifdef VOL_LIMIT_WITH_IEM_AUDIO
    iem_audio_reapply_live();
#else
    volume_reapply_live();
#endif
}

static u8 *safe_resolve_media_ui(void) {
    u8 *svc = CALL(FW_A_000623FC, u8 *(*)(u32))(0x3300u);
    if (!svc || WORD(svc, 0u) == 0u)
        return 0;
    return CALL(FW_A_0005B224, u8 *(*)(u8 *, u32))(svc, 0x3300u);
}

static void notify_settings_prop(u8 *settings, u32 prop) {
    u32 vt = settings ? WORD(settings, 0u) : 0u;
    if (!vt)
        return;
    CALL(vt + WORD((u8 *)vt, 0x48u), void (*)(u8 *, u32, u32))(settings, 0x2A2A2A2Au, prop);
}

typedef struct {
    u32 magic, generation, generation_inverse, cap, cap_inverse;
} Record;

typedef struct {
    int drive;
    char path[36];
} Path;

static int make_path(Path *path, int slot) {
    const char *name = "iPod_Control\\Device\\VolumeLimit0";
    unsigned i = 0;
    path->drive = CALL(FW_A_0009D37C, int (*)(void))();
    do {
        path->path[i] = name[i];
    } while (name[i++]);
    path->path[i - 2] = (char)('0' + slot);
    return path->drive != -1;
}

static int read_record(int slot, Record *record) {
    Path path;
    int handle = -1;
    u32 size[2] = {0, 0}, count = 0;
    if (!make_path(&path, slot))
        return -1;
    /* 0x08ea68 collapses read-open failures to -43; lower native 0x09da78
     * preserves -12 (file absent) vs real I/O errors.
     */
    handle = CALL(FW_A_0009DA78, int (*)(int, const char *, int))
        (path.drive, path.path, 1);
    if (handle < 0)
        return handle == -12 ? 0 : -1;
    int status = CALL(FW_A_0008E9EC, int (*)(int, u32 *))(handle, size) ? -1 : 0;
    if (!status && size[0] == sizeof(*record) && size[1] == 0)
        status = CALL(FW_A_0008EAD4, int (*)(int, void *, u32, int, u32 *))
                     (handle, record, sizeof(*record), 0, &count) ||
                 count != sizeof(*record) ? -1 : 1;
    if (CALL(FW_A_0008E9C8, int (*)(int))(handle))
        return -1;
    if (status != 1)
        return status;
    return record->magic == 0x564c4d31 && record->cap <= 256 &&
           record->generation_inverse == ~record->generation &&
           record->cap_inverse == ~record->cap;
}

static int newest(Record records[2], int saving) {
    int first = read_record(0, &records[0]);
    int second = read_record(1, &records[1]);
    if (saving && (first < 0 || second < 0))
        return -2;
    if (first != 1)
        return second == 1 ? 1 : -1;
    if (second != 1)
        return 0;
    return (int)(records[1].generation - records[0].generation) > 0 ? 1 : 0;
}

static int save_record(u32 cap) {
    Record previous[2], next;
    int latest = newest(previous, 1);
    if (latest == -2)
        return 0;
    next.magic = 0x564c4d31;
    next.generation = latest < 0 ? 0 : previous[latest].generation + 1;
    next.generation_inverse = ~next.generation;
    next.cap = cap;
    next.cap_inverse = ~cap;
    Path path;
    int handle = -1;
    u32 count = 0;
    if (!make_path(&path, latest == 0 ? 1 : 0) ||
        CALL(FW_A_000488B0, int (*)(void))() ||
        CALL(FW_A_00048A00, int (*)(void))() ||
        CALL(FW_A_0008EA68, int (*)(Path *, u32, int, int *))
            (&path, 0x64617461, 2, &handle))
        return 0;
    int ok = !CALL(FW_A_0008ECDC, int (*)(int, const void *, u32, int, u32 *))
                 (handle, &next, sizeof(next), 0, &count) && count == sizeof(next);
    if (ok && CALL(FW_A_0009D250, int (*)(int))(handle))
        ok = 0;
    if (CALL(FW_A_0008E9C8, int (*)(int))(handle))
        ok = 0;
    return ok;
}

/* Hook BL 0x0af0dc at 0x088d68 in prefs constructor. */
int volume_load(u8 *prefs) {
    int result = CALL(FW_A_000AF0DC, int (*)(u8 *))(prefs);
    u32 eu_on = resolve_eu_on(prefs);
    Record records[2];
    int latest = newest(records, 0);
    u32 user_cap = (latest >= 0 && records[latest].cap <= 256u) ? records[latest].cap : 256u;
    u32 eff_cap = calc_eff_cap(eu_on, user_cap);
    WORD(prefs, 0xb48) = eff_cap;
    g_eu_cap_state = 0x80000000u | ((user_cap & 0x1FFu) << 8) | (eu_on & 1u);
    g_vol_limit_cap = 0x80000000u | eff_cap;
#ifdef VOL_LIMIT_WITH_BT_ACC
    bt_acc_refresh_lo(bt_acc_current_raw_vol());
#endif
    return result;
}

/* Tail hook at Preferences::load sole epilogue (0x0AF228 2G / 0x0AEF14 1G). */
__attribute__((noinline)) static int volume_apply_cap(
    u8 *prefs,
    u8 *ui,
    u32 eu_on,
    u32 user_cap,
    int force_audio
) {
    u32 eff_cap = calc_eff_cap(eu_on, user_cap);
    u32 previous = prefs ? WORD(prefs, 0xb48) : eff_cap;
    int result = 0;

    if (prefs)
        WORD(prefs, 0xb48) = eff_cap;
    g_eu_cap_state = 0x80000000u | ((user_cap & 0x1FFu) << 8) | (eu_on & 1u);
    g_vol_limit_cap = 0x80000000u | eff_cap;
    if (ui) {
        WORD(ui, 0x184c) = eff_cap;
        if (WORD(ui, 0x1844) > eff_cap)
            WORD(ui, 0x1844) = eff_cap;
    }
    if (prefs && force_audio >= 0) {
        u8 *audio = (u8 *)WORD(prefs, 4u);
        if (audio && (force_audio > 0 || eff_cap != previous))
            result = CALL(FW_A_000A4008, int (*)(u8 *, int, int, int))
                (audio, (int)WORD(audio, 0x2770), (int)WORD(audio, 0x2774), 1);
    }
    refresh_live_output();
    if (ui)
        CALL(FW_A_000397C8, void (*)(u8 *, u32, int))(ui, 0x436e746c, 0x333e);
    return result;
}

void volume_sync_prefs(u8 *prefs) {
    if (!prefs)
        return;
    volume_apply_cap(prefs, 0, resolve_eu_on(prefs), current_user_limit(), -1);
}

/* Tail hook at Preferences::reset_defaults epilogue (0x088CCC 2G / 0x088998 1G).
 * prefs_body = r4 = prefs + 8 -> prefs_body[0xB0E] == prefs[0xB16].
 */
void volume_reset_prefs(u8 *prefs_body) {
    u32 eu_on = CALL(FW_A_00075EFC, int (*)(void))() ? 1u : 0u;
    if (prefs_body)
        prefs_body[0xB0Eu] = (u8)(0xA0u | eu_on);
    u8 *ui = safe_resolve_media_ui();
    u8 *full_prefs = ui ? (u8 *)WORD(ui, 0x18u) : 0;
    if (!full_prefs || (full_prefs + 8u) != prefs_body) {
        ui = 0;
        full_prefs = 0;
    }
    volume_apply_cap(full_prefs, ui, eu_on, current_user_limit(), 1);
}

u32 volume_get(u8 *settings) {
    u8 *bridge = settings ? (u8 *)WORD(settings, 0x58u) : 0;
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0u) : 0;
    return resolve_eu_on(prefs) ? 0x27A1u : 0x27A2u;
}

u32 volume_set(u8 *settings, u32 tag, u32 prop, const u16 *value) {
    if (!settings || tag != 0x70724944u || prop != 0x6201u || !value)
        return 0u;
    u8 *bridge = (u8 *)WORD(settings, 0x58u);
    u8 *prefs = bridge ? (u8 *)WORD(bridge, 0u) : 0;
    if (!prefs)
        return 0u;
    u32 old_eu = resolve_eu_on(prefs);
    u32 new_eu;
    if (*value == 0x283Fu)
        new_eu = old_eu ^ 1u;
    else if (*value == 0x27A1u)
        new_eu = 1u;
    else if (*value == 0x27A2u)
        new_eu = 0u;
    else
        return 0u;
    prefs[0xB16u] = (u8)(0xA0u | new_eu);
    CALL(FW_A_000992B0, void (*)(u8 *))(prefs);
    volume_apply_cap(prefs, safe_resolve_media_ui(), new_eu, current_user_limit(), 1);
    notify_settings_prop(settings, 0x6201u);
    return 1u;
}

static u8 *slider_for(u8 *renderer) {
    u8 *root = renderer ? (u8 *)WORD(renderer, 0x18) : 0;
    if (!root)
        return 0;
    u32 table = WORD(root, 0);
    return CALL(table + WORD((u8 *)table, 0xc8), u8 *(*)(u8 *, u32, int))
        (root, 0x2a2a2a2a, 0x6121);
}

/* Replaces ScriptVM Renderer::sel 0xA5 thunk pointer at 0x1c7dc8. */
int volume_control(u8 *renderer, int operation) {
    if (operation > -1 || (operation < -4 && operation > -16))
        return CALL(FW_A_0001BACC, int (*)(u8 *, int))(renderer, operation);
    u8 *ui = CALL(FW_A_000623FC, u8 *(*)(u32))(0x3300);
    ui = CALL(FW_A_0005B224, u8 *(*)(u8 *, u32))(ui, 0x3300);
    u8 *prefs = ui ? (u8 *)WORD(ui, 0x18) : 0;
    u8 *slider = slider_for(renderer);
    if (!prefs || !slider)
        return 0;
    u32 eu_on = resolve_eu_on(prefs);
    u32 maximum = eu_on ? 216u : 256u;
    if (operation == -1) {
        u32 init_val = WORD(prefs, 0xb48);
        if (init_val > maximum)
            init_val = maximum;
        CALL(FW_A_000C4574, void (*)(u8 *, int))(slider, 0);
        CALL(FW_A_000C43E8, void (*)(u8 *, int))(slider, (int)maximum);
        CALL(FW_A_000C7224, void (*)(u8 *, int, int))(slider, (int)init_val, 0);
    } else if (operation == -2 || operation == -3 || operation <= -16) {
        int value = (int)WORD(slider, 0x6c);
        u32 magnitude = 1;
        int decrease = operation == -3;
        if (operation <= -16) {
            magnitude = (0u - (u32)operation - 16u) >> 1;
            if (magnitude > 256)
                magnitude = 256;
            decrease = (u32)operation & 1;
        }
        if (!magnitude)
            return 1;
        CALL(FW_A_000C7224, void (*)(u8 *, int, int))
            (slider, value + (decrease ? -(int)magnitude : (int)magnitude), 0);
    } else {
        u32 cap = WORD(slider, 0x6c);
        u32 saved_user_cap = (cap == maximum) ? 256u : cap;
        if (cap > maximum || !save_record(saved_user_cap))
            return 0;
        return volume_apply_cap(prefs, ui, eu_on, saved_user_cap, 0) == 0;
    }
    CALL(FW_A_000C4650, void (*)(u8 *))(slider);
    return 1;
}
