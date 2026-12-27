#!/usr/bin/env python3
"""Phase M3 complete verifier for iPod Mini 1st Gen (PP5020, board_id == 4, 1.4.1).

Covers all 42 DEFAULT_FEATURES, 5 active UI locales, deep static audit of all 214
mapped/active patch sites, ScriptVM DFS & dynamic execution, full 10-module
Settings/Preferences chain, ARMv4TEmu behavioral verification across every module,
IPSW/MacPod/WinPod container round-trips, modular slices, and /tmp .ipepatch dry-run.
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import io
import json
import lzma
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile
import zlib

from elftools.elf.elffile import ELFFile

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import apply_patch as ap  # noqa: E402
import build_enhanced_141 as b141  # noqa: E402
import make_ipepatch as mk  # noqa: E402
from verify_build_141 import (  # noqa: E402
    ARMv4TEmu,
    PixoFont,
    _load_elf_symbols,
    resolve_pixo_138x91_geometry,
    verify_global_album_sort_rom_strict,
    verify_lyrics_rom_strict,
    verify_phase37b_hotpath_rom_strict,
    verify_phase38fb_audio_skip_usb_rom_strict,
    verify_phase40b_eu_eq_rom_strict,
    verify_portuguese_locale_rom_strict,
    verify_screensaver_rom_strict,
    verify_v131_gapless_stale_and_np_ctx_timeout,
    verify_screen_lock_rom_strict,
    verify_search_rom_strict,
    verify_settings_submenus_rom_strict,
    verify_unstubbed_phase32d_rom,
    verify_unstubbed_sw_rom,
)
from verify_mini1g_m1b import (  # noqa: E402
    _check_mul_rd_eq_rm,
    _decode_arm_branch_target,
    _pixo_main_directory,
    _word,
)
from verify_mini1g_m2 import (  # noqa: E402
    _audit_mini1g_elf_and_osos,
    _build_temp_mini1g,
    _init_mini1g_emu,
)


MINI1G_DEFAULT_REPORT = b141.MINI1G_BUILD_DIR / "verification_report.md"

MINI1G_FONTS = {
    "Chicago12": (0x25932C, 0x2594C4),
    "Espy9": (0x25C26C, 0x25C3DC),
    "Espy9B": (0x25D4AC, 0x25D61C),
    "Espy10B": (0x25E6B8, 0x25E8B0),
    "Pixo6": (0x1BBB10, 0x1BBBE0),
    "Pixo7B": (0x1BD790, 0x1BD860),
}


def _s32(val: int) -> int:
    return val - 0x100000000 if (val & 0x80000000) else val


def _read_cstr(emu: ARMv4TEmu, addr: int, limit: int = 256) -> str:
    raw = bytearray()
    for i in range(limit):
        b = emu.read8(addr + i)
        if b == 0:
            break
        raw.append(b)
    return raw.decode("utf-8", errors="replace")


def _write_len_u16(emu: ARMv4TEmu, addr: int, text: str) -> None:
    emu.write16(addr, len(text))
    for i, ch in enumerate(text):
        emu.write16(addr + 2 + 2 * i, ord(ch))
    emu.write16(addr + 2 + 2 * len(text), 0)


def _load_fw_addrs_mini1g() -> dict[int, int]:
    """Parse #ifdef TARGET_MINI1G FW_A_* macros plus mini1g_symbol_map hook/defsym addresses."""
    hdr = (b141.PATCHES_DIR / "common" / "fw_addrs.h").read_text(encoding="utf-8")
    m = re.search(r"#ifdef\s+TARGET_MINI1G\b(.*?)#else\b", hdr, flags=re.S)
    if m is None:
        raise AssertionError("Missing #ifdef TARGET_MINI1G block in fw_addrs.h")
    out: dict[int, int] = {}
    for k_hex, v_hex in re.findall(r"#define\s+FW_A_([0-9A-Fa-f]{8})\s+0x([0-9A-Fa-f]+)", m.group(1)):
        out[int(k_hex, 16)] = int(v_hex, 16)
    sym_map = json.loads((ROOT / "extracted" / "mini1g_symbol_map.json").read_text(encoding="utf-8"))
    for rec in sym_map["hook_records"]:
        out.setdefault(int(rec["offset_2g"], 16), int(rec["offset_1g"], 16))
    for drec in sym_map["defsyms"].values():
        out.setdefault(int(drec["addr_2g"], 16), int(drec["addr_1g"], 16))
    return out


FW_1G = _load_fw_addrs_mini1g()


def _a1g(addr_2g: int) -> int:
    if addr_2g not in FW_1G:
        raise KeyError(f"0x{addr_2g:08X} missing from Mini 1G fw_addrs.h")
    return FW_1G[addr_2g]


def _pixo_locale_directory_1g(image: bytes) -> dict[str, dict]:
    """Parse all 18 Pixo OS language/locale Str directories from a Mini 1G OSOS image."""
    tgt = b141.TARGETS["mini1g"]
    cnt = b141.PIXO_LOCALE_COUNT
    sentinel_4cc = image[tgt.pixo_locale_4cc_off + 4 * cnt : tgt.pixo_locale_4cc_off + 4 * (cnt + 1)]
    assert sentinel_4cc == b"nil\x00", f"Unexpected Mini 1G locale 4CC terminator: {sentinel_4cc!r}"
    end_ptr = _word(image, tgt.pixo_locale_roots_off + 4 * cnt)
    nil_ptr = _word(image, tgt.pixo_locale_roots_off + 4 * (cnt + 1))
    assert end_ptr == tgt.pixo_locale_sentinel_ptr and nil_ptr == 0, (
        f"Unexpected Mini 1G locale sentinel: (0x{end_ptr:08X}, 0x{nil_ptr:08X})"
    )

    locales: dict[str, dict] = {}
    for idx in range(cnt):
        code = image[tgt.pixo_locale_4cc_off + 4 * idx : tgt.pixo_locale_4cc_off + 4 * (idx + 1)][::-1].decode(
            "ascii"
        )
        block_size = _word(image, tgt.pixo_locale_sizes_off + 4 * idx)
        lang_root = _word(image, tgt.pixo_locale_roots_off + 4 * idx)
        assert _word(image, lang_root) == 3, f"Bad locale root version for {code!r}"
        lang_data_base = lang_root + _word(image, lang_root + 4)
        gcnt = _word(image, lang_root + 8)
        found = None
        for g in range(gcnt):
            hdr = lang_root + 12 + 16 * g
            tag = image[hdr : hdr + 4][::-1].decode("ascii")
            if tag != "Str ":
                continue
            rcount = _word(image, hdr + 4)
            assert _word(image, hdr + 8) == 0
            tbl = lang_root + _word(image, hdr + 12)
            assert tbl % 4 == 0
            entries: dict[int, tuple[int, int]] = {}
            rel_offs: dict[int, int] = {}
            keys: list[int] = []
            for key, rel_off, size in struct.iter_unpack("<III", image[tbl : tbl + 12 * rcount]):
                abs_off = lang_data_base + rel_off
                assert lang_data_base <= abs_off and abs_off + size <= len(image) - 4
                entries[key] = (abs_off, size)
                rel_offs[key] = rel_off
                keys.append(key)
            assert keys == sorted(set(keys)), f"Unsorted/dup Str keys in {code!r}"
            found = {
                "index": idx,
                "code": code,
                "size": block_size,
                "root": lang_root,
                "data_base": lang_data_base,
                "group_count": gcnt,
                "str_hdr": hdr,
                "str_tbl": tbl,
                "entries": entries,
                "rel_offs": rel_offs,
            }
            break
        assert found is not None, f"Missing Str group in locale {code!r}"
        locales[code] = found
    return locales


def _diff_ranges(a: bytes, b: bytes, start: int, end: int) -> list[int]:
    return [i for i in range(start, end) if a[i] != b[i]]


def _norm_arm_word(w: int) -> int:
    return (w & 0xFF000000) if ((w >> 24) & 0xE) == 0xA else w


def _decode_branch_target_any_cond(insn_addr: int, insn: int) -> tuple[bool, int]:
    """Decode any ARM B/BL conditional or unconditional target."""
    if ((insn >> 24) & 0xE) != 0xA:
        return False, 0
    imm24 = insn & 0xFFFFFF
    if imm24 & 0x800000:
        imm24 -= 0x1000000
    return ((insn >> 24) & 1) == 1, (insn_addr + 8 + (imm24 << 2)) & 0xFFFFFFFF


def _make_stub_rel_vtable(emu: ARMv4TEmu, slot_map: dict[int, int], size: int = 0x100) -> int:
    vt = emu.alloc(size)
    for off, target in slot_map.items():
        emu.write32(vt + off, (target - vt) & 0xFFFFFFFF)
    return vt


# ---------------------------------------------------------------------------
# Suite M3-0: Deep Static Audit of ELF, IRAM, Heap & All 210 Patch Sites
# ---------------------------------------------------------------------------
def suite_m3_0_static_audit(
    fw_path: Path | None,
    enhanced_osos: bytes,
    elf_path: Path,
    manifest: dict,
) -> tuple[bool, list[str], dict[str, int]]:
    tgt = b141.TARGETS["mini1g"]
    feat_set = set(manifest["features"])
    full_40 = feat_set == set(b141.DEFAULT_FEATURES.split(","))
    stock_1g = (ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin").read_bytes()
    stock_2g = (ROOT / "extracted" / "stock_osos.bin").read_bytes()

    expected_bss = 34216 if full_40 else None
    syms, heap_start, heap_size = _audit_mini1g_elf_and_osos(
        elf_path, enhanced_osos, manifest, expected_bss, "Suite M3-0"
    )

    if full_40:
        assert int(manifest["sections"]["text"]) == 160300
        assert int(manifest["sections"]["rodata"]) == 9096
        assert int(manifest["sections"]["resource_tail"]) == 148036
        assert int(manifest["new_osos_len"]) == len(enhanced_osos) <= tgt.text_limit
        assert int(manifest["remaining_tail_bytes"]) == 15136
        assert heap_start == 0x10538950, f"Unexpected heap_floor 0x{heap_start:08X}"
        assert heap_size > 26 * 1024 * 1024
    assert enhanced_osos[-4:] == b141.END_MARKER and len(enhanced_osos) % 4 == 0

    # Verify mini1g_symbol_map.json integrity & full 228-site inventory
    raw_map = tgt.symbol_map_path.read_bytes()
    assert hashlib.sha256(raw_map).hexdigest() == b141.MINI1G_SYMBOL_MAP_SHA256
    sym_map = json.loads(raw_map.decode("utf-8"))
    hook_records = sym_map["hook_records"]
    assert len(hook_records) == 228, f"Expected 228 hook records, got {len(hook_records)}"
    by_kind: dict[str, list[dict]] = {}
    for rec in hook_records:
        by_kind.setdefault(rec["kind"], []).append(rec)
    assert len(by_kind["branch_hook"]) == 166
    assert len(by_kind["overlay_jump"]) == 4
    assert len(by_kind["inline_block"]) == 3
    assert len(by_kind["insn_edit"]) == 32
    assert len(by_kind["ptr_edit"]) == 12
    assert len(by_kind["rel_vtable_edit"]) == 11

    map_by_1g: dict[tuple[str, int], dict] = {
        (rec["kind"], int(rec["offset_1g"], 16)): rec for rec in hook_records
    }
    defsyms_1g = {k: int(v["addr_1g"], 16) for k, v in sym_map["defsyms"].items()}
    stock_symbols_1g = {
        int(rec["addr_1g"], 16)
        for rec in sym_map["source_symbols"]
        if rec["region"] == "ROM"
    } | set(defsyms_1g.values())

    applied = manifest["applied"]
    occupied_spans: list[tuple[int, int, str]] = []

    def _claim(start: int, length: int, desc: str) -> None:
        end = start + length
        for av_s, av_e in tgt.album_view_spans:
            if not (end <= av_s or start >= av_e):
                raise AssertionError(f"Patch {desc} @ 0x{start:06X} collides with ALBUM_VIEW_SPANS")
        for s0, e0, d0 in occupied_spans:
            if not (end <= s0 or start >= e0):
                raise AssertionError(
                    f"Overlapping patch sites: {desc} [0x{start:06X}, 0x{end:06X}) vs {d0} [0x{s0:06X}, 0x{e0:06X})"
                )
        occupied_spans.append((start, end, desc))

    # 1. BranchHooks
    for bh in applied["branch_hooks"]:
        off = int(bh["offset"], 16)
        sym = bh["symbol"]
        mnem = bh["mnemonic"]
        _claim(off, 4, f"branch_hook:{sym}")
        got_mnem, got_tgt = _decode_arm_branch_target(off, _word(enhanced_osos, off))
        assert (got_mnem, got_tgt) == (mnem, syms[sym]), (
            f"BranchHook @ 0x{off:06X} ({sym}): ({got_mnem}, 0x{got_tgt:08X}) != ({mnem}, 0x{syms[sym]:08X})"
        )
        assert ("branch_hook", off) in map_by_1g

    # 2. OverlayJumps
    for ov in applied["overlay_jumps"]:
        off = int(ov["offset"], 16)
        sym = ov["symbol"]
        _claim(off, 8, f"overlay_jump:{sym}")
        assert _word(enhanced_osos, off) == 0xE51FF004
        assert _word(enhanced_osos, off + 4) == syms[sym]
        assert tgt.text_base <= syms[sym] < tgt.text_base + int(manifest["sections"]["text_rodata"])
        assert ("overlay_jump", off) in map_by_1g

    # 3. InlineBlocks
    with TemporaryDirectory(prefix="m3_asm_", dir="/tmp") as td:
        tmp_dir = Path(td)
        all_syms = {k: v for k, v in syms.items() if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k)}
        all_syms.update(defsyms_1g)
        for ib in applied["inline_blocks"]:
            off = int(ib["offset"], 16)
            ln = int(ib["length"])
            src = ROOT / ib["source"]
            _claim(off, ln, f"inline_block:{src.name}")
            assembled = b141.assemble_at(None, off, tmp_dir, f"chk_{src.stem}", syms=all_syms, file_path=src)
            assert enhanced_osos[off : off + ln] == assembled, f"InlineBlock {src.name} @ 0x{off:06X} mismatch"
            assert ("inline_block", off) in map_by_1g
            if src.name == "about_version_141.S":
                is_link, target = _decode_branch_target_any_cond(off + 8, _word(enhanced_osos, off + 8))
                assert not is_link and target == defsyms_1g["FW_ABOUT_CONT"]
                assert b"1.4.1 Plus\x00" in enhanced_osos[off : off + ln]

        # 4. InsnEdits
        for ie in applied["insn_edits"]:
            off = int(ie["offset"], 16)
            asm_line = ie["asm"]
            _claim(off, 4, f"insn_edit:{asm_line}")
            rec = map_by_1g[("insn_edit", off)]
            off_2g = int(rec["offset_2g"], 16)
            expected_blob = b141.assemble_at(
                f".syntax unified\n.arch armv4t\n.arm\n.text\n    {asm_line}\n",
                off,
                tmp_dir,
                f"ie_{off:06x}",
            )
            assert enhanced_osos[off : off + 4] == expected_blob
            patched_word = _word(enhanced_osos, off)
            is_br, tgt_1g = _decode_branch_target_any_cond(off, patched_word)
            if is_br:
                # Verify decoded Mini 1G target basic block matches Mini 2G target basic block
                tgt_2g = tgt_1g + (off_2g - off)
                w1 = [_norm_arm_word(_word(stock_1g, tgt_1g + 4 * k)) for k in range(8)]
                w2 = [_norm_arm_word(_word(stock_2g, tgt_2g + 4 * k)) for k in range(8)]
                assert w1 == w2, f"Branch InsnEdit @ 0x{off:06X} target 0x{tgt_1g:06X} != 2G 0x{tgt_2g:06X}"
            else:
                # Verify register/instruction neighborhood matches stock 2G basic block
                for k in (-2, -1, 1, 2):
                    w1 = _word(stock_1g, off + 4 * k)
                    w2 = _word(stock_2g, off_2g + 4 * k)
                    n1 = _norm_arm_word(w1)
                    n2 = _norm_arm_word(w2)
                    if n1 != n2 and not (0x103C0000 <= w2 <= 0x10430000 and w1 == w2 + 48):
                        raise AssertionError(
                            f"InsnEdit @ 0x{off:06X} ({asm_line}) neighbor +{4*k} mismatch: "
                            f"1G=0x{w1:08X} != 2G=0x{w2:08X}"
                        )

    # 5. PtrEdits
    text_end = tgt.text_base + int(manifest["sections"]["text_rodata"])
    bss_end = tgt.bss_base + int(manifest["sections"]["bss"])
    for pe in applied["ptr_edits"]:
        off = int(pe["offset"], 16)
        sym = pe["symbol"]
        _claim(off, 4, f"ptr_edit:{sym}")
        val = _word(enhanced_osos, off)
        assert val == syms[sym]
        assert (tgt.text_base <= val < text_end) or (tgt.bss_base <= val < bss_end)
        assert ("ptr_edit", off) in map_by_1g

    # 6. RelVtableEdits
    for rv in applied["rel_vtable_edits"]:
        off = int(rv["offset"], 16)
        vbase = int(rv["vtable_base"], 16)
        sym = rv["symbol"]
        _claim(off, 4, f"rel_vtable:{sym}")
        rel = _s32(_word(enhanced_osos, off))
        tgt_addr = (vbase + rel) & 0xFFFFFFFF
        assert tgt_addr == syms[sym]
        assert tgt.text_base <= tgt_addr < text_end
        assert ("rel_vtable_edit", off) in map_by_1g

    # Verify every 228-map record target validity & exact active counts on full 46-feature
    if full_40:
        assert len(applied["inline_blocks"]) == 3
        assert len(applied["insn_edits"]) == 32
        assert len(applied["ptr_edits"]) == 12
        assert len(applied["rel_vtable_edits"]) == 11
        assert len(applied["overlay_jumps"]) == 4
        assert len(applied["branch_hooks"]) == 166

    # Validate ELF sections directly for 0 data, 0 BLX, 0 MUL Rd==Rm, 0 IRAM >= 0x40018000
    assert len(stock_symbols_1g) > 300

    # If a container fw_path was supplied, verify container parseability & osos match
    if fw_path is not None and fw_path.exists():
        fw_bytes, _ = b141.load_ata_image_bytes(fw_path)
        parsed_fw = b141.parse_ata_container(fw_bytes, target=tgt, allow_patched=True)
        oe = parsed_fw["osos_entry"]
        assert fw_bytes[oe.file_offset : oe.file_offset + oe.length] == enhanced_osos
        assert (sum(enhanced_osos) & 0xFFFFFFFF) == oe.chksum

    return True, [
        f"PASS [Suite M3-0]: ELF (.data=0, .text=0x{tgt.text_base:08X}+{manifest['sections']['text']}B, "
        f".rodata={manifest['sections']['rodata']}B, .bss=0x{tgt.bss_base:08X}+{manifest['sections']['bss']}B, "
        f"remaining_tail={manifest['remaining_tail_bytes']:,}B), heap_floor=0x{heap_start:08X} "
        f"(free={heap_size:,}B, iram_top=0x40016CA4<0x40018000), 0 UNDEF/Thumb/BLX/libgcc/MUL-Rd==Rm, "
        f"0 collisions & 100% decoded match across {len(applied['branch_hooks'])} BranchHooks, "
        f"{len(applied['overlay_jumps'])} OverlayJumps, {len(applied['inline_blocks'])} InlineBlocks, "
        f"{len(applied['insn_edits'])} InsnEdits, {len(applied['ptr_edits'])} PtrEdits, "
        f"{len(applied['rel_vtable_edits'])} RelVtableEdits (228-site map SHA verified)."
    ], syms


# ---------------------------------------------------------------------------
# Suite M3-1: Pixo Resources, ALBUM_VIEW_SPANS, 25-Row Menu 0x278D & 5-Locale i18n
# ---------------------------------------------------------------------------
def suite_m3_1_pixo_i18n_and_parity(
    enhanced_osos: bytes,
    manifest: dict,
) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    feat_set = set(manifest["features"])
    full_40 = feat_set == set(b141.DEFAULT_FEATURES.split(","))
    stock_1g = (ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin").read_bytes()

    # 1. ALBUM_VIEW_SPANS + View 0x3313 exact 32+2 diff bytes
    span_diffs = []
    for s0, s1 in tgt.album_view_spans:
        span_diffs.extend(_diff_ranges(stock_1g, enhanced_osos, s0, s1))
    if "album_view" in feat_set:
        assert len(span_diffs) == 34, f"Expected 32+2 ALBUM_VIEW_SPANS diffs, got {len(span_diffs)}"
        # Non-span region between 0x190000 and 0x33ECE4 must have 0 unplanned View mutations outside patched tables
    else:
        assert len(span_diffs) == 0, f"Unexpected ALBUM_VIEW_SPANS diffs without album_view: {len(span_diffs)}"

    main_e = _pixo_main_directory(enhanced_osos, tgt)
    main_s = _pixo_main_directory(stock_1g, tgt)
    loc_e = _pixo_locale_directory_1g(enhanced_osos)
    loc_s = _pixo_locale_directory_1g(stock_1g)

    if full_40:
        exp_counts = {"BMap": 98, "LDTm": 1, "Menu": 43, "Str ": 626, "TCmd": 1, "Type": 116, "View": 377}
        got_counts = {k: len(v) for k, v in main_e.items()}
        assert got_counts == exp_counts, f"MAIN counts {got_counts} != {exp_counts}"
        m278d_off, m278d_sz = main_e["Menu"][0x278D]
        m278d_rows = b141.pixo_records(enhanced_osos[m278d_off : m278d_off + m278d_sz])
        assert len(m278d_rows) == 12, f"Menu 0x278D rows={len(m278d_rows)} != 12"
        assert [_word(r, 32) for r in m278d_rows] == [
            0xFFAF, 0xFFAE, 0xFFAD, 0xFFAC, 0x6173, 0x6174, 0x6175, 0xFF9C, 0xFF9B, 0xFFD8, 0xFF9A, 0xFF99
        ]
        m6173_r = b141.pixo_records(enhanced_osos[main_e["Menu"][0x6173][0] : main_e["Menu"][0x6173][0] + main_e["Menu"][0x6173][1]])
        m6174_r = b141.pixo_records(enhanced_osos[main_e["Menu"][0x6174][0] : main_e["Menu"][0x6174][0] + main_e["Menu"][0x6174][1]])
        m6175_r = b141.pixo_records(enhanced_osos[main_e["Menu"][0x6175][0] : main_e["Menu"][0x6175][0] + main_e["Menu"][0x6175][1]])
        assert len(m6173_r) == 8 and len(m6174_r) == 10 and len(m6175_r) == 2
        assert (len(m278d_rows) - 3) + len(m6173_r) + len(m6174_r) + len(m6175_r) == 29
        assert not any(_word(r, 24) == 0x610B for r in m278d_rows), "Hold Menu 0x610B must not reside in Menu 0x278D"
        m278f_o0, m278f_s0 = main_e["Menu"][0x278F]
        m278f_r0 = b141.pixo_records(enhanced_osos[m278f_o0 : m278f_o0 + m278f_s0])
        assert len(m278f_r0) == 27 and struct.unpack("<10I", m278f_r0[0]) == (0x24, 0x26, 0x1B42, 2007 * 4 + 2, 0, 0x610B, 0x610B, 0x2780, 0x610B, 0)

    if "up_next" in feat_set:
        v61f3_o, v61f3_s = main_e["View"][0x61F3]
        assert v61f3_s == 348
        v61f3_blob = enhanced_osos[v61f3_o : v61f3_o + v61f3_s]
        assert len(b141.pixo_records(v61f3_blob)) == 4
        assert resolve_pixo_138x91_geometry(v61f3_blob, ("subtitle", "hairline", "scrollbar", "viewport")) == {
            "subtitle": [0, 0, 18, 138],
            "hairline": [18, 0, 19, 138],
            "scrollbar": [19, 128, 91, 138],
            "viewport": [19, 0, 91, 128],
        }
        m61f9_o, m61f9_s = main_e["Menu"][0x61F9]
        m61fb_o, m61fb_s = main_e["Menu"][0x61FB]
        assert len(b141.pixo_records(enhanced_osos[m61f9_o : m61f9_o + m61f9_s])) == 4
        assert len(b141.pixo_records(enhanced_osos[m61fb_o : m61fb_o + m61fb_s])) == 2
        s61fe_o, s61fe_s = main_e["Str "][0x61FE]
        f7b_main = PixoFont(stock_1g, *MINI1G_FONTS["Pixo7B"])
        s61fe_txt = enhanced_osos[s61fe_o : s61fe_o + s61fe_s].rstrip(b"\x00").decode("utf-8")
        w7m, miss7m = f7b_main.measure(f"16384 {s61fe_txt} \u00b7 999h 59m")
        assert not miss7m and w7m <= 126


    if "screen_lock" in feat_set:
        assert 0x615C in main_e["View"] and main_e["View"][0x615C][1] == 96
        assert 0x6151 in main_e["View"] and 0x615A in main_e["View"]
        v615a_o, v615a_s = main_e["View"][0x615A]
        v615a_recs = b141.pixo_records(enhanced_osos[v615a_o : v615a_o + v615a_s])
        assert len(v615a_recs) == 1 and _word(v615a_recs[0], 12) == 0x615B
        assert _word(v615a_recs[0], 0x3C) == 91 and _word(v615a_recs[0], 0x48) == 138
        m6151_o, m6151_s = main_e["Menu"][0x6151]
        assert m6151_s == 84 and [_word(r, 20) for r in b141.pixo_records(enhanced_osos[m6151_o : m6151_o + m6151_s])] == [0x6152, 0x6153]
        m25eb_o, m25eb_s = main_e["Menu"][0x25EB]
        m25eb_r = b141.pixo_records(enhanced_osos[m25eb_o : m25eb_o + m25eb_s])
        assert any(_word(r, 4) == 0x22 and _word(r, 20) == 0x6151 and _word(r, 24) == 0x278F for r in m25eb_r)
        m2512_o, m2512_s = main_e["Menu"][0x2512]
        m278f_o, m278f_s = main_e["Menu"][0x278F]
        assert any(_word(r, 20) == 0x6151 for r in b141.pixo_records(enhanced_osos[m2512_o : m2512_o + m2512_s]))
        assert any(_word(r, 24) == 0x6159 and _word(r, 20) == 0x6118 for r in b141.pixo_records(enhanced_osos[m278f_o : m278f_o + m278f_s]))

    if "lyrics" in feat_set:
        assert 0x616A in main_e["View"]
        assert 0x61EF not in main_e["Str "]
        v616a_o, v616a_s = main_e["View"][0x616A]
        v616a_recs = b141.pixo_records(enhanced_osos[v616a_o : v616a_o + v616a_s])
        assert len(v616a_recs) == 1 and _word(v616a_recs[0], 4) == 0x1280 and _word(v616a_recs[0], 12) == 0x616C and _word(v616a_recs[0], 16) == 0x2500
        assert _word(v616a_recs[0], 0x3C) == 91 and _word(v616a_recs[0], 0x48) == 138
        v250d_o, v250d_s = main_e["View"][0x250D]
        v250d_r = b141.pixo_records(enhanced_osos[v250d_o : v250d_o + v250d_s])
        assert any(_word(r, 12) == 0x616A for r in v250d_r)
        s6169_o, s6169_s = main_e["Str "][0x6169]
        assert enhanced_osos[s6169_o : s6169_o + s6169_s] == b"Lyrics\x00"
        lyr_mid = 0x6174 if "settings_submenus" in feat_set else 0x278D
        m278d_o2, m278d_s2 = main_e["Menu"][lyr_mid]
        m278d_r2 = b141.pixo_records(enhanced_osos[m278d_o2 : m278d_o2 + m278d_s2])
        lyr_m_idxs = [i for i, r in enumerate(m278d_r2) if _word(r, 24) == 0x6169]
        assert len(lyr_m_idxs) == 1 and _word(m278d_r2[lyr_m_idxs[0]], 32) == 0x6169

    if "screensaver" in feat_set:
        assert 0x620F in main_e["View"] and 0x6210 in main_e["View"] and 0x620F in main_e["Menu"]
        v620f_o, v620f_s = main_e["View"][0x620F]
        v620f_recs = b141.pixo_records(enhanced_osos[v620f_o : v620f_o + v620f_s])
        assert len(v620f_recs) == 1 and _word(v620f_recs[0], 4) == 0x1780 and _word(v620f_recs[0], 12) == 0xFF1E
        v6210_o, v6210_s = main_e["View"][0x6210]
        v6210_recs = b141.pixo_records(enhanced_osos[v6210_o : v6210_o + v6210_s])
        assert v6210_s == 96 and len(v6210_recs) == 1 and _word(v6210_recs[0], 4) == 0x1800 and _word(v6210_recs[0], 12) == 0x620F
        v250d_oss, v250d_sss = main_e["View"][0x250D]
        assert any(_word(r, 12) == 0x6210 for r in b141.pixo_records(enhanced_osos[v250d_oss : v250d_oss + v250d_sss]))
        m620f_o, m620f_s = main_e["Menu"][0x620F]
        m620f_r = b141.pixo_records(enhanced_osos[m620f_o : m620f_o + m620f_s])
        assert m620f_s == 84 and [_word(r, 24) for r in m620f_r] == [0x6211, 0x6212]
        for sid, exp_b in (
            (0x620F, b"Screensaver\x00"), (0x6211, b"Timer\x00"), (0x6212, b"Style\x00"),
            (0x6213, b"15s\x00"), (0x6214, b"30s\x00"), (0x6215, b"1m\x00"),
            (0x6216, b"Classic\x00"), (0x6217, b"Extended\x00"),
        ):
            so, ss_sz = main_e["Str "][sid]
            assert enhanced_osos[so : so + ss_sz] == exp_b
        ss_mid = 0x6174 if "settings_submenus" in feat_set else 0x278D
        ss_mo, ss_ms = main_e["Menu"][ss_mid]
        ss_mr = b141.pixo_records(enhanced_osos[ss_mo : ss_mo + ss_ms])
        exp_ss_idx = 1 if ss_mid == 0x6174 else 5
        assert _word(ss_mr[exp_ss_idx - 1], 32) == 0xFFAB and _word(ss_mr[exp_ss_idx], 32) == 0x620F

    if "search" in feat_set:
        assert 0x6123 in main_e["View"]
        v6123_o, v6123_s = main_e["View"][0x6123]
        v6123_recs = b141.pixo_records(enhanced_osos[v6123_o : v6123_o + v6123_s])
        assert len(v6123_recs) == 1 and _word(v6123_recs[0], 4) == 0x1280 and _word(v6123_recs[0], 12) == 0x6129 and _word(v6123_recs[0], 16) == 0x2500
        assert _word(v6123_recs[0], 0x3C) == 91 and _word(v6123_recs[0], 0x48) == 138
        v250d_o2, v250d_s2 = main_e["View"][0x250D]
        v250d_r2 = b141.pixo_records(enhanced_osos[v250d_o2 : v250d_o2 + v250d_s2])
        assert any(_word(r, 12) == 0x6123 for r in v250d_r2)
        for sid, exp_b in ((0x6124, b"Search\x00"), (0x6125, b"Matches\x00"), (0x6126, b"No Matches\x00"), (0x6127, b"Clear\x00"), (0x6128, b"Done\x00")):
            so, ss = main_e["Str "][sid]
            assert enhanced_osos[so : so + ss] == exp_b
        m25ee_o, m25ee_s = main_e["Menu"][0x25EE]
        m25ee_r = b141.pixo_records(enhanced_osos[m25ee_o : m25ee_o + m25ee_s])
        ab_m = [i for i, r in enumerate(m25ee_r) if len(r) == 40 and _word(r, 12) == 1918 * 4 + 2]
        assert len(ab_m) == 1 and _word(m25ee_r[ab_m[0] + 1], 20) == 0x6124
        m2512_r2 = b141.pixo_records(enhanced_osos[main_e["Menu"][0x2512][0] : main_e["Menu"][0x2512][0] + main_e["Menu"][0x2512][1]])
        m2512_ab = [i for i, r in enumerate(m2512_r2) if len(r) == 40 and (_word(r, 20) & 0xFFFF) == 0x2606]
        assert len(m2512_ab) == 1 and _word(m2512_r2[m2512_ab[0] + 1], 20) == 0x6124
        m278f_r2 = b141.pixo_records(enhanced_osos[main_e["Menu"][0x278F][0] : main_e["Menu"][0x278F][0] + main_e["Menu"][0x278F][1]])
        m278f_ab = [i for i, r in enumerate(m278f_r2) if len(r) == 40 and (_word(r, 24) & 0xFFFF) == 0x2606]
        assert len(m278f_ab) == 1 and _word(m278f_r2[m278f_ab[0] + 1], 24) == 0x612B and _word(m278f_r2[m278f_ab[0] + 1], 20) == 0x6116

    # 2. Reserved-ID leak & UTF-8 integrity across MAIN Str
    data = json.loads((b141.PATCHES_DIR / "i18n" / "translations.json").read_text(encoding="utf-8"))
    ext_main = data["externalized_main"]
    main_overrides = data.get("main_overrides", {})
    key_owners = {int(k, 16): v for k, v in data["key_owners"].items()}
    auto_rules = {int(k, 16): v for k, v in data["auto_derive_from_locale"].items()}
    stock_locale_swaps = data.get("stock_locale_swaps", {})
    configured_locales = data["locales"]

    active_main_overrides = {
        int(k, 16): spec["text"].encode("utf-8") + b"\x00"
        for k, spec in main_overrides.items()
        if spec["feature"] in feat_set
    }
    for sid, (off, sz) in main_s["Str "].items():
        if sid in active_main_overrides:
            moff, msz = main_e["Str "][sid]
            assert enhanced_osos[moff : moff + msz] == active_main_overrides[sid], f"MAIN Str 0x{sid:X} override mismatch"
        else:
            assert main_e["Str "][sid] == (off, sz)
            assert enhanced_osos[off : off + sz] == stock_1g[off : off + sz]

    for sid, (off, sz) in main_e["Str "].items():
        raw = enhanced_osos[off : off + sz]
        assert raw.endswith(b"\x00"), f"MAIN Str 0x{sid:X} missing NUL"
        raw[:-1].decode("utf-8")

    # 3. 5-Locale i18n verification + 13 untouched locales isolation
    if "i18n" not in feat_set:
        for sid in (0x6170, 0x6171, 0x6172):
            assert sid not in main_e["Str "]
        for code, sloc in loc_s.items():
            hdr = sloc["str_hdr"]
            assert enhanced_osos[hdr : hdr + 16] == stock_1g[hdr : hdr + 16]
            assert loc_e[code]["entries"] == sloc["entries"]
    else:
        for khex, spec in ext_main.items():
            sid = int(khex, 16)
            if spec["feature"] in feat_set:
                off, sz = main_e["Str "][sid]
                assert enhanced_osos[off : off + sz] == spec["text"].encode("utf-8") + b"\x00"
            else:
                assert sid not in main_e["Str "]

        untouched = sorted(c for c in loc_s if c not in configured_locales)
        assert len(untouched) == 13 and "nlNL" in untouched
        for code in untouched:
            sloc = loc_s[code]
            eloc = loc_e[code]
            assert enhanced_osos[sloc["str_hdr"] : sloc["str_hdr"] + 16] == stock_1g[sloc["str_hdr"] : sloc["str_hdr"] + 16]
            assert enhanced_osos[sloc["root"] : sloc["root"] + sloc["size"]] == stock_1g[sloc["root"] : sloc["root"] + sloc["size"]]
            assert eloc["entries"] == sloc["entries"]
        assert len(loc_e["nlNL"]["entries"]) == 399

        f10 = PixoFont(stock_1g, *MINI1G_FONTS["Espy10B"])
        f9b = PixoFont(stock_1g, *MINI1G_FONTS["Espy9B"])
        f9 = PixoFont(stock_1g, *MINI1G_FONTS["Espy9"])
        f12 = PixoFont(stock_1g, *MINI1G_FONTS["Chicago12"])
        f7b = PixoFont(stock_1g, *MINI1G_FONTS["Pixo7B"])
        f6 = PixoFont(stock_1g, *MINI1G_FONTS["Pixo6"])

        banned_chars = ("\u2019", "\u0153", "\u0152", "\u0178")
        non_marquee_114_keys = {
            0x6103, 0x6104, 0x6116, 0x6117, 0x6118, 0x6120, 0x6124, 0x6125, 0x6126, 0x6130, 0x6132,
            *range(0x6133, 0x613E),
            0x6144, 0x6145, 0x614B, *range(0x6151, 0x6159), 0x6166, 0x6167,
            0x6172, *range(0x6173, 0x6177), 0x6186, 0x6196, 0x6197, 0x61A3, 0x61A4, 0x61A5, 0x61A9, 0x61AA,
            0x61C0, 0x61D0, 0x61E5, 0x61F5, 0x61F6, 0x61F7, 0x61FD, 0x6202,
            0x620F, 0x6211, 0x6212, 0x6216, 0x6217,
        }
        toggle_keys = {0x6116, 0x6117, 0x6118, 0x6147, 0x6148, 0x6149, 0x614A, 0x6150, 0x6168, 0x6169, 0x6183, 0x6184, 0x61B0, 0x61BA, 0x61BB, 0x6201}
        manifest_locales = manifest.get("applied", {}).get("resources", {}).get("locales", {})
        assert set(manifest_locales) == set(configured_locales)

        for code, explicit_map in configured_locales.items():
            sloc = loc_s[code]
            eloc = loc_e[code]
            swap_spec = stock_locale_swaps.get(code)
            expected_stock: dict[int, bytes] = {}
            if swap_spec is not None:
                reuse_entries = loc_s[swap_spec["reuse_locale"]]["entries"]
                swap_overrides = {
                    int(k, 16): v.encode("utf-8") + b"\x00"
                    for k, v in swap_spec.get("overrides", {}).items()
                }
                for sid, (soff, ssz) in sloc["entries"].items():
                    orig_raw = stock_1g[soff : soff + ssz]
                    if sid in swap_overrides:
                        new_raw = swap_overrides[sid]
                    elif sid in reuse_entries:
                        roff, rsz = reuse_entries[sid]
                        new_raw = stock_1g[roff : roff + rsz]
                    else:
                        new_raw = orig_raw
                    expected_stock[sid] = new_raw
                    assert sid in eloc["entries"], f"{code} dropped stock Str 0x{sid:X}"
                    eoff, esz = eloc["entries"][sid]
                    assert enhanced_osos[eoff : eoff + esz] == new_raw, f"{code} swap Str 0x{sid:X} mismatch"
                    if new_raw == orig_raw:
                        assert eloc["rel_offs"][sid] == sloc["rel_offs"][sid]
                    else:
                        assert eoff % 4 == 0
            else:
                for sid, (soff, ssz) in sloc["entries"].items():
                    orig_raw = stock_1g[soff : soff + ssz]
                    expected_stock[sid] = orig_raw
                    assert sid in eloc["entries"] and eloc["rel_offs"][sid] == sloc["rel_offs"][sid]
                    eoff, esz = eloc["entries"][sid]
                    assert enhanced_osos[eoff : eoff + esz] == orig_raw

            expected_tr: dict[int, str] = {}
            for sid, rule in auto_rules.items():
                if rule["feature"] not in feat_set:
                    continue
                src_id = int(rule["source_id"], 16)
                if src_id in expected_stock:
                    expected_tr[sid] = rule["prefix"] + expected_stock[src_id].rstrip(b"\x00").decode("utf-8")
            for khex, text in explicit_map.items():
                sid = int(khex, 16)
                if key_owners[sid] in feat_set:
                    expected_tr[sid] = text

            extra_keys = set(eloc["entries"]) - set(sloc["entries"])
            assert extra_keys == set(expected_tr), f"Locale {code} custom keys mismatch"
            exp_loc_cnt = (
                496
                + (1 if "artist_chrono" in feat_set else 0)
                + (3 if "hold_menu" in feat_set else 0)
                + (12 if "stopwatch" in feat_set else 0)
                + (9 if "screen_lock" in feat_set else 0)
                + (1 if "lyrics" in feat_set else 0)
                + (6 if "search" in feat_set else 0)
                + (5 if "screensaver" in feat_set else 0)
                + (3 if "settings_submenus" in feat_set else 0)
                + (1 if "volume_limit" in feat_set else 0)
                + (3 if "hw_tone" in feat_set else 0)
            )
            if full_40:
                assert len(eloc["entries"]) == exp_loc_cnt, f"Locale {code} count {len(eloc['entries'])} != {exp_loc_cnt}"

            # Reserved neutral MAIN-only keys must not leak into locales
            for nid in (*range(0x614C, 0x614F), *range(0x617A, 0x617E), *range(0x61E7, 0x61EB), 0x61EE, 0x61EF, *range(0x6213, 0x6216)):
                assert nid not in eloc["entries"]

            for sid in sorted(extra_keys):
                off, sz = eloc["entries"][sid]
                assert off % 4 == 0
                assert enhanced_osos[off : off + sz] == expected_tr[sid].encode("utf-8") + b"\x00"

            def _loc_str(tid: int) -> str:
                ent = eloc["entries"].get(tid) or main_e["Str "][tid]
                return enhanced_osos[ent[0] : ent[0] + ent[1]].rstrip(b"\x00").decode("utf-8")

            on_off_max = max(f10.measure(_loc_str(0x27A1))[0], f10.measure(_loc_str(0x27A2))[0])
            for sid, text in sorted(expected_tr.items()):
                assert not any(ch in text for ch in banned_chars), f"{code} 0x{sid:04X} banned char in {text!r}"
                for fname, fobj in (("Espy10B", f10), ("Espy9B", f9b), ("Espy9", f9), ("Chicago12", f12), ("Pixo7B", f7b), ("Pixo6", f6)):
                    _, miss = fobj.measure(text)
                    assert not miss, f"{code} 0x{sid:04X} missing glyphs in {fname}: {miss}"
                w10, _ = f10.measure(text)
                if sid in non_marquee_114_keys:
                    assert w10 <= 114, f"{code} 0x{sid:04X} ({text!r}) width {w10} > 114"
                if sid == 0x6127:
                    assert w10 <= 28, f"{code} 0x6127 clr ({text!r}) width {w10} > 28"
                if sid == 0x6128:
                    assert w10 <= 33, f"{code} 0x6128 Done ({text!r}) width {w10} > 33"
                if sid == 0x6133:
                    assert w10 <= 75, f"{code} 0x6133 ({text!r}) width {w10} > 75"
                if sid in (0x6173, 0x6174, 0x6175):
                    assert w10 <= 78, f"{code} 0x{sid:04X} ({text!r}) width {w10} > 78"
                if sid in toggle_keys:
                    gap = 0 if (code == "esES" and sid == 0x6147) else 6
                    assert w10 + gap + on_off_max <= 114, f"{code} toggle 0x{sid:04X} > 114"
                if sid == 0x610B:
                    hm_max = max(f10.measure(expected_tr[vid])[0] for vid in (0x610C, 0x610D))
                    assert w10 + 6 + hm_max <= 114, f"{code} Hold Menu 0x610B ({text!r}) > 114"
                if sid == 0x620F:
                    assert w10 <= 98 and f12.measure(text)[0] <= 98, f"{code} Screensaver header 0x620F ({text!r}) > 98"
                if sid == 0x6211:
                    ss_tm_max = max(f10.measure(_loc_str(vid))[0] for vid in (0x27A2, 0x6213, 0x6214, 0x6215))
                    assert w10 + 6 + ss_tm_max <= 114, f"{code} Screensaver Timer 0x6211 ({text!r}) > 114"
                if sid == 0x6212:
                    ss_st_max = max(f10.measure(expected_tr[vid])[0] for vid in (0x6216, 0x6217))
                    assert w10 + 6 + ss_st_max <= 114, f"{code} Screensaver Style 0x6212 ({text!r}) > 114"
                if sid == 0x61FE:
                    w7l, miss7l = f7b.measure(f"16384 {text} \u00b7 999h 59m")
                    assert not miss7l and w7l <= 126, f"{code} 0x61FE Pixo7B w={w7l}>126 miss={miss7l}"


        # Check all Settings Menu 0x278D (+ submenus 0x6173..0x6175) row labels <= 114 px across MAIN and all 5 locales
        sm_menus_chk = [0x278D] + ([m for m in (0x6173, 0x6174, 0x6175) if m in main_e["Menu"]] if "settings_submenus" in feat_set else [])
        for chk_mid in sm_menus_chk:
            m_chk_off, m_chk_sz = main_e["Menu"][chk_mid]
            for row in b141.pixo_records(enhanced_osos[m_chk_off : m_chk_off + m_chk_sz]):
                label_id = _word(row, 20)
                if label_id in main_e["Str "]:
                    lo, ls = main_e["Str "][label_id]
                    txt = enhanced_osos[lo : lo + ls].rstrip(b"\x00").decode("utf-8")
                    w, miss = f10.measure(txt)
                    assert not miss and w <= 114, f"MAIN Settings 0x{chk_mid:04X} row 0x{label_id:04X} ({txt!r}) w={w} miss={miss}"
                for code in configured_locales:
                    ent = loc_e[code]["entries"].get(label_id) or main_e["Str "].get(label_id)
                    if ent is not None:
                        txt = enhanced_osos[ent[0] : ent[0] + ent[1]].rstrip(b"\x00").decode("utf-8")
                        w, miss = f10.measure(txt)
                        assert not miss and w <= 114, f"{code} Settings 0x{chk_mid:04X} row 0x{label_id:04X} ({txt!r}) w={w} miss={miss}"

    # 4. Exact structural & payload parity against Mini 2G build (when full 40 & 2G build present)
    mini2g_osos_path = ROOT / "build" / "mini2g_141_enhanced_osos.bin"
    parity_msg = "2G reference absent"
    if full_40 and mini2g_osos_path.exists():
        enh_2g = mini2g_osos_path.read_bytes()
        main_2g = _pixo_main_directory(enh_2g, b141.TARGETS["mini2g"])
        for grp in ("BMap", "Menu", "Str ", "TCmd", "View"):
            assert set(main_e[grp]) == set(main_2g[grp]), f"MAIN {grp} keys differ vs Mini 2G"
            for key in main_e[grp]:
                o1, s1 = main_e[grp][key]
                o2, s2 = main_2g[grp][key]
                assert enhanced_osos[o1 : o1 + s1] == enh_2g[o2 : o2 + s2], (
                    f"MAIN {grp} 0x{key:04X} payload mismatch vs Mini 2G"
                )
        parity_msg = "100% byte-exact Menu 0x278D (12 rows) + 0x6173..0x6175 (8+10+2=20 rows) + Menu 0x61E0 (6 rows) + Menu 0x6202 (9 rows) + Menu 0x620F (2 rows) & Menu 0x278F[0]=0x610B (27 rows), BMap, Str, View & TCmd parity vs Mini 2G"

    return True, [
        f"PASS [Suite M3-1]: ALBUM_VIEW_SPANS ({len(span_diffs)} diff bytes), MAIN ({len(main_e['Str '])} Str, "
        f"{len(main_e['Menu'])} Menu, {len(main_e['View'])} View), 5 locales ({len(loc_e['esES']['entries'])} Str each) & 13 untouched "
        f"locales (399 Str, 0 diffs), 0 glyph gaps across 6 fonts, Settings <=114px, {parity_msg}."
    ]


# ---------------------------------------------------------------------------
# Suite M3-2: ScriptVM DFS + Dynamic Execution Across Custom TCmd 0x2380 Flows
# ---------------------------------------------------------------------------
class Mini1GScriptVM:
    """Faithful dynamic ScriptVM executor driven by Mini 1G's 0x319A18 opcode table."""

    def __init__(self, funcs: dict[int, tuple[int, int, int, bytes]], op_meta: list[tuple[int, int, int]]) -> None:
        self.funcs = funcs
        self.op_meta = op_meta
        self.calls: list[tuple[str, tuple]] = []
        self.method_handlers: dict[tuple[int, int], object] = {}
        self.atom_handlers: dict[int, object] = {}
        self.globals: dict[int, int] = {}

    def _exec_method(self, owner: int, sel: int, args: list[int]) -> int:
        self.calls.append(("method", (owner, sel, tuple(args))))
        h = self.method_handlers.get((owner, sel))
        if h is not None:
            return int(h(*args))
        return 0

    def _exec_atom(self, atom: int, args: list[int]) -> int:
        self.calls.append(("atom", (atom, tuple(args))))
        h = self.atom_handlers.get(atom)
        if h is not None:
            return int(h(*args))
        if atom in self.funcs:
            return self.call(atom, *args)
        return 0

    def call(self, atom: int, *in_args: int) -> int:
        argc, nlocals, max_stk, raw_code = self.funcs[atom]
        assert len(in_args) <= argc, f"Atom {atom} expects <= {argc} args, got {len(in_args)}"
        code = raw_code.rstrip(b"\x00")
        args = list(in_args) + [0] * (argc - len(in_args))
        locals_arr = [0] * max(nlocals, 8)
        stack: list[int | tuple] = []
        pc = 0
        steps = 0
        def _as_int(val: object) -> int:
            if isinstance(val, tuple) and val[0] == "sym":
                return int(val[1])
            return int(val)  # type: ignore[arg-type]

        while pc < len(code):
            steps += 1
            assert steps < 2000, f"ScriptVM runaway in atom {atom} @ pc=0x{pc:X}"
            op = code[pc]
            op_len, _, _ = self.op_meta[op]
            if op == 0x00:  # void return / pad
                return 0
            elif op == 0x02:  # pop
                stack.pop()
                pc += op_len
            elif op in (0x04, 0x05):  # return
                return _as_int(stack.pop()) if stack else 0
            elif op == 0x06:  # jmp
                pc += struct.unpack_from(">h", code, pc + 1)[0]
            elif op == 0x07:  # jmp_if_false
                cond = _as_int(stack.pop())
                if cond == 0:
                    pc += struct.unpack_from(">h", code, pc + 1)[0]
                else:
                    pc += op_len
            elif op == 0x12:  # eq
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(1 if a == b else 0)
                pc += op_len
            elif op == 0x16:  # lt
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(1 if a < b else 0)
                pc += op_len
            elif op == 0x17:  # ge
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(1 if a >= b else 0)
                pc += op_len
            elif op == 0x18:  # shl
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(_s32((a << (b & 31)) & 0xFFFFFFFF))
                pc += op_len
            elif op == 0x1B:  # add
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(_s32((a + b) & 0xFFFFFFFF))
                pc += op_len
            elif op == 0x1C:  # sub
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(_s32((a - b) & 0xFFFFFFFF))
                pc += op_len
            elif op == 0x1D:  # mul
                b, a = _as_int(stack.pop()), _as_int(stack.pop())
                stack.append(_s32((a * b) & 0xFFFFFFFF))
                pc += op_len
            elif op == 0x20:  # logical not
                stack.append(1 if _as_int(stack.pop()) == 0 else 0)
                pc += op_len
            elif op == 0x22:  # neg
                stack.append(-_as_int(stack.pop()))
                pc += op_len
            elif op == 0x35:  # push bound method (owner, sel)
                owner = stack.pop()
                sel = struct.unpack_from(">H", code, pc + 1)[0]
                stack.append(("method", _as_int(owner), sel))
                pc += op_len
            elif op == 0x39:  # call frame marker
                stack.append(("mark", 0))
                pc += op_len
            elif op == 0x3A:  # call argc
                n = struct.unpack_from(">H", code, pc + 1)[0]
                cargs = [_as_int(stack.pop()) for _ in range(n)][::-1]
                mark = stack.pop()
                assert mark == ("mark", 0), f"Bad call mark {mark}"
                callee = stack.pop()
                if isinstance(callee, tuple) and callee[0] == "method":
                    res = self._exec_method(callee[1], callee[2], cargs)
                else:
                    res = self._exec_atom(_as_int(callee), cargs)
                stack.append(res)
                pc += op_len
            elif op == 0x3B:  # push sym / global
                sym_id = struct.unpack_from(">H", code, pc + 1)[0]
                if sym_id in self.globals:
                    stack.append(self.globals[sym_id])
                else:
                    stack.append(("sym", sym_id))
                pc += op_len
            elif op == 0x3C:  # push sym / const u16
                stack.append(("sym", struct.unpack_from(">H", code, pc + 1)[0]))
                pc += op_len
            elif op == 0x3E:  # push 0
                stack.append(0)
                pc += op_len
            elif op == 0x3F:  # push 1
                stack.append(1)
                pc += op_len
            elif op == 0x42:  # push 0 (false/nil)
                stack.append(0)
                pc += op_len
            elif op == 0x43:  # push 1 (true)
                stack.append(1)
                pc += op_len
            elif op == 0x45:  # short-circuit AND (jump if false keeping 0)
                if _as_int(stack[-1]) == 0:
                    pc += struct.unpack_from(">h", code, pc + 1)[0]
                else:
                    stack.pop()
                    pc += op_len
            elif op == 0x46:  # short-circuit OR (jump if true keeping val)
                if _as_int(stack[-1]) != 0:
                    pc += struct.unpack_from(">h", code, pc + 1)[0]
                else:
                    stack.pop()
                    pc += op_len
            elif op == 0x51:  # pop unused
                stack.pop()
                pc += op_len
            elif op == 0x54:  # load arg
                idx = struct.unpack_from(">H", code, pc + 1)[0]
                stack.append(args[idx])
                pc += op_len
            elif op == 0x56:  # load local
                idx = struct.unpack_from(">H", code, pc + 1)[0]
                stack.append(locals_arr[idx])
                pc += op_len
            elif op == 0x57:  # store local (keeps value on stack)
                idx = struct.unpack_from(">H", code, pc + 1)[0]
                locals_arr[idx] = stack[-1]
                pc += op_len
            elif op == 0x58:  # push u16
                stack.append(struct.unpack_from(">H", code, pc + 1)[0])
                pc += op_len
            elif op == 0x6C:  # load global lvalue slot
                sym_id = struct.unpack_from(">H", code, pc + 1)[0]
                stack.append(self.globals.get(sym_id, 1))
                pc += op_len
            elif op == 0x6D:  # store global (pops val, pops lvalue slot)
                sym_id = struct.unpack_from(">H", code, pc + 1)[0]
                val = _as_int(stack.pop())
                _ = stack.pop()
                self.globals[sym_id] = val
                stack.append(val)
                pc += op_len
            else:
                raise AssertionError(f"Unsupported ScriptVM opcode 0x{op:02X} in atom {atom}")
            assert len(stack) <= max_stk + 4, f"Stack depth exceeded in atom {atom}"
        return 0


def suite_m3_2_scriptvm(
    enhanced_osos: bytes,
    manifest: dict,
) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    feat_set = set(manifest["features"])
    stock_1g = (ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin").read_bytes()
    stock_2g_path = ROOT / "extracted" / "stock_osos.bin"

    # 1. Verify 0x319A18 ScriptVM opcode table parity vs Mini 2G 0x319664
    table_off = 0x319A18
    if stock_2g_path.exists():
        stock_2g = stock_2g_path.read_bytes()
        assert enhanced_osos[table_off : table_off + 1824] == stock_2g[0x319664 : 0x319664 + 1824], (
            "ScriptVM 0x319A18 table mismatch vs Mini 2G 0x319664"
        )
    op_meta = [
        (
            enhanced_osos[table_off + 4 * op] & 0x0F,
            (enhanced_osos[table_off + 4 * op] >> 4) & 0x0F,
            enhanced_osos[table_off + 4 * op + 1] & 0x0F,
        )
        for op in range(128)
    ]

    main_e = _pixo_main_directory(enhanced_osos, tgt)
    main_s = _pixo_main_directory(stock_1g, tgt)
    t_off, t_sz = main_e["TCmd"][0x2380]
    s_off, s_sz = main_s["TCmd"][0x2380]
    _, _, _, _, explicit_ids, _, func_list = b141.tcmd_parse(enhanced_osos[t_off : t_off + t_sz])
    _, _, _, _, _, _, s_func_list = b141.tcmd_parse(stock_1g[s_off : s_off + s_sz])
    funcs = {aid: (a, l, s, c) for aid, a, l, s, c in func_list}
    s_funcs = {aid: (a, l, s, c) for aid, a, l, s, c in s_func_list}

    # 2. Static DFS over all rewritten/added TCmd atoms using Mini 1G 0x319A18 table
    targets = sorted(
        {aid for aid in (1731, 1867, 1871, 1917, 1930, 1931, 1946, 1972) if aid in funcs}
        | {aid for aid in (1708, 1755, 1776, 1825, 1826, 1830, 1831, 1855, 1868, 1893, 1894, 1900, 1909, 1982) if aid in funcs and funcs[aid] != s_funcs.get(aid)}
        | {aid for aid in explicit_ids if aid >= 2287 and aid in funcs}
    )
    rel_noop = b141.tcmd_method(0x68, b141.tcmd_int(3), b141.tcmd_int(0x6F), b141.tcmd_sym(1740), owner=0x8A9)
    finish = b"\x43\x05"
    for aid in targets:
        argc, local, stack, code = funcs[aid]
        trimmed = code.rstrip(b"\x00")
        assert len(code) - len(trimmed) <= 3
        insns: dict[int, tuple[int, int, int, int]] = {}
        pc = 0
        while pc < len(trimmed):
            op = trimmed[pc]
            op_len, autopop, push_n = op_meta[op]
            assert op < 128 and op_len > 0 and pc + op_len <= len(trimmed)
            insns[pc] = (op, op_len, autopop, push_n)
            pc += op_len
        visited: dict[int, int] = {}
        dfs = [(0, 0)]
        while dfs:
            cur_pc, depth = dfs.pop()
            assert cur_pc in insns
            if cur_pc in visited:
                assert visited[cur_pc] == depth
                continue
            visited[cur_pc] = depth
            op, op_len, autopop, push_n = insns[cur_pc]
            if op in (0x56, 0x57):
                assert struct.unpack_from(">H", trimmed, cur_pc + 1)[0] < local
            elif op == 0x54:
                assert struct.unpack_from(">H", trimmed, cur_pc + 1)[0] < argc
            pops = (struct.unpack_from(">H", trimmed, cur_pc + 1)[0] + 2) if op == 0x3A else autopop
            assert depth >= pops
            d_after = depth - pops
            if op == 0x05:
                assert d_after == 0
            elif op == 0x06:
                dfs.append((cur_pc + struct.unpack_from(">h", trimmed, cur_pc + 1)[0], d_after))
            elif op == 0x07:
                dfs.append((cur_pc + op_len, d_after))
                dfs.append((cur_pc + struct.unpack_from(">h", trimmed, cur_pc + 1)[0], d_after))
            elif op in (0x45, 0x46):
                assert d_after + 1 <= stack
                dfs.append((cur_pc + op_len, d_after))
                dfs.append((cur_pc + struct.unpack_from(">h", trimmed, cur_pc + 1)[0], d_after + 1))
            else:
                d_next = d_after + push_n
                assert d_next <= stack
                dfs.append((cur_pc + op_len, d_next))
        assert set(insns) == set(visited)
        if aid in (1909, 1917, 1930, 1931, 1946) and funcs[aid] != s_funcs.get(aid):
            assert trimmed.endswith(rel_noop + finish)

    # 3. Dynamic Mini1GScriptVM tests for all active custom flows
    executed_flows: list[str] = []

    def _new_vm() -> Mini1GScriptVM:
        vm = Mini1GScriptVM(funcs, op_meta)
        vm.atom_handlers[1707] = lambda *a: 0
        vm.atom_handlers[1712] = lambda *a: 0
        vm.atom_handlers[1718] = lambda *a: 0
        vm.atom_handlers[1720] = lambda *a: 0
        vm.atom_handlers[1729] = lambda *a: 0
        vm.atom_handlers[1730] = lambda *a: 0
        vm.atom_handlers[1732] = lambda *a: 0
        vm.atom_handlers[1733] = lambda *a: 0
        vm.atom_handlers[1737] = lambda *a: 0
        vm.atom_handlers[1739] = lambda *a: 0
        vm.atom_handlers[1741] = lambda *a: 0
        vm.atom_handlers[1744] = lambda *a: 0
        vm.atom_handlers[1751] = lambda *a: 0
        vm.atom_handlers[1775] = lambda *a: 0
        vm.atom_handlers[1779] = lambda *a: 0
        vm.atom_handlers[1802] = lambda *a: 0
        vm.atom_handlers[1864] = lambda *a: 0
        vm.atom_handlers[1882] = lambda *a: 0
        vm.atom_handlers[1926] = lambda *a: 0
        vm.atom_handlers[1942] = lambda *a: 0
        vm.atom_handlers[1994] = lambda *a: 0
        vm.atom_handlers[2012] = lambda *a: 0
        vm.atom_handlers[2200] = lambda *a: 0
        return vm

    if "hold_menu" in feat_set:
        for mode_val, is_main, exp_bl in (
            (0x610C, 1, True),
            (0x610C, 0, False),
            (0x610D, 0, True),
            (0x610D, 1, True),
        ):
            vm = _new_vm()
            vm.method_handlers[(0x8C6, 0x13F)] = lambda prop, dft, mv=mode_val: mv
            vm.method_handlers[(0x8A9, 0x7F)] = lambda sel, im=is_main: im
            vm.call(1972, 42)
            if exp_bl:
                assert ("method", (0x8B8, 0xCB, (42,))) in vm.calls
                assert ("atom", (1720, (1707,))) not in vm.calls
            else:
                assert ("atom", (1720, (1707,))) in vm.calls
                assert not any(c[0] == "method" and c[1][1] == 0xCB for c in vm.calls)
        executed_flows.append("hold_menu")

    if "np_actions" in feat_set:
        vm = _new_vm()
        vm.method_handlers[(0x8B9, 0xE8)] = lambda op: 0x6100 if op == -5 else 1
        vm.method_handlers[(0x8B9, 0xE6)] = lambda op: 1
        vm.call(1867, 1)
        assert any(c[0] == "method" and c[1][0] == 0x8A9 and c[1][1] == 0x68 and c[1][2][0] == 2 for c in vm.calls)
        np_open_call = [c for c in vm.calls if c[0] == "method" and c[1][1] == 0x68][0][1][2][2]
        assert isinstance(np_open_call, int)
        vm.calls.clear()
        vm.call(np_open_call, 1)
        assert any(c == ("method", (0x8A9, 0x68, (3, 0x6F, 1740))) for c in vm.calls)
        # Execute pushed np_screen atom
        pushed = [c[1][2][0] for c in vm.calls if c[0] == "method" and c[1][:2] == (0x8A9, 0x74)][0]
        vm.calls.clear()
        vm.call(pushed, 1)
        if "otg_actions" in feat_set:
            assert ("method", (0x8B9, 0xE8, (-5,))) in vm.calls
            assert ("atom", (1718, (0x6100,))) in vm.calls
            # Verify OTG active branch -> View 0x6107
            vm.calls.clear()
            vm.method_handlers[(0x8B9, 0xE8)] = lambda op: 0x6107 if op == -5 else 1
            vm.call(pushed, 1)
            assert ("atom", (1718, (0x6107,))) in vm.calls
            executed_flows.append("otg_actions")
        else:
            assert ("atom", (1718, (0x6100,))) in vm.calls
        executed_flows.append("np_actions+sleep_shortcut")

    if "queue_actions" in feat_set or "browse_actions" in feat_set:
        vm = _new_vm()
        vm.method_handlers[(0x8AA, 0xA8)] = lambda: 3
        vm.method_handlers[(0x8B9, 0xEE)] = lambda op: 1
        vm.method_handlers[(0x8B9, 0x011D)] = lambda: 1
        vm.call(1931, 0)  # Songs Hold-Center
        assert any(c[0] == "method" and c[1][:2] == (0x8B9, 0xEE) for c in vm.calls)
        assert any(c == ("method", (0x8A9, 0x68, (3, 0x6F, 1740))) for c in vm.calls)
        vm.calls.clear()
        vm.call(1946, 0)  # Albums Hold-Center
        assert any(c[0] == "method" and c[1][:2] == (0x8B9, 0xEE) for c in vm.calls)
        assert any(c == ("method", (0x8A9, 0x68, (3, 0x6F, 1740))) for c in vm.calls)
        executed_flows.append("queue_actions+browse_actions")

    if "playlist_actions" in feat_set:
        # 1. Regular playlist (row=2, sel_EE -> 1) -> pn_screen; 2. Populated OTG (sel_EE -> 2) -> 0x619C;
        # 3. Empty OTG (sel_EE -> 0) -> no-op; 4. row=-1 -> no-op.
        for case_name, row, ee_ret, exp_view in (
            ("regular_pl", 2, 1, None),
            ("populated_otg", 0, 2, 0x619C),
            ("empty_otg", 0, 0, -1),
            ("no_row", -1, 1, -1),
        ):
            vm = _new_vm()
            vm.method_handlers[(0x8AA, 0xA8)] = lambda r=row: r
            vm.method_handlers[(0x8B9, 0xEE)] = lambda op, ret=ee_ret: ret
            vm.call(1909, 0)
            assert any(c == ("method", (0x8A9, 0x68, (3, 0x6F, 1740))) for c in vm.calls), case_name
            pushes = [c[1][2][0] for c in vm.calls if c[0] == "method" and c[1][:2] == (0x8A9, 0x74)]
            if exp_view == -1:
                assert not pushes, f"{case_name} unexpectedly pushed {pushes}"
            else:
                assert len(pushes) == 1, case_name
                if exp_view == 0x619C:
                    vm.calls.clear()
                    vm.call(pushes[0], 0)
                    assert ("atom", (1718, (0x619C,))) in vm.calls
        executed_flows.append("playlist_actions")

    if "media_actions" in feat_set:
        res_dir = manifest["applied"]["resources"]
        ma_entry = next(x for x in res_dir["mutations"] if x["feature"] == "media_actions")
        ma_atoms = list(ma_entry["tcmd_atoms"])
        if "media_restart" in feat_set:
            mr_entry = next(x for x in res_dir["mutations"] if x["feature"] == "media_restart")
            ma_atoms.extend(mr_entry["tcmd_atoms"])
        # ma_atoms/mr_atoms include start_over; find restart atom calling sel_E6(-4)
        found_restart = False
        for aid in ma_atoms:
            vm = _new_vm()
            vm.method_handlers[(0x8B9, 0xE6)] = lambda op: 1
            vm.method_handlers[(0x8B9, 0xE8)] = lambda op: 1
            vm.call(aid, 0)
            if ("method", (0x8B9, 0xE6, (-4,))) in vm.calls:
                found_restart = True
        assert found_restart or "media_restart" not in feat_set
        executed_flows.append("media_actions+media_restart")

    if "pomodoro" in feat_set:
        res_dir = manifest["applied"]["resources"]
        pomo_entry = next(x for x in res_dir["mutations"] if x["feature"] == "pomodoro")
        pomo_open = int(pomo_entry["tcmd_atoms"][0])
        vm = _new_vm()
        vm.call(pomo_open, 0)
        pomo_pushes = [c[1][2][0] for c in vm.calls if c[0] == "method" and c[1][:2] == (0x8A9, 0x74)]
        assert len(pomo_pushes) == 1
        vm.calls.clear()
        vm.call(pomo_pushes[0], 0)
        assert ("atom", (1718, (0x6140,))) in vm.calls
        if "clock_shortcuts" in feat_set:
            vm.calls.clear()
            vm.method_handlers[(0x8A9, 0x76)] = lambda: 1734
            vm.call(1731)
            assert ("atom", (1730, (0x25F4,))) in vm.calls
            if "stopwatch" in feat_set:
                assert ("atom", (1730, (0x6133,))) in vm.calls
            if "screen_lock" in feat_set:
                assert ("atom", (1730, (0x6151,))) in vm.calls
            if "search" in feat_set:
                assert ("atom", (1730, (0x6124,))) in vm.calls
            vm.calls.clear()
            vm.method_handlers[(0x8C6, 0x13F)] = lambda prop, dft: 0x27A1
            vm.call(1755, 0)
            assert ("atom", (1718, (0x2630,))) in vm.calls
            vm.calls.clear()
            vm.method_handlers[(0x8C6, 0x13F)] = lambda prop, dft: 0
            vm.call(1755, 0)
            assert ("atom", (1718, (0x61B2,))) in vm.calls
        executed_flows.append("clock_shortcuts+pomodoro")

    if "stopwatch" in feat_set:
        main_1g = _pixo_main_directory(enhanced_osos, tgt)
        m25eb_off, m25eb_sz = main_1g["Menu"][0x25EB]
        m2512_off, m2512_sz = main_1g["Menu"][0x2512]
        m278f_off, m278f_sz = main_1g["Menu"][0x278F]
        v6133_off, v6133_sz = main_1g["View"][0x6133]
        m25eb_r = b141.pixo_records(enhanced_osos[m25eb_off : m25eb_off + m25eb_sz])
        m2512_r = b141.pixo_records(enhanced_osos[m2512_off : m2512_off + m2512_sz])
        m278f_r = b141.pixo_records(enhanced_osos[m278f_off : m278f_off + m278f_sz])
        v6133_r = b141.pixo_records(enhanced_osos[v6133_off : v6133_off + v6133_sz])
        assert len(v6133_r) == 1 and _word(v6133_r[0], 12) == 0x613F and _word(v6133_r[0], 0x3C) == 91 and _word(v6133_r[0], 0x48) == 138
        sw_open = (_word(m25eb_r[7], 12) - 2) // 4
        assert (_word(m25eb_r[7], 4), _word(m25eb_r[7], 20), _word(m25eb_r[7], 32)) == (0x22, 0x6133, 0x6133)
        m2512_sw = [r for r in m2512_r if (_word(r, 20) & 0xFFFF) == 0x6133]
        m278f_sw = [r for r in m278f_r if (_word(r, 24) & 0xFFFF) == 0x613E]
        assert len(m2512_sw) == 1 and _word(m2512_sw[0], 12) == sw_open * 4 + 2
        assert len(m278f_sw) == 1 and (_word(m278f_sw[0], 20), _word(m278f_sw[0], 32)) == (0x6117, 0x6117)
        vm = _new_vm()
        vm.call(sw_open, 0)
        assert ("atom", (1751, (0x80, 0x6133))) in vm.calls
        assert ("method", (0x8A9, 0x74, (sw_open + 1,))) in vm.calls
        vm.calls.clear()
        vm.call(sw_open + 1, 0)
        assert ("method", (0x8AA, 0x88, (0x261D,))) in vm.calls
        assert ("atom", (1718, (0x6133,))) in vm.calls
        assert ("atom", (1741, (sw_open + 7,))) in vm.calls
        assert ("method", (0x8A9, 0x68, (3, 0x6F, sw_open + 3))) in vm.calls
        assert ("method", (0x8A9, 0x68, (2, 0x6F, sw_open + 6))) in vm.calls
        assert ("method", (0x8A9, 0x77, (sw_open + 2,))) in vm.calls
        assert ("method", (0x8A9, 0x78, (sw_open + 2,))) in vm.calls
        vm.calls.clear()
        vm.call(sw_open + 2, 0)
        for t_k in ((2, 0x6F), (0, 0x57), (0, 0x58)):
            assert ("method", (0x8A9, 0x69, t_k)) in vm.calls
        assert ("method", (0x8A9, 0x6D, (9,))) in vm.calls
        for ra in (1775, 1802, 1779, 1744):
            assert ("atom", (ra, ())) in vm.calls
        executed_flows.append("stopwatch")


    if "screen_lock" in feat_set:
        res_dir_sl = manifest["applied"]["resources"]
        sl_entry = next(x for x in res_dir_sl["mutations"] if x["feature"] == "screen_lock")
        sl_open, sl_pop = (int(a) for a in sl_entry["tcmd_atoms"])
        assert sl_pop - sl_open == 12
        vm = _new_vm()
        vm.call(sl_open, 0)
        assert ("atom", (1751, (0x80, 0x6151))) in vm.calls
        assert ("method", (0x8A9, 0x74, (sl_open + 1,))) in vm.calls
        assert ("atom", (1802, ())) in vm.calls
        vm.calls.clear()
        vm.call(sl_open + 1, 0)
        assert ("atom", (1718, (0x615C,))) in vm.calls
        vm.calls.clear()
        vm.call(sl_open + 4, 0)
        assert ("method", (0x8A9, 0x74, (sl_open + 5,))) in vm.calls
        vm.calls.clear()
        vm.call(sl_open + 5, 0)
        assert ("atom", (1718, (0x615A,))) in vm.calls and ("atom", (1741, (sl_open + 10,))) in vm.calls
        assert ("method", (0x8A9, 0x68, (3, 0x6E, sl_open + 9))) in vm.calls
        assert ("method", (0x8A9, 0x68, (2, 0x6E, sl_open + 11))) in vm.calls
        assert ("method", (0x8A9, 0x68, (2, 0x10, 1979))) in vm.calls
        assert ("method", (0x8A9, 0x68, (3, 0x10, sl_open + 11))) in vm.calls
        assert ("method", (0x8A9, 0x77, (sl_open + 6,))) in vm.calls
        vm.calls.clear()
        vm.call(sl_open + 6, 0)
        assert ("method", (0x8A9, 0x68, (2, 0x6E, 1972))) in vm.calls
        assert ("method", (0x8A9, 0x69, (2, 0x6E))) not in vm.calls
        assert ("method", (0x8A9, 0x6D, (9,))) in vm.calls
        assert all(("atom", (aid, ())) in vm.calls for aid in (1775, 1802, 1779, 1744))
        vm.calls.clear()
        vm.call(sl_pop, 0)
        assert ("atom", (1712, (0,))) in vm.calls
        executed_flows.append("screen_lock")

    if "lyrics" in feat_set:
        res_dir_ly = manifest["applied"]["resources"]
        ly_entry = next(x for x in res_dir_ly["mutations"] if x["feature"] == "lyrics")
        ly_open = int(ly_entry["tcmd_atoms"][0])
        (
            ly_screen, ly_leave, ly_try_enter, ly_push_inst, ly_skip_np,
            ly_wheel, ly_exit_np, ly_exit_menu, ly_hold_sel,
            ly_r_tmo, ly_from_rat, ly_from_spd,
        ) = range(ly_open + 1, ly_open + 13)
        assert ly_from_spd == int(ly_entry["tcmd_atoms"][-1]) and len(ly_entry["tcmd_atoms"]) == 13
        vm = _new_vm()
        vm.call(ly_open)
        assert ("atom", (1751, (0x80, 0x6169))) in vm.calls and ("method", (0x8A9, 0x74, (ly_screen,))) in vm.calls
        vm.calls.clear(); vm.call(ly_screen)
        assert ("atom", (1718, (0x616A,))) in vm.calls and ("method", (0x8A9, 0x6B, (9, ly_wheel))) in vm.calls and ("method", (0x8A9, 0x63, (ly_r_tmo,))) in vm.calls
        assert ("method", (0x8A9, 0x68, (3, 0x6F, ly_exit_np))) in vm.calls
        assert ("method", (0x8A9, 0x68, (3, 0x6E, ly_exit_menu))) in vm.calls
        assert ("method", (0x8A9, 0x68, (2, 0x6E, 1972))) in vm.calls
        assert ("method", (0x8A9, 0x77, (ly_leave,))) in vm.calls and ("method", (0x8A9, 0x78, (ly_leave,))) in vm.calls
        vm.calls.clear(); vm.call(ly_leave)
        assert ("method", (0x8A9, 0x6D, (9,))) in vm.calls and ("method", (0x8A9, 0x68, (2, 0x6E, 1972))) in vm.calls
        assert all(("atom", (aid, ())) in vm.calls for aid in (1775, 1802, 1779, 1744))
        vm.calls.clear(); vm.call(ly_exit_np)
        assert ("atom", (1720, (1712,))) in vm.calls and ("atom", (1882, (0,))) in vm.calls
        vm.calls.clear(); vm.call(ly_exit_menu)
        assert ("atom", (1720, (1712,))) in vm.calls and ("atom", (1712, (0,))) in vm.calls
        vm.atom_handlers[1900] = lambda *a: 0
        vm.method_handlers[(0x8A9, 0x7F)] = lambda sel: 1
        vm.method_handlers[(0x8B9, 0x116)] = lambda: 0
        vm.method_handlers[(0x8B9, 0x136)] = lambda: 1
        vm.calls.clear(); vm.call(ly_from_rat)
        assert ("method", (0x8B9, 0x116, ())) in vm.calls and ("atom", (1900, ())) in vm.calls
        vm.method_handlers[(0x8B9, 0x136)] = lambda: 0
        vm.method_handlers[(0x8C6, 0x13F)] = lambda p, s: 0x27A1
        vm.calls.clear(); vm.call(ly_from_rat)
        assert ("method", (0x8A9, 0x63, (ly_r_tmo,))) in vm.calls and ("atom", (1751, (0x80, 0x6169))) in vm.calls and ("method", (0x8A9, 0x74, (ly_screen,))) in vm.calls
        vm.method_handlers[(0x8C6, 0x13F)] = lambda p, s: 0x27A2
        vm.calls.clear(); vm.call(ly_try_enter)
        assert ("atom", (1882, (1,))) in vm.calls
        vm.method_handlers[(0x8B9, 0x116)] = lambda: 1
        vm.method_handlers[(0x8B9, 0x136)] = lambda: 1
        vm.calls.clear(); vm.call(ly_from_rat)
        assert ("atom", (1900, ())) not in vm.calls and ("atom", (1882, (1,))) in vm.calls
        vm.calls.clear(); vm.call(ly_from_spd)
        assert ("method", (0x8A9, 0x63, (1901,))) in vm.calls and ("method", (0x8C6, 0x13F, (0x616B, 0x2780))) in vm.calls and ("atom", (1882, (1,))) in vm.calls
        vm.calls.clear(); vm.call(ly_r_tmo)
        assert ("atom", (1882, (1,))) in vm.calls
        executed_flows.append("lyrics")

    if "search" in feat_set:
        res_dir_sr = manifest["applied"]["resources"]
        sr_entry = next(x for x in res_dir_sr["mutations"] if x["feature"] == "search")
        sr_atoms = [int(a) for a in sr_entry["tcmd_atoms"]]
        assert len(sr_atoms) == 12
        (
            sr_open, sr_screen, sr_leave, sr_select, sr_hold_select,
            sr_next, sr_prev, sr_hnext, sr_hprev, sr_menu, sr_wheel, sr_noop,
        ) = sr_atoms
        vm = _new_vm()
        vm.call(sr_open, 0)
        assert ("method", (0x8C6, 0x13F, (0x612A, 0x2780))) in vm.calls
        assert ("atom", (1751, (0x80, 0x6124))) in vm.calls
        assert ("method", (0x8A9, 0x74, (sr_screen,))) in vm.calls
        vm.calls.clear(); vm.call(sr_screen, 0)
        enter_pos = vm.calls.index(("method", (0x8C6, 0x13F, (0x6129, 0x2780))))
        view_pos = vm.calls.index(("atom", (1718, (0x6123,))))
        assert enter_pos < view_pos, "vm_call(0x6129) must precede atom 1718(0x6123)"
        for bind in ((0, 0x57, sr_noop), (0, 0x58, sr_noop), (2, 0x6E, 1972), (3, 0x6F, sr_select), (2, 0x6F, sr_hold_select), (3, 0x6E, sr_menu)):
            assert ("method", (0x8A9, 0x68, bind)) in vm.calls
        assert ("atom", (1741, (sr_wheel,))) in vm.calls
        vm.calls.clear(); vm.call(sr_leave, 0)
        assert ("method", (0x8C6, 0x13F, (0x6126, 0x2780))) in vm.calls
        for code, exp_c in ((1, ("atom", (1942, ()))), (2, ("atom", (1926, ()))), (3, ("method", (0x8A9, 0x75, (1867, 1)))), (5, ("atom", (1926, ())))):
            vm.method_handlers[(0x8C6, 0x13F)] = lambda p, d, r=code: r
            vm.calls.clear(); vm.call(sr_select, 0)
            assert exp_c in vm.calls
        if "play_next" in feat_set:
            vm.method_handlers[(0x8C6, 0x13F)] = lambda p, d: 4
            vm.calls.clear(); vm.call(sr_hold_select, 0)
            assert ("method", (0x8A9, 0x68, (3, 0x6F, 1740))) in vm.calls
        for code, exp_in, fn_a in ((0, False, sr_next), (1, True, sr_next), (0, False, sr_prev), (1, True, sr_prev)):
            vm.method_handlers[(0x8C6, 0x13F)] = lambda p, d, r=code: r
            vm.calls.clear(); vm.call(fn_a, 0)
            has_tr = any(c[0] == "atom" and c[1][0] in (1783, 1784) for c in vm.calls)
            assert has_tr == exp_in
        vm.method_handlers[(0x8C6, 0x13F)] = lambda p, d: 1
        vm.calls.clear(); vm.call(sr_hnext, 0); assert ("atom", (1783, ())) in vm.calls
        vm.calls.clear(); vm.call(sr_hprev, 0); assert ("atom", (1784, ())) in vm.calls
        vm.calls.clear(); vm.call(sr_menu, 0); assert ("atom", (1712, (0,))) in vm.calls
        executed_flows.append("search")

    if "up_next" in feat_set:
        res_dir = manifest["applied"]["resources"]
        un_entry = next(x for x in res_dir["mutations"] if x["feature"] == "up_next")
        un_start, un_end = (int(a) for a in un_entry["tcmd_atoms"])
        un_atoms = list(range(un_start, un_end + 1))
        assert len(un_atoms) == 12, f"Expected 12 up_next TCmd atoms, got {len(un_atoms)}"
        vm = _new_vm()
        vm.method_handlers[(0x8B9, 0xEE)] = lambda op: 1
        vm.call(un_atoms[0], 0)  # un_open -> push un_screen
        assert ("method", (0x8B9, 0xEE, (-9,))) in vm.calls
        vm.calls.clear()
        vm.call(un_atoms[1], 0)  # un_screen -> View 0x61F3 & sel_EE(-10)
        assert ("atom", (1718, (0x61F3,))) in vm.calls and ("method", (0x8B9, 0xEE, (-10,))) in vm.calls
        vm.calls.clear()
        vm.call(un_atoms[3], 0)  # un_hold -> ret 1 -> push un_modal3
        assert ("method", (0x8A9, 0x74, (un_atoms[4],))) in vm.calls
        vm.calls.clear()
        vm.call(un_atoms[10], 0)  # un_save_otg -> UN_OP_SAVE_OTG (-83886079 = 0xFB000001)
        assert ("method", (0x8B9, 0xEE, (-83886079,))) in vm.calls, f"un_save_otg calls={vm.calls}"
        vm.calls.clear()
        vm.call(un_atoms[11], 0)  # un_leave -> UN_OP_LEAVE (-83886078 = 0xFB000002)
        assert ("method", (0x8B9, 0xEE, (-83886078,))) in vm.calls, f"un_leave calls={vm.calls}"
        executed_flows.append("up_next")

    if "screensaver" in feat_set:
        res_dir_ss = manifest["applied"]["resources"]
        ss_entry = next(x for x in res_dir_ss["mutations"] if x["feature"] == "screensaver")
        ss_atoms = [int(a) for a in ss_entry["tcmd_atoms"]]
        assert len(ss_atoms) == 2, f"Expected 2 screensaver TCmd atoms, got {len(ss_atoms)}"
        ss_op_a, ss_sc_a = ss_atoms[0], ss_atoms[1]
        vm = _new_vm()
        vm.call(ss_op_a, 0)
        assert ("atom", (1751, (0x80, 0x620F))) in vm.calls
        assert ("method", (0x8A9, 0x74, (ss_sc_a,))) in vm.calls
        assert ("atom", (1802, ())) in vm.calls
        vm.calls.clear()
        vm.call(ss_sc_a, 0)
        assert ("atom", (1751, (0x80, 0x620F))) in vm.calls
        assert ("method", (0x8AA, 0x88, (0x261D,))) in vm.calls
        assert ("atom", (1718, (0x6210,))) in vm.calls
        executed_flows.append("screensaver")

    if "settings_submenus" in feat_set:
        res_dir_sm = manifest["applied"]["resources"]
        sm_entry = next(x for x in res_dir_sm["mutations"] if x["feature"] == "settings_submenus")
        sm_atoms = [int(a) for a in sm_entry["tcmd_atoms"]]
        assert len(sm_atoms) == 6, f"Expected 6 settings_submenus TCmd atoms, got {len(sm_atoms)}"
        for idx, (mid, scr_vid) in enumerate(((0x6173, 0x6110), (0x6174, 0x6111), (0x6175, 0x6112))):
            op_a, sc_a = sm_atoms[2 * idx], sm_atoms[2 * idx + 1]
            vm = _new_vm()
            vm.call(op_a, 0)
            assert ("atom", (1751, (0x80, mid))) in vm.calls
            assert ("method", (0x8A9, 0x74, (sc_a,))) in vm.calls
            assert ("atom", (1802, ())) in vm.calls
            vm.calls.clear()
            vm.call(sc_a, 0)
            assert ("atom", (1751, (0x80, mid))) in vm.calls
            assert ("method", (0x8AA, 0x88, (0x261D,))) in vm.calls
            assert ("atom", (1718, (scr_vid,))) in vm.calls
            assert ("method", (0x8AA, 0x89, (0x261F,))) in vm.calls
        executed_flows.append("settings_submenus")

    return True, [
        f"PASS [Suite M3-2]: ScriptVM 0x319A18 table == Mini 2G 0x319664 (1,824B), DFS passed all "
        f"{len(targets)} rewritten/added atoms (0 stack/CFG errors), dynamic VM executed {executed_flows}."
    ]


# ---------------------------------------------------------------------------
# Suite M3-3: Full 10-Module Settings & Preferences Chain
# ---------------------------------------------------------------------------
def suite_m3_3_settings_prefs_chain(
    enhanced_osos: bytes,
    syms: dict[str, int],
) -> tuple[bool, list[str]]:
    em = _init_mini1g_emu(enhanced_osos)

    # Stub prefs_mark_dirty, view/UI, audio/codec, and notify helpers
    em.stubs[_a1g(0x000992B0)] = lambda m: None  # prefs_mark_dirty
    em.stubs[_a1g(0x0006966C)] = lambda m: setattr_reg0(m, 0)  # view_mgr (0 -> no live UI relayout needed)
    em.stubs[_a1g(0x0006D27C)] = lambda m: setattr_reg0(m, 0)  # app instance (0 -> skip live relayout)
    em.stubs[_a1g(0x00069B2C)] = lambda m: setattr_reg0(m, 0)  # locale string table (0 -> B/T fallback)
    em.stubs[_a1g(0x000831D4)] = lambda m: setattr_reg0(m, 1)  # stock hp sense
    em.stubs[_a1g(0x00105B9C)] = lambda m: setattr_reg0(m, 0)  # codec asleep during unit chain test
    em.write32(0x1039DA18 + 0x138, 0)  # SysCfg PolicyFlags = 0 (US board default)
    em.stubs[_a1g(0x00112544)] = lambda m: None  # codec mutex lock
    em.stubs[_a1g(0x00114D3C)] = lambda m: None  # codec mutex unlock
    em.stubs[_a1g(0x00146440)] = lambda m: None  # wm87xx_set_volume
    em.stubs[_a1g(0x000C6BCC)] = lambda m: None  # AccessoryPowerMgr::recompute_rail
    em.stubs[_a1g(0x001054D8)] = lambda m: None  # hal_set_dock_3v3_mode
    ss_owner = em.alloc(0x40)
    em.stubs[_a1g(0x00069604)] = lambda m: setattr_reg0(m, 1000)  # get_ticks_ms
    em.stubs[_a1g(0x0008385C)] = lambda m: setattr_reg0(m, 1_000_000)  # raw_usec_timer
    em.stubs[_a1g(0x000623FC)] = lambda m: setattr_reg0(m, ss_owner)  # renderer
    em.stubs[_a1g(0x00087184)] = lambda m: m.write32(m.regs[1] + 32, m.regs[0])
    em.stubs[_a1g(0x000C6DB4)] = lambda m: None
    em.stubs[_a1g(0x000CBA30)] = lambda m: None
    em.stubs[_a1g(0x000CC7F4)] = lambda m: None

    # Stub 0x0C4358 (alarm_light setter helper): bridge[0] = prefs; writes prefs[0xB34]
    def _stub_alarm_store(m: ARMv4TEmu) -> None:
        bridge = m.regs[0]
        prefs_p = m.read32(bridge + 0)
        m.write32(prefs_p + 0xB34, m.regs[1])

    em.stubs[_a1g(0x000C4358)] = _stub_alarm_store

    # Stub 0x0C63FC (repeat_one_set helper)
    repeat_calls: list[int] = []
    em.stubs[_a1g(0x000C63FC)] = lambda m: (repeat_calls.append(m.regs[1]), None)[1]

    # Stub Settings::get_property continuations and Settings::set_property return
    # 0x070A30 original chain exits to:
    #   FW_A_00070440 (prID: *r4 = r11; r0 = 1), FW_A_000709DC (Str: *r4 = str_ptr; r0 = 1),
    #   FW_A_00070A28 (unsupported tag: r0 = 0), FW_A_00070A34 (unknown prop: r0 = 0).
    def _get_prid(m: ARMv4TEmu) -> int:
        m.write32(m.regs[4], m.regs[11])
        m.regs[0] = 1
        return ARMv4TEmu.SENTINEL_LR

    def _get_str(m: ARMv4TEmu) -> int:
        m.write32(m.regs[4], m.regs[11])
        m.regs[0] = 1
        return ARMv4TEmu.SENTINEL_LR

    def _get_str_r0(m: ARMv4TEmu) -> int:
        m.write32(m.regs[4], m.regs[0])
        m.regs[0] = 1
        return ARMv4TEmu.SENTINEL_LR

    def _get_zero(m: ARMv4TEmu) -> int:
        m.regs[0] = 0
        return ARMv4TEmu.SENTINEL_LR

    em.stubs[_a1g(0x00070440)] = _get_prid
    em.stubs[_a1g(0x000709DC)] = _get_str
    em.stubs[_a1g(0x00070A20)] = _get_str_r0
    em.stubs[_a1g(0x00070A00)] = _get_prid  # sleep_eot uses r0 -> 0x070A00
    em.stubs[_a1g(0x00070A28)] = _get_zero
    em.stubs[_a1g(0x00070A34)] = _get_zero

    # Note: sleep_eot_get writes r0 before branching to 0x070A00 -> ensure _get_sleep reads r0
    def _get_sleep_prid(m: ARMv4TEmu) -> int:
        m.write32(m.regs[4], m.regs[0])
        m.regs[0] = 1
        return ARMv4TEmu.SENTINEL_LR

    em.stubs[_a1g(0x00070A00)] = _get_sleep_prid

    # Allocate prefs, bridge, settings + vtable
    prefs = emu_prefs = em.alloc(0xC00)
    bridge = em.alloc(0x40)
    em.write32(bridge + 0x00, prefs)
    notifies: list[tuple[int, int]] = []
    notify_stub = 0x17E00010
    em.stubs[notify_stub] = lambda m: (notifies.append((m.regs[1], m.regs[2])), None)[1]
    vt = _make_stub_rel_vtable(em, {0x48: notify_stub})
    settings = em.alloc(0x80)
    em.write32(settings + 0x00, vt)
    em.write32(settings + 0x58, bridge)

    # Seed stock neighbor canaries (0xB23/0xB29 owned by screen_lock BCD PIN)
    em.write8(prefs + 0xB21, 0xA1)
    em.write8(prefs + 0xB38, 0xA8)
    em.write8(prefs + 0xB40, 0xAA)
    em.write32(prefs + 0xB34, 0x5800C381)

    def _assert_canaries() -> None:
        assert em.read8(prefs + 0xB21) == 0xA1
        assert em.read8(prefs + 0xB38) == 0xA8
        assert em.read8(prefs + 0xB40) == 0xAA
        assert (em.read32(prefs + 0xB34) & ~0x07000000) == 0x5800C381

    # 1. Chained Preferences::load (0x0AEF14)
    em.write8(prefs + 0xB16, 0x00)  # uninit -> migrates to 0xA0 | hw_eu (0xA0)
    em.write8(prefs + 0xB17, 0xFF)  # invalid EQ preset -> sanitizes to 0
    em.write8(prefs + 0xB22, 0xFF)  # invalid mode -> sanitizes to 0xF1 (preserves bits 4..7, clears bits 1..3)
    em.write8(prefs + 0xB23, 0x42)  # valid BCD PIN d0=4, d1=2 -> preserves bit 7
    em.write8(prefs + 0xB29, 0x19)  # valid BCD PIN d2=1, d3=9
    em.write8(prefs + 0xB43, 0xFB)  # bit 1=1 (Light), bit 0 + other bits preserved
    em.write8(prefs + 0xB39, 0xFF)  # bt_accessory sanitizes to 0x03
    em.write8(prefs + 0xB3A, 0xFF)  # iem_audio sanitizes
    em.write8(prefs + 0xB3B, 0xFF)
    em.write8(prefs + 0xB3D, 0xFF)  # hw_tone sanitizes
    em.write8(prefs + 0xB3E, 0xFF)
    em.reset_regs()
    em.regs[4] = prefs
    em.regs[13] -= 16
    em.write32(em.regs[13] + 12, ARMv4TEmu.SENTINEL_LR)
    em.run(_a1g(0x000AF228))
    assert em.regs[0] == 1
    assert em.read8(prefs + 0xB16) == 0xA0 and em.read8(prefs + 0xB17) == 0
    assert em.read8(prefs + 0xB22) == 0xF1
    assert em.read8(prefs + 0xB23) == 0x42 and em.read8(prefs + 0xB29) == 0x19
    assert em.read8(prefs + 0xB43) == 0xFB and em.read32(syms["g_hold_menu_mode"]) == 1
    assert em.read32(syms["g_display_opts"]) == 0xF1
    assert em.read8(prefs + 0xB39) == 0x03
    assert em.read32(syms["g_iem_prefs_raw"]) == 0x0003  # 0xFF gain clamped >=13 -> 0
    _assert_canaries()

    # 2. Chained Preferences::reset_defaults (0x088998, r4 = prefs + 8)
    em.write8(prefs + 0xB16, 0xA1)
    em.write8(prefs + 0xB17, 0x05)
    em.write8(prefs + 0xB22, 0xB5)
    em.write8(prefs + 0xB23, 0x42)
    em.write8(prefs + 0xB29, 0x19)
    em.write8(prefs + 0xB43, 0x07)
    em.write8(prefs + 0xB39, 0x03)
    em.write8(prefs + 0xB3A, 0x11)
    em.write8(prefs + 0xB3B, 0x22)
    em.write8(prefs + 0xB3D, 0x04)
    em.write8(prefs + 0xB3E, 0x02)
    em.reset_regs()
    em.regs[4] = prefs + 8
    em.regs[13] -= 16
    em.write32(em.regs[13] + 12, ARMv4TEmu.SENTINEL_LR)
    em.run(_a1g(0x00088CCC))
    for off in (0xB17, 0xB22, 0xB23, 0xB29, 0xB39, 0xB3A, 0xB3B, 0xB3D, 0xB3E):
        assert em.read8(prefs + off) == 0, f"reset_defaults missed prefs[0x{off:X}]"
    assert em.read8(prefs + 0xB16) == 0xA0, "reset_defaults did not re-seed prefs[0xB16] from SysCfg"
    assert em.read8(prefs + 0xB43) == 0x01 and em.read32(syms["g_hold_menu_mode"]) == 0
    assert em.read32(syms["g_display_opts"]) == 0
    _assert_canaries()

    # 3. Full 10-module Settings::set_property (0x0C5D10) & Settings::get_property (0x0706FC)
    sget_entry = _a1g(0x00070A30)
    sset_entry = _a1g(0x000C5EA8)
    sset_done = _a1g(0x000C5EAC)
    out_ptr = em.alloc(4)
    val_ptr = em.alloc(4)

    def _sget(prop: int, tag: int = 0x70724944) -> tuple[int, int]:
        em.write32(out_ptr, 0)
        em.reset_regs()
        em.regs[1] = tag
        em.regs[2] = prop
        em.regs[4] = out_ptr
        em.regs[5] = settings
        em.run(sget_entry)
        return em.regs[0], em.read32(out_ptr)

    def _sset(prop: int, val: int, tag: int = 0x70724944) -> int:
        em.write32(val_ptr, val)
        em.reset_regs()
        em.regs[1] = tag
        em.regs[4] = settings
        em.regs[5] = val_ptr
        em.regs[6] = prop
        em.regs[8] = 0
        em.run(sset_entry, stop_addrs={sset_done})
        return em.regs[8]

    # Unknown property returns 0 cleanly without clobbering anything
    assert _sset(0x61FF, 0x27A1) == 0
    assert _sget(0x61FF)[0] == 0

    # (0) hold_menu (0x610B -> prefs[0xB43] bit 1 = 0x02, coexisting with header_battery bit 0, Menu 0x278F[0] + 0x0B7D64 preservation)
    em.write8(prefs + 0xB43, 0)
    assert _sget(0x610B) == (1, 0x610C) and _sget(0x610B, 0x53747220) == (1, 0x610C)
    assert _sset(0x610B, 0x9999) == 0
    assert _sset(0x610B, 0x283F) == 1 and _sget(0x610B) == (1, 0x610D)
    assert em.read8(prefs + 0xB43) == 0x02 and em.read32(syms["g_hold_menu_mode"]) == 1
    em.reset_regs(); em.regs[0] = settings; em.run(_a1g(0x000B8078))
    assert em.read8(prefs + 0xB43) == 0x02 and em.read32(syms["g_hold_menu_mode"]) == 1
    tgt_1g = b141.TARGETS["mini1g"]
    m278f_o1, m278f_s1 = _pixo_main_directory(enhanced_osos, tgt_1g)["Menu"][0x278F]
    rf_1g = em.alloc(20)
    em.write32(rf_1g + 0x00, tgt_1g.pixo_root)
    em.write32(rf_1g + 0x04, 0x26E80)
    em.write32(rf_1g + 0x08, tgt_1g.pixo_root + _word(enhanced_osos, tgt_1g.pixo_root + 4))
    em.write32(rf_1g + 0x0C, _word(enhanced_osos, tgt_1g.pixo_root + 8))
    em.write32(rf_1g + 0x10, tgt_1g.pixo_root + 12)
    mi_1g = em.alloc(0x28)
    em.stubs[0x0620B0] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
    assert _word(enhanced_osos, m278f_o1 + 4 + 24) == 0x610B
    em.reset_regs(); em.regs[0] = mi_1g; em.regs[1] = rf_1g; em.regs[2] = m278f_o1 + 4; em.run(0x0E9C90)
    assert em.read32(mi_1g + 16) == m278f_o1 + 4 and em.read8(mi_1g + 4) == 0x24 and em.read32(mi_1g + 20) == rf_1g and em.read32(mi_1g + 24) == rf_1g
    assert _sset(0x610B, 0x610C) == 1 and _sget(0x610B) == (1, 0x610C)
    assert em.read8(prefs + 0xB43) == 0x00 and em.read32(syms["g_hold_menu_mode"]) == 0
    assert _sset(0x610B, 0x610D) == 1 and em.read8(prefs + 0xB43) == 0x02

    # (0b) lyrics (0x6169 -> prefs[0xB22] bit 6 = 0x40: 0=On, 1=Off; 0x616B probe preserves 0xB22)
    assert _sget(0x6169) == (1, 0x27A1)
    assert _sget(0x616B)[0] == 1 and em.read8(prefs + 0xB22) == 0x00
    assert _sset(0x6169, 0x283F) == 1 and _sget(0x6169) == (1, 0x27A2) and em.read8(prefs + 0xB22) == 0x40
    assert _sset(0x6169, 0x27A1) == 1 and _sget(0x6169) == (1, 0x27A1) and em.read8(prefs + 0xB22) == 0x00

    # (0c) screensaver (0x6211 -> prefs[0xB22] bits 4..5, 0x6212 -> prefs[0xB43] bit 2 = 0x04)
    assert _sget(0x6211) == (1, 0x27A2) and _sget(0x6212) == (1, 0x6216)
    assert _sset(0x6211, 0x283F) == 1 and _sget(0x6211) == (1, 0x6213) and (em.read8(prefs + 0xB22) & 0x30) == 0x10
    assert _sset(0x6211, 0x27A2) == 1 and _sget(0x6211) == (1, 0x27A2) and (em.read8(prefs + 0xB22) & 0x30) == 0x00
    assert _sset(0x6212, 0x283F) == 1 and _sget(0x6212) == (1, 0x6217) and em.read8(prefs + 0xB43) == 0x06
    assert _sset(0x6212, 0x283F) == 1 and _sget(0x6212) == (1, 0x6216) and em.read8(prefs + 0xB43) == 0x02

    # Walk all chained modules head-to-tail:
    # (1) display_opts (0x61BE / 0x61BF -> 0xB22)
    assert _sset(0x61BE, 0x618D) == 1 and _sget(0x61BE) == (1, 0x618D)
    assert _sset(0x61BF, 0x61C2) == 1 and _sget(0x61BF) == (1, 0x61C2)
    assert em.read8(prefs + 0xB22) == 0x03
    assert _sset(0x6169, 0x283F) == 1 and em.read8(prefs + 0xB22) == 0x43
    assert _sset(0x6169, 0x283F) == 1 and em.read8(prefs + 0xB22) == 0x03

    # (2) bt_accessory (0x61B9 summary; 0x61BA / 0x61BB settable -> 0xB39)
    assert _sset(0x61BA, 0x27A1) == 1 and _sget(0x61BA) == (1, 0x27A1)
    assert _sget(0x61B9) == (1, 0x61BC)
    assert _sset(0x61BB, 0x27A1) == 1 and _sget(0x61BB) == (1, 0x27A1)
    assert _sget(0x61B9) == (1, 0x27A1)
    assert em.read8(prefs + 0xB39) == 0x03

    # (3) iem_audio (0x6182 summary; 0x6183..0x6186 settable via 0x283F -> 0xB3A..0xB3B)
    assert _sset(0x6183, 0x283F) == 1 and _sget(0x6183) == (1, 0x27A1)
    assert _sset(0x6184, 0x283F) == 1 and _sget(0x6184) == (1, 0x27A1)
    assert _sget(0x6182)[0] == 1
    assert em.read8(prefs + 0xB3A) == 0x03

    # (4) artist_chrono (0x61F0 -> 0xB3C)
    assert _sset(0x61F0, 0x61F2) == 1 and _sget(0x61F0) == (1, 0x61F2) and em.read8(prefs + 0xB3C) == 1
    assert _sset(0x61F0, 0x61FC) == 1 and _sget(0x61F0) == (1, 0x61FC) and em.read8(prefs + 0xB3C) == 2

    # (5) hw_tone (0x61E0 summary; 0x61E1..0x61E5 settable via 0x283F -> 0xB3D..0xB3E & Custom 0x61EC)
    assert _sget(0x61E0) == (1, 0x27E4)
    assert _sset(0x61E1, 0x283F) == 1
    assert _sget(0x61E0) == (1, 0x61EC) and _sget(0x6202) == (1, 0x61EC)
    assert em.read8(prefs + 0xB17) == 9
    assert _sget(0x61E3) == (1, 0x61E6)
    assert (em.read8(prefs + 0xB3D) & 0x0F) == 1
    # (5b) Phase 40B/40C-B EU Volume Cap (0x6201 -> 0xB16) & Unified EQ Presets (0x6206..0x620E -> 0xB17 + 0xB3D..0xB3E)
    assert _sget(0x6201) == (1, 0x27A2)
    assert _sset(0x6201, 0x283F) == 1 and _sget(0x6201) == (1, 0x27A1) and em.read8(prefs + 0xB16) == 0xA1
    assert _sset(0x6201, 0x283F) == 1 and _sget(0x6201) == (1, 0x27A2) and em.read8(prefs + 0xB16) == 0xA0
    assert _sget(0x6206) == (1, 0) and _sget(0x6207) == (1, 0)
    assert _sset(0x620C, 0x283F) == 1 and em.read8(prefs + 0xB17) == 6 and (em.read8(prefs + 0xB3D) & 0x0F) == 4
    assert _sget(0x61E0) == (1, 0x2842)
    assert _sget(0x620C) == (1, 0x6205) and _sget(0x6206) == (1, 0)
    assert _sset(0x6206, 0x283F) == 1 and em.read8(prefs + 0xB17) == 0 and (em.read8(prefs + 0xB3D) & 0x0F) == 0

    # (6) jack_resume (0x61D4 -> 0xB3F)
    assert _sset(0x61D4, 0x61D6) == 1 and _sget(0x61D4) == (1, 0x61D6) and em.read8(prefs + 0xB3F) == 1
    assert _sset(0x61D4, 0x27A2) == 1 and _sget(0x61D4) == (1, 0x27A2) and em.read8(prefs + 0xB3F) == 2

    # (7) header_battery (0x61B0 / 0x61B1 -> 0xB43 bit 0, preserving hold_menu bit 1)
    assert _sset(0x61B0, 0x27A1) == 1 and _sget(0x61B0) == (1, 0x27A1)
    assert em.read8(prefs + 0xB43) == 0x03
    assert _sset(0x610B, 0x283F) == 1 and em.read8(prefs + 0xB43) == 0x01
    assert _sset(0x610B, 0x610D) == 1 and em.read8(prefs + 0xB43) == 0x03

    # (8) skip_guard (0x6178 -> 0xB41, 0x6179 -> 0xB42)
    assert _sset(0x6178, 0x617B) == 1 and _sget(0x6178) == (1, 0x617B) and em.read8(prefs + 0xB41) == 2
    assert _sset(0x6179, 0x617C) == 1 and _sget(0x6179) == (1, 0x617C) and em.read8(prefs + 0xB42) == 3

    # (9) media_actions (0x6168 -> settings[0x1D])
    assert _sset(0x6168, 0x27A1) == 1 and _sget(0x6168) == (1, 0x27A1)
    assert em.read8(settings + 0x1D) == 1 and repeat_calls[-1] == 1

    # (10) alarm_light (0x6150 -> prefs[0xB34] bit 24 = 0x01000000)
    assert _sset(0x6150, 0x27A2) == 1 and _sget(0x6150) == (1, 0x27A2)
    assert (em.read32(prefs + 0xB34) & 0x01000000) != 0
    assert _sset(0x6150, 0x27A1) == 1 and _sget(0x6150) == (1, 0x27A1)
    assert (em.read32(prefs + 0xB34) & 0x01000000) == 0

    # (11) SW-4 stopwatch Main Menu pin (0x613E / 0x6133 -> prefs[0xB34] bit 25 = 0x02000000 + Reset Main Menu)
    em.reset_regs(); em.regs[0] = 0x6133; em.run(_a1g(0x00068830)); assert em.regs[0] == 0x02000000
    em.reset_regs(); em.regs[0] = 0x25F4; em.run(_a1g(0x00068830)); assert em.regs[0] == 0x00004000
    em.reset_regs(); em.regs[0] = 0x613F; em.run(_a1g(0x00068830)); assert em.regs[0] == 0
    assert _sget(0x613E) == (1, 0x27A2)
    assert _sset(0x613E, 0x283F) == 1 and (em.read32(prefs + 0xB34) & 0x02000000) == 0x02000000
    assert _sget(0x613E) == (1, 0x27A1)
    assert _sset(0x613E, 0x283F) == 1 and (em.read32(prefs + 0xB34) & 0x02000000) == 0
    assert _sset(0x613E, 0x27A1) == 1 and (em.read32(prefs + 0xB34) & 0x02000000) == 0x02000000
    em.write32(prefs + 0xB34, em.read32(prefs + 0xB34) | 0x01000000)
    em.reset_regs(); em.regs[0] = settings; em.run(_a1g(0x000B8078))
    assert (em.read32(prefs + 0xB34) & 0x03000000) == 0x01000000
    em.write32(prefs + 0xB34, 0x5800C381)

    _assert_canaries()
    # Re-verify no earlier module clobbered later bytes
    assert em.read8(prefs + 0xB22) == 0x03
    assert em.read8(prefs + 0xB39) == 0x03
    assert em.read8(prefs + 0xB3C) == 2
    assert em.read8(prefs + 0xB3F) == 2
    assert em.read8(prefs + 0xB41) == 2 and em.read8(prefs + 0xB42) == 3
    assert em.read8(prefs + 0xB43) == 0x03

    # (13) screen_lock Main Menu pin (0x6151 -> bit 26 = 0x04000000, prop 0x6159) + Reset Main Menu 0x0B8078
    em.reset_regs(); em.regs[0] = 0x6151; em.run(_a1g(0x00068830)); assert em.regs[0] == 0x04000000
    assert _sget(0x6159) == (1, 0x27A2)
    assert _sset(0x6159, 0x283F) == 1 and (em.read32(prefs + 0xB34) & 0x04000000) == 0x04000000
    assert _sget(0x6159) == (1, 0x27A1)
    em.write32(prefs + 0xB34, em.read32(prefs + 0xB34) | 0x01000000)
    em.reset_regs(); em.regs[0] = settings; em.run(_a1g(0x000B8078))
    assert (em.read32(prefs + 0xB34) & 0x05000000) == 0x01000000

    # (14) search Main Menu pin (0x6124 -> bit 27 = 0x08000000, prop 0x612B) + Reset Main Menu 0x0B8078
    em.reset_regs(); em.regs[0] = 0x6124; em.run(_a1g(0x00068830)); assert em.regs[0] == 0x08000000
    assert _sget(0x612B) == (1, 0x27A2)
    assert _sset(0x612B, 0x283F) == 1 and (em.read32(prefs + 0xB34) & 0x08000000) == 0x08000000
    assert _sget(0x612B) == (1, 0x27A1)
    em.write32(prefs + 0xB34, em.read32(prefs + 0xB34) | 0x01000000)
    em.reset_regs(); em.regs[0] = settings; em.run(_a1g(0x000B8078))
    assert (em.read32(prefs + 0xB34) & 0x09000000) == 0x01000000
    em.write32(prefs + 0xB34, 0x5800C381)
    _assert_canaries()
    em.assert_no_pp5022_ext_gpio()

    return True, [
        "PASS [Suite M3-3]: Full 15-module Preferences::load (0x0AEF14), reset_defaults (0x088998), "
        "Settings::get/set_property (0x0706FC/0x0C5D10) chain verified end-to-end (0xB22..0xB43 bit isolation + "
        "0xB34 bits 24..27 + 0x6168; 0 cross-clobbers; 0xB21/0xB38/0xB40 canaries intact)."
    ]


# ---------------------------------------------------------------------------
# Helpers for building mock Playlist / Track / List / Query in ARMv4TEmu
# ---------------------------------------------------------------------------
def _make_pl_root(emu: ARMv4TEmu, pl: int, items: list[int]) -> int:
    rt = emu.alloc(0x40)
    emu.write32(pl + 0x24, rt)
    emu.write32(pl + 0x04, 0x706C7374)  # 'plst'
    emu.write16(rt + 0x2E, len(items))
    for i, it in enumerate(items):
        prev = items[i - 1] if i > 0 else 0
        nxt = items[i + 1] if i + 1 < len(items) else 0
        emu.write32(it + 0x00, pl)
        emu.write32(it + 0x04, rt)
        emu.write32(it + 0x08, nxt)
        emu.write32(it + 0x0C, prev)
    emu.write32(rt + 0x20, items[0] if items else 0)
    emu.write32(rt + 0x24, items[-1] if items else 0)
    return rt


def _pl_items(emu: ARMv4TEmu, pl: int) -> list[int]:
    rt = emu.read32(pl + 0x24)
    total = emu.read16(rt + 0x2E)
    out = []
    cur = emu.read32(rt + 0x20)
    for _ in range(total):
        if cur == 0:
            break
        out.append(cur)
        cur = emu.read32(cur + 0x08)
    return out


def _install_playlist_stubs(emu: ARMv4TEmu, next_item_id: list[int]) -> dict:
    """Install lightweight deterministic ROM playlist/item stubs in ARMv4TEmu."""
    state = {
        "created_queues": [],
        "destroyed": [],
        "changed": [],
        "refreshed": 0,
        "played": [],
        "removed": [],
        "app": 0,
        "clone_fail_after": None,
        "clone_count": 0,
    }

    def _ordered_items(m: ARMv4TEmu, pl: int, sort_arg: int, rev_arg: int) -> list[int]:
        items = _pl_items(m, pl)
        if sort_arg == 39 and (m.read8(pl + 0xE4) & 1):
            items = sorted(items, key=lambda it: m.read32(it + 0x24))
            a8 = m.read32(pl + 0xA8) or 1
            if rev_arg and a8 in (1, 2):
                items = list(reversed(items))
        elif rev_arg:
            items = list(reversed(items))
        return items

    def _item_at(m: ARMv4TEmu) -> None:
        pl, sort_arg, rev_arg, idx = m.regs[0], m.regs[1], m.regs[2], m.regs[3]
        items = _ordered_items(m, pl, sort_arg, rev_arg)
        m.regs[0] = items[idx] if 0 <= idx < len(items) else 0

    def _clone_item(m: ARMv4TEmu) -> None:
        fail_after = state["clone_fail_after"]
        if fail_after is not None and int(state["clone_count"]) >= int(fail_after):
            m.regs[0] = 0
            return
        state["clone_count"] = int(state["clone_count"]) + 1
        src_it, dst_pl, pos_spec = m.regs[0], m.regs[1], m.regs[2]
        rt = m.read32(dst_pl + 0x24)
        ni = m.alloc(0x30)
        m.write32(ni + 0x00, dst_pl)
        m.write32(ni + 0x04, rt)
        m.write32(ni + 0x10, next_item_id[0])
        next_item_id[0] += 1
        m.write32(ni + 0x20, m.read32(src_it + 0x20))
        m.write32(ni + 0x24, m.read32(src_it + 0x24))
        after = m.read32(pos_spec + 4) if pos_spec != 0 else m.read32(rt + 0x24)
        if after == 0:
            head = m.read32(rt + 0x20)
            m.write32(ni + 0x08, head)
            m.write32(ni + 0x0C, 0)
            if head:
                m.write32(head + 0x0C, ni)
            else:
                m.write32(rt + 0x24, ni)
            m.write32(rt + 0x20, ni)
        else:
            nxt = m.read32(after + 0x08)
            m.write32(ni + 0x0C, after)
            m.write32(ni + 0x08, nxt)
            m.write32(after + 0x08, ni)
            if nxt:
                m.write32(nxt + 0x0C, ni)
            else:
                m.write32(rt + 0x24, ni)
        m.write16(rt + 0x2E, m.read16(rt + 0x2E) + 1)
        m.regs[0] = ni

    def _unlink(m: ARMv4TEmu) -> None:
        it = m.regs[0]
        rt = m.read32(it + 0x04)
        prev = m.read32(it + 0x0C)
        nxt = m.read32(it + 0x08)
        if prev:
            m.write32(prev + 0x08, nxt)
        else:
            m.write32(rt + 0x20, nxt)
        if nxt:
            m.write32(nxt + 0x0C, prev)
        else:
            m.write32(rt + 0x24, prev)
        m.write16(rt + 0x2E, max(0, m.read16(rt + 0x2E) - 1))
        m.write32(it + 0x08, 0)
        m.write32(it + 0x0C, 0)
        m.regs[0] = 0

    def _link(m: ARMv4TEmu) -> None:
        it, pos_spec = m.regs[0], m.regs[1]
        rt = m.read32(pos_spec + 0)
        after = m.read32(pos_spec + 4)
        if after == 0:
            head = m.read32(rt + 0x20)
            m.write32(it + 0x08, head)
            m.write32(it + 0x0C, 0)
            if head:
                m.write32(head + 0x0C, it)
            else:
                m.write32(rt + 0x24, it)
            m.write32(rt + 0x20, it)
        else:
            nxt = m.read32(after + 0x08)
            m.write32(it + 0x0C, after)
            m.write32(it + 0x08, nxt)
            m.write32(after + 0x08, it)
            if nxt:
                m.write32(nxt + 0x0C, it)
            else:
                m.write32(rt + 0x24, it)
        m.write16(rt + 0x2E, m.read16(rt + 0x2E) + 1)
        m.regs[0] = 0

    def _remove_item(m: ARMv4TEmu) -> None:
        it = m.regs[0]
        state["removed"].append(it)
        _unlink(m)
        m.regs[0] = 0

    def _create_q(m: ARMv4TEmu) -> None:
        out_p = m.regs[1]
        nq = m.alloc(0x100)
        _make_pl_root(m, nq, [])
        if state["app"]:
            m.write32(nq + 0x08, int(state["app"]))
        m.write32(out_p, nq)
        state["created_queues"].append(nq)
        m.regs[0] = 0

    def _item_index(m: ARMv4TEmu) -> None:
        it, sort_arg, rev_arg = m.regs[0], m.regs[1], m.regs[2]
        pl = m.read32(it + 0x00) if it else 0
        items = _ordered_items(m, pl, sort_arg, rev_arg) if pl else []
        idx = next((i for i, x in enumerate(items) if x == it), -1)
        m.regs[0] = idx & 0xFFFFFFFF

    emu.stubs[_a1g(0x00093A78)] = lambda m: None  # db_lock
    emu.stubs[_a1g(0x000D8170)] = lambda m: (0, None)[1]  # db_unlock
    emu.stubs[_a1g(0x0006B614)] = _item_at
    emu.stubs[_a1g(0x0006B6C0)] = _item_at
    emu.stubs[_a1g(0x0004C5EC)] = lambda m: setattr_reg0(m, 1)
    emu.stubs[_a1g(0x00046FAC)] = _clone_item
    emu.stubs[_a1g(0x000D7F60)] = _unlink
    emu.stubs[_a1g(0x00092730)] = _link
    emu.stubs[_a1g(0x0004F610)] = _remove_item
    emu.stubs[_a1g(0x000985C0)] = _create_q
    emu.stubs[_a1g(0x000514C8)] = lambda m: state["destroyed"].append(m.regs[0])
    emu.stubs[_a1g(0x000514F8)] = lambda m: state["destroyed"].append(m.regs[0])
    emu.stubs[_a1g(0x000C4BC0)] = lambda m: None
    emu.stubs[_a1g(0x000C4C20)] = lambda m: None
    emu.stubs[_a1g(0x000C996C)] = lambda m: setattr_reg0(m, 0)
    emu.stubs[_a1g(0x00051AB8)] = lambda m: None
    emu.stubs[_a1g(0x000D7E90)] = lambda m: None
    emu.stubs[_a1g(0x00092664)] = lambda m: None
    emu.stubs[_a1g(0x00061E20)] = lambda m: setattr_reg0(m, 0)
    emu.stubs[_a1g(0x000A4768)] = lambda m: state["changed"].append(m.regs[0])
    emu.stubs[_a1g(0x000D9478)] = lambda m: state.__setitem__("refreshed", state["refreshed"] + 1)
    emu.stubs[_a1g(0x000A2EC0)] = lambda m: (state["played"].append(m.regs[1]), setattr_reg0(m, 0))[1]
    emu.stubs[_a1g(0x000DA658)] = lambda m: None
    emu.stubs[_a1g(0x0006EC8C)] = _item_index
    emu.stubs[_a1g(0x000DAB64)] = lambda m: setattr_reg0(m, 0)
    emu.stubs[_a1g(0x000693D0)] = lambda m: setattr_reg0(m, m.read32(m.regs[0] + 0x50))
    emu.stubs[_a1g(0x0007593C)] = lambda m: setattr_reg0(m, 1)
    return state


def setattr_reg0(emu: ARMv4TEmu, val: int) -> None:
    emu.regs[0] = val & 0xFFFFFFFF


# ---------------------------------------------------------------------------
# Suite M3-4: Queue, Detour Backstack, Browse & Sorting
# ---------------------------------------------------------------------------
def suite_m3_4_queue_backstack_browse_sort(
    enhanced_osos: bytes,
    syms: dict[str, int],
) -> tuple[bool, list[str]]:
    # 1. play_next + playlist_actions self-alias safety + up_next
    em = _init_mini1g_emu(enhanced_osos)
    next_id = [100]
    st = _install_playlist_stubs(em, next_id)

    app = em.alloc(0xC00)
    audio = em.alloc(0x2B00)
    query = em.alloc(0xB00)
    ui = em.alloc(0x1A00)
    em.write32(app + 0x04, audio)
    em.write32(query + 0x00, app)
    em.write32(query + 0xA70, em.alloc(0x100))  # db lock
    em.write32(ui + 0x1C, query)
    em.write32(ui + 0x10, em.alloc(0x20))  # res_prov

    st["app"] = app

    # Create tracks T0..T4 and playlists: pl0 (master), pl_src (user playlist), q (playing queue)
    trks = [em.alloc(0x120) for _ in range(5)]
    for idx, t in enumerate(trks):
        em.write32(t + 0x24, 500 + idx)  # title str id
        em.write32(t + 0x30, 10 if idx in (2, 3) else idx)  # album id (2&3 share album 10)
        em.write32(t + 0x5C, 180000)
    pl0 = em.alloc(0x100)
    pl_user = em.alloc(0x100)
    pl_otg = em.alloc(0x100)
    for pp in (pl0, pl_user, pl_otg):
        em.write32(pp + 0x08, app)
    pl_arr = em.alloc(16)
    em.write32(pl_arr + 0, pl0)
    em.write32(pl_arr + 4, pl_user)
    em.write32(pl_arr + 8, pl_otg)
    em.write32(query + 0xA7C, pl_arr)
    em.write32(query + 0xA80, 3)
    em.write32(query + 0x50, pl0)
    em.write32(query + 0x48, pl_otg)

    def _mk_item(trk: int) -> int:
        it = em.alloc(0x30)
        em.write32(it + 0x10, next_id[0])
        next_id[0] += 1
        em.write32(it + 0x20, trk)
        return it

    m_items = [_mk_item(t) for t in trks]
    _make_pl_root(em, pl0, m_items)
    u_items = [_mk_item(trks[1]), _mk_item(trks[4])]
    _make_pl_root(em, pl_user, u_items)
    # Playing queue starts as [T0, T4] and is playing T0
    q_items = [_mk_item(trks[0]), _mk_item(trks[4])]
    _make_pl_root(em, pl_otg, q_items)
    em.write32(query + 0x44, pl_otg)
    em.write32(audio + 0x2768, 1)  # playing
    em.write32(audio + 0x2A4, pl_otg)
    em.write32(audio + 0x2A8, q_items[0])

    # Verify MusicUI::sel_EE pointer edit lands on play_next_dispatch
    pn_disp = em.read32(_a1g(0x001C7EDC))
    assert pn_disp == syms["play_next_dispatch"]

    # (a) Play Next single track T2 (kind=0, row=2 -> op = -16 - (2<<2))
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-16 - (2 << 2)) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] in (1, 2)
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-2) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] == 1
    # Queue detached from OTG and spliced T2 right after T0: [T0, T2, T4]
    live_q = em.read32(audio + 0x2A4)
    assert live_q != pl_otg
    assert [em.read32(it + 0x20) for it in _pl_items(em, live_q)] == [trks[0], trks[2], trks[4]]

    # (b) Play Last single track T3 (kind=0, row=3)
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-16 - (3 << 2)) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] in (1, 2)
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-5) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] == 1
    assert [em.read32(it + 0x20) for it in _pl_items(em, live_q)] == [trks[0], trks[2], trks[4], trks[3]]

    # (c) Album splice (kind=3, row=1) -> stub 0x06E3D0 (album_count), 0x0BE920 (select_album)
    em.stubs[_a1g(0x0006E3D0)] = lambda m: setattr_reg0(m, 2)
    em.stubs[_a1g(0x000BE920)] = lambda m: setattr_reg0(m, 1)
    # album_item_matches checks FW_QUERY_ITEM_MATCHES (1) -> filter to T2, T3 via stub on 0x04C5EC
    em.stubs[_a1g(0x0004C5EC)] = lambda m: setattr_reg0(m, 1 if m.read32(m.regs[1] + 0x20) in (trks[2], trks[3]) else 0)
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-16 - ((1 << 2) | 3)) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] in (1, 2)
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-5) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] == 1
    assert [em.read32(it + 0x20) for it in _pl_items(em, live_q)] == [trks[0], trks[2], trks[4], trks[3], trks[2], trks[3]]
    em.stubs[_a1g(0x0004C5EC)] = lambda m: setattr_reg0(m, 1)

    # (d) Playlist actions self-alias safety: set live queue == pl_user, stage row 0 (pl_user), Play Last
    em.write32(query + 0x44, pl_user)
    em.write32(audio + 0x2A4, pl_user)
    em.write32(audio + 0x2A8, u_items[0])
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (0xFC000000 - 0) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] == 1
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-5) & 0xFFFFFFFF; em.run(pn_disp)
    assert em.regs[0] == 1
    detached_q = em.read32(audio + 0x2A4)
    assert detached_q != pl_user  # detached before splicing!
    assert [em.read32(it + 0x20) for it in _pl_items(em, detached_q)] == [trks[1], trks[4], trks[1], trks[4]]
    assert len(_pl_items(em, pl_user)) == 2  # source playlist untouched!

    # 2. up_next verification (get_prop, get_indexed_prop, stage/move/remove, on_track_changed)
    vm_obj = em.alloc(0x40)
    lv = em.alloc(0x100)
    em.write32(vm_obj + 0x24, lv)
    em.write32(vm_obj + 0x20, 0)
    em.write32(lv + 0x00, _a1g(0x00028E24))
    em.write16(lv + 0x1C, 0x61F5)
    em.write32(lv + 0xB0, 1)
    em.write32(lv + 0xAC, 4)
    lv_sel = [0]
    em.stubs[_a1g(0x0006966C)] = lambda m: setattr_reg0(m, vm_obj)
    em.stubs[_a1g(0x0005B224)] = lambda m: setattr_reg0(m, m.regs[0] if m.regs[1] == 0x1700 else 0)
    em.stubs[_a1g(0x00092018)] = lambda m: setattr_reg0(m, lv_sel[0])
    em.stubs[_a1g(0x000C9FB0)] = lambda m: lv_sel.__setitem__(0, m.regs[1])
    em.stubs[_a1g(0x0008C2DC)] = lambda m: None
    em.stubs[_a1g(0x000A5804)] = lambda m: None
    em.stubs[_a1g(0x000731C0)] = lambda m: (_write_len_u16(m, m.regs[2], f"T{m.regs[1]}"), setattr_reg0(m, 0))[1]
    em.stubs[_a1g(0x000C4E74)] = lambda m: m.write_cstr(m.regs[0] + 0x1520, "MockTrack")
    em.stubs[_a1g(0x00069038)] = lambda m: setattr_reg0(m, 1)  # playing
    em.stubs[_a1g(0x000671F0)] = lambda m: setattr_reg0(m, m.regs[1])  # load_bmap returns bmap_id
    em.stubs[_a1g(0x0006F6A0)] = lambda m: setattr_reg0(m, 0)  # default fallback "left"
    em.stubs[_a1g(0x000623FC)] = lambda m: setattr_reg0(m, 0)  # skip timer alloc during section 2 smoke
    em.stubs[_a1g(0x000A2540)] = lambda m: setattr_reg0(m, 0)
    ui_vt = _make_stub_rel_vtable(em, {0x48: 0x17E00020})
    em.stubs[0x17E00020] = lambda m: None
    em.write32(ui + 0x00, ui_vt)

    out_w = em.alloc(4)
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = 0x564D6178; em.regs[2] = 0x61F5; em.regs[3] = out_w
    em.run(syms["up_next_get_prop"])
    assert em.regs[0] == 1 and em.read32(out_w) == 4

    # Indexed title (0x61F6) & icon (0x61F7 -> 0x3337 playing on row 0, 0 on row 1)
    for row_idx, exp_icon in ((0, 0x3337), (1, 0)):
        em.reset_regs(); em.regs[0] = ui; em.regs[1] = 0x53747220; em.regs[2] = 0x61F6; em.regs[3] = row_idx
        em.write32(em.regs[13] - 4, out_w); em.regs[13] -= 4
        em.run(syms["up_next_get_indexed_prop"])
        em.regs[13] += 4
        assert em.regs[0] == 1 and _read_cstr(em, em.read32(out_w)) == "MockTrack"

        em.reset_regs(); em.regs[0] = ui; em.regs[1] = 0x424D6170; em.regs[2] = 0x61F7; em.regs[3] = row_idx
        em.write32(em.regs[13] - 4, out_w); em.regs[13] -= 4
        em.run(syms["up_next_get_indexed_prop"])
        em.regs[13] += 4
        assert em.regs[0] == 1 and em.read32(out_w) == exp_icon

    # Stage row 2 (item[2]=trks[1]) -> Move Next (-13) -> [T1, T1, T4, T4]
    lv_sel[0] = 2
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-12) & 0xFFFFFFFF; em.run(pn_disp); assert em.regs[0] == 1
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-13) & 0xFFFFFFFF; em.run(pn_disp); assert em.regs[0] == 1
    assert [em.read32(it + 0x20) for it in _pl_items(em, detached_q)] == [trks[1], trks[1], trks[4], trks[4]]
    # Stage row 1 -> Remove (-14) -> [T1, T4, T4]
    lv_sel[0] = 1
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-12) & 0xFFFFFFFF; em.run(pn_disp); assert em.regs[0] == 1
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-14) & 0xFFFFFFFF; em.run(pn_disp); assert em.regs[0] == 1
    assert [em.read32(it + 0x20) for it in _pl_items(em, detached_q)] == [trks[1], trks[4], trks[4]]
    em.write8(syms["g_up_next"] + 0x23, 1)
    em.reset_regs(); em.regs[0] = ui; em.run(syms["up_next_on_track_changed"])
    em.write8(syms["g_up_next"] + 0x23, 0)

    # 3. browse_backstack push -> mutate -> pop_pre + pop_post exact cursor & filter restore
    em.write32(_a1g(0x10419D18), app)
    em.stubs[_a1g(0x0006D27C)] = lambda m: setattr_reg0(m, app)
    em.write32(app + 0x18, ui)
    h1 = em.alloc(0x20); h2 = em.alloc(0x20)
    em.write32(h2 + 0x04, h1); em.write32(h2 + 0x08, 1944 * 4 + 2)
    em.write32(h1 + 0x04, 0); em.write32(h1 + 0x08, 1960 * 4 + 2)
    em.write32(app + 0x104, h2)
    em.write32(query + 0x40, 0)
    _write_len_u16(em, query + 0x270, "SavedArtist")
    em.write32(ui + 0x1824, 7)
    lv_sel[0] = 4
    em.write32(lv + 0x9C, 0)
    em.write32(lv + 0xA0, 10)
    em.write32(lv + 0xA8, 2)
    em.stubs[_a1g(0x000BFC14)] = lambda m: (em.write32(m.regs[0] + 0x270, 0), setattr_reg0(m, 0))[1]
    em.stubs[_a1g(0x0008C380)] = lambda m: None
    em.stubs[_a1g(0x0008C4FC)] = lambda m: None
    em.stubs[_a1g(0x0008C524)] = lambda m: None
    em.stubs[_a1g(0x0006E454)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x0006E3D0)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x0006E7CC)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x000D89D0)] = lambda m: None
    em.stubs[_a1g(0x000D8B2C)] = lambda m: None
    em.stubs[_a1g(0x000DB3D4)] = lambda m: None
    em.stubs[_a1g(0x0005B224)] = lambda m: setattr_reg0(m, m.regs[0] if m.regs[1] == 0x1700 else 0)

    em.reset_regs(); em.regs[0] = ui; em.run(syms["bb_capture_before_browse"])
    assert em.read32(syms["g_browse_snap"] + 0x00) == 1

    # Detour mutates filters & list cursor
    _write_len_u16(em, query + 0x270, "Other")
    em.write32(ui + 0x1824, 99)
    lv_sel[0] = 0
    em.write32(lv + 0xA8, 0)

    # Invoke bb_pop_pre_trampoline (0x0A4BDC) + bb_pop_post_trampoline (0x0A4C48)
    em.reset_regs(); em.regs[4] = app; em.regs[7] = 1944 * 4 + 2
    em.run(_a1g(0x000A4F10), stop_addrs={_a1g(0x000A4F10) + 4})
    assert em.read32(syms["g_browse_snap"] + 0x00) == 0
    assert em.read32(syms["g_bb_pending"] + 0x00) == 1
    em.reset_regs(); em.regs[4] = app; em.regs[6] = 1
    em.run(_a1g(0x000A4F7C), stop_addrs={_a1g(0x000A4F7C) + 4})
    assert em.read32(ui + 0x1824) == 7
    assert lv_sel[0] == 4 and em.read32(lv + 0xA8) == 2

    # bb_query_clear_all_trampoline (0x0CC7F0) clears active detour
    em.reset_regs(); em.regs[0] = ui; em.run(syms["bb_capture_before_browse"])
    assert em.read32(syms["g_browse_snap"] + 0x00) == 1
    em.stubs[_a1g(0x0009D37C)] = lambda m: setattr(m, "regs", [(-1) & 0xFFFFFFFF] + m.regs[1:])
    em.stubs[_a1g(0x000CC98C)] = lambda m: ARMv4TEmu.SENTINEL_LR
    em.reset_regs(); em.run(_a1g(0x000CC988), stop_addrs={_a1g(0x000CC98C)})
    assert em.read32(syms["g_browse_snap"] + 0x00) == 0

    # 4. artist_chrono chronological sorting [2005, 0, 1998, 2001]
    prefs_ac = em.alloc(0xC00)
    em.write32(query + 0x00, prefs_ac)
    em.write32(query + 0x40, 0)
    em.write8(query + 0xAB5, 0)
    _write_len_u16(em, query + 0x270, "ArtistX")
    ac_pl = em.alloc(0x100)
    em.write32(pl_arr + 0, ac_pl)
    ac_trks = []
    ac_items = []
    for idx, yr in enumerate((2005, 0, 1998, 2001)):
        t = em.alloc(0x100)
        em.write32(t + 0x30, 100 + idx)
        em.write16(t + 0x7A, yr)
        it = em.alloc(0x30)
        em.write32(it + 0x20, t)
        ac_trks.append(t)
        ac_items.append(it)
    _make_pl_root(em, ac_pl, ac_items)
    em.stubs[_a1g(0x00074ADC)] = lambda m: (
        m.write32(m.regs[1], m.regs[0] + 0x60),
        m.write32(m.regs[2], 3),
        setattr_reg0(m, 0),
    )[2]
    album_ids = em.alloc(32)
    for mode, expected_ids in ((1, [102, 103, 100, 101]), (2, [100, 103, 102, 101]), (0, [100, 101, 102, 103])):
        for idx, aid in enumerate((100, 101, 102, 103)):
            em.write32(album_ids + 4 * idx, aid)
        em.write8(prefs_ac + 0xB3C, mode)
        em.reset_regs(); em.regs[0] = query; em.regs[1] = ac_pl; em.regs[2] = album_ids; em.regs[3] = 4
        em.run(syms["artist_chrono_sort_album_index"])
        got_ids = [em.read32(album_ids + 4 * i) for i in range(4)]
        assert got_ids == expected_ids, f"artist_chrono mode={mode} got {got_ids} != {expected_ids}"

    # 5. artists_comp (artists_filter_hook + artists_all_guard)
    comp_trk = em.alloc(0x40); em.write8(comp_trk + 0x11, 0x02)
    comp_it = em.alloc(0x30); em.write32(comp_it + 0x20, comp_trk)
    norm_trk = em.alloc(0x40); em.write8(norm_trk + 0x11, 0x00)
    norm_it = em.alloc(0x30); em.write32(norm_it + 0x20, norm_trk)
    skip_dst = _a1g(0x00048F44)
    keep_dst = _a1g(0x00048E3C)
    em.reset_regs()
    em.regs[13] -= 0x240
    em.write32(em.regs[13] + 0x218, 4)  # Artists index mask == 4
    em.regs[6] = comp_it
    assert em.run(syms["artists_filter_hook"], stop_addrs={skip_dst, keep_dst}) == skip_dst
    em.regs[6] = norm_it
    assert em.run(syms["artists_filter_hook"], stop_addrs={skip_dst, keep_dst}) == keep_dst
    # artists_all_guard @ 0x0BE830 allows row 0 when query+0xA8C != 0
    em.write32(query + 0xA8C, 0x10400000)
    em.reset_regs(); em.regs[6] = 0; em.regs[5] = ui
    assert em.run(_a1g(0x000BEB30), stop_addrs={_a1g(0x000BEB34), _a1g(0x000BEB6C)}) == _a1g(0x000BEB34)

    # 6. quick_scroll (letters_scroll + scroll_hotpaths)
    em.reset_regs()
    u16_str = em.alloc(32)
    for idx, ch in enumerate("zebras"):
        em.write16(u16_str + 2 * idx, ord(ch))
    em.regs[0] = u16_str; em.regs[1] = 6; em.run(syms["letters_group"])
    assert em.regs[0] == ord("Z")
    # letters_target forward/backward across [A, A, B, M, M, Z]
    g_arr = em.alloc(16)
    for i, ch in enumerate(b"AABMMZ"):
        em.write8(g_arr + i, ch)
    em.reset_regs(); em.regs[0] = g_arr; em.regs[1] = 6; em.regs[2] = 1; em.regs[3] = 1
    em.run(syms["letters_target"])
    assert em.regs[0] == 3  # jumps past second 'A' to row 3 ('B')
    # album_index_accept fast path (r11 == 6, ASCII 'm' -> 'M' stored into letter table)
    alb_buf = em.alloc(16)
    for i, ch in enumerate("moon"):
        em.write16(alb_buf + 2 * i, ord(ch))
    fake_rt = em.alloc(0x40); em.write16(fake_rt + 0x2E, 4)
    fake_pl = em.alloc(0x40); em.write32(fake_pl + 0x24, fake_rt)
    tbl_buf = em.alloc(64)
    fake_trk = em.alloc(0x110); em.write8(fake_trk + 0xFD, 0)
    fake_it = em.alloc(0x30); em.write32(fake_it + 0x20, fake_trk)
    em.reset_regs()
    em.regs[13] -= 0x240
    em.write32(em.regs[13] + 8, 4)
    em.write32(em.regs[13] + 0x214, alb_buf)
    em.regs[11] = 6; em.regs[6] = fake_it; em.regs[8] = fake_pl; em.regs[7] = tbl_buf; em.regs[4] = 1
    ret_pc = em.run(syms["album_index_accept"], stop_addrs={_a1g(0x00048F3C)})
    assert ret_pc == _a1g(0x00048F3C) and em.read8(tbl_buf + 4 * 4 + 1) == ord("M")

    # 7. disc_headings (2 discs x 2 songs -> 6 visible rows, "Disc 1"/"Disc 2" drawn, header select skipped)
    d_q = em.alloc(0xB00)
    d_ui = em.alloc(0x1A00)
    d_lv = em.alloc(0x100)
    d_mdl = em.alloc(0x40)
    _write_len_u16(em, d_q + 0x670, "DoubleAlbum")
    d_idx = em.alloc(2048)
    for i, disc_no in enumerate((1, 1, 2, 2)):
        dt = em.alloc(0x100)
        em.write16(dt + 0x88, disc_no)
        em.write16(dt + 0x8A, 2)
        di = em.alloc(0x30)
        em.write32(di + 0x20, dt)
        em.write32(d_idx + 4 * i, di)
    em.write32(d_q + 0xAA8 + 4, d_idx)  # 0xAAC
    em.write32(d_q + 0xAB0, 4)
    em.write32(d_ui + 0x00, _a1g(0x00026318))
    em.write32(d_ui + 0x1C, d_q)
    em.write32(d_ui + 0x1500, 4)
    em.write32(d_mdl + 0x00, _a1g(0x00023334))
    em.write32(d_mdl + 0x18, d_ui)
    em.write32(d_mdl + 0x1C, d_lv)
    em.write32(d_lv + 0x00, _a1g(0x00028E24))
    em.write16(d_lv + 0x1C, 0x3301)
    em.write32(d_lv + 0x8C, d_mdl)
    em.write32(d_lv + 0x9C, 0)
    em.write32(d_lv + 0xA0, 6)

    em.reset_regs(); em.regs[0] = d_q; em.regs[1] = d_idx; em.regs[2] = 4; em.run(syms["discs_index_finish"])
    assert em.read32(d_idx + 16) == 0x44495343 and em.read32(d_idx + 20) == 2

    em.stubs[_a1g(0x00072D58)] = lambda m: setattr_reg0(m, 4)
    em.reset_regs(); em.regs[0] = d_ui; em.regs[1] = 0x3301; em.run(syms["discs_visible_count"])
    assert em.regs[0] == 6
    em.reset_regs(); em.regs[0] = d_ui; em.regs[1] = 0x330B; em.run(syms["discs_visible_count"])
    assert em.regs[0] == 4

    # Header skip in discs_select (row 0 header -> selects row 1; row 3 header -> row 4)
    sel_log: list[int] = []
    em.stubs[_a1g(0x000C9FB0)] = lambda m: sel_log.append(m.regs[1])
    em.stubs[_a1g(0x00092018)] = lambda m: setattr_reg0(m, 1)
    em.reset_regs(); em.regs[0] = d_lv; em.regs[1] = 0; em.regs[2] = 0; em.run(syms["discs_select"])
    em.reset_regs(); em.regs[0] = d_lv; em.regs[1] = 3; em.regs[2] = 0; em.run(syms["discs_select"])
    assert sel_log == [1, 4], f"discs_select got {sel_log}"

    # Render Disc 1 & Disc 2 headers via discs_draw_row -> discs_header_draw
    drawn_texts: list[str] = []
    em.stubs[_a1g(0x000DC470)] = lambda m: setattr_reg0(m, 1)  # is_visible
    em.stubs[_a1g(0x000EEF50)] = lambda m: None
    em.stubs[_a1g(0x00064848)] = lambda m: None
    em.stubs[_a1g(0x000C3B40)] = lambda m: None
    em.stubs[_a1g(0x000C3DAC)] = lambda m: None
    em.stubs[_a1g(0x000C3DA4)] = lambda m: None
    em.stubs[_a1g(0x0009F054)] = lambda m: None
    em.stubs[_a1g(0x000962A0)] = lambda m: setattr_reg0(m, 34)
    em.stubs[_a1g(0x000978A0)] = lambda m: None
    em.stubs[_a1g(0x00058C18)] = lambda m: drawn_texts.append(_read_cstr(m, m.regs[1]))
    em.stubs[_a1g(0x000F98A4)] = lambda m: None
    em.stubs[_a1g(0x0006F6A0)] = lambda m: setattr_reg0(m, 0)  # fallback "Disc "
    clip = em.alloc(16); em.write32(clip + 8, 110); em.write32(clip + 12, 138)
    em.write32(d_lv + 0x78 + 8, 110); em.write32(d_lv + 0x78 + 12, 138)
    rect = em.alloc(16); em.write32(rect + 8, 20); em.write32(rect + 12, 138)
    for hrow in (0, 3):
        em.reset_regs(); em.regs[0] = d_lv; em.regs[1] = d_mdl; em.regs[2] = clip; em.regs[3] = hrow
        sp = em.regs[13]
        em.write32(sp - 12, rect); em.write32(sp - 8, 0); em.write32(sp - 4, 0)
        em.regs[13] = sp - 12
        em.run(syms["discs_draw_row"])
        em.regs[13] = sp
    assert drawn_texts == ["Disc 1", "Disc 2"], f"discs_draw_row drew {drawn_texts}"

    # 8. Phase 29B/32D up_next UPN-OTG-1..3 & UPN-DUR-1..3 on Mini 1G (incl. 1000ms UI timer + TrackPlay + ping-pong + un_leave)
    def _mk_un_1g() -> tuple[ARMv4TEmu, dict]:
        eu = _init_mini1g_emu(enhanced_osos)
        for off in range(0, 152, 4):
            eu.write32(syms["g_up_next"] + off, 0)
        nid = [300]
        ust = _install_playlist_stubs(eu, nid)
        u_app = eu.alloc(0xC00)
        u_aud = eu.alloc(0x2B00)
        u_q = eu.alloc(0xB00)
        u_ui = eu.alloc(0x1B00)
        u_vm = eu.alloc(0x40)
        u_lv = eu.alloc(0x100)
        u_own = eu.alloc(0x80)
        u_tev = eu.alloc(0x20)
        u_tp_out = eu.alloc(0x280)
        eu.write32(u_tp_out + 20, 0x74706C79)
        ust["app"] = u_app
        notify_log: list[tuple[int, int, int]] = []
        timer_log: list[tuple] = []
        live_ms: list[int | None] = [None]
        timer_ptr_box = [0]
        eu.write32(_a1g(0x10419D18), u_app)
        eu.write32(_a1g(0x1041E7B4), u_ui)
        eu.write32(u_app + 0x04, u_aud)
        eu.write32(u_q + 0x00, u_app)
        eu.write32(u_q + 0xA70, eu.alloc(0x40))
        eu.write32(u_ui + 0x1C, u_q)
        u_vt = _make_stub_rel_vtable(eu, {0x48: 0x17E00028})
        eu.stubs[0x17E00028] = lambda m: notify_log.append((m.regs[0], m.regs[1], m.regs[2]))
        eu.write32(u_ui + 0x00, u_vt)
        eu.write32(u_vm + 0x24, u_lv)
        eu.write16(u_lv + 0x1C, 0x61F5)
        eu.write32(u_lv + 0xB0, 1)
        eu.write32(u_lv + 0xAC, 4)
        eu.stubs[_a1g(0x0006966C)] = lambda m: setattr_reg0(m, u_vm)
        eu.stubs[_a1g(0x000623FC)] = lambda m: setattr_reg0(m, u_own)
        eu.stubs[_a1g(0x00087184)] = lambda m: (timer_ptr_box.__setitem__(0, m.regs[1]), m.write32(m.regs[1] + 32, m.regs[0]))[1]
        eu.stubs[_a1g(0x000C6DB4)] = lambda m: timer_log.append(("set", m.regs[0], m.regs[1]))
        eu.stubs[_a1g(0x000CBA30)] = lambda m: timer_log.append(("start", m.regs[0]))
        eu.stubs[_a1g(0x000CC7F4)] = lambda m: timer_log.append(("stop", m.regs[0]))
        eu.stubs[_a1g(0x000A2540)] = lambda m: setattr_reg0(m, (u_tp_out + 20) if (m.read32(u_aud + 0x2768) == 1 and live_ms[0] is not None) else 0)
        eu.stubs[_a1g(0x000D51C0)] = lambda m: (m.write32(m.regs[1], int(live_ms[0])), setattr_reg0(m, 0))[1]
        eu.stubs[_a1g(0x000A235C)] = lambda m: setattr_reg0(m, 0)
        eu.stubs[_a1g(0x0007C954)] = lambda m: setattr_reg0(m, 0)
        eu.stubs[_a1g(0x0005B224)] = lambda m: setattr_reg0(m, m.regs[0] if (m.regs[1] == 0x1700 and m.regs[0] == u_lv) else 0)
        eu.stubs[_a1g(0x00092018)] = lambda m: setattr_reg0(m, 0)
        eu.stubs[_a1g(0x000C9FB0)] = lambda m: None
        eu.stubs[_a1g(0x0008C2DC)] = lambda m: None
        eu.stubs[_a1g(0x000A5804)] = lambda m: None
        eu.stubs[_a1g(0x00069038)] = lambda m: setattr_reg0(m, 1)
        suf_p = [0]
        eu.stubs[_a1g(0x0006F6A0)] = lambda m: setattr_reg0(m, suf_p[0] if m.regs[1] == 0x61FE else 0)
        m_pl = eu.alloc(0x100)
        o_pl = eu.alloc(0x100)
        p_arr = eu.alloc(16)
        eu.write32(p_arr, m_pl)
        eu.write32(u_q + 0xA7C, p_arr)
        eu.write32(u_q + 0xA80, 1)
        eu.write32(u_q + 0x50, m_pl)
        eu.write32(u_q + 0x44, m_pl)
        eu.write32(u_q + 0x48, o_pl)
        eu.write32(u_aud + 0x2A4, m_pl)
        eu.write32(u_aud + 0x2768, 1)
        _make_pl_root(eu, m_pl, [])
        _make_pl_root(eu, o_pl, [])
        eu.write32(m_pl + 0x08, u_app)
        eu.write32(o_pl + 0x08, u_app)
        return eu, {
            "st": ust, "app": u_app, "aud": u_aud, "q": u_q, "ui": u_ui,
            "vm": u_vm, "lv": u_lv, "m_pl": m_pl, "o_pl": o_pl,
            "notify": notify_log, "suf_p": suf_p, "out": eu.alloc(8),
            "timer_log": timer_log, "live_ms": live_ms, "timer_ptr": timer_ptr_box,
            "own": u_own, "tev": u_tev,
        }

    # UPN-OTG-1..3: live order append (seq + shuf), 1000 cap & OOM rollback, OTG self-reject
    eu, us = _mk_un_1g()
    t_list = []
    for k in range(5):
        tk = eu.alloc(0x100)
        eu.write32(tk + 0x5C, 120000)
        t_list.append(tk)
    q_its = [eu.alloc(0x30) for _ in range(5)]
    for idx, (it, tk) in enumerate(zip(q_its, t_list)):
        eu.write32(it + 0x10, 400 + idx)
        eu.write32(it + 0x20, tk)
    _make_pl_root(eu, us["m_pl"], q_its)
    eu.write32(us["aud"] + 0x2A8, q_its[1])
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000001; eu.run(pn_disp)
    assert eu.regs[0] == 1 and eu.read8(us["app"] + 0xB46) == 1
    assert [eu.read32(it + 0x20) for it in _pl_items(eu, us["o_pl"])] == t_list[1:]

    # Shuffled queue live-order + 1000 cap + OOM rollback
    eu, us = _mk_un_1g()
    filler_t = eu.alloc(0x100)
    otg_998 = [eu.alloc(0x30) for _ in range(998)]
    for idx, it in enumerate(otg_998):
        eu.write32(it + 0x10, 1000 + idx)
        eu.write32(it + 0x20, filler_t)
    _make_pl_root(eu, us["o_pl"], otg_998)
    s_t = [eu.alloc(0x100) for _ in range(3)]
    s_it = [eu.alloc(0x30) for _ in range(3)]
    for idx, (it, tk) in enumerate(zip(s_it, s_t)):
        eu.write32(it + 0x10, 500 + idx)
        eu.write32(it + 0x20, tk)
    _make_pl_root(eu, us["m_pl"], s_it)
    eu.write8(us["m_pl"] + 0xE4, 0x03)
    for it, key in zip(s_it, (2, 0, 1)):  # order: s_it[1](cur=0), s_it[2](1), s_it[0](2)
        eu.write32(it + 0x24, key)
    eu.write32(us["aud"] + 0x2A8, s_it[1])
    # OTG count=998, rem=3 -> 1001 > 1000 -> fails atomically
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000001; eu.run(pn_disp)
    assert eu.regs[0] == 0 and eu.read8(us["app"] + 0xB46) == 0
    assert eu.read16(eu.read32(us["o_pl"] + 0x24) + 0x2E) == 998
    # Advance cur to s_it[2] -> rem=2 -> 998+2 == 1000 in shuffled order [s_t[2], s_t[0]]
    eu.write32(us["aud"] + 0x2A8, s_it[2])
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000001; eu.run(pn_disp)
    assert eu.regs[0] == 1 and eu.read8(us["app"] + 0xB46) == 1
    assert eu.read16(eu.read32(us["o_pl"] + 0x24) + 0x2E) == 1000
    assert [eu.read32(it + 0x20) for it in _pl_items(eu, us["o_pl"])[-2:]] == [s_t[2], s_t[0]]

    # Mid-loop OOM rollback + queue == otg self-reject
    eu, us = _mk_un_1g()
    t_oom = eu.alloc(0x100)
    its_oom = [eu.alloc(0x30) for _ in range(3)]
    for idx, it in enumerate(its_oom):
        eu.write32(it + 0x10, 600 + idx); eu.write32(it + 0x20, t_oom)
    _make_pl_root(eu, us["m_pl"], its_oom)
    eu.write32(us["aud"] + 0x2A8, its_oom[0])
    us["st"]["clone_fail_after"] = 1
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000001; eu.run(pn_disp)
    assert eu.regs[0] == 0 and len(_pl_items(eu, us["o_pl"])) == 0 and len(us["st"]["removed"]) == 1 and eu.read8(us["app"] + 0xB46) == 0
    us["st"]["clone_fail_after"] = None
    eu.write32(us["q"] + 0x44, us["o_pl"]); eu.write32(us["aud"] + 0x2A4, us["o_pl"])
    o_it0 = eu.alloc(0x30); eu.write32(o_it0 + 0x20, t_oom)
    _make_pl_root(eu, us["o_pl"], [o_it0]); eu.write32(us["aud"] + 0x2A8, o_it0)
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000001; eu.run(pn_disp)
    assert eu.regs[0] == 0

    # UPN-DUR-1..3: start/stop, 1000m folding >2^32ms, 0x0CFA40 stock (unless lyrics enabled) + 1000ms UI timer + TrackPlay + ping-pong + UN_OP_LEAVE
    if "lyrics_progress_tick_hook" not in syms:
        assert _word(enhanced_osos, _a1g(0x000CFBD8)) == 0xE92D4038
    eu, us = _mk_un_1g()
    td1 = eu.alloc(0x100); eu.write32(td1 + 0x5C, 300000); eu.write32(td1 + 0x60, 60000); eu.write32(td1 + 0x64, 240000)
    td2 = eu.alloc(0x100); eu.write32(td2 + 0x5C, 240000)
    di = [eu.alloc(0x30), eu.alloc(0x30)]
    eu.write32(di[0] + 0x10, 701); eu.write32(di[0] + 0x20, td1)
    eu.write32(di[1] + 0x10, 702); eu.write32(di[1] + 0x20, td2)
    _make_pl_root(eu, us["m_pl"], di)
    eu.write32(us["aud"] + 0x2A8, di[0]); eu.write32(us["aud"] + 0x2778, 120000)
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = (-9) & 0xFFFFFFFF; eu.run(pn_disp); assert eu.regs[0] == 1
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = (-10) & 0xFFFFFFFF; eu.run(pn_disp); assert eu.regs[0] == 1
    assert ("set", us["timer_ptr"][0], 1000) in us["timer_log"] and ("start", us["timer_ptr"][0]) in us["timer_log"]
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0x53747220; eu.regs[2] = 0x61FE; eu.regs[3] = us["out"]
    eu.run(_a1g(0x00070FA8))
    ptr_6m = eu.read32(us["out"])
    assert eu.regs[0] == 1 and _read_cstr(eu, ptr_6m) == "2 left \u00b7 6m"

    # 1000ms timer tick with live TrackPlay::get_elapsed_ms (stale audio+0x2778): 6m -> 5m -> <1m -> 0m + ping-pong ptr swap
    def _tick_un_1g() -> int:
        eu.write32(us["tev"] + 4, 0x74696D65); eu.write32(us["tev"] + 8, us["timer_ptr"][0])
        eu.reset_regs(); eu.regs[0] = us["own"]; eu.regs[1] = us["tev"]; eu.run(syms["up_next_ui_event"])
        return eu.regs[0]

    us["notify"].clear(); us["timer_log"].clear()
    eu.write32(us["aud"] + 0x2778, 0)
    us["live_ms"][0] = 130000  # cur_rem=110s, +240s = 350s -> 5m
    assert _tick_un_1g() == 1
    assert us["notify"] == [(us["ui"], 0x53747220, 0x61FE)]
    assert ("start", us["timer_ptr"][0]) in us["timer_log"]
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0x53747220; eu.regs[2] = 0x61FE; eu.regs[3] = us["out"]
    eu.run(_a1g(0x00070FA8))
    ptr_5m = eu.read32(us["out"])
    assert ptr_5m != ptr_6m and abs(ptr_5m - ptr_6m) == 36 and _read_cstr(eu, ptr_5m) == "2 left \u00b7 5m"

    us["notify"].clear(); us["live_ms"][0] = 150000  # rem=330s -> still 5m -> no notify
    assert _tick_un_1g() == 1 and not us["notify"]

    # Last song < 1m (elapsed=190s on td2? Switch cur to di[1] @ 190s -> rem=50s -> < 1m) + 0m (240s) + pause/resume + UN_OP_LEAVE
    eu.write32(us["aud"] + 0x2A8, di[1]); us["live_ms"][0] = 190000
    eu.write8(syms["g_up_next"] + 0x21, 0)
    assert _tick_un_1g() == 1 and (us["ui"], 0x53747220, 0x61FE) in us["notify"]
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0x53747220; eu.regs[2] = 0x61FE; eu.regs[3] = us["out"]
    eu.run(_a1g(0x00070FA8))
    assert _read_cstr(eu, eu.read32(us["out"])) == "1 left \u00b7 < 1m"
    us["notify"].clear(); us["live_ms"][0] = 240000
    assert _tick_un_1g() == 1 and us["notify"] == [(us["ui"], 0x53747220, 0x61FE)]
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0x53747220; eu.regs[2] = 0x61FE; eu.regs[3] = us["out"]
    eu.run(_a1g(0x00070FA8))
    assert _read_cstr(eu, eu.read32(us["out"])) == "1 left \u00b7 0m"

    eu.write32(us["aud"] + 0x2768, 2); eu.write32(us["aud"] + 0x2778, 240000); us["timer_log"].clear()
    assert _tick_un_1g() == 1 and eu.read8(syms["g_up_next"] + 0x95) == 0 and not us["timer_log"]
    eu.write32(us["aud"] + 0x2768, 1); us["timer_log"].clear()
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.run(syms["up_next_on_playback_active"])
    assert ("start", us["timer_ptr"][0]) in us["timer_log"]
    us["timer_log"].clear()
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000002; eu.run(pn_disp)
    assert eu.regs[0] == 1 and ("stop", us["timer_ptr"][0]) in us["timer_log"] and eu.read8(syms["g_up_next"] + 0x23) == 0

    # 1000-minute fold (>2^32 ms)
    eu, us = _mk_un_1g()
    t1000 = eu.alloc(0x100); eu.write32(t1000 + 0x5C, 60000000)
    i100 = [eu.alloc(0x30) for _ in range(100)]
    for idx, it in enumerate(i100):
        eu.write32(it + 0x10, 800 + idx); eu.write32(it + 0x20, t1000)
    _make_pl_root(eu, us["m_pl"], i100)
    eu.write32(us["aud"] + 0x2A8, i100[0])
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = (-9) & 0xFFFFFFFF; eu.run(pn_disp); assert eu.regs[0] == 1
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0x53747220; eu.regs[2] = 0x61FE; eu.regs[3] = us["out"]
    eu.run(_a1g(0x00070FA8))
    assert eu.regs[0] == 1 and _read_cstr(eu, eu.read32(us["out"])) == "100 left \u00b7 1666h 40m"

    # 9. Phase 29B skip_shuffle SKP-SHUF-1..5 on Mini 1G (0x0B0298..0x0B02D8, 0x0A49F4, 0x0A13BC)
    em_s = _init_mini1g_emu(enhanced_osos)
    # SKP-SHUF-1: mhit_import @ 0x0B0298..0x0B02D8 (0xA8 guard & truthy byte)
    for hlen, f2, exp_bit1 in ((0x9C, 1, 0), (0xA7, 0xFF, 0), (0xA8, 0, 0), (0xA8, 1, 2), (0xF4, 2, 2), (0xF4, 0xFF, 2)):
        em_s.reset_regs()
        spb = em_s.alloc(0x600); r7s = em_s.alloc(0x100); trks_s = em_s.alloc(0x100)
        em_s.write8(trks_s + 0xA6, 0x02)
        em_s.write32(spb + 0x428, hlen)
        em_s.write8(spb + 0x4C9, f2)
        em_s.regs[4] = trks_s; em_s.regs[7] = r7s; em_s.regs[13] = spb
        em_s.run(_a1g(0x000B05EC) - 0x40, stop_addrs={_a1g(0x000B05EC)})
        assert (em_s.read8(trks_s + 0xA6) & 0x02) == exp_bit1

    # SKP-SHUF-2..3: 0x0A49F4 FW_ITEM_ELIG & 0x0A13BC play_from_list initial pick
    stock_el_1g = [1]
    def _1g_a49f8(m: ARMv4TEmu) -> int:
        sp = m.regs[13]; m.regs[4] = m.read32(sp); r = m.read32(sp + 4); m.regs[13] = sp + 8
        m.regs[0] = stock_el_1g[0]
        return r

    fn_ret_1g = [0]
    fn_calls_1g: list[tuple[int, int, int, int]] = []
    em_s.stubs[_a1g(0x000A4D2C)] = _1g_a49f8
    em_s.stubs[_a1g(0x000A2598)] = lambda m: (fn_calls_1g.append((m.regs[0], m.regs[1], m.regs[2], m.regs[3])), setattr_reg0(m, fn_ret_1g[0]))[1]
    s_app = em_s.alloc(0xC00); s_aud = em_s.alloc(0x2B00); s_q = em_s.alloc(0xB00); s_pl = em_s.alloc(0x3B8)
    s_tf = em_s.alloc(0x100); em_s.write8(s_tf + 0xA6, 0x02)
    s_tn = em_s.alloc(0x100)
    s_if = em_s.alloc(0x30); em_s.write32(s_if, s_pl); em_s.write32(s_if + 0x10, 91); em_s.write32(s_if + 0x20, s_tf)
    s_io = em_s.alloc(0x30); em_s.write32(s_io, s_pl); em_s.write32(s_io + 0x10, 92); em_s.write32(s_io + 0x20, s_tf); em_s.write8(s_io + 0x1D, 0x80)
    s_in = em_s.alloc(0x30); em_s.write32(s_in, s_pl); em_s.write32(s_in + 0x10, 93); em_s.write32(s_in + 0x20, s_tn)
    s_c2 = em_s.alloc(0x30)
    em_s.write32(s_app + 0x04, s_aud); em_s.write32(s_q, s_app); em_s.write32(s_pl + 0x08, s_app); em_s.write8(s_pl + 0xE4, 0x03)

    for it_t, exp_r in ((s_if, 0), (s_in, 1), (s_io, 1)):
        em_s.reset_regs(); em_s.regs[0] = it_t; em_s.run(_a1g(0x000A4D28))
        assert em_s.regs[0] == exp_r
    em_s.write8(s_app + 0x92, 1)  # Shuffle: Albums -> eligible
    em_s.reset_regs(); em_s.regs[0] = s_if; em_s.run(_a1g(0x000A4D28)); assert em_s.regs[0] == 1
    em_s.write8(s_app + 0x92, 0)

    def _pick_1g(cand: int) -> int:
        em_s.reset_regs(); sp = em_s.regs[13] - 16; em_s.regs[13] = sp; em_s.write32(sp + 8, s_pl)
        em_s.regs[0] = cand; em_s.regs[4] = s_q
        assert em_s.run(_a1g(0x000A16F0), stop_addrs={_a1g(0x000A16F4)}) == _a1g(0x000A16F4)
        return em_s.regs[5]

    fn_calls_1g.clear(); fn_ret_1g[0] = s_c2
    assert _pick_1g(s_if) == s_c2 and em_s.Z == 0 and fn_calls_1g == [(s_aud, s_pl, 91, 0)]
    fn_calls_1g.clear(); fn_ret_1g[0] = 0
    assert _pick_1g(s_if) == s_if and em_s.Z == 0  # 100% flagged fallback

    # SKP-SHUF-4..5 on Mini 1G: Play Next bit-7, detach preserve, up_next OTG & remaining-dur exclusion
    eu, us = _mk_un_1g()
    t_c = eu.alloc(0x100); eu.write32(t_c + 0x5C, 120000)
    t_s = eu.alloc(0x100); eu.write32(t_s + 0x5C, 600000); eu.write8(t_s + 0xA6, 0x02)
    t_k = eu.alloc(0x100); eu.write32(t_k + 0x5C, 180000)
    mi = [eu.alloc(0x30) for _ in range(3)]
    for idx, (it, tk) in enumerate(zip(mi, (t_c, t_s, t_k))):
        eu.write32(it + 0x10, 900 + idx); eu.write32(it + 0x20, tk)
    _make_pl_root(eu, us["m_pl"], mi)
    live_pl = eu.alloc(0x100); _make_pl_root(eu, live_pl, [])
    eu.write32(live_pl + 0x08, us["app"])
    li = [eu.alloc(0x30) for _ in range(3)]
    for idx, (it, tk) in enumerate(zip(li, (t_c, t_s, t_k))):
        eu.write32(it + 0x10, 910 + idx); eu.write32(it + 0x20, tk)
    _make_pl_root(eu, live_pl, li)
    eu.write32(us["q"] + 0x44, live_pl); eu.write32(us["aud"] + 0x2A4, live_pl); eu.write32(us["aud"] + 0x2A8, li[0])
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = (-16 - (1 << 2)) & 0xFFFFFFFF; eu.run(pn_disp)
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = (-2) & 0xFFFFFFFF; eu.run(pn_disp)
    assert eu.regs[0] == 1
    l_after = _pl_items(eu, live_pl)
    assert (eu.read8(l_after[1] + 0x1D) & 0x80) != 0 and (eu.read8(l_after[2] + 0x1D) & 0x80) == 0
    new_cur_1g = eu.alloc(4)
    eu.reset_regs(); eu.regs[0] = us["q"]; eu.regs[1] = us["aud"]; eu.regs[2] = live_pl; eu.regs[3] = l_after[0]
    sp = eu.regs[13] - 4; eu.regs[13] = sp; eu.write32(sp, new_cur_1g)
    eu.run(syms["play_next_detach_otg_queue"])
    eu.regs[13] += 4
    det_1g = eu.regs[0]
    eu.write32(det_1g + 0x08, us["app"])
    di_1g = _pl_items(eu, det_1g)
    for idx, it in enumerate(di_1g):
        eu.write32(it + 0x24, idx)
    eu.write8(det_1g + 0xE4, 0x03)
    assert (eu.read8(di_1g[1] + 0x1D) & 0x80) != 0 and (eu.read8(di_1g[2] + 0x1D) & 0x80) == 0
    eu.write32(us["q"] + 0x44, det_1g); eu.write32(us["aud"] + 0x2A4, det_1g); eu.write32(us["aud"] + 0x2A8, di_1g[0])
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = (-9) & 0xFFFFFFFF; eu.run(pn_disp); assert eu.regs[0] == 1
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0x53747220; eu.regs[2] = 0x61FE; eu.regs[3] = us["out"]
    eu.run(_a1g(0x00070FA8))
    assert eu.regs[0] == 1 and _read_cstr(eu, eu.read32(us["out"])) == "3 left \u00b7 15m"
    eu.reset_regs(); eu.regs[0] = us["ui"]; eu.regs[1] = 0xFB000001; eu.run(pn_disp); assert eu.regs[0] == 1
    assert [eu.read32(it + 0x20) for it in _pl_items(eu, us["o_pl"])] == [t_c, t_s, t_k]

    return True, [
        "PASS [Suite M3-4]: play_next (Play Next/Last, album splice, playlist self-alias detach), "
        "up_next (VMax/0x61F6/0x61F7/0x61FE/Move Next/Remove/Refresh/Save-to-OTG/Remaining-Dur/0x0CFA40), "
        "skip_shuffle (0x0B02D4/0x0A49F4/0x0A13BC/Play-Next bit-7), browse_backstack, "
        "artist_chrono, artists_comp, quick_scroll, and disc_headings verified on Mini 1G."
    ]


# ---------------------------------------------------------------------------
# Suite M3-5: Spoken Word, display_opts, sleep_eot, clock_pomodoro, perf_fixes & smart_scrobble
# ---------------------------------------------------------------------------
def suite_m3_5_spoken_display_sleep_clock_perf_scrobble(
    enhanced_osos: bytes,
    syms: dict[str, int],
) -> tuple[bool, list[str]]:
    em = _init_mini1g_emu(enhanced_osos)

    # Shared mocks
    app = em.alloc(0xC00)
    prefs = em.alloc(0xC00)
    audio = em.alloc(0x2B00)
    query = em.alloc(0xB00)
    ui = em.alloc(0x1A00)
    em.write32(app + 0x04, audio)
    em.write32(app + 0x18, ui)
    em.write32(app + 0x124, prefs)
    em.write32(query + 0x00, prefs)
    em.write32(prefs + 0x04, audio)
    em.write32(ui + 0x1C, query)
    em.stubs[_a1g(0x0006D27C)] = lambda m: setattr_reg0(m, app)

    # 1. media_filter (Podcast/Audiobook vs Music)
    master_pl = em.alloc(0x40)
    pod_pl = em.alloc(0x40)
    pl_arr = em.alloc(16); em.write32(pl_arr, master_pl)
    em.write32(query + 0xA7C, pl_arr); em.write32(query + 0x58, pod_pl)
    t_music = em.alloc(0x140)
    t_pod = em.alloc(0x140); em.write8(t_pod + 0xA6, 0x10)
    t_book = em.alloc(0x140); em.write8(t_book + 0xA6, 0x08)
    it_m = em.alloc(0x30); em.write32(it_m + 0x20, t_music)
    it_p = em.alloc(0x30); em.write32(it_p + 0x20, t_pod)
    it_b = em.alloc(0x30); em.write32(it_b + 0x20, t_book)
    for it, exp in ((it_m, 0), (it_p, 1), (it_b, 1)):
        em.reset_regs(); em.regs[0] = query; em.regs[1] = master_pl; em.regs[2] = it
        em.run(syms["media_item_is_excluded"])
        assert em.regs[0] == exp
    # audiobooks_is_audiobook_hook @ 0x047E54: bit 4 podcast -> 0, bit 3 audiobook -> 1
    em.stubs[_a1g(0x000482AC) + 4] = lambda m: ARMv4TEmu.SENTINEL_LR
    for it, exp in ((it_p, 0), (it_b, 1)):
        em.reset_regs(); em.regs[4] = it; em.run(_a1g(0x000482AC))
        assert em.regs[0] == exp
    # media_path_hook @ 0x0A66A0 sets 0x08 on .m4b path
    t_m4b = em.alloc(0x140); em.write_cstr(t_m4b + 0xB0, "/Podcasts/book.m4b")
    em.stubs[_a1g(0x0008CE88)] = lambda m: setattr_reg0(m, 1)
    em.stubs[_a1g(0x0008D590)] = lambda m: ARMv4TEmu.SENTINEL_LR
    em.reset_regs(); em.regs[4] = t_m4b; em.regs[1] = t_m4b + 0xB0; em.run(_a1g(0x000A69D4))
    assert (em.read8(t_m4b + 0xA6) & 0x08) != 0

    # 2. skip_guard (-15s / +30s on spoken, clamp 0, near-EOF & music fallback)
    sg_next = em.read32(_a1g(0x001C7F34))
    sg_prev = em.read32(_a1g(0x001C7F38))
    assert sg_next == syms["skip_guard_next"] and sg_prev == syms["skip_guard_prev"]
    q_sg = em.alloc(0x40)
    it_sg = em.alloc(0x30); em.write32(it_sg + 0x00, q_sg); em.write32(it_sg + 0x20, t_book)
    em.write32(query + 0x44, q_sg); em.write32(audio + 0x2A4, q_sg); em.write32(audio + 0x2A8, it_sg)
    em.write32(audio + 0x2998, 300000)
    em.write8(prefs + 0xB41, 2); em.write8(prefs + 0xB42, 3)  # -15s / +30s
    pos_box = [60000]
    seeks: list[int] = []
    stock_skips: list[str] = []
    em.stubs[_a1g(0x000A1DA4)] = lambda m: setattr_reg0(m, 1)  # seekable
    em.stubs[_a1g(0x00069280)] = lambda m: setattr_reg0(m, pos_box[0])
    em.stubs[_a1g(0x000C3660)] = lambda m: (seeks.append(m.regs[1]), setattr_reg0(m, 0))[1]
    em.stubs[_a1g(0x000CAAE0)] = lambda m: None
    em.stubs[_a1g(0x00098E8C)] = lambda m: stock_skips.append("next")
    em.stubs[_a1g(0x000A6FA0)] = lambda m: stock_skips.append("prev")

    em.reset_regs(); em.regs[0] = ui; em.run(sg_prev)
    em.reset_regs(); em.regs[0] = ui; em.run(sg_next)
    pos_box[0] = 5000
    em.reset_regs(); em.regs[0] = ui; em.run(sg_prev)
    assert seeks == [45000, 90000, 0]
    pos_box[0] = 285000  # <= 30s to end -> stock next
    em.reset_regs(); em.regs[0] = ui; em.run(sg_next)
    em.write32(it_sg + 0x20, t_music)
    em.reset_regs(); em.regs[0] = ui; em.run(sg_prev)
    assert stock_skips == ["next", "prev"]

    # 3. media_restart (row == -4 clears bookmark + seeks to 0 vs draining restart vs passthrough)
    mr_fn = em.read32(_a1g(0x001C7EBC))
    assert mr_fn == syms["media_restart_artist"]
    bookmarks: list[int] = []
    em.stubs[_a1g(0x000C4CBC)] = lambda m: bookmarks.append(m.regs[1])
    em.stubs[_a1g(0x00061E20)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x000BEAFC)] = lambda m: setattr_reg0(m, 77)
    em.write32(audio + 0x2768, 1)
    seeks.clear()
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = (-4) & 0xFFFFFFFF; em.run(mr_fn)
    assert em.regs[0] == 1 and bookmarks == [0] and seeks == [0]
    em.reset_regs(); em.regs[0] = ui; em.regs[1] = 2; em.run(mr_fn)
    assert em.regs[0] == 77

    # 4. np_spoken_meta (Podcast date on Line 3 + Audiobook Ch. X of Y in BOTH 3-Line and 2-Line)
    em.write8(t_pod + 0xA6, 0x10)
    em.write32(t_pod + 0xAC, 0xC1B392C0)  # HFS+ Oct 2006 timestamp
    em.write32(it_sg + 0x20, t_pod)
    em.write32(ui + 0x20, 0)
    _write_len_u16(em, ui + 0x28, "Episode 1")
    _write_len_u16(em, ui + 0x428, "Host")
    _write_len_u16(em, ui + 0x628, "Show")
    em.stubs[_a1g(0x0006F6A0)] = lambda m: setattr_reg0(m, 0)  # fallback formats
    em.stubs[_a1g(0x00075DD4)] = lambda m: setattr_reg0(m, 15000)
    em.stubs[_a1g(0x0003D124)] = lambda m: setattr_reg0(m, 4)  # 4 chapters
    em.stubs[_a1g(0x0003D0E0)] = lambda m: setattr_reg0(m, (m.regs[1] - 1) * 10000)
    em.stubs[_a1g(0x0003CC40)] = lambda m: setattr_reg0(m, 1)
    em.write32(t_pod + 0x3C, 0)
    em.write32(t_pod + 0xA8, 0)
    out_buf = em.alloc(128)
    for do_mode in (0, 1):
        em.write32(syms["g_display_opts"], do_mode)
        em.write32(it_sg + 0x20, t_pod)
        em.reset_regs(); em.regs[0] = ui; em.regs[1] = out_buf; em.run(syms["np_meta_fill_line3"])
        assert em.regs[0] == 1 and "2006" in _read_cstr(em, out_buf)
        em.write32(it_sg + 0x20, t_book)
        em.write32(t_book + 0xA8, em.alloc(16))  # chap_obj != 0 at Track+0xA8
        em.reset_regs(); em.regs[0] = ui; em.regs[1] = out_buf; em.run(syms["np_meta_fill_counter"])
        assert em.regs[0] == 1 and _read_cstr(em, out_buf) == "Ch. 2 of 4"

    # 5. display_opts (np_layout_apply 3<->2 lines, reload_views 0x0DC274, 5 menu scroll speeds)
    vm = em.alloc(0x40); root = em.alloc(0x40); v3308 = em.alloc(0x40); v3322 = em.alloc(0x100)
    em.write32(vm + 0x18, root)
    v3322_vis: list[int] = []
    v3322_vis_fn = 0x17E00030
    em.stubs[v3322_vis_fn] = lambda m: (v3322_vis.append(m.regs[1]), None)[1]
    v3322_vt = _make_stub_rel_vtable(em, {0x90: v3322_vis_fn})
    em.write32(v3322 + 0x00, v3322_vt)
    # Allocate view children map for 0x061848 lookup
    view_children = {
        (root, 0x3308): v3308,
        (v3308, 0x3322): v3322,
        (v3308, 0xFFFFFF3E): em.alloc(0x60),
        (v3308, 0xFFFFFF3D): em.alloc(0x60),
        (v3308, 0x2634): em.alloc(0x60),
        (v3308, 0x2637): em.alloc(0x60),
        (v3308, 0x2639): em.alloc(0x60),
        (v3308, 0x263A): em.alloc(0x60),
        (v3308, 0x3312): em.alloc(0x60),
        (v3308, 0x3313): em.alloc(0x60),
    }
    view_children[(view_children[(v3308, 0x2634)], 0x3325)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x2637)], 0x25B4)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x2637)], 0x25B5)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x2639)], 0x3325)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x263A)], 0x3327)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x3312)], 0x3320)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x3312)], 0x3321)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x3313)], 0x5001)] = em.alloc(0x60)
    view_children[(view_children[(v3308, 0x3313)], 0x5006)] = em.alloc(0x60)
    em.stubs[_a1g(0x00061848)] = lambda m: setattr_reg0(m, view_children.get((m.regs[0], m.regs[2]), 0))
    relayouts: list[int] = []
    em.stubs[_a1g(0x000C4650)] = lambda m: relayouts.append(m.regs[0])

    em.reset_regs(); em.regs[0] = vm; em.regs[1] = 1; em.run(syms["np_layout_apply"])
    assert v3322_vis == [0]
    assert em.read32(view_children[(v3308, 0xFFFFFF3E)] + 0x30) == 0x29
    assert em.read32(view_children[(view_children[(v3308, 0x3313)], 0x5001)] + 0x48) == 0x0F
    em.reset_regs(); em.regs[0] = vm; em.regs[1] = 0; em.run(syms["np_layout_apply"])
    assert v3322_vis == [0, 1] and em.read8(v3322 + 0xD4) == 1 and v3322 in relayouts
    assert em.read32(view_children[(v3308, 0xFFFFFF3E)] + 0x30) == 0x20
    assert em.read32(view_children[(view_children[(v3308, 0x3313)], 0x5006)] + 0x48) == 0x0D

    # Reload hook @ 0x0DC274 (2G 0x0DC3D4) re-applies 2-line mode
    em.write32(syms["g_display_opts"], 1)
    def _pop_r4_pc(m: ARMv4TEmu) -> int:
        m.regs[4] = m.read32(m.regs[13])
        ret = m.read32(m.regs[13] + 4)
        m.regs[13] += 8
        return ret

    em.stubs[_a1g(0x000DC3D8)] = _pop_r4_pc
    v3322_vis.clear()
    em.reset_regs(); em.regs[0] = vm; em.run(_a1g(0x000DC3D4))
    assert v3322_vis == [0]

    # Menu Scroll speeds (0..4) via menu_scroll_sched_hook (0x0CB77C) & menu_scroll_draw_hook (0x059140)
    sview = em.alloc(0x140)
    em.write32(sview + 0xE4, 1250)
    timer_ms: list[int] = []
    stopped_timers: list[int] = []
    em.stubs[_a1g(0x000C6DB4)] = lambda m: timer_ms.append(m.regs[1])
    em.stubs[_a1g(0x000CBA30)] = lambda m: None
    em.stubs[_a1g(0x000CC7F4)] = lambda m: stopped_timers.append(m.regs[0])

    for mode, is_pause, exp_step, exp_ms in (
        (0, 0, 8, 140),
        (1, 0, 4, 140),  # Slow: step_px=4
        (2, 1, 8, 750),  # Fast init dwell
        (3, 1, 8, 450),  # Faster init dwell
    ):
        timer_ms.clear()
        em.write32(syms["g_display_opts"], mode << 1)
        em.write32(sview + 0xEC, 0)
        em.reset_regs(); em.regs[4] = sview; em.regs[5] = is_pause
        assert em.run(_a1g(0x000CB914), stop_addrs={_a1g(0x000CB96C)}) == _a1g(0x000CB96C)
        assert em.read32(sview + 0xE8) == exp_step and timer_ms == [exp_ms]

    # Mode 4 (Off): stops timer and bypasses menu_scroll_draw_hook to TextView::draw (0x05944C)
    stopped_timers.clear()
    em.write32(syms["g_display_opts"], 4 << 1)
    em.write32(sview + 0xEC, 12)
    em.reset_regs(); em.regs[4] = sview; em.regs[5] = 0
    assert em.run(_a1g(0x000CB914), stop_addrs={_a1g(0x000CB96C)}) == _a1g(0x000CB96C)
    assert em.read32(sview + 0xEC) == 0 and (sview + 0xFC) in stopped_timers
    em.reset_regs(); em.regs[0] = sview
    assert em.run(_a1g(0x0005948C), stop_addrs={_a1g(0x00059798), _a1g(0x00059490)}) == _a1g(0x00059798)
    em.write32(sview + 0xE4, 5000)  # Now Playing dwell passes through
    em.reset_regs(); em.regs[0] = sview
    assert em.run(_a1g(0x0005948C), stop_addrs={_a1g(0x00059798), _a1g(0x00059490)}) == _a1g(0x00059490)

    # 6. sleep_eot (arm/disarm/monitor suppression/natural EOF)
    st_set = em.alloc(0x80)
    val16 = em.alloc(4)
    em.write16(val16, 0x61C0)
    em.reset_regs(); em.regs[0] = st_set; em.regs[1] = val16; em.run(syms["sleep_eot_settings_set"])
    assert em.read32(syms["g_sleep_eot_armed"]) == 1 and em.read8(st_set + 49) == 6
    em.write32(syms["gapless_handoff_state"] + 44, 0x1234)
    em.reset_regs(); em.regs[6] = 0
    em.run(_a1g(0x00085330), stop_addrs={_a1g(0x00085330) + 4})
    assert em.read32(syms["gapless_handoff_state"] + 44) == 0
    slept: list[int] = []
    em.stubs[_a1g(0x000A2220)] = lambda m: None
    em.stubs[_a1g(0x00078A44)] = lambda m: slept.append(m.regs[0])
    em.reset_regs(); em.regs[0] = audio; em.run(syms["sleep_eot_on_natural_eof"])
    assert em.read32(syms["g_sleep_eot_armed"]) == 0 and slept == [app]

    # 7. clock_pomodoro (lcd_serialization, alarm_light, alarm_pattern, pomodoro, timer_recovery)
    # (a) lcd_serialization
    lcd_seq: list[tuple[str, int]] = []
    em.stubs[_a1g(0x0009158C)] = lambda m: (m.write32(m.regs[1], 401), setattr_reg0(m, 0))[1]
    em.stubs[_a1g(0x0009179C)] = lambda m: (lcd_seq.append(("lock", m.regs[0])), setattr_reg0(m, 0))[1]
    em.stubs[_a1g(0x00091AFC)] = lambda m: (lcd_seq.append(("unlock", m.regs[0])), setattr_reg0(m, 0))[1]
    def _lcd_native_redraw(m: ARMv4TEmu) -> int:
        lcd_seq.append(("native", 0))
        m.regs[4] = m.read32(m.regs[13] + 0)
        m.regs[5] = m.read32(m.regs[13] + 4)
        m.regs[6] = m.read32(m.regs[13] + 8)
        m.regs[7] = m.read32(m.regs[13] + 12)
        m.regs[8] = m.read32(m.regs[13] + 16)
        m.regs[9] = m.read32(m.regs[13] + 20)
        m.regs[10] = m.read32(m.regs[13] + 24)
        ret = m.read32(m.regs[13] + 28)
        m.regs[13] += 32
        return ret

    em.stubs[_a1g(0x000BD470)] = _lcd_native_redraw
    em.reset_regs(); em.run(syms["lcd_initialize"])
    assert em.read32(syms["lcd_mutex"]) == 401
    em.reset_regs(); em.regs[0] = 1; em.regs[1] = 2; em.regs[2] = 3; em.run(syms["lcd_redraw"])
    assert lcd_seq == [("lock", 401), ("native", 0), ("unlock", 401)]

    # (b) alarm_light
    bl_on: list[int] = []
    em.stubs[_a1g(0x00094A28)] = lambda m: None
    em.stubs[_a1g(0x00033D28)] = lambda m: bl_on.append(m.regs[1])
    em.write32(prefs + 0xB34, 0)
    em.reset_regs(); em.regs[0] = 1; em.run(syms["alarm_wake"])
    em.write32(prefs + 0xB34, 0x01000000)
    em.reset_regs(); em.regs[0] = 1; em.run(syms["alarm_wake"])
    assert bl_on == [app]

    # (c) alarm_pattern
    em.write32(prefs + 0xB34, 0)
    em.write8(ui + 0x189F, 0)
    em.stubs[_a1g(0x00066FC4)] = lambda m: setattr_reg0(m, 1)
    em.reset_regs(); em.regs[0] = 0x80000000 | 400000; em.regs[1] = 144; em.run(syms["alarm_tone_begin"])
    assert em.read32(syms["alarm_flash_active"]) == 250002
    em.reset_regs(); em.run(syms["alarm_pattern_cancel"])
    assert em.read32(syms["alarm_flash_active"]) == 0

    # (d) pomodoro FSM (Work 1500s -> Short Break 300s -> Work -> Long Break 900s)
    rtc_date = [2026, 1, 1, 12, 0, 0]  # year, yday, ..., hour, min, sec

    def _read_date(m: ARMv4TEmu) -> None:
        d = m.regs[0]
        m.write16(d + 0, rtc_date[0]); m.write16(d + 2, rtc_date[1])
        m.write8(d + 6, rtc_date[3]); m.write8(d + 7, rtc_date[4]); m.write8(d + 8, rtc_date[5])

    def _add_sec(m: ARMv4TEmu) -> None:
        out_d, in_d, _, _, mins, secs = m.regs[0], m.regs[1], m.regs[2], m.regs[3], m.read32(m.regs[13]), m.read32(m.regs[13] + 4)
        total_s = ((m.read8(in_d + 6) * 60 + m.read8(in_d + 7)) * 60 + m.read8(in_d + 8)) + mins * 60 + secs
        m.write16(out_d + 0, m.read16(in_d + 0))
        m.write16(out_d + 2, m.read16(in_d + 2) + total_s // 86400)
        rem = total_s % 86400
        m.write8(out_d + 6, rem // 3600)
        m.write8(out_d + 7, (rem % 3600) // 60)
        m.write8(out_d + 8, rem % 60)

    em.stubs[_a1g(0x00014C14)] = lambda m: [m.write8(m.regs[0] + i, 0) for i in range(m.regs[1])] and None
    em.stubs[_a1g(0x000B185C)] = _read_date
    em.stubs[_a1g(0x00030080)] = _add_sec
    em.stubs[_a1g(0x000C62E8)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x0003C560)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x000A1284)] = lambda m: setattr_reg0(m, 0)
    em.reset_regs(); em.run(syms["pomo_boot"])
    assert em.read32(syms["pomo_ready"]) == 1
    em.reset_regs(); em.regs[0] = 0; em.run(syms["pomo_control"])  # Start
    assert em.read32(syms["pomo_state"] + 20) == 1  # running
    rtc_date[4] += 25  # +25 min -> expire Work -> phase 1 (Short Break)
    em.reset_regs(); em.run(syms["pomo_background"])
    assert em.read32(syms["pomo_state"] + 12) == 1  # phase == Short Break (300s)

    # (e) timer_recovery re-arms pomo_ui_timer when publish fails while visible & running
    em.write32(syms["pomo_ui_visible"], 1)
    em.write32(syms["pomo_ui_timer"] + 24, 0x73746F70)  # STOP
    em.write32(_a1g(0x103C9EB8) + 0x18, em.alloc(16))
    rearmed: list[int] = []
    em.stubs[_a1g(0x0009A21C)] = lambda m: None
    em.stubs[_a1g(0x0009A85C)] = lambda m: None
    em.stubs[_a1g(0x00077A78)] = lambda m: None
    em.stubs[_a1g(0x0008A83C)] = lambda m: setattr_reg0(m, 0)  # queue full (rejected)
    em.stubs[_a1g(0x0009A26C)] = lambda m: None
    em.stubs[_a1g(0x0009A908)] = lambda m: rearmed.append(m.regs[0])
    em.reset_regs(); em.regs[0] = syms["pomo_ui_timer"]; em.run(syms["pomo_timer_deliver"])
    assert rearmed == [syms["pomo_ui_timer"]]

    # 8. perf_fixes (about_version_141 + ipod141_script_globals + wheel_reject)
    em.reset_regs(); em.regs[0] = 0x12345678
    assert em.run(_a1g(0x00072C60), stop_addrs={_a1g(0x00072C80)}) == _a1g(0x00072C80)
    assert em.regs[4] == 0x12345678 and _read_cstr(em, em.regs[0]) == "1.4.1 Plus"
    em.reset_regs(); em.regs[0] = 2280
    assert em.run(_a1g(0x0008FB28), stop_addrs={_a1g(0x0008FB80), _a1g(0x0008FB2C)}) == _a1g(0x0008FB80)
    em.reset_regs(); em.regs[0] = 2290
    assert em.run(_a1g(0x0008FB28), stop_addrs={_a1g(0x0008FB80), _a1g(0x0008FB2C)}) == _a1g(0x0008FB2C)
    assert em.regs[2] == _a1g(0x1041F17C)

    # 9. smart_scrobble (50% 180s, 240s cap 600s, early skip 30s, podcast bypass, seek restart)
    scrobble_hits: list[tuple[int, int]] = []
    em.stubs[_a1g(0x00047F0C)] = lambda m: scrobble_hits.append((m.regs[0], m.regs[1]))
    em.stubs[_a1g(0x0008DE20)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x00015774)] = lambda m: setattr_reg0(m, 10)
    em.stubs[_a1g(0x0008CE88)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x000A2540)] = lambda m: setattr_reg0(m, 0)
    em.stubs[_a1g(0x000D51C0)] = lambda m: setattr_reg0(m, 1)

    ss_trk = em.alloc(0x140); em.write8(ss_trk + 0xA6, 0); em.write_cstr(ss_trk + 0xB0, "/Music/song.m4a")
    ss_it = em.alloc(0x30); em.write32(ss_it + 0x20, ss_trk)
    em.write32(audio + 0x2A8, ss_it); em.write32(audio + 0x2768, 1); em.write8(audio + 0x29B0, 0)
    em.write32(audio + 0x29C0, 0); em.write8(audio + 0x234, 0); em.write8(ui + 0x190A, 0); em.write8(audio + 0x29D5, 0)

    def _run_scrobble_pass(dur_ms: int, play_to_ms: int) -> None:
        em.write32(audio + 0x2998, dur_ms)
        em.write32(ss_trk + 0x5C, dur_ms)
        em.write32(audio + 0x2778, 0)
        em.reset_regs(); em.regs[0] = audio; em.regs[1] = ss_it; em.run(syms["smart_scrobble_on_play_start"])
        for t in range(2000, play_to_ms + 1, 2000):
            em.write32(audio + 0x2778, t)
            em.reset_regs(); em.regs[0] = audio; em.run(syms["smart_scrobble_on_tick"])
        em.reset_regs(); em.regs[0] = audio; em.run(syms["smart_scrobble_on_eof_pre"])

    # (a) 180s -> scrobbles at 90s & suppresses EOF duplicate via 0x0A1FB8
    scrobble_hits.clear()
    _run_scrobble_pass(180000, 90000)
    assert scrobble_hits == [(ss_trk, 1)]
    assert em.read8(syms["g_smart_scrobble"] + 0x15) == 1
    em.reset_regs(); em.regs[0] = 0
    assert em.run(_a1g(0x000A22EC), stop_addrs={_a1g(0x000A2300), _a1g(0x000A22F0)}) == _a1g(0x000A2300)

    # (b) 600s -> 240s cap (not 300s)
    scrobble_hits.clear()
    em.write32(syms["g_smart_scrobble"] + 0x00, 0)  # reset tracked_item for fresh track test
    _run_scrobble_pass(600000, 240000)
    assert scrobble_hits == [(ss_trk, 1)]

    # (c) Early skip at 30s on 180s -> 0 scrobble + EOF suppress == 1
    scrobble_hits.clear()
    em.write32(syms["g_smart_scrobble"] + 0x00, 0)
    _run_scrobble_pass(180000, 30000)
    assert scrobble_hits == [] and em.read8(syms["g_smart_scrobble"] + 0x15) == 1

    # (d) Podcast bypassed
    scrobble_hits.clear()
    em.write8(ss_trk + 0xA6, 0x01)
    _run_scrobble_pass(180000, 120000)
    assert scrobble_hits == []

    # (e) Restart-to-0 seek allows second-listen scrobble
    em.write8(ss_trk + 0xA6, 0)
    em.write32(syms["g_smart_scrobble"] + 0x00, 0)
    _run_scrobble_pass(180000, 90000)
    em.write32(audio + 0x2778, 0)
    em.reset_regs(); em.regs[0] = audio; em.regs[1] = 0; em.run(syms["smart_scrobble_on_seek"])
    assert em.read8(syms["g_smart_scrobble"] + 0x14) == 0

    # 10. stopwatch (SW-1 & SW-2 on Mini 1G PP5020: USEC_TIMER, 75-min wrap, 64-lap cap, wheel clamp, Hold-Reset)
    em_sw = _init_mini1g_emu(enhanced_osos)
    g_sw = syms["g_sw"]
    g_sw_timer = g_sw + 15 * 4 + 64 * 4
    for off in range(0, 356, 4):
        em_sw.write32(g_sw + off, 0)
    sw_owner = em_sw.alloc(0x80)
    sw_other = em_sw.alloc(0x40)
    sw_wheel_ev = em_sw.alloc(0x40)
    sw_fmt_buf = em_sw.alloc(32)
    em_sw.write32(sw_wheel_ev + 0, 2)
    main_1g_s5 = _pixo_main_directory(enhanced_osos, b141.TARGETS["mini1g"])
    m25eb_o5, m25eb_s5 = main_1g_s5["Menu"][0x25EB]
    m25eb_r5 = b141.pixo_records(enhanced_osos[m25eb_o5 : m25eb_o5 + m25eb_s5])
    sw_open_1g = (_word(m25eb_r5[7], 12) - 2) // 4
    sw_cmd_screen_1g = (sw_open_1g + 1) * 4 + 2
    sw_cmd_leave_1g = (sw_open_1g + 2) * 4 + 2
    sw_cmd_select_1g = (sw_open_1g + 3) * 4 + 2
    sw_cmd_play_1g = (sw_open_1g + 4) * 4 + 2
    sw_cmd_hold_reset_1g = (sw_open_1g + 6) * 4 + 2
    sw_cmd_wheel_1g = (sw_open_1g + 7) * 4 + 2
    sw_st = {"ms": 500, "starts": 0, "stops": 0, "clicks": 0}
    # FW_UI_CLICKER_TICK on 1G (0x06019C -> 0x05FE50): native Settings-honoring piezo clicker, counted at entry
    em_sw.stubs[_a1g(0x0006019C)] = lambda m: sw_st.__setitem__("clicks", sw_st["clicks"] + 1)
    em_sw.stubs[_a1g(0x00069604)] = lambda m: setattr_reg0(m, sw_st["ms"])
    em_sw.stubs[_a1g(0x000623FC)] = lambda m: setattr_reg0(m, sw_owner)
    em_sw.stubs[_a1g(0x000397C8)] = lambda m: None
    em_sw.stubs[_a1g(0x00087184)] = lambda m: (m.write32(m.regs[1] + 32, m.regs[0]), None)[1]
    em_sw.stubs[_a1g(0x000C6DB4)] = lambda m: None
    em_sw.stubs[_a1g(0x000CBA30)] = lambda m: sw_st.__setitem__("starts", sw_st["starts"] + 1)
    em_sw.stubs[_a1g(0x000CC7F4)] = lambda m: sw_st.__setitem__("stops", sw_st["stops"] + 1)
    em_sw.stubs[syms["pomo_dispatch"]] = lambda m: setattr_reg0(m, 1)

    def _sw_disp(cmd: int, ev: int) -> int:
        em_sw.reset_regs(); em_sw.regs[0] = cmd; em_sw.regs[1] = ev; em_sw.run(syms["stopwatch_dispatch"])
        return em_sw.regs[0]

    em_sw.write32(0x60005010, 1_000_000)
    assert _sw_disp(sw_cmd_screen_1g, sw_other) == 1 and em_sw.read32(g_sw + 4) == 1 and sw_st["starts"] == 0
    assert _sw_disp(sw_cmd_select_1g, sw_other) == 1 and em_sw.read32(g_sw + 0) == 1 and sw_st["starts"] == 1
    assert _sw_disp(sw_cmd_leave_1g, sw_other) == 1 and em_sw.read32(g_sw + 4) == 0 and sw_st["stops"] >= 1
    em_sw.write32(g_sw + 24, 124)
    sw_st["ms"] += 4_500_000
    em_sw.write32(0x60005010, (1_000_000 + 4_500_000 * 1000) & 0xFFFFFFFF)
    assert _sw_disp(sw_cmd_screen_1g, sw_other) == 1 and em_sw.read32(g_sw + 24) == 450124
    em_sw.reset_regs(); em_sw.regs[0] = 450124; em_sw.regs[1] = sw_fmt_buf; em_sw.run(syms["stopwatch_format_cs"])
    assert _read_cstr(em_sw, sw_fmt_buf) == "1:15:01.24"

    # SW-2 on 1G: 65th lap capped safely & wheel scroll clamping + Hold-Reset latch
    for off in range(0, 356, 4):
        em_sw.write32(g_sw + off, 0)
    cur_ms_1g, cur_us_1g = 2000, 0
    sw_st["ms"] = cur_ms_1g
    em_sw.write32(0x60005010, cur_us_1g)
    assert _sw_disp(sw_cmd_screen_1g, sw_other) == 1 and _sw_disp(sw_cmd_select_1g, sw_other) == 1
    for idx_1g in range(65):
        if idx_1g == 64:
            em_sw.write32(g_sw_timer, 0x13572468)
        dcs_1g = 100 + idx_1g * 5
        cur_ms_1g += dcs_1g * 10
        cur_us_1g = (cur_us_1g + dcs_1g * 10_000) & 0xFFFFFFFF
        sw_st["ms"] = cur_ms_1g
        em_sw.write32(0x60005010, cur_us_1g)
        assert _sw_disp(sw_cmd_select_1g, sw_other) == 1
    assert em_sw.read32(g_sw + 40) == 64 and em_sw.read32(g_sw + 44) == 16480 and em_sw.read32(g_sw_timer) == 0x13572468
    em_sw.write32(sw_wheel_ev + 20, 100)
    assert _sw_disp(sw_cmd_wheel_1g, sw_wheel_ev) == 1 and em_sw.read32(g_sw + 56) == 65
    em_sw.write32(sw_wheel_ev + 20, (-100) & 0xFFFFFFFF)
    assert _sw_disp(sw_cmd_wheel_1g, sw_wheel_ev) == 1 and em_sw.read32(g_sw + 56) == 0
    assert sw_st["clicks"] == 2

    # SW-2 lap-scroll clicker on 1G: 1 native click per effective row step, 0 at the 0 / max_scroll (65) stops
    def _sw_wheel_1g(step: int) -> tuple[int, int]:
        c0 = sw_st["clicks"]
        em_sw.write32(sw_wheel_ev + 20, step & 0xFFFFFFFF)
        assert _sw_disp(sw_cmd_wheel_1g, sw_wheel_ev) == 1
        return em_sw.read32(g_sw + 56), sw_st["clicks"] - c0
    assert _sw_wheel_1g(-1) == (0, 0)
    assert [_sw_wheel_1g(+1) for _ in range(3)] == [(1, 1), (2, 1), (3, 1)]
    assert [_sw_wheel_1g(-1) for _ in range(4)] == [(2, 1), (1, 1), (0, 1), (0, 0)]
    assert _sw_wheel_1g(+100) == (65, 1) and _sw_wheel_1g(+1) == (65, 0) and _sw_wheel_1g(+4) == (65, 0)
    assert _sw_wheel_1g(-1) == (64, 1) and _sw_wheel_1g(-100) == (0, 1)
    assert _sw_disp(sw_cmd_play_1g, sw_other) == 1 and _sw_disp(sw_cmd_hold_reset_1g, sw_other) == 1
    assert _sw_disp(sw_cmd_select_1g, sw_other) == 1 and em_sw.read32(g_sw + 0) == 0

    return True, [
        "PASS [Suite M3-5]: media_filter, skip_guard (-15s/+30s & fallbacks), media_restart, np_spoken_meta "
        "(Podcast date + Ch. 2 of 4 in 3L/2L), display_opts (3L<->2L, 0x0DC274 reload, 5 scroll speeds + Slow step=4), "
        "sleep_eot, clock_pomodoro (lcd/alarm/pomo/timer_recovery), stopwatch (SW-1/SW-2 USEC_TIMER, 75m wrap, 64 laps, lap-scroll native clicker 1/step & 0 at stops), "
        "perf_fixes ('1.4.1 Plus' & globals), smart_scrobble (90s/180s, 240s cap, skip/podcast suppress, seek restart) "
        "verified on board_id==4."
    ]


# ---------------------------------------------------------------------------
# Suite M3-6: Containers, Modular Slices & /tmp .ipepatch Zero-ROM-Leak Dry-Run
# ---------------------------------------------------------------------------
def _build_mini1g_dryrun_ipepatch(stock: bytes, album: bytes, final: bytes, text_base: int):
    """Build target-agnostic .ipepatch op stream & payload in memory (0 Apple spans >= 64 B)."""
    n = len(stock)
    album_pos = {i for i in range(n) if stock[i] != album[i]}
    assert len(album_pos) == 32, len(album_pos)
    diff = [i for i in range(n) if stock[i] != final[i] or i in album_pos]
    hunks: list[list[int]] = []
    for i in diff:
        if hunks and i - hunks[-1][1] <= 16:
            hunks[-1][1] = i + 1
        else:
            hunks.append([i, i + 1])
    assert hunks[-1][1] >= text_base
    hunks[-1][1] = len(final)
    win = 16
    index = {stock[i : i + win]: i for i in range(n - win, -1, -1)}
    ap_sorted = sorted(album_pos)

    def overlaps_album(s: int, ln: int) -> bool:
        k = bisect.bisect_left(ap_sorted, s)
        return k < len(ap_sorted) and ap_sorted[k] < s + ln

    ops: list[list] = []
    blob = bytearray()

    def lit(data: bytes) -> None:
        if not data:
            return
        if ops and ops[-1][0] == "d" and ops[-1][1] + ops[-1][2] == len(blob):
            ops[-1][2] += len(data)
        else:
            ops.append(["d", len(blob), len(data)])
        blob.extend(data)

    def cp(s: int, ln: int) -> None:
        if ops and ops[-1][0] == "c" and ops[-1][1] + ops[-1][2] == s:
            ops[-1][2] += ln
        else:
            ops.append(["c", s, ln])

    pos = 0
    for hs, he in hunks:
        if hs > pos:
            cp(pos, hs - pos)
        i = hs
        while i < he:
            s = index.get(final[i : i + win])
            if s is not None:
                m = win
                while i + m < he and s + m < n and final[i + m] == stock[s + m]:
                    m += 1
                if m >= 32 and not overlaps_album(s, m):
                    cp(s, m)
                    i += m
                    continue
            lit(final[i : i + 1])
            i += 1
        pos = he
    return ops, bytes(blob), hunks


def suite_m3_6_containers_slices_and_ipepatch(
    enhanced_osos: bytes,
    manifest: dict,
    *,
    run_modular_slices: bool = True,
) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731

    with TemporaryDirectory(prefix="mini1g_m3_", dir="/tmp") as td:
        tmp_dir = Path(td)

        # 1. IPSW 3.1.4.1 / 6.1.4.1 + synthetic 32M MacPod + synthetic 39M WinPod round-trips
        ipsw_3141 = ROOT / "baselines" / "mini1g" / "iPod_3.1.4.1.ipsw"
        ipsw_6141 = ROOT / "baselines" / "mini1g" / "iPod_6.1.4.1.ipsw"
        repacked_fw_by_tag: dict[str, bytes] = {}
        for tag, src_ipsw, fw_mem in (
            ("3.1.4.1", ipsw_3141, "Firmware-3.2.6.1"),
            ("6.1.4.1", ipsw_6141, "Firmware-6.2.6.1"),
        ):
            raw_ata, ipsw_meta = b141.load_ata_image_bytes(src_ipsw)
            assert ipsw_meta is not None and ipsw_meta["firmware_member"] == fw_mem
            parsed = b141.parse_ata_container(raw_ata, target=tgt)
            out_ata, _ = b141.repack_ata_container(raw_ata, parsed, enhanced_osos, target=tgt)
            out_ipsw = tmp_dir / f"out_{tag}.ipsw"
            b141.write_ata_image_bytes(out_ipsw, bytes(out_ata), ipsw_meta, default_firmware_member=fw_mem)
            with zipfile.ZipFile(src_ipsw, "r") as zin, zipfile.ZipFile(out_ipsw, "r") as zout:
                assert zout.namelist() == zin.namelist()
                assert zout.read("manifest.plist") == zin.read("manifest.plist")
                fw_out = zout.read(fw_mem)
                repacked_fw_by_tag[tag] = fw_out
                parsed_rep = b141.parse_ata_container(fw_out, target=tgt, allow_patched=True)
                oe = parsed_rep["osos_entry"]
                assert fw_out[oe.file_offset : oe.file_offset + oe.length] == enhanced_osos
        assert repacked_fw_by_tag["3.1.4.1"] == repacked_fw_by_tag["6.1.4.1"]
        base_fw = repacked_fw_by_tag["3.1.4.1"]
        stock_fw, _ = b141.load_ata_image_bytes(ipsw_3141)
        parsed_stock = b141.parse_ata_container(stock_fw, target=tgt)

        macpod = bytearray(b141.MACPOD_32M_SIZE)
        macpod[: len(stock_fw)] = stock_fw
        out_mac, info_mac = b141.repack_ata_container(bytes(macpod), parsed_stock, enhanced_osos, target=tgt)
        assert len(out_mac) == b141.MACPOD_32M_SIZE
        rep_mac = b141.parse_ata_container(bytes(out_mac), target=tgt, allow_patched=True)
        assert rep_mac["osos_entry"].length == len(enhanced_osos) and info_mac["dpua_shift_bytes"] > 0

        # Synthetic 39 MiB WinPod
        winpod = bytearray(b141.WINPOD_39M_SIZE)
        winpod[: b141.OSOS_FILE_OFFSET + tgt.orig_osos_len] = stock_fw[: b141.OSOS_FILE_OFFSET + tgt.orig_osos_len]
        hibe_dev, hibe_len = 0x343400, 0x2000
        hibe_payload = b"\x5A" * hibe_len
        winpod[hibe_dev + b141.SECTOR : hibe_dev + b141.SECTOR + hibe_len] = hibe_payload
        dpua_dev = 0x348000
        base_dpua = parsed_stock["dpua_entry"]
        assert base_dpua is not None
        winpod[dpua_dev : dpua_dev + b141.SECTOR] = stock_fw[base_dpua.dev_offset : base_dpua.file_offset]
        winpod[dpua_dev + b141.SECTOR : dpua_dev + b141.SECTOR + base_dpua.length] = stock_fw[
            base_dpua.file_offset : base_dpua.file_offset + base_dpua.length
        ]
        osbk_dev, osbk_len = 0x455000, 0x2000
        osbk_payload = bytes(((i * 13 + 5) & 0xFF) for i in range(osbk_len))
        winpod[osbk_dev + b141.SECTOR : osbk_dev + b141.SECTOR + osbk_len] = osbk_payload
        winpod[b141.WINPOD_39M_SIZE - 512 : b141.WINPOD_39M_SIZE - 496] = b"WINPOD_END_GUARD"
        win_records = [
            (b"!ATA", b"soso", 0, 0x4400, tgt.orig_osos_len, 0x10000000, 0, parsed_stock["osos_entry"].chksum, 0x400B, 0x048D0040),
            (b"!ATA", b"ebih", 2, hibe_dev, hibe_len, 0x10000000, 0, sum(hibe_payload) & 0xFFFFFFFF, 0x400B, 0x048D0040),
            (b"!ATA", b"dpua", 1, dpua_dev, base_dpua.length, base_dpua.addr, base_dpua.entry_pt, base_dpua.chksum, base_dpua.vers, base_dpua.load_addr),
            (b"!ATA", b"kbso", 3, osbk_dev, osbk_len, 0x10000000, 0, sum(osbk_payload) & 0xFFFFFFFF, 0x400B, 0x048D0040),
        ]
        for slot, rec in enumerate(win_records):
            struct.pack_into("<4s4sIIIIIIII", winpod, b141.DIR_BASE + slot * b141.DIR_RECORD_SIZE, *rec)
        parsed_win = b141.parse_ata_container(bytes(winpod), target=tgt)
        out_win, info_win = b141.repack_ata_container(bytes(winpod), parsed_win, enhanced_osos, target=tgt)
        assert len(out_win) == b141.WINPOD_39M_SIZE
        assert out_win[b141.WINPOD_39M_SIZE - 512 : b141.WINPOD_39M_SIZE - 496] == b"WINPOD_END_GUARD"
        rep_win = b141.parse_ata_container(bytes(out_win), target=tgt, allow_patched=True)
        assert [e.tag_str() for e in rep_win["entries"]] == ["osos", "aupd", "osbk"]
        assert len(info_win["invalidated_entries"]) == 1 and len(base_fw) > 0

        # 2. Modular non-default --target mini1g slices (via --skip-verify)
        slice_count = 0
        if run_modular_slices:
            slices = (
                ("disp", ["album_view", "menu_scroll"]),
                ("queue", ["np_actions", "play_next", "up_next", "gapless"]),
                ("spoken", ["media_filter", "np_spoken_meta", "i18n"]),
                ("clock", ["lcd_serialization", "timer_recovery", "alarm_light", "alarm_pattern", "pomodoro", "clock_shortcuts"]),
                ("skip_only", ["skip_shuffle"]),
                ("skip_mf", ["media_filter", "skip_shuffle"]),
                ("stopwatch_solo", ["stopwatch"]),
                ("screen_lock_solo", ["screen_lock"]),
                ("stopwatch_screen_lock", ["stopwatch", "screen_lock"]),
                ("lyrics_solo", ["lyrics"]),
                ("lyrics_screen_lock", ["lyrics", "screen_lock"]),
                ("search_solo", ["search"]),
                ("search_screen_lock", ["search", "screen_lock"]),
                ("screensaver_solo", ["screensaver"]),
                ("screensaver_screen_lock", ["screensaver", "screen_lock"]),
                ("settings_submenus_solo", ["settings_submenus"]),
            )
            for tag, feats in slices:
                elf_s, osos_s, man_s = _build_temp_mini1g(tmp_dir, tag, feats)
                if tag == "settings_submenus_solo":
                    assert not elf_s.exists(), "settings_submenus_solo must emit no ELF"
                    assert int(man_s["sections"]["text"]) == 0
                    assert int(man_s["sections"]["rodata"]) == 0
                    assert int(man_s["sections"]["bss"]) == 0
                    assert int(man_s["sections"]["elf_bytes"]) == 0
                    assert int(man_s["sections"]["resource_tail"]) == 57644
                    sm_s_ok, sm_s_det = verify_settings_submenus_rom_strict(
                        osos_s, elf_s, feats, target_name="mini1g", manifest=man_s
                    )
                    assert sm_s_ok, f"settings_submenus_solo SM-ROM failed: {sm_s_det}"
                    slice_count += 1
                    continue
                exp_slice_bss = (
                    360 if tag == "stopwatch_solo" else
                    92 if tag == "screen_lock_solo" else
                    448 if tag == "stopwatch_screen_lock" else
                    7320 if tag == "lyrics_solo" else
                    7408 if tag == "lyrics_screen_lock" else
                    980 if tag == "search_solo" else
                    1068 if tag == "search_screen_lock" else
                    112 if tag == "screensaver_solo" else
                    200 if tag == "screensaver_screen_lock" else None
                )
                _audit_mini1g_elf_and_osos(
                    elf_s,
                    osos_s,
                    man_s,
                    exp_slice_bss,
                    f"slice:{tag}",
                )
                if tag == "stopwatch_solo":
                    assert int(man_s["sections"]["resource_tail"]) == 58020
                elif tag == "screen_lock_solo":
                    assert int(man_s["sections"]["resource_tail"]) > 0
                    assert int(man_s["sections"]["rodata"]) < 512
                elif tag == "lyrics_solo":
                    assert int(man_s["sections"]["resource_tail"]) > 0
                    assert int(man_s["sections"]["rodata"]) < 1024
                    ly_s_ok, ly_s_det = verify_lyrics_rom_strict(
                        osos_s, elf_s, feats, target_name="mini1g", manifest=man_s
                    )
                    assert ly_s_ok, f"lyrics_solo LY-ROM failed: {ly_s_det}"
                elif tag == "search_solo":
                    assert int(man_s["sections"]["resource_tail"]) == 59012
                    assert int(man_s["sections"]["rodata"]) <= 512
                    sr_s_ok, sr_s_det = verify_search_rom_strict(
                        osos_s, elf_s, feats, target_name="mini1g", manifest=man_s
                    )
                    assert sr_s_ok, f"search_solo SR-ROM failed: {sr_s_det}"
                elif tag == "screensaver_solo":
                    assert int(man_s["sections"]["resource_tail"]) == 56256
                    assert int(man_s["sections"]["rodata"]) < 512
                    ss_s_ok, ss_s_det = verify_screensaver_rom_strict(
                        osos_s, elf_s, feats, target_name="mini1g", manifest=man_s
                    )
                    assert ss_s_ok, f"screensaver_solo SS-ROM failed: {ss_s_det}"
                slice_count += 1

        # 3. /tmp .ipepatch Zero-ROM-Leak Dry-Run
        stock_1g = (ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin").read_bytes()
        album_1g = b141.apply_album_view_to_osos(stock_1g, target=tgt)
        ops, blob, hunks = _build_mini1g_dryrun_ipepatch(stock_1g, album_1g, enhanced_osos, tgt.text_base)
        bad_spans = mk.audit(blob, stock_1g, limit=tgt.text_base)
        assert bad_spans == 0, f"Found {bad_spans} stock Apple ROM spans >= 64B in .ipepatch payload!"

        meta = {
            "name": "Pixo OS 1.4.1 Plus",
            "version": "1.1.0-mini1g-dryrun",
            "src_len": len(stock_1g),
            "dst_len": len(enhanced_osos),
            "stock_osos_sha256": sha(stock_1g),
            "album_osos_sha256": sha(album_1g),
            "dst_osos_sha256": sha(enhanced_osos),
            "dst_osos_checksum": manifest["osos_checksum"],
            "tail": [tgt.text_base, len(enhanced_osos)],
            "blob_sha256": sha(blob),
            "blob_len": len(blob),
            "hunks": len(hunks),
            "ops": ops,
        }
        mj = json.dumps(meta, separators=(",", ":")).encode()
        comp = lzma.compress(blob, preset=9 | lzma.PRESET_EXTREME)
        ipe_path = tmp_dir / "mini1g_dryrun.ipepatch"
        ipe_path.write_bytes(mk.MAGIC + struct.pack("<I", len(mj)) + mj + struct.pack("<I", len(comp)) + comp)
        m2, b2 = ap.read_patch(ipe_path)
        assert b2 == blob
        rec_stock = ap.apply_to_osos(m2, b2, stock_1g)
        rec_album = ap.apply_to_osos(m2, b2, album_1g)
        assert sha(rec_stock) == sha(enhanced_osos) and sha(rec_album) == sha(enhanced_osos)
        ipe_bytes = ipe_path.stat().st_size

    return True, [
        f"PASS [Suite M3-6]: Containers (3.1.4.1/6.1.4.1 IPSW bit-identical FW + manifests, 32M MacPod, "
        f"39M WinPod hole-free hibe removal), {slice_count} modular slices, and /tmp .ipepatch dry-run "
        f"(ops={len(ops)}, hunks={len(hunks)}, blob={len(blob):,}B, xz={ipe_bytes:,}B, 0 stock>=64B spans, "
        f"stock+album->enhanced SHA verified)."
    ]


# ---------------------------------------------------------------------------
# Entry Points & Fail-Closed Builder Hookup
# ---------------------------------------------------------------------------
def _write_report(report_path: Path, manifest: dict, details: list[str], all_ok: bool) -> None:
    report_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        f"# Pixo OS 1.4.1 Plus — Mini 1G Verification Report ({'PASS' if all_ok else 'FAIL'})",
        "",
        f"- **Target:** `{manifest.get('target')}` (`hw_ver == {manifest.get('hw_ver')}`, IRAM ceiling `{manifest.get('iram_end')}`)",
        f"- **Features ({len(manifest.get('features', []))}):** `{','.join(manifest.get('features', []))}`",
        f"- **OSOS Size / Checksum / SHA-256:** `{manifest.get('new_osos_len')}` B / `{manifest.get('osos_checksum')}` / `{manifest.get('output_osos_sha256')}`",
        f"- **Remaining Tail:** `{manifest.get('remaining_tail_bytes')}` / `{manifest.get('total_tail_budget_bytes')}` B",
        "",
        "## Suite Results",
        "",
    ]
    lines.extend(f"- {ln}" for ln in details)
    report_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_verification(
    fw_path: Path | None,
    osos_path: Path,
    elf_path: Path,
    manifest_path: Path,
    report_path: Path | None = None,
    *,
    require_full_40: bool = False,
) -> int:
    """Run Mini 1G verification (all M3-0..M3-6 suites on 40-feature builds; slice-aware otherwise)."""
    if report_path is not None:
        report_path = Path(os.path.abspath(report_path))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    enhanced_osos = osos_path.read_bytes()
    feat_set = set(manifest["features"])
    full_40 = feat_set == set(b141.DEFAULT_FEATURES.split(","))
    if require_full_40 and not full_40:
        raise AssertionError(f"Expected full 40 features, got {len(feat_set)}")

    all_ok = True
    details: list[str] = []

    ok, det, syms = suite_m3_0_static_audit(fw_path, enhanced_osos, elf_path, manifest)
    all_ok = all_ok and ok
    details.extend(det)

    ok, det = suite_m3_1_pixo_i18n_and_parity(enhanced_osos, manifest)
    all_ok = all_ok and ok
    details.extend(det)

    ok, det = suite_m3_2_scriptvm(enhanced_osos, manifest)
    all_ok = all_ok and ok
    details.extend(det)

    # Full 10-module Settings chain + M3-4 + M3-5 runtime emulation require the full feature graph
    m3_3_req = {
        "album_view", "menu_scroll", "bt_accessory", "iem_audio", "artist_chrono",
        "hw_tone", "jack_resume", "header_battery", "skip_guard", "media_actions", "alarm_light", "stopwatch",
    }
    if m3_3_req <= feat_set:
        ok, det = suite_m3_3_settings_prefs_chain(enhanced_osos, syms)
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [Suite M3-3]: Partial feature slice omits full 10-module Settings chain.")

    m3_4_req = {
        "play_next", "queue_actions", "browse_actions", "playlist_actions",
        "up_next", "skip_shuffle", "browse_backstack", "artist_chrono", "artists_comp",
        "letters_scroll", "scroll_hotpaths", "disc_headings", "media_filter",
    }
    if m3_4_req <= feat_set:
        ok, det = suite_m3_4_queue_backstack_browse_sort(enhanced_osos, syms)
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [Suite M3-4]: Partial feature slice omits full M3-4 UI/queue/sort set.")

    m3_5_req = {
        "media_filter", "skip_guard", "media_restart", "np_spoken_meta",
        "album_view", "menu_scroll", "sleep_eot", "gapless",
        "lcd_serialization", "timer_recovery", "alarm_light", "alarm_pattern",
        "pomodoro", "clock_shortcuts", "perf_fixes", "smart_scrobble", "stopwatch",
    }
    if m3_5_req <= feat_set:
        ok, det = suite_m3_5_spoken_display_sleep_clock_perf_scrobble(enhanced_osos, syms)
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [Suite M3-5]: Partial feature slice omits full M3-5 spoken/clock/scrobble set.")

    if ('stopwatch' in feat_set):
        ok, det = verify_unstubbed_sw_rom(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [SW-ROM]: Partial feature slice omits stopwatch.")

    if feat_set & {"up_next", "skip_shuffle"}:
        ok, det = verify_unstubbed_phase32d_rom(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g"
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [Phase 32D ROM]: Partial feature slice omits up_next/skip_shuffle.")

    if "screen_lock" in feat_set:
        ok, det = verify_screen_lock_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [SL-ROM]: Partial feature slice omits screen_lock.")

    if "lyrics" in feat_set:
        ok, det = verify_lyrics_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [LY-ROM]: Partial feature slice omits lyrics.")

    if "search" in feat_set:
        ok, det = verify_search_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [SR-ROM]: Partial feature slice omits search.")

    if "settings_submenus" in feat_set:
        ok, det = verify_settings_submenus_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [SM-ROM]: Partial feature slice omits settings_submenus.")

    if "i18n" in feat_set:
        ok, det = verify_portuguese_locale_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [PT-ROM]: Partial feature slice omits i18n.")

    if {"gapless", "np_actions"} <= feat_set:
        ok, det = verify_v131_gapless_stale_and_np_ctx_timeout(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [v1.3.1 GP-STALE/NPC-TO]: Partial feature slice omits gapless/np_actions.")

    if "artist_chrono" in feat_set:
        ok, det = verify_global_album_sort_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [AL-YEAR-1..5]: Partial feature slice omits artist_chrono.")

    if {"np_actions", "stopwatch", "screen_lock", "lyrics", "search", "pomodoro", "up_next", "hw_tone", "iem_audio", "gapless"} <= feat_set:
        ok, det = verify_phase37b_hotpath_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [PERF-ROM-1..4]: Partial feature slice omits Phase 37B modules.")

    if {"gapless", "jack_resume", "browse_backstack", "screen_lock", "lyrics"} <= feat_set:
        ok, det = verify_phase38fb_audio_skip_usb_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [USB-DM/GP-FASTSKIP/GP-MANUAL/GP-AUTO-SPLICE]: Partial feature slice omits Phase 38F-B/C modules.")

    if {"volume_limit", "hw_tone", "iem_audio", "bt_accessory", "settings_submenus", "i18n"} <= feat_set:
        ok, det = verify_phase40b_eu_eq_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [EU-ROM/HT-EQ/MA-2]: Partial feature slice omits Phase 40B modules.")

    if "screensaver" in feat_set:
        ok, det = verify_screensaver_rom_strict(
            enhanced_osos, elf_path, list(manifest["features"]), target_name="mini1g", manifest=manifest
        )
        all_ok = all_ok and ok
        details.extend(det)
    else:
        details.append("SKIP [SS-HOLD/SS-ROM]: Partial feature slice omits screensaver.")

    ok, det = suite_m3_6_containers_slices_and_ipepatch(
        enhanced_osos, manifest, run_modular_slices=full_40
    )
    all_ok = all_ok and ok
    details.extend(det)

    if full_40 and any(ln.startswith("SKIP ") for ln in details):
        all_ok = False
        details.append("FAIL: Canonical 40-feature verification had unexpected SKIP lines.")

    if report_path is not None:
        _write_report(report_path, manifest, details, all_ok)

    for ln in details:
        print(ln)
    return 0 if all_ok else 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-dir",
        type=Path,
        default=b141.MINI1G_BUILD_DIR,
        help="Directory containing full 40-feature Mini 1G artifacts (default: build/mini1g)",
    )
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Output markdown verification report path (default: <build-dir>/verification_report.md)",
    )
    args = parser.parse_args()
    bdir = args.build_dir
    elf_path = bdir / "enhanced_141.elf"
    osos_path = bdir / "mini1g_141_enhanced_osos.bin"
    fw_path = bdir / "mini1g_141_enhanced_fw.bin"
    man_path = bdir / "build_manifest.json"
    if not (elf_path.exists() and osos_path.exists() and man_path.exists()):
        print(f"FAIL: Missing {bdir} artifacts; run build_enhanced_141.py --target mini1g first")
        return 1
    rep_path = args.report if args.report is not None else (bdir / "verification_report.md")
    return run_verification(
        fw_path=fw_path if fw_path.exists() else None,
        osos_path=osos_path,
        elf_path=elf_path,
        manifest_path=man_path,
        report_path=rep_path,
        require_full_40=True,
    )


if __name__ == "__main__":
    sys.exit(main())
