/* Volume Limit for Mini 2G 1.4.1: the visible native slider owns the draft;
 * prefs+0xb48 owns the effective runtime ceiling. Two checked Device records
 * retain the preceding valid setting across a short write. Single 4B uncached
 * mirror word g_vol_limit_cap synchronizes CPU prefs -> COP/CPU codec hooks.
 */
#include "../common/fw_addrs.h"
typedef unsigned char u8;
typedef unsigned int u32;
#define WORD(p, o) (*(u32 *)((u8 *)(p) + (o)))
#define CALL(a, t) ((t)(a))

/* Uncached 0x1452xxxx mirror: 0 = uninitialized, else 0x80000000 | cap_256. */
volatile u32 g_vol_limit_cap;
#ifdef VOL_LIMIT_WITH_BT_ACC
extern u32 bt_acc_current_raw_vol(void);
extern void bt_acc_refresh_lo(u32 raw_vol);
#endif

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
    Record records[2];
    int latest = newest(records, 0);
    if (latest >= 0 && records[latest].cap < WORD(prefs, 0xb48))
        WORD(prefs, 0xb48) = records[latest].cap;
    u32 cap = WORD(prefs, 0xb48);
    if (cap > 256u)
        cap = 256u;
    g_vol_limit_cap = 0x80000000u | cap;
#ifdef VOL_LIMIT_WITH_BT_ACC
    bt_acc_refresh_lo(bt_acc_current_raw_vol());
#endif
    return result;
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
    u32 maximum = CALL(FW_A_00075EFC, int (*)(void))() ? 216 : 256;
    if (operation == -1) {
        CALL(FW_A_000C4574, void (*)(u8 *, int))(slider, 0);
        CALL(FW_A_000C43E8, void (*)(u8 *, int))(slider, (int)maximum);
        CALL(FW_A_000C7224, void (*)(u8 *, int, int))(slider, (int)WORD(prefs, 0xb48), 0);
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
        if (cap > maximum || !save_record(cap == maximum ? 256 : cap))
            return 0;
        u32 previous = WORD(prefs, 0xb48);
        WORD(prefs, 0xb48) = cap;
        WORD(ui, 0x184c) = cap;
        g_vol_limit_cap = 0x80000000u | cap;
#ifdef VOL_LIMIT_WITH_BT_ACC
        bt_acc_refresh_lo(bt_acc_current_raw_vol());
#endif
        u8 *audio = (u8 *)WORD(prefs, 4);
        int result = 0;
        if (audio && cap != previous)
            result = CALL(FW_A_000A4008, int (*)(u8 *, int, int, int))
                (audio, (int)WORD(audio, 0x2770), (int)WORD(audio, 0x2774), 1);
        CALL(FW_A_000397C8, void (*)(u8 *, u32, int))(ui, 0x436e746c, 0x333e);
        return result == 0;
    }
    CALL(FW_A_000C4650, void (*)(u8 *))(slider);
    return 1;
}
