#!/usr/bin/env python3
"""Deterministic multi-pass ARMv4T symbol & hook matcher: Mini 2G (1.4.1) -> Mini 1G (1.4.1).

Extracts all active hooks/edits/defsyms from scripts/build_enhanced_141.py and all
stock ROM/SDRAM/IRAM symbol references from patches/enhanced_141/**/*.{c,S,h},
then matches them against Mini 1G 1.4.1 OSOS (PP5020) without modifying any
existing workspace files.
"""

from __future__ import annotations

import argparse
import hashlib
import inspect
import json
import re
import struct
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT_DIR / "scripts"
PATCHES_DIR = ROOT_DIR / "patches" / "enhanced_141"

DEFAULT_MINI2G = ROOT_DIR / "extracted" / "stock_osos.bin"
DEFAULT_MINI1G = ROOT_DIR / "baselines" / "mini1g" / "stock_mini1g_osos.bin"
DEFAULT_OUTPUT = ROOT_DIR / "extracted" / "mini1g_symbol_map.json"


# ---------------------------------------------------------------------------
# ARMv4T decoding & masking helpers
# ---------------------------------------------------------------------------

def u32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def s32(buf: bytes, off: int) -> int:
    return struct.unpack_from("<i", buf, off)[0]


def is_arm_branch(w: int) -> bool:
    return (w >> 28) != 0xF and ((w >> 25) & 7) == 5


def branch_target(addr: int, w: int) -> int:
    imm = w & 0x00FFFFFF
    if imm & 0x00800000:
        imm -= 0x01000000
    return (addr + 8 + (imm << 2)) & 0xFFFFFFFF


def is_pc_ldr(w: int) -> bool:
    """True for LDR/LDRB Rd, [pc, #+/-imm12] (excludes cond=0xF)."""
    return (w >> 28) != 0xF and (w & 0x0E1F0000) == 0x041F0000


def pc_ldr_target(addr: int, w: int) -> int:
    imm = w & 0xFFF
    up = (w >> 23) & 1
    return addr + 8 + (imm if up else -imm)


def is_pc_ldrh(w: int) -> bool:
    """True for LDRH/LDRSB/LDRSH Rd, [pc, #+/-imm8]."""
    return (w >> 28) != 0xF and (w & 0x0E4F0090) == 0x004F0090


def pc_ldrh_target(addr: int, w: int) -> int:
    imm = ((w >> 4) & 0xF0) | (w & 0xF)
    up = (w >> 23) & 1
    return addr + 8 + (imm if up else -imm)


def is_pc_add_sub(w: int) -> bool:
    """True for ADD/SUB Rd, pc, #imm (immediate data-proc with Rn==15)."""
    return (
        (w >> 28) != 0xF
        and (w & 0x0E0F0000) == 0x020F0000
        and ((w >> 21) & 0xF) in (2, 4)
    )


def mask_arm_insn(w: int, relax_regs: bool = False) -> int:
    """Return canonical masked 32-bit instruction pattern for ARMv4T matching."""
    if is_arm_branch(w):
        return w & 0xFF000000
    if is_pc_ldr(w):
        return (w & 0xFFF00000) if relax_regs else (w & 0xFFFFF000)
    if is_pc_ldrh(w):
        return (w & 0xFFF000F0) if relax_regs else (w & 0xFFF000F0)
    if is_pc_add_sub(w):
        return (w & 0xFFF00000) if relax_regs else (w & 0xFFFFF000)
    if not relax_regs:
        return w
    cond_top = (w >> 25) & 7
    if cond_top in (0, 1):  # Data processing / misc
        if (w & 0x0FC000F0) == 0x00000090:  # MUL/MLA
            return w & 0xFFF000F0
        if (w & 0x0E000090) == 0x00000090:  # Halfword/signed load/store
            return w & 0xFFF000F0
        if cond_top == 1:  # Immediate data-proc
            return w & 0xFFF00000
        return w & 0xFFF00FF0  # Reg data-proc (keep cond, op, S, shift)
    if cond_top in (2, 3):  # Single data transfer
        if cond_top == 2:
            return w & 0xFFF00000
        return w & 0xFFF00FF0
    if cond_top == 4:  # LDM/STM (keep base/load/P/U/W, mask register list except LR/PC)
        return (w & 0xFFF0C000)
    return w


def classify_addr_region(val: int, osos_len: int) -> str:
    if 0x00010000 <= val < osos_len:
        return "ROM"
    if 0x10390000 <= val < 0x10550000:
        return "SDRAM_CACHED"
    if 0x14465000 <= val < 0x14550000:
        return "SDRAM_UNCACHED"
    if 0x40000000 <= val < 0x40020000:
        return "IRAM"
    if 0x60000000 <= val < 0x70010000:
        return "MMIO"
    return "CONST"


# ---------------------------------------------------------------------------
# Scatter table & IRAM overlay parsing
# ---------------------------------------------------------------------------

def find_scatter_table(osos: bytes) -> list[dict]:
    """Locate and parse the 20-byte ARM scatterload table via 0x10390004."""
    hits = [
        i
        for i in range(0x18000, 0x30000, 4)
        if u32(osos, i) == 0x10390004
    ]
    if not hits:
        raise RuntimeError("Could not locate scatter table (0x10390004)")
    anchor = hits[0] - 4
    start = anchor
    while start >= 0x18000:
        s, d, c, z, zd = struct.unpack_from("<5I", osos, start - 20)
        if d == 0 and s == 0 and c == 0 and z == 0 and zd == 0:
            start -= 20
            break
        if (0x40000000 <= d < 0x40020000) or (0x10000000 <= d < 0x14600000):
            start -= 20
        else:
            break

    records = []
    for idx in range(32):
        off = start + idx * 20
        src, dst, clen, zlen, zdst = struct.unpack_from("<5I", osos, off)
        if idx > 13 and dst == 0 and src == 0 and clen == 0 and zlen == 0:
            # Continue up to slot 23 since scatter tables have 4 zero slots in the middle
            if idx >= 24:
                break
        if idx >= 24 and not (0x40000000 <= dst < 0x40020000 or 0x10000000 <= dst < 0x14600000):
            break
        records.append({
            "index": idx,
            "table_off": off,
            "src_raw": src,
            "file_off": src & ~0x04000000 if (src & 0x04000000) else src,
            "dst": dst,
            "copy_len": clen,
            "zero_len": zlen,
            "zero_dst": zdst,
            "end": (zdst + zlen) & 0xFFFFFFFF if (dst or zdst) else 0,
        })
    return records


def extract_startup_metadata(osos: bytes, scatter: list[dict]) -> dict:
    total_len = u32(osos, 0xE8)
    boot_end = u32(osos, 0x2E8)
    memmap_end = u32(osos, 0x4A8)
    sdram_data_base = u32(osos, 0x4AC)
    startup_bss_end = u32(osos, 0x4B0)
    scatter_bss_rec = [r for r in scatter if 0x14460000 <= r["dst"] < 0x14500000 and r["zero_len"] > 0x10000][0]
    return {
        "osos_len": len(osos),
        "text_base": len(osos) - 4,
        "startup_patches": {
            "osos_total_len": {"offset": 0xE8, "value": total_len},
            "boot_end_marker_check": {"offset": 0x2E8, "value": boot_end},
            "memmap_end_marker": {"offset": 0x4A8, "value": memmap_end},
            "scatter_bss_zero_len": {"offset": scatter_bss_rec["table_off"] + 12, "value": scatter_bss_rec["zero_len"]},
            "startup_bss_end": {"offset": 0x4B0, "value": startup_bss_end},
        },
        "bss_base": startup_bss_end,
        "sdram_data_base": sdram_data_base,
    }


def build_iram_overlay_map(scatter2: list[dict], scatter1: list[dict]) -> list[dict]:
    """Pair IRAM scatter entries with copy_len > 0 between Mini 2G and Mini 1G."""
    ov2 = [r for r in scatter2 if 0x40000000 <= r["dst"] < 0x40020000 and r["copy_len"] > 0]
    ov1 = [r for r in scatter1 if 0x40000000 <= r["dst"] < 0x40020000 and r["copy_len"] > 0]
    pairs = []
    used1 = set()
    for r2 in ov2:
        # Match by scatter index first, checking copy_len similarity
        best = None
        for r1 in ov1:
            if r1["index"] in used1:
                continue
            if r1["index"] == r2["index"]:
                best = r1
                break
        if best is not None:
            used1.add(best["index"])
            pairs.append({"r2": r2, "r1": best})
    return pairs


# ---------------------------------------------------------------------------
# Source extraction (build_enhanced_141.py + patches/enhanced_141/**/*.{c,S,h})
# ---------------------------------------------------------------------------

def collect_builder_specs() -> tuple[list, dict]:
    """Instantiate all 40 canonical FeatureSpecs + display_opts from build_enhanced_141."""
    if str(SCRIPTS_DIR) not in sys.path:
        sys.path.insert(0, str(SCRIPTS_DIR))
    import build_enhanced_141 as b  # noqa: E402

    feature_names = [f.strip() for f in b.DEFAULT_FEATURES.split(",") if f.strip()]
    feature_set = set(feature_names)
    has_display_opts = (
        "album_view" in feature_set
        or "menu_scroll" in feature_set
        or "hold_menu" in feature_set
    )

    # Exact canonical wiring matching main() in build_enhanced_141.py
    def instantiate(name: str):
        if name == "gapless":
            return b.build_gapless_feature(
                with_letters=("letters_scroll" in feature_set),
                with_sleep_eot=("sleep_eot" in feature_set),
            )
        if name == "artists_comp":
            return b.build_artists_comp_feature(with_media_filter=("media_filter" in feature_set))
        if name == "media_filter":
            return b.build_media_filter_feature(with_artists_comp=("artists_comp" in feature_set))
        if name == "volume_limit":
            return b.build_volume_limit_feature(
                with_iem_audio=("iem_audio" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
            )
        if name == "np_actions":
            return b.build_np_actions_feature(
                with_otg=("otg_actions" in feature_set),
                with_media_actions=("media_actions" in feature_set),
                with_media_restart=("media_restart" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
            )
        if name == "otg_actions":
            return b.build_otg_actions_feature(with_media_actions=("media_actions" in feature_set))
        if name == "alarm_light":
            return b.build_alarm_light_feature(
                with_media_actions=("media_actions" in feature_set),
                with_skip_guard=True,
            )
        if name == "media_actions":
            return b.build_media_actions_feature(
                with_otg=("otg_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_skip_guard=True,
            )
        if name == "skip_guard":
            return b.build_skip_guard_feature(
                with_media_actions=("media_actions" in feature_set),
                with_alarm_light=("alarm_light" in feature_set),
                with_header_battery=True,
            )
        if name == "about_battery":
            return b.build_about_battery_feature(with_header_battery=("header_battery" in feature_set))
        if name in ("header_battery", "jack_resume", "hw_tone", "artist_chrono", "iem_audio", "bt_accessory"):
            fn = b.FEATURE_REGISTRY[name]
            sig = inspect.signature(fn)
            kw = {p: True for p in sig.parameters}
            return fn(**kw)
        if name == "letters_scroll":
            return b.build_letters_scroll_feature(
                with_discs=("disc_headings" in feature_set),
                with_hotpaths=("scroll_hotpaths" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
            )
        if name == "disc_headings":
            return b.build_disc_headings_feature(
                with_i18n=("i18n" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
            )
        if name == "pomodoro":
            return b.build_pomodoro_feature(
                with_alarm_pattern=("alarm_pattern" in feature_set),
                with_i18n=("i18n" in feature_set),
            )
        if name == "play_next":
            return b.build_play_next_feature(
                with_gapless=("gapless" in feature_set),
                with_media_filter=("media_filter" in feature_set),
                with_queue_actions=("queue_actions" in feature_set),
                with_browse_actions=("browse_actions" in feature_set),
                with_artist_chrono=("artist_chrono" in feature_set),
                with_browse_backstack=("browse_backstack" in feature_set),
                with_up_next=("up_next" in feature_set),
                with_playlist_actions=("playlist_actions" in feature_set),
            )
        if name == "up_next":
            return b.build_up_next_feature(with_gapless=("gapless" in feature_set))
        if name == "sleep_eot":
            return b.build_sleep_eot_feature(
                with_gapless=("gapless" in feature_set),
                with_bt_accessory=("bt_accessory" in feature_set),
            )
        return b.FEATURE_REGISTRY[name]()

    specs = [instantiate(n) for n in feature_names]
    if has_display_opts:
        specs.append(
            b.build_display_opts_feature(
                with_album_view=True,
                with_menu_scroll=True,
                with_hold_menu=True,
                with_bt_accessory=True,
                with_iem_audio=True,
                with_artist_chrono=True,
                with_hw_tone=True,
                with_jack_resume=True,
                with_header_battery=True,
                with_skip_guard=True,
                with_media_actions=True,
                with_alarm_light=True,
            )
        )

    meta = {
        "default_features": feature_names,
        "album_view_spans": [list(s) for s in b.ALBUM_VIEW_SPANS],
        "pixo_root_2g": b.PIXO_ROOT,
        "pixo_data_base_2g": b.PIXO_DATA_BASE,
        "pixo_locale_sizes_off_2g": b.PIXO_LOCALE_SIZES_OFF,
        "pixo_locale_4cc_off_2g": b.PIXO_LOCALE_4CC_OFF,
        "pixo_locale_roots_off_2g": b.PIXO_LOCALE_ROOTS_OFF,
    }
    return specs, meta


def extract_patch_source_symbols(osos2_len: int) -> dict[int, dict]:
    """Scan patches/enhanced_141/**/*.{c,S,h} for all ROM, SDRAM, and IRAM symbols."""
    non_address_consts = {
        0x00FFFFFF, 0x007FFFFF, 0x00FFFF00, 0x00FF0000, 0x000FFFFF, 0x000F0000,
        0x0007FFFF, 0x001FFFFF, 0x003FFFFF, 0x00390000, 0x0033EC3C, 0x0033EC40,
        0x00040083, 0x00081201, 0x0010FFFF, 0x001FFFFE, 0x00200000,
    }
    low_rom_addrs = {0x000000EC, 0x00000348, 0x0001BACC}
    def_re = re.compile(r"^\s*#define\s+([A-Za-z0-9_]+)\s+(?:\([^)]+\)\s*)?0[xX]([0-9a-fA-F]+)[uUlL]*")
    hex_re = re.compile(r"\b0[xX]([0-9a-fA-F]{2,8})[uUlL]*\b")

    symbols: dict[int, dict] = {}
    for p in sorted(PATCHES_DIR.rglob("*")):
        if p.suffix not in (".c", ".S", ".h"):
            continue
        if p.name in ("sort_prefix.h", "letter_map.h", "linker.ld"):
            continue
        txt = p.read_text(encoding="utf-8", errors="ignore")
        # Replace block comments with spaces preserving newlines
        no_blk = re.sub(r"/\*.*?\*/", lambda m: "\n" * m.group(0).count("\n"), txt, flags=re.S)
        rel_path = str(p.relative_to(PATCHES_DIR))
        feature_dir = rel_path.split("/")[0]

        for lineno, line in enumerate(no_blk.splitlines(), 1):
            clean = line.split("//")[0]
            if p.suffix == ".S":
                clean = clean.split("@")[0]
            stripped = clean.strip()
            if not stripped:
                continue

            macro_match = def_re.match(stripped)
            macro_name = macro_match.group(1) if macro_match else None

            for m in hex_re.finditer(stripped):
                val = int(m.group(1), 16)
                if val in non_address_consts:
                    continue
                if 0x00020000 <= val < osos2_len:
                    region = "ROM"
                elif val in low_rom_addrs:
                    region = "ROM"
                elif 0x10390000 <= val < 0x10550000:
                    region = "SDRAM_CACHED"
                elif 0x14465000 <= val < 0x14550000:
                    region = "SDRAM_UNCACHED"
                elif 0x40000000 <= val < 0x40020000:
                    region = "IRAM"
                else:
                    continue

                # Skip non-address power-of-2 sizes unless explicitly macro/call/ptr
                if region == "ROM" and (val & (val - 1)) == 0 and not any(
                    tok in stripped for tok in ("CALL(", "FN(", "#define FW_", "#define ADDR_", ".word", "bl ", "b ")
                ):
                    continue

                entry = symbols.setdefault(
                    val,
                    {
                        "addr_2g": f"0x{val:08X}",
                        "addr_2g_int": val,
                        "region": region,
                        "names": set(),
                        "features": set(),
                        "refs": [],
                    },
                )
                if macro_name and int(macro_match.group(2), 16) == val:
                    entry["names"].add(macro_name)
                entry["features"].add(feature_dir)
                if len(entry["refs"]) < 8:
                    entry["refs"].append(f"{rel_path}:{lineno}")

    return symbols


# ---------------------------------------------------------------------------
# Multi-pass ARMv4T Matcher
# ---------------------------------------------------------------------------

class Mini1GMatcher:
    def __init__(self, osos2: bytes, osos1: bytes) -> None:
        self.osos2 = osos2
        self.osos1 = osos1
        self.len2 = len(osos2)
        self.len1 = len(osos1)

        self.scatter2 = find_scatter_table(osos2)
        self.scatter1 = find_scatter_table(osos1)
        self.overlay_pairs = build_iram_overlay_map(self.scatter2, self.scatter1)

        # Code boundary: 0x000000..0x164400 (executable ARM code + inline literal pools)
        self.code_end2 = 0x164400
        self.code_end1 = 0x164400

        self.w2 = [u32(osos2, o) for o in range(0, self.code_end2, 4)]
        self.w1 = [u32(osos1, o) for o in range(0, self.code_end1, 4)]
        self.m1_strict = [mask_arm_insn(w, relax_regs=False) for w in self.w1]
        self.m1_relax = [mask_arm_insn(w, relax_regs=True) for w in self.w1]

        # 4-instruction masked signature index for Mini 1G
        self.idx4_strict: dict[tuple[int, int, int, int], list[int]] = defaultdict(list)
        self.idx4_relax: dict[tuple[int, int, int, int], list[int]] = defaultdict(list)
        for i in range(len(self.m1_strict) - 3):
            k_s = (self.m1_strict[i], self.m1_strict[i + 1], self.m1_strict[i + 2], self.m1_strict[i + 3])
            self.idx4_strict[k_s].append(i)
            k_r = (self.m1_relax[i], self.m1_relax[i + 1], self.m1_relax[i + 2], self.m1_relax[i + 3])
            self.idx4_relax[k_r].append(i)

        # Build B/BL caller graphs
        self.callers2: dict[int, list[int]] = defaultdict(list)
        self.callers1: dict[int, list[int]] = defaultdict(list)
        for idx, w in enumerate(self.w2):
            if is_arm_branch(w):
                self.callers2[branch_target(idx * 4, w)].append(idx * 4)
        for idx, w in enumerate(self.w1):
            if is_arm_branch(w):
                self.callers1[branch_target(idx * 4, w)].append(idx * 4)

        # Build PC-relative literal pool reference indexes & literal-pool location sets
        self.lit_refs2: dict[int, list[tuple[int, int]]] = defaultdict(list)  # val -> [(insn_off, lit_off)]
        self.lit_pool_locs2: set[int] = set()
        self.lit_pool_locs1: set[int] = set()
        for idx, w in enumerate(self.w2):
            off = idx * 4
            if is_pc_ldr(w):
                lo = pc_ldr_target(off, w)
                if 0 <= lo <= self.code_end2 - 4 and (lo & 3) == 0:
                    self.lit_refs2[u32(osos2, lo)].append((off, lo))
                    self.lit_pool_locs2.add(lo)
        for idx, w in enumerate(self.w1):
            off = idx * 4
            if is_pc_ldr(w):
                lo = pc_ldr_target(off, w)
                if 0 <= lo <= self.code_end1 - 4 and (lo & 3) == 0:
                    self.lit_pool_locs1.add(lo)

        # Overlay slices & IRAM VMA maps
        self.ov_file2iram_2: list[tuple[int, int, int]] = []
        self.ov_file2iram_1: list[tuple[int, int, int]] = []
        for pair in self.overlay_pairs:
            r2, r1 = pair["r2"], pair["r1"]
            self.ov_file2iram_2.append((r2["file_off"], r2["file_off"] + r2["copy_len"], r2["dst"]))
            self.ov_file2iram_1.append((r1["file_off"], r1["file_off"] + r1["copy_len"], r1["dst"]))

        # Known anchor mappings (2G ROM off -> 1G ROM off) + literal mappings (2G val -> 1G val)
        self.rom_map: dict[int, dict] = {}
        self.lit_votes: dict[int, Counter] = defaultdict(Counter)
        self.rom_votes: dict[int, Counter] = defaultdict(Counter)

    def insn_equal_semantic(self, w2: int, w1: int, off2: int, off1: int, relax_regs: bool = False) -> tuple[bool, int]:
        """Compare two instructions, checking literal pool constants when PC-relative."""
        if mask_arm_insn(w2, relax_regs=relax_regs) != mask_arm_insn(w1, relax_regs=relax_regs):
            return False, 0
        if is_pc_ldr(w2):
            lo2 = pc_ldr_target(off2, w2)
            lo1 = pc_ldr_target(off1, w1)
            if not (0 <= lo2 <= self.len2 - 4 and 0 <= lo1 <= self.len1 - 4):
                return False, 0
            v2 = u32(self.osos2, lo2)
            v1 = u32(self.osos1, lo1)
            r2 = classify_addr_region(v2, self.len2)
            r1 = classify_addr_region(v1, self.len1)
            if r2 != r1:
                return False, 0
            if r2 == "CONST":
                if v2 != v1:
                    return False, 0
                return True, 3  # Strong literal constant match
            return True, 1
        return True, 1

    def score_window(self, off2: int, off1: int, radius: int = 14, relax_regs: bool = False) -> dict:
        """Score how well code around off2 matches code around off1."""
        i2_center = off2 // 4
        i1_center = off1 // 4
        if i2_center < 0 or i2_center >= len(self.w2) or i1_center < 0 or i1_center >= len(self.w1):
            return {"score": 0, "run": 0, "left": 0, "right": 0, "const_hits": 0, "reg_exact": False}

        ok_c, bonus_c = self.insn_equal_semantic(self.w2[i2_center], self.w1[i1_center], off2, off1, relax_regs)
        if not ok_c:
            return {"score": 0, "run": 0, "left": 0, "right": 0, "const_hits": 0, "reg_exact": False}

        score = bonus_c
        const_hits = 1 if bonus_c >= 3 else 0
        reg_exact = (mask_arm_insn(self.w2[i2_center], False) == mask_arm_insn(self.w1[i1_center], False))

        left = 0
        for d in range(1, radius + 1):
            i2, i1 = i2_center - d, i1_center - d
            if i2 < 0 or i1 < 0:
                break
            ok, b = self.insn_equal_semantic(self.w2[i2], self.w1[i1], i2 * 4, i1 * 4, relax_regs)
            if not ok:
                break
            left += 1
            score += b
            if b >= 3:
                const_hits += 1
            if mask_arm_insn(self.w2[i2], False) != mask_arm_insn(self.w1[i1], False):
                reg_exact = False

        right = 0
        for d in range(1, radius + 1):
            i2, i1 = i2_center + d, i1_center + d
            if i2 >= len(self.w2) or i1 >= len(self.w1):
                break
            ok, b = self.insn_equal_semantic(self.w2[i2], self.w1[i1], i2 * 4, i1 * 4, relax_regs)
            if not ok:
                break
            right += 1
            score += b
            if b >= 3:
                const_hits += 1
            if mask_arm_insn(self.w2[i2], False) != mask_arm_insn(self.w1[i1], False):
                reg_exact = False

        return {
            "off1": off1,
            "run": 1 + left + right,
            "left": left,
            "right": right,
            "score": score,
            "const_hits": const_hits,
            "reg_exact": reg_exact,
        }

    def match_code_site(self, off2: int, allow_relax: bool = True) -> dict | None:
        """Find best Mini 1G code offset matching Mini 2G off2 via Pass 1 seed index."""
        if off2 < 0 or off2 >= self.code_end2 or (off2 & 3) != 0:
            return None
        i2 = off2 // 4
        # Try strict 4-insn seeds sliding across [i2 - 8, i2 + 5]
        cand_set: set[int] = set()
        for seed_rel in range(-8, 6):
            s = i2 + seed_rel
            if s < 0 or s + 3 >= len(self.w2):
                continue
            key = (
                mask_arm_insn(self.w2[s], False),
                mask_arm_insn(self.w2[s + 1], False),
                mask_arm_insn(self.w2[s + 2], False),
                mask_arm_insn(self.w2[s + 3], False),
            )
            hits = self.idx4_strict.get(key)
            if hits and len(hits) <= 64:
                for h in hits:
                    cand_i1 = h - seed_rel
                    if 0 <= cand_i1 < len(self.w1):
                        cand_set.add(cand_i1 * 4)

        results = []
        for c1 in cand_set:
            sc = self.score_window(off2, c1, radius=16, relax_regs=False)
            if sc["run"] >= 4:
                results.append(sc)

        if not results and allow_relax:
            cand_relax: set[int] = set()
            for seed_rel in range(-6, 4):
                s = i2 + seed_rel
                if s < 0 or s + 3 >= len(self.w2):
                    continue
                key = (
                    mask_arm_insn(self.w2[s], True),
                    mask_arm_insn(self.w2[s + 1], True),
                    mask_arm_insn(self.w2[s + 2], True),
                    mask_arm_insn(self.w2[s + 3], True),
                )
                hits = self.idx4_relax.get(key)
                if hits and len(hits) <= 48:
                    for h in hits:
                        cand_i1 = h - seed_rel
                        if 0 <= cand_i1 < len(self.w1):
                            cand_relax.add(cand_i1 * 4)
            for c1 in cand_relax:
                sc = self.score_window(off2, c1, radius=14, relax_regs=True)
                if sc["run"] >= 5:
                    results.append(sc)

        if not results:
            return None

        # Rank by (score, run, -abs(off1 - off2))
        results.sort(key=lambda r: (r["score"], r["run"], -abs(r["off1"] - off2)), reverse=True)
        best = results[0]
        # Disambiguate ties via caller match if multiple share the top score
        tied = [r for r in results if r["score"] == best["score"] and r["run"] == best["run"]]
        if len(tied) > 1:
            # Score tied candidates by caller similarity
            callers2 = self.callers2.get(off2, [])
            best_caller_score = -1
            caller_picked = None
            for r in tied:
                callers1 = self.callers1.get(r["off1"], [])
                c_score = 0
                if abs(len(callers1) - len(callers2)) == 0 and len(callers2) > 0:
                    c_score += 1
                for c2 in callers2[:6]:
                    for c1 in callers1[:6]:
                        if abs((c1 - c2) - (r["off1"] - off2)) < 0x1000:
                            sc_c = self.score_window(c2, c1, radius=6, relax_regs=False)
                            if sc_c["run"] >= 4:
                                c_score += sc_c["run"]
                if c_score > best_caller_score:
                    best_caller_score = c_score
                    caller_picked = r
            if caller_picked is not None and best_caller_score > 0:
                best = caller_picked
            best["ambiguous_count"] = len(tied)
            best["caller_disambiguated"] = (best_caller_score > 0)
        else:
            best["ambiguous_count"] = 1
            best["caller_disambiguated"] = False
        return best

    def harvest_from_pair(self, off2: int, off1: int, left: int, right: int) -> None:
        """Harvest callee B/BL targets and literal-pool constants across aligned run."""
        for d in range(-left, right + 1):
            a2 = off2 + 4 * d
            a1 = off1 + 4 * d
            w2 = self.w2[a2 // 4]
            w1 = self.w1[a1 // 4]
            if is_arm_branch(w2) and is_arm_branch(w1) and (w2 >> 24) == (w1 >> 24):
                t2 = branch_target(a2, w2)
                t1 = branch_target(a1, w1)
                if 0 < t2 < self.code_end2 and 0 < t1 < self.code_end1:
                    self.rom_votes[t2][t1] += 1
            if is_pc_ldr(w2) and is_pc_ldr(w1) and (w2 & 0xFFFFF000) == (w1 & 0xFFFFF000):
                lo2 = pc_ldr_target(a2, w2)
                lo1 = pc_ldr_target(a1, w1)
                if 0 <= lo2 <= self.len2 - 4 and 0 <= lo1 <= self.len1 - 4:
                    v2 = u32(self.osos2, lo2)
                    v1 = u32(self.osos1, lo1)
                    r2 = classify_addr_region(v2, self.len2)
                    r1 = classify_addr_region(v1, self.len1)
                    if r2 == r1 and r2 in ("ROM", "SDRAM_CACHED", "SDRAM_UNCACHED", "IRAM"):
                        self.lit_votes[v2][v1] += 1

    def match_overlay_site(self, off2: int) -> dict | None:
        """Match file offsets inside IRAM scatter overlays."""
        for pair in self.overlay_pairs:
            r2, r1 = pair["r2"], pair["r1"]
            if r2["file_off"] <= off2 < r2["file_off"] + r2["copy_len"]:
                rel = off2 - r2["file_off"]
                # Search nearby within overlay [r1["file_off"] .. +copy_len]
                best = None
                ov_len1 = r1["copy_len"]
                for cand_rel in range(0, ov_len1 - 16, 4):
                    a1 = r1["file_off"] + cand_rel
                    # Check 4-word masked match
                    run = 0
                    for k in range(-3, 8):
                        p2 = off2 + 4 * k
                        p1 = a1 + 4 * k
                        if not (r2["file_off"] <= p2 < r2["file_off"] + r2["copy_len"]):
                            continue
                        if not (r1["file_off"] <= p1 < r1["file_off"] + r1["copy_len"]):
                            continue
                        if mask_arm_insn(u32(self.osos2, p2)) == mask_arm_insn(u32(self.osos1, p1)):
                            run += 1
                        else:
                            if k in (0, 1):
                                run = -999
                                break
                    if run >= 6:
                        score = (run, -abs(cand_rel - rel))
                        if best is None or score > best[0]:
                            best = (score, a1, r1["dst"] + cand_rel, r2["dst"] + rel, run)
                if best is not None:
                    return {
                        "off1": best[1],
                        "iram_2g": best[3],
                        "iram_1g": best[2],
                        "run": best[4],
                        "overlay_index": r2["index"],
                    }
        return None

    def run(self, specs: list, src_symbols: dict[int, dict]) -> dict:
        # Collect all unique ROM/data addresses to resolve
        hook_records = []
        seen_hooks = {}
        all_defsyms: dict[str, int] = {}

        for sp in specs:
            for k, v in sp.defsyms.items():
                all_defsyms[k] = v
            for h in sp.branch_hooks:
                key = ("branch_hook", h.offset)
                rec = seen_hooks.setdefault(key, {
                    "kind": "branch_hook",
                    "offset_2g": h.offset,
                    "expected_2g": h.expected,
                    "mnemonic": h.mnemonic,
                    "symbols": [],
                    "features": [],
                })
                rec["symbols"].append(h.symbol)
                rec["features"].append(sp.name)
            for h in sp.overlay_jumps:
                key = ("overlay_jump", h.offset)
                rec = seen_hooks.setdefault(key, {
                    "kind": "overlay_jump",
                    "offset_2g": h.offset,
                    "expected_2g": [h.expected_w0, h.expected_w1],
                    "symbols": [],
                    "features": [],
                })
                rec["symbols"].append(h.symbol)
                rec["features"].append(sp.name)
            for h in sp.inline_blocks:
                key = ("inline_block", h.offset)
                rec = seen_hooks.setdefault(key, {
                    "kind": "inline_block",
                    "offset_2g": h.offset,
                    "expected_2g": list(h.expected_words),
                    "asm_path": str(h.asm_path.relative_to(ROOT_DIR)),
                    "symbols": [h.asm_path.stem],
                    "features": [],
                })
                rec["features"].append(sp.name)
            for h in sp.insn_edits:
                key = ("insn_edit", h.offset)
                rec = seen_hooks.setdefault(key, {
                    "kind": "insn_edit",
                    "offset_2g": h.offset,
                    "expected_2g": h.expected,
                    "asm_line": h.asm_line,
                    "symbols": [],
                    "features": [],
                })
                rec["features"].append(sp.name)
            for h in sp.ptr_edits:
                key = ("ptr_edit", h.offset)
                rec = seen_hooks.setdefault(key, {
                    "kind": "ptr_edit",
                    "offset_2g": h.offset,
                    "expected_2g": h.expected,
                    "symbols": [],
                    "features": [],
                })
                rec["symbols"].append(h.symbol)
                rec["features"].append(sp.name)
            for h in sp.rel_vtable_edits:
                key = ("rel_vtable_edit", h.offset)
                rec = seen_hooks.setdefault(key, {
                    "kind": "rel_vtable_edit",
                    "offset_2g": h.offset,
                    "vtable_base_2g": h.vtable_base,
                    "expected_2g": h.expected,
                    "symbols": [],
                    "features": [],
                })
                rec["symbols"].append(h.symbol)
                rec["features"].append(sp.name)

        hook_records = sorted(seen_hooks.values(), key=lambda r: (r["offset_2g"], r["kind"]))

        def is_rel32_vtable(val: int, names: set[str]) -> bool:
            if not (0x020900 <= val < 0x038000 or any("VTABLE" in n for n in names)):
                return False
            valid = 0
            for slot_off in range(0, 24, 4):
                tgt = (val + s32(self.osos2, val + slot_off)) & 0xFFFFFFFF
                if (0x1000 <= tgt < self.code_end2 and (tgt & 3) == 0) or (0x40000000 <= tgt < 0x40020000):
                    valid += 1
            return valid >= 3

        vtable_addrs2: set[int] = set()
        for val, info in src_symbols.items():
            if info["region"] == "ROM" and (val & 3) == 0 and is_rel32_vtable(val, info["names"]):
                vtable_addrs2.add(val)

        # Gather all code addresses we want resolved (excluding rel32 vtables)
        rom_targets: set[int] = set()
        for r in hook_records:
            if r["kind"] in ("branch_hook", "inline_block", "insn_edit"):
                rom_targets.add(r["offset_2g"])
        for val, info in src_symbols.items():
            if info["region"] == "ROM" and val < self.code_end2 and (val & 3) == 0 and val not in vtable_addrs2:
                rom_targets.add(val)
        for v in all_defsyms.values():
            if v < self.code_end2 and (v & 3) == 0 and v not in vtable_addrs2:
                rom_targets.add(v)

        # ---- Pass 1: Window signature matching ----
        for addr2 in sorted(rom_targets):
            m = self.match_code_site(addr2, allow_relax=False)
            if m and m["run"] >= 5 and (m["ambiguous_count"] == 1 or m["caller_disambiguated"]):
                self.rom_map[addr2] = {
                    "addr_1g": m["off1"],
                    "method": "pass1_window",
                    "confidence": "high" if m["run"] >= 8 else "medium",
                    "run": m["run"],
                    "score": m["score"],
                    "reg_exact": m["reg_exact"],
                    "ambiguous_count": m["ambiguous_count"],
                }
                self.harvest_from_pair(addr2, m["off1"], m["left"], m["right"])

        # ---- Pass 2: Call-graph propagation + caller matching for short targets ----
        for _ in range(3):
            progressed = False
            # Vote propagation from Pass 1 harvested callees
            for t2, counter in list(self.rom_votes.items()):
                if t2 in self.rom_map or not counter:
                    continue
                top_t1, cnt = counter.most_common(1)[0]
                if len(counter) == 1 or cnt >= 2 * counter.most_common(2)[1][1]:
                    sc = self.score_window(t2, top_t1, radius=10, relax_regs=False)
                    if sc["run"] >= 2:
                        self.rom_map[t2] = {
                            "addr_1g": top_t1,
                            "method": "pass2_callee_prop",
                            "confidence": "high" if sc["run"] >= 4 or cnt >= 2 else "medium",
                            "run": sc["run"],
                            "score": sc["score"],
                            "reg_exact": sc["reg_exact"],
                            "ambiguous_count": 1,
                        }
                        self.harvest_from_pair(t2, top_t1, sc["left"], sc["right"])
                        progressed = True

            # Reverse caller lookup for any unmatched rom_targets
            for addr2 in sorted(rom_targets):
                if addr2 in self.rom_map:
                    continue
                callers2 = self.callers2.get(addr2, [])
                cand_votes: Counter = Counter()
                for c2 in callers2[:12]:
                    cm = self.match_code_site(c2, allow_relax=False)
                    if cm and cm["run"] >= 6 and (cm["ambiguous_count"] == 1 or cm["caller_disambiguated"]):
                        w1 = self.w1[cm["off1"] // 4]
                        if is_arm_branch(w1):
                            t1 = branch_target(cm["off1"], w1)
                            cand_votes[t1] += 1
                if cand_votes:
                    top_t1, cnt = cand_votes.most_common(1)[0]
                    if len(cand_votes) == 1 or cnt > cand_votes.most_common(2)[1][1]:
                        sc = self.score_window(addr2, top_t1, radius=10, relax_regs=False)
                        if sc["run"] >= 1:
                            self.rom_map[addr2] = {
                                "addr_1g": top_t1,
                                "method": "pass2_caller_prop",
                                "confidence": "high" if cnt >= 2 or sc["run"] >= 3 else "medium",
                                "run": sc["run"],
                                "score": sc["score"],
                                "reg_exact": sc["reg_exact"],
                                "ambiguous_count": 1,
                            }
                            self.harvest_from_pair(addr2, top_t1, sc["left"], sc["right"])
                            progressed = True
            if not progressed:
                break

        # Also attempt Pass 1 with relaxed registers or smaller unambiguous runs (>=4) for remaining targets
        for addr2 in sorted(rom_targets):
            if addr2 in self.rom_map:
                continue
            m = self.match_code_site(addr2, allow_relax=True)
            if m and (m["ambiguous_count"] == 1 or m["caller_disambiguated"]):
                self.rom_map[addr2] = {
                    "addr_1g": m["off1"],
                    "method": "pass1_relaxed" if not m["reg_exact"] else "pass1_short",
                    "confidence": "medium" if m["run"] >= 6 else "low",
                    "run": m["run"],
                    "score": m["score"],
                    "reg_exact": m["reg_exact"],
                    "ambiguous_count": m["ambiguous_count"],
                }
                self.harvest_from_pair(addr2, m["off1"], m["left"], m["right"])

        # ---- Pass 3: Literal-pool data/SDRAM/IRAM resolution ----
        # For every patch literal (SDRAM, ROM data, IRAM) without votes yet, match its PC-rel LDR code site!
        needed_lits: set[int] = set()
        for val, info in src_symbols.items():
            if info["region"] in ("SDRAM_CACHED", "SDRAM_UNCACHED", "IRAM") or (
                info["region"] == "ROM" and val >= self.code_end2
            ):
                needed_lits.add(val)
        for r in hook_records:
            if r["kind"] == "ptr_edit":
                needed_lits.add(r["expected_2g"])
                # Also map the ptr_edit's own offset if it sits in code/literal pool!
                if r["offset_2g"] < self.code_end2:
                    needed_lits.add(r["offset_2g"])

        for val in sorted(needed_lits):
            for insn_off2, _lit_off2 in self.lit_refs2.get(val, [])[:8]:
                m = self.rom_map.get(insn_off2)
                if m is None:
                    mc = self.match_code_site(insn_off2, allow_relax=False)
                    if mc and mc["run"] >= 5 and (mc["ambiguous_count"] == 1 or mc["caller_disambiguated"]):
                        off1 = mc["off1"]
                    else:
                        continue
                else:
                    off1 = m["addr_1g"]
                w2 = self.w2[insn_off2 // 4]
                w1 = self.w1[off1 // 4]
                if is_pc_ldr(w2) and is_pc_ldr(w1):
                    lo1 = pc_ldr_target(off1, w1)
                    if 0 <= lo1 <= self.len1 - 4:
                        v1 = u32(self.osos1, lo1)
                        if classify_addr_region(val, self.len2) == classify_addr_region(v1, self.len1):
                            self.lit_votes[val][v1] += 1

        # Also map IRAM overlays via scatter pairs directly (for overlay symbols & hooks)
        iram_map: dict[int, dict] = {}
        for pair in self.overlay_pairs:
            r2, r1 = pair["r2"], pair["r1"]
            # Check source IRAM literals inside this overlay range
            for val, info in src_symbols.items():
                if info["region"] != "IRAM":
                    continue
                if val == 0x40000000:
                    iram_map[val] = {"addr_1g": 0x40000000, "method": "iram_base", "confidence": "high"}
                elif r2["dst"] <= val < r2["dst"] + r2["copy_len"] + r2["zero_len"]:
                    rel = val - r2["dst"]
                    if rel < r2["copy_len"]:
                        om = self.match_overlay_site(r2["file_off"] + rel)
                        if om:
                            iram_map[val] = {
                                "addr_1g": om["iram_1g"],
                                "method": "overlay_match",
                                "confidence": "high",
                            }
                    else:
                        # Zero-region symbol (like 0x4001DEAC -> 0x40017E8C): check literal pool refs!
                        if self.lit_votes.get(val):
                            top1, _ = self.lit_votes[val].most_common(1)[0]
                            iram_map[val] = {"addr_1g": top1, "method": "lit_pool_match", "confidence": "high"}
                elif val == 0x4000C68C:
                    # AAC decoder obj in scatter[8] or scatter[9]
                    if self.lit_votes.get(val):
                        top1, _ = self.lit_votes[val].most_common(1)[0]
                        iram_map[val] = {"addr_1g": top1, "method": "lit_pool_match", "confidence": "high"}

        # For any IRAM literal still unmapped, check lit_votes
        for val, info in src_symbols.items():
            if info["region"] == "IRAM" and val not in iram_map and self.lit_votes.get(val):
                top1, cnt = self.lit_votes[val].most_common(1)[0]
                iram_map[val] = {"addr_1g": top1, "method": "lit_pool_match", "confidence": "high" if cnt >= 2 else "medium"}

        # ---- Pass 4: Vtable, PtrEdit, RelVtableEdit, & Hook Classification ----
        vtable_cache: dict[int, int] = {}

        def resolve_code_on_demand(addr2: int) -> int | None:
            if addr2 in self.rom_map:
                return self.rom_map[addr2]["addr_1g"]
            m = self.match_code_site(addr2, allow_relax=False)
            if m and m["run"] >= 5 and (m["ambiguous_count"] == 1 or m["caller_disambiguated"]):
                self.rom_map[addr2] = {
                    "addr_1g": m["off1"],
                    "method": "pass1_ondemand",
                    "confidence": "high" if m["run"] >= 8 else "medium",
                    "run": m["run"],
                    "score": m["score"],
                    "reg_exact": m["reg_exact"],
                    "ambiguous_count": m["ambiguous_count"],
                }
                return m["off1"]
            return None

        def resolve_vtable(vt2: int) -> int | None:
            if vt2 in vtable_cache:
                return vtable_cache[vt2]
            mapped_slots = []
            for slot_off in range(0, 0x100, 4):
                rel2 = s32(self.osos2, vt2 + slot_off)
                tgt2 = (vt2 + rel2) & 0xFFFFFFFF
                if 0x1000 <= tgt2 < self.code_end2 and (tgt2 & 3) == 0:
                    tgt1 = resolve_code_on_demand(tgt2)
                    if tgt1 is not None:
                        mapped_slots.append((slot_off, tgt1))
                        if len(mapped_slots) >= 6:
                            break
            if len(mapped_slots) < 2:
                return None
            s0_off, t0_1g = mapped_slots[0]
            candidates = []
            for vt1 in range(max(0x10000, vt2 - 0x4000), min(0x190000, vt2 + 0x4000), 4):
                if (vt1 + s32(self.osos1, vt1 + s0_off)) & 0xFFFFFFFF != t0_1g:
                    continue
                if all((vt1 + s32(self.osos1, vt1 + soff)) & 0xFFFFFFFF == t1 for soff, t1 in mapped_slots[1:]):
                    candidates.append(vt1)
            if len(candidates) == 1:
                vtable_cache[vt2] = candidates[0]
                return candidates[0]
            if candidates:
                candidates.sort(key=lambda c: abs(c - vt2))
                vtable_cache[vt2] = candidates[0]
                return candidates[0]
            return None

        def is_prologue_push(w: int) -> bool:
            return (w & 0xFFFF4000) == 0xE92D4000

        def is_return_or_tail(w: int) -> bool:
            return (
                (w & 0xFFFF8000) == 0xE8BD8000  # pop {..., pc}
                or w == 0xE1A0F00E              # mov pc, lr
                or w == 0xE12FFF1E              # bx lr
                or (w & 0xFF000000) == 0xEA000000  # unconditional b
                or w == 0xE49DF004              # pop {pc}
            )

        # Resolve PtrEdits & RelVtableEdits & OverlayJumps & classify all hooks
        for r in hook_records:
            kind = r["kind"]
            off2 = r["offset_2g"]
            r["features"] = sorted(set(r["features"]))
            r["symbols"] = sorted(set(r["symbols"]))

            if kind in ("branch_hook", "inline_block", "insn_edit"):
                m = self.rom_map.get(off2)
                if m is None:
                    r["offset_1g"] = None
                    r["classification"] = "UNMATCHED"
                    r["confidence"] = "none"
                    r["method"] = "unmatched"
                    continue
                off1 = m["addr_1g"]
                r["offset_1g"] = off1
                r["confidence"] = m["confidence"]
                r["method"] = m["method"]
                r["run"] = m["run"]

                # Verify exact instruction match & in-function +/-3 reg liveness
                if kind in ("branch_hook", "insn_edit"):
                    exp2 = r["expected_2g"]
                    w1 = u32(self.osos1, off1)
                    r["actual_1g"] = w1
                    liveness_ok = True
                    # Walk backward up to 3 instructions, stopping at prologue or prior return/literal pool
                    if not is_prologue_push(exp2):
                        for d in range(1, 4):
                            p2, p1 = off2 - 4 * d, off1 - 4 * d
                            if p2 < 0 or p1 < 0 or p2 in self.lit_pool_locs2 or p1 in self.lit_pool_locs1:
                                break
                            iw2, iw1 = u32(self.osos2, p2), u32(self.osos1, p1)
                            if is_return_or_tail(iw2):
                                break
                            ok_i, _ = self.insn_equal_semantic(iw2, iw1, p2, p1, False)
                            if not ok_i:
                                liveness_ok = False
                                break
                            if is_prologue_push(iw2):
                                break
                    # Walk forward up to 3 instructions, stopping at return or literal pool
                    if liveness_ok and not is_return_or_tail(exp2):
                        for d in range(1, 4):
                            p2, p1 = off2 + 4 * d, off1 + 4 * d
                            if p2 >= self.code_end2 or p1 >= self.code_end1:
                                break
                            if p2 in self.lit_pool_locs2 or p1 in self.lit_pool_locs1:
                                break
                            iw2, iw1 = u32(self.osos2, p2), u32(self.osos1, p1)
                            ok_i, _ = self.insn_equal_semantic(iw2, iw1, p2, p1, False)
                            if not ok_i:
                                liveness_ok = False
                                break
                            if is_return_or_tail(iw2):
                                break

                    same_insn = (w1 == exp2) or (
                        is_arm_branch(exp2) and is_arm_branch(w1) and (exp2 >> 24) == (w1 >> 24)
                    ) or (
                        is_pc_ldr(exp2) and is_pc_ldr(w1) and (exp2 & 0xFFFFF000) == (w1 & 0xFFFFF000)
                    )

                    # Flag IRAM-literal hooks (e.g. hw_tone_reset_outptrs_hook loading 0x4001DEAC -> 0x40017E8C)
                    iram_divergent = False
                    if is_pc_ldr(exp2) and is_pc_ldr(w1):
                        lv2 = u32(self.osos2, pc_ldr_target(off2, exp2))
                        lv1 = u32(self.osos1, pc_ldr_target(off1, w1))
                        if 0x40000000 <= lv2 < 0x40020000 and lv2 != lv1:
                            iram_divergent = True
                            r["iram_2g"] = lv2
                            r["iram_1g"] = lv1

                    if iram_divergent:
                        r["classification"] = "HARDWARE_DIVERGENT"
                    elif same_insn and liveness_ok:
                        r["classification"] = "EXACT_INSN_MATCH"
                    else:
                        r["classification"] = "FUNC_MATCH_REG_DIFF"
                else:  # inline_block
                    exp_ws = r["expected_2g"]
                    ws1 = [u32(self.osos1, off1 + 4 * k) for k in range(len(exp_ws))]
                    r["actual_1g"] = ws1
                    all_ok = all(
                        (w1 == w2) or (is_arm_branch(w2) and is_arm_branch(w1) and (w2 >> 24) == (w1 >> 24))
                        or (is_pc_ldr(w2) and is_pc_ldr(w1) and (w2 & 0xFFFFF000) == (w1 & 0xFFFFF000))
                        for w2, w1 in zip(exp_ws, ws1)
                    )
                    r["classification"] = "EXACT_INSN_MATCH" if all_ok else "FUNC_MATCH_REG_DIFF"

            elif kind == "overlay_jump":
                om = self.match_overlay_site(off2)
                if om is None:
                    r["offset_1g"] = None
                    r["classification"] = "UNMATCHED"
                    r["confidence"] = "none"
                    r["method"] = "unmatched"
                else:
                    off1 = om["off1"]
                    w1_0, w1_1 = u32(self.osos1, off1), u32(self.osos1, off1 + 4)
                    r["offset_1g"] = off1
                    r["iram_2g"] = om["iram_2g"]
                    r["iram_1g"] = om["iram_1g"]
                    r["actual_1g"] = [w1_0, w1_1]
                    r["confidence"] = "high"
                    r["method"] = f"overlay_{om['overlay_index']}"
                    exp0, exp1 = r["expected_2g"]
                    same = (
                        mask_arm_insn(exp0, False) == mask_arm_insn(w1_0, False)
                        and mask_arm_insn(exp1, False) == mask_arm_insn(w1_1, False)
                    )
                    r["classification"] = "EXACT_INSN_MATCH" if same else "FUNC_MATCH_REG_DIFF"

            elif kind == "ptr_edit":
                exp2 = r["expected_2g"]
                matched_off1 = None
                for idx in range(max(0, (off2 - 0x1020) // 4), min(len(self.w2), (off2 + 0x1020) // 4)):
                    insn2 = idx * 4
                    w2 = self.w2[idx]
                    if is_pc_ldr(w2) and pc_ldr_target(insn2, w2) == off2:
                        m = self.rom_map.get(insn2) or self.match_code_site(insn2, allow_relax=False)
                        if m:
                            insn1 = m.get("addr_1g", m.get("off1"))
                            w1 = self.w1[insn1 // 4]
                            if is_pc_ldr(w1):
                                matched_off1 = pc_ldr_target(insn1, w1)
                                break
                if matched_off1 is not None:
                    r["offset_1g"] = matched_off1
                    r["actual_1g"] = u32(self.osos1, matched_off1)
                    r["confidence"] = "high"
                    r["method"] = "literal_pool_ref"
                    r["classification"] = "EXACT_INSN_MATCH"
                else:
                    found_tbl = None
                    tgt1 = resolve_code_on_demand(exp2)
                    if tgt1 is not None:
                        nb_pairs = []
                        for d in (-8, -4, 4, 8):
                            if 0 <= off2 + d <= self.len2 - 4:
                                nv2 = u32(self.osos2, off2 + d)
                                if 0x1000 <= nv2 < self.code_end2 and (nv2 & 3) == 0:
                                    nv1 = resolve_code_on_demand(nv2)
                                    if nv1 is not None:
                                        nb_pairs.append((d, nv1))
                        pat1 = struct.pack("<I", tgt1)
                        cands = []
                        for cand_off1 in range(max(0, off2 - 0x4000), min(self.len1 - 4, off2 + 0x4000), 4):
                            if self.osos1[cand_off1 : cand_off1 + 4] == pat1:
                                nb_hits = sum(
                                    1 for d, nv1 in nb_pairs
                                    if 0 <= cand_off1 + d <= self.len1 - 4 and u32(self.osos1, cand_off1 + d) == nv1
                                )
                                if nb_hits >= 2 or (len(nb_pairs) == 1 and nb_hits == 1):
                                    cands.append((nb_hits, -abs(cand_off1 - off2), cand_off1))
                        if cands:
                            cands.sort(reverse=True)
                            found_tbl = cands[0][2]
                    if found_tbl is not None:
                        r["offset_1g"] = found_tbl
                        r["actual_1g"] = u32(self.osos1, found_tbl)
                        r["confidence"] = "high"
                        r["method"] = "ptr_table_match"
                        r["classification"] = "EXACT_INSN_MATCH"
                    else:
                        r["offset_1g"] = None
                        r["classification"] = "UNMATCHED"
                        r["confidence"] = "none"
                        r["method"] = "unmatched"

            elif kind == "rel_vtable_edit":
                vt2 = r["vtable_base_2g"]
                slot_rel = off2 - vt2
                vt1 = resolve_vtable(vt2)
                if vt1 is None:
                    r["offset_1g"] = None
                    r["vtable_base_1g"] = None
                    r["classification"] = "UNMATCHED"
                    r["confidence"] = "none"
                    r["method"] = "unmatched"
                else:
                    off1 = vt1 + slot_rel
                    orig_tgt2 = (vt2 + (r["expected_2g"] if r["expected_2g"] < 0x80000000 else r["expected_2g"] - 0x100000000)) & 0xFFFFFFFF
                    orig_tgt1 = (vt1 + s32(self.osos1, off1)) & 0xFFFFFFFF
                    m_tgt = self.rom_map.get(orig_tgt2)
                    r["offset_1g"] = off1
                    r["vtable_base_1g"] = vt1
                    r["actual_1g"] = u32(self.osos1, off1)
                    r["orig_target_2g"] = orig_tgt2
                    r["orig_target_1g"] = orig_tgt1
                    r["confidence"] = "high"
                    r["method"] = "vtable_rel32"
                    if m_tgt and m_tgt["addr_1g"] == orig_tgt1:
                        r["classification"] = "EXACT_INSN_MATCH"
                    else:
                        r["classification"] = "FUNC_MATCH_REG_DIFF"

        # Build resolved source symbol table
        symbol_entries = []
        for val in sorted(src_symbols):
            info = src_symbols[val]
            region = info["region"]
            entry = {
                "addr_2g": f"0x{val:08X}",
                "region": region,
                "names": sorted(info["names"]),
                "features": sorted(info["features"]),
                "refs": info["refs"],
            }
            if region == "ROM":
                if val in vtable_addrs2 or val in vtable_cache:
                    vt1 = resolve_vtable(val)
                    if vt1 is not None:
                        entry["addr_1g"] = f"0x{vt1:08X}"
                        entry["delta"] = vt1 - val
                        entry["method"] = "vtable_rel32"
                        entry["confidence"] = "high"
                        entry["status"] = "EXACT_INSN_MATCH"
                    else:
                        entry["addr_1g"] = None
                        entry["status"] = "UNMATCHED"
                        entry["confidence"] = "none"
                elif val < self.code_end2 and (val & 3) == 0:
                    m = self.rom_map.get(val)
                    if m:
                        entry["addr_1g"] = f"0x{m['addr_1g']:08X}"
                        entry["delta"] = m["addr_1g"] - val
                        entry["method"] = m["method"]
                        entry["confidence"] = m["confidence"]
                        entry["status"] = "EXACT_INSN_MATCH" if m["reg_exact"] else "FUNC_MATCH_REG_DIFF"
                    else:
                        entry["addr_1g"] = None
                        entry["status"] = "UNMATCHED"
                        entry["confidence"] = "none"
                elif self.lit_votes.get(val):
                    top1, cnt = self.lit_votes[val].most_common(1)[0]
                    entry["addr_1g"] = f"0x{top1:08X}"
                    entry["delta"] = top1 - val
                    entry["method"] = "lit_pool_match"
                    entry["confidence"] = "high" if cnt >= 2 else "medium"
                    entry["status"] = "EXACT_INSN_MATCH"
                else:
                    entry["addr_1g"] = None
                    entry["status"] = "UNMATCHED"
                    entry["confidence"] = "none"
            elif region in ("SDRAM_CACHED", "SDRAM_UNCACHED"):
                # Special hardware/static constants already proven invariant
                if val in (0x103902A4, 0x103902C2):
                    entry["addr_1g"] = f"0x{val:08X}"
                    entry["delta"] = 0
                    entry["method"] = "sdram_data_verified"
                    entry["confidence"] = "high"
                    entry["status"] = "EXACT_INSN_MATCH"
                elif val == 0x1452E670:
                    bss1 = u32(self.osos1, 0x4B0)
                    entry["addr_1g"] = f"0x{bss1:08X}"
                    entry["delta"] = bss1 - val
                    entry["method"] = "startup_bss_end"
                    entry["confidence"] = "high"
                    entry["status"] = "EXACT_INSN_MATCH"
                elif self.lit_votes.get(val):
                    top1, cnt = self.lit_votes[val].most_common(1)[0]
                    entry["addr_1g"] = f"0x{top1:08X}"
                    entry["delta"] = top1 - val
                    entry["method"] = "lit_pool_match"
                    entry["confidence"] = "high" if cnt >= 2 else "medium"
                    entry["status"] = "EXACT_INSN_MATCH"
                else:
                    # Generic sandwich-bracketed SDRAM offset resolution via nearby mapped literal pool pointers
                    lo_cand = None
                    hi_cand = None
                    for lval in sorted(self.lit_refs2):
                        if classify_addr_region(lval, self.len2) != region:
                            continue
                        if abs(lval - val) > 0x8000:
                            continue
                        if not self.lit_votes.get(lval):
                            for insn_off2, _ in self.lit_refs2[lval][:4]:
                                off1 = resolve_code_on_demand(insn_off2)
                                if off1 is not None:
                                    w2 = self.w2[insn_off2 // 4]
                                    w1 = self.w1[off1 // 4]
                                    if is_pc_ldr(w2) and is_pc_ldr(w1):
                                        lo1 = pc_ldr_target(off1, w1)
                                        if 0 <= lo1 <= self.len1 - 4:
                                            v1 = u32(self.osos1, lo1)
                                            if classify_addr_region(v1, self.len1) == region:
                                                self.lit_votes[lval][v1] += 1
                        if not self.lit_votes.get(lval):
                            continue
                        lv1 = self.lit_votes[lval].most_common(1)[0][0]
                        if lval < val:
                            lo_cand = (lval, lv1)
                        elif lval > val and hi_cand is None:
                            hi_cand = (lval, lv1)
                    if lo_cand and hi_cand and (lo_cand[1] - lo_cand[0]) == (hi_cand[1] - hi_cand[0]):
                        d_sdram = lo_cand[1] - lo_cand[0]
                        entry["addr_1g"] = f"0x{val + d_sdram:08X}"
                        entry["delta"] = d_sdram
                        entry["method"] = "sdram_sandwich_bracket"
                        entry["bracket"] = [f"0x{lo_cand[0]:08X}", f"0x{hi_cand[0]:08X}"]
                        entry["confidence"] = "high"
                        entry["status"] = "EXACT_INSN_MATCH"
                    else:
                        entry["addr_1g"] = None
                        entry["status"] = "UNMATCHED"
                        entry["confidence"] = "none"
            elif region == "IRAM":
                im = iram_map.get(val)
                if im:
                    entry["addr_1g"] = f"0x{im['addr_1g']:08X}"
                    entry["delta"] = im["addr_1g"] - val
                    entry["method"] = im["method"]
                    entry["confidence"] = im["confidence"]
                    entry["status"] = "HARDWARE_DIVERGENT" if im["addr_1g"] != val else "EXACT_INSN_MATCH"
                else:
                    entry["addr_1g"] = None
                    entry["status"] = "UNMATCHED"
                    entry["confidence"] = "none"
            symbol_entries.append(entry)

        # Format hook records cleanly with hex strings
        formatted_hooks = []
        for r in hook_records:
            out = {
                "kind": r["kind"],
                "offset_2g": f"0x{r['offset_2g']:06X}",
                "offset_1g": f"0x{r['offset_1g']:06X}" if r["offset_1g"] is not None else None,
                "delta": (r["offset_1g"] - r["offset_2g"]) if r["offset_1g"] is not None else None,
                "classification": r["classification"],
                "confidence": r["confidence"],
                "method": r["method"],
                "features": r["features"],
                "symbols": r["symbols"],
            }
            if isinstance(r["expected_2g"], int):
                out["expected_2g"] = f"0x{r['expected_2g']:08X}"
            else:
                out["expected_2g"] = [f"0x{x:08X}" for x in r["expected_2g"]]
            if "actual_1g" in r:
                if isinstance(r["actual_1g"], int):
                    out["actual_1g"] = f"0x{r['actual_1g']:08X}"
                else:
                    out["actual_1g"] = [f"0x{x:08X}" for x in r["actual_1g"]]
            for extra_k in ("mnemonic", "asm_line", "asm_path", "iram_2g", "iram_1g", "vtable_base_2g", "vtable_base_1g"):
                if extra_k in r:
                    val = r[extra_k]
                    out[extra_k] = f"0x{val:08X}" if isinstance(val, int) else val
            formatted_hooks.append(out)

        defsyms_out = {}
        for k in sorted(all_defsyms):
            v2 = all_defsyms[k]
            m = self.rom_map.get(v2)
            defsyms_out[k] = {
                "addr_2g": f"0x{v2:08X}",
                "addr_1g": f"0x{m['addr_1g']:08X}" if m else None,
                "delta": (m["addr_1g"] - v2) if m else None,
                "status": ("EXACT_INSN_MATCH" if m["reg_exact"] else "FUNC_MATCH_REG_DIFF") if m else "UNMATCHED",
            }

        # Build summary + per-feature breakdown
        hook_counts = Counter(h["classification"] for h in formatted_hooks)
        sym_counts = Counter(s["status"] for s in symbol_entries)

        per_feature = {}
        all_feat_names = sorted({f for h in formatted_hooks for f in h["features"]} | {f for s in symbol_entries for f in s["features"]})
        for fname in all_feat_names:
            fh = [h for h in formatted_hooks if fname in h["features"]]
            fs = [s for s in symbol_entries if fname in s["features"]]
            per_feature[fname] = {
                "hooks": dict(Counter(h["classification"] for h in fh)),
                "hooks_total": len(fh),
                "symbols": dict(Counter(s["status"] for s in fs)),
                "symbols_total": len(fs),
            }

        # Monotonic delta sanity audit across matched ROM code addresses (0x1000 <= addr2 < code_end2)
        code_pts = sorted(
            (int(h["offset_2g"], 16), h["delta"], f"hook:{h['kind']}@{h['offset_2g']}")
            for h in formatted_hooks
            if h["offset_1g"] is not None
            and h["kind"] in ("branch_hook", "inline_block", "insn_edit")
            and int(h["offset_2g"], 16) >= 0x1000
        )
        code_pts.extend(
            (int(s["addr_2g"], 16), s["delta"], f"sym:{s['addr_2g']}")
            for s in symbol_entries
            if s["region"] == "ROM"
            and s.get("addr_1g")
            and 0x1000 <= int(s["addr_2g"], 16) < self.code_end2
            and s.get("method") != "vtable_rel32"
        )
        code_pts.sort(key=lambda x: x[0])
        delta_sanity_warnings = []
        for idx, (addr2, delta, label) in enumerate(code_pts):
            lo = max(0, idx - 5)
            hi = min(len(code_pts), idx + 6)
            nb_deltas = sorted(code_pts[j][1] for j in range(lo, hi) if j != idx)
            if len(nb_deltas) >= 4:
                med = nb_deltas[len(nb_deltas) // 2]
                if abs(delta - med) > 0x400:
                    delta_sanity_warnings.append({
                        "item": label,
                        "addr_2g": f"0x{addr2:06X}",
                        "delta": delta,
                        "neighbor_median_delta": med,
                    })

        return {
            "hook_records": formatted_hooks,
            "source_symbols": symbol_entries,
            "defsyms": defsyms_out,
            "summary": {
                "unique_hook_sites_total": len(formatted_hooks),
                "hooks_by_classification": dict(hook_counts),
                "source_symbols_total": len(symbol_entries),
                "source_symbols_by_status": dict(sym_counts),
                "defsyms_total": len(defsyms_out),
                "delta_sanity_warnings": delta_sanity_warnings,
                "per_feature": per_feature,
            },
        }


def main() -> int:
    parser = argparse.ArgumentParser(description="Map Mini 2G 1.4.1 symbols/hooks to Mini 1G 1.4.1")
    parser.add_argument("--mini2g", type=Path, default=DEFAULT_MINI2G)
    parser.add_argument("--mini1g", type=Path, default=DEFAULT_MINI1G)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    osos2 = args.mini2g.read_bytes()
    osos1 = args.mini1g.read_bytes()

    specs, builder_meta = collect_builder_specs()
    src_symbols = extract_patch_source_symbols(len(osos2))

    matcher = Mini1GMatcher(osos2, osos1)
    mapped = matcher.run(specs, src_symbols)

    result = {
        "schema_version": "1.0",
        "mini2g": {
            "path": str(args.mini2g.relative_to(ROOT_DIR)) if args.mini2g.is_relative_to(ROOT_DIR) else str(args.mini2g),
            "sha256": hashlib.sha256(osos2).hexdigest(),
            **extract_startup_metadata(osos2, matcher.scatter2),
            "scatter_table": matcher.scatter2,
        },
        "mini1g": {
            "path": str(args.mini1g.relative_to(ROOT_DIR)) if args.mini1g.is_relative_to(ROOT_DIR) else str(args.mini1g),
            "sha256": hashlib.sha256(osos1).hexdigest(),
            **extract_startup_metadata(osos1, matcher.scatter1),
            "scatter_table": matcher.scatter1,
        },
        "builder_metadata": builder_meta,
        **mapped,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {args.output}")
    print(json.dumps(result["summary"]["hooks_by_classification"], indent=2))
    print(json.dumps(result["summary"]["source_symbols_by_status"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
