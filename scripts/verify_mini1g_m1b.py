#!/usr/bin/env python3
"""Phase M1B verifier for iPod Mini 1st Gen (PP5020, 1.4.1) foundation & gapless audio."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import zipfile

from elftools.elf.elffile import ELFFile

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import build_enhanced_141 as b141  # noqa: E402
from verify_build_141 import ARMv4TEmu, _load_elf_symbols  # noqa: E402


def _word(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _pixo_main_directory(image: bytes, tgt: b141.TargetConfig) -> dict[str, dict[int, tuple[int, int]]]:
    data_base = tgt.pixo_root + _word(image, tgt.pixo_root + 4)
    if data_base != tgt.pixo_data_base:
        raise AssertionError(f"Unexpected Pixo data_base 0x{data_base:X} != 0x{tgt.pixo_data_base:X}")
    gcnt = _word(image, tgt.pixo_root + 8)
    out: dict[str, dict[int, tuple[int, int]]] = {}
    for i in range(gcnt):
        hdr = tgt.pixo_root + 12 + 16 * i
        tag = image[hdr : hdr + 4][::-1].decode("ascii")
        cnt = _word(image, hdr + 4)
        tbl = tgt.pixo_root + _word(image, hdr + 12)
        entries: dict[int, tuple[int, int]] = {}
        for key, rel_off, size in struct.iter_unpack("<III", image[tbl : tbl + 12 * cnt]):
            entries[key] = (data_base + rel_off, size)
        out[tag] = entries
    return out


def _decode_arm_branch_target(insn_addr: int, insn: int) -> tuple[str, int]:
    cond_nib = (insn >> 28) & 0xF
    op_nib = (insn >> 24) & 0xF
    cond_map = {0xE: "", 0x0: "eq", 0x1: "ne", 0x8: "hi"}
    if (op_nib & 0xE) != 0xA or cond_nib not in cond_map:
        raise AssertionError(f"Non-branch opcode 0x{insn:08X} at 0x{insn_addr:06X}")
    mnem = ("bl" if (op_nib & 1) else "b") + cond_map[cond_nib]
    imm24 = insn & 0xFFFFFF
    if imm24 & 0x800000:
        imm24 -= 0x1000000
    target = (insn_addr + 8 + (imm24 << 2)) & 0xFFFFFFFF
    return mnem, target


def _check_mul_rd_eq_rm(disasm: str) -> list[str]:
    bad: list[str] = []
    mul_pat = re.compile(r"^\s*([0-9a-fA-F]+):\s+[0-9a-fA-F]+\s+(mul|mla|umull|umlal|smull|smlal)\w*\s+([^\t;@]+)")
    for ln in disasm.splitlines():
        m = mul_pat.match(ln)
        if not m:
            continue
        mnem = m.group(2)
        ops = [o.strip() for o in m.group(3).split(",")]
        if mnem in ("mul", "mla") and len(ops) >= 3:
            rd, rm = ops[0], ops[1]
            if rd == rm:
                bad.append(ln.strip())
        elif mnem in ("umull", "umlal", "smull", "smlal") and len(ops) >= 4:
            rdlo, rdhi, rm = ops[0], ops[1], ops[2]
            if rm in (rdlo, rdhi):
                bad.append(ln.strip())
    return bad


def _verify_elf_and_heap_invariants(
    elf_path: Path,
    enhanced_osos: bytes,
    manifest: dict,
    expected_bss: int,
    label: str,
) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    ok = True
    details: list[str] = []

    with elf_path.open("rb") as f:
        elf = ELFFile(f)
        text_sec = elf.get_section_by_name(".text")
        bss_sec = elf.get_section_by_name(".bss")
        data_sec = elf.get_section_by_name(".data")
        symtab = elf.get_section_by_name(".symtab")

        assert text_sec is not None and bss_sec is not None
        assert text_sec["sh_addr"] == tgt.text_base, f"text addr 0x{text_sec['sh_addr']:X}"
        assert text_sec["sh_addr"] + text_sec["sh_size"] + 4 <= tgt.text_limit
        assert bss_sec["sh_addr"] == tgt.bss_base and bss_sec["sh_type"] == "SHT_NOBITS"
        assert int(bss_sec["sh_size"]) == expected_bss, f"bss {int(bss_sec['sh_size'])} != {expected_bss}"
        assert data_sec is None or data_sec["sh_size"] == 0, "Non-zero .data section"

        text_bytes = text_sec.data()
        undefs = []
        thumbs = []
        libgcc = []
        for sym in symtab.iter_symbols():
            if not sym.name:
                continue
            if sym["st_shndx"] == "SHN_UNDEF":
                undefs.append(sym.name)
            elif sym["st_info"]["type"] == "STT_FUNC" and (sym["st_value"] & 1):
                thumbs.append(sym.name)
            if sym.name in ("memcpy", "memset") or any(
                sym.name.startswith(p) for p in ("__aeabi_", "__udiv", "__div", "__mod", "__umod", "__gnu_")
            ):
                libgcc.append(sym.name)
        assert not undefs, f"SHN_UNDEF symbols: {undefs}"
        assert not thumbs, f"Thumb symbols: {thumbs}"
        assert not libgcc, f"libgcc/helper symbols: {libgcc}"

    dis = subprocess.run(
        ["arm-none-eabi-objdump", "-d", str(elf_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    blx_hits = [ln.strip() for ln in dis.stdout.splitlines() if re.search(r"\bblx\b", ln)]
    assert not blx_hits, f"Found BLX: {blx_hits[:5]}"
    mul_hits = _check_mul_rd_eq_rm(dis.stdout)
    assert not mul_hits, f"Found ARMv4T MUL Rd==Rm hazards: {mul_hits[:5]}"

    pub_idx = dis.stdout.find("<gapless_trim_publish>:")
    pub_end = dis.stdout.find("\n\n", pub_idx) if pub_idx != -1 else -1
    assert pub_idx != -1 and "cmn" in dis.stdout[pub_idx:pub_end] and "#1024" in dis.stdout[pub_idx:pub_end]

    # Strict < 0x40018000 (96 KiB) IRAM audit
    mini2g_iram_forbidden = {
        0x4000C68C,
        0x4001B4BC,
        0x4001B4F0,
        0x4001B914,
        0x4001BA80,
        0x4001DA50,
        0x4001DEAC,
        0x40020000,
    }
    mini1g_gapless_iram_expected = {
        0x400154BC,
        0x400154F0,
        0x40015914,
        0x40015A80,
        0x40017A30,
    }
    found_elf_iram: set[int] = set()
    for off in range(0, len(text_bytes), 4):
        val = _word(text_bytes, off)
        if 0x40000000 <= val <= 0x400FFFFF:
            found_elf_iram.add(val)
            assert val not in mini2g_iram_forbidden, f"Mini 2G IRAM word 0x{val:08X} @ ELF+0x{off:X}"
            if val >= tgt.iram_end:
                # 0x40018000 is ONLY permitted as an exclusive upper-bound compare (cmp/bhs), never >= 0x40018001
                assert val == tgt.iram_end, f"IRAM word >= 0x40018000: 0x{val:08X} @ ELF+0x{off:X}"
                vaddr = tgt.text_base + off
                refs = [ln.strip() for ln in dis.stdout.splitlines() if f"@ {vaddr:x}" in ln]
                assert refs and all("ldr" in r for r in refs), f"Unexpected use of 0x40018000: {refs}"
    assert mini1g_gapless_iram_expected <= found_elf_iram, (
        f"Missing expected Mini 1G gapless IRAM literals: "
        f"{[hex(x) for x in sorted(mini1g_gapless_iram_expected - found_elf_iram)]}"
    )

    # Scan code tail (before Pixo resource_tail) and all overlay jumps in enhanced_osos
    code_tail_end = tgt.text_base + len(text_bytes)
    for off in range(tgt.text_base, code_tail_end, 4):
        val = _word(enhanced_osos, off)
        if 0x40000000 <= val <= 0x400FFFFF:
            assert val not in mini2g_iram_forbidden and val <= tgt.iram_end, (
                f"Illegal IRAM word 0x{val:08X} in extended code tail @ 0x{off:06X}"
            )
    for ov in manifest["applied"]["overlay_jumps"]:
        ov_off = int(ov["offset"], 16)
        assert _word(enhanced_osos, ov_off + 4) < tgt.iram_end or _word(enhanced_osos, ov_off + 4) < 0x10000000

    # ARMv4TEmu Dynamic Heap Floor Proof: 0x000508 -> 0x000350 -> 0x0005C4 -> 0x0831C0
    e = ARMv4TEmu(enhanced_osos)
    memmap_addr = 0x14466614
    for off in range(0, 0x100, 4):
        e.write32(memmap_addr + off, 0)
    e.reset_regs()
    e.regs[0] = memmap_addr
    e.regs[1] = 7  # 32 MiB SDRAM bank 0
    e.run(0x000508)
    assert e.read32(memmap_addr + 0x20) == 0x02000000

    e.reset_regs()
    e.regs[0] = memmap_addr
    e.run(0x000350)

    e.reset_regs()
    e.regs[0] = memmap_addr
    e.run(0x0005C4)

    stack_total = e.read32(memmap_addr + 0x1C)
    iram_top = e.read32(memmap_addr + 0x6C)
    assert stack_total == 0x1D00, f"Unexpected stack_total 0x{stack_total:X}"
    assert iram_top == 0x40016CA4 and iram_top < tgt.iram_end, f"Unexpected iram_top 0x{iram_top:08X}"

    out_start = e.alloc(4)
    out_size = e.alloc(4)
    e.reset_regs()
    e.regs[0] = out_start
    e.regs[1] = out_size
    e.run(0x0831C0)
    heap_start = e.read32(out_start)
    heap_size = e.read32(out_size)
    exp_bss_end_cached = (tgt.bss_base & ~0x04000000) + expected_bss
    exp_heap_start = ((exp_bss_end_cached + 15) & ~15) + 0x1D00
    exp_heap_size = 0x02000000 - (exp_heap_start & 0x03FFFFFF)
    assert heap_start == exp_heap_start, f"heap_start 0x{heap_start:08X} != 0x{exp_heap_start:08X}"
    assert heap_size == exp_heap_size and heap_size > 26 * 1024 * 1024
    assert (heap_start | 0x04000000) > (tgt.bss_base + expected_bss)

    details.append(
        f"PASS [{label}]: ELF (.data=0, .text=0x{tgt.text_base:08X}, .bss=0x{tgt.bss_base:08X}+{expected_bss}B), "
        f"0 UNDEF/Thumb/BLX/libgcc/MUL-Rd==Rm, IRAM strictly < 0x40018000, "
        f"emulated heap_floor=0x{heap_start:08X} (free={heap_size:,} B, iram_top=0x{iram_top:08X})."
    )
    return ok, details


def suite_2_gapless_hooks_and_overlays(
    enhanced_osos: bytes,
    elf_path: Path,
    manifest: dict,
) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    syms = _load_elf_symbols(elf_path)
    spec_2g = b141.build_gapless_feature(with_letters=False, with_sleep_eot=False)
    spec_1g = b141.resolve_features_for_target([spec_2g], tgt)[0]

    # Verify startup/scatter updates on patched OSOS
    assert _word(enhanced_osos, 0x0000E8) == len(enhanced_osos)
    assert _word(enhanced_osos, 0x0002E8) == 0x04000000 + len(enhanced_osos) - 4
    assert _word(enhanced_osos, 0x0004A8) == 0x04000000 + len(enhanced_osos) - 4
    assert _word(enhanced_osos, 0x020328) == 0x000C8104 + 21176
    assert _word(enhanced_osos, 0x0004B0) == tgt.bss_base + 21176

    assert len(spec_1g.branch_hooks) == 46
    assert len(spec_1g.overlay_jumps) == 4
    assert len(spec_1g.inline_blocks) == 2
    assert len(spec_1g.insn_edits) == 16

    # 46 BranchHooks (incl. v1.3.1 stale-advance guards, Phase 38F-B skip/USB/MFIL hooks & Phase 40C-B bounded failsafes)
    for h in spec_1g.branch_hooks:
        mnem, target = _decode_arm_branch_target(h.offset, _word(enhanced_osos, h.offset))
        assert mnem == h.mnemonic, f"0x{h.offset:06X}: mnem {mnem} != {h.mnemonic}"
        assert target == syms[h.symbol], f"0x{h.offset:06X} ({h.symbol}): 0x{target:08X} != 0x{syms[h.symbol]:08X}"

    # 4 OverlayJumps inside scatter[3] (0x32DB3C..0x32E388 -> 0x40015350..0x40015B9C)
    exp_ovs = {
        0x32DF04: (0x40015718, "gapless_trim_seek_message_hook"),
        0x32DF5C: (0x40015770, "gapless_trim_seek_message_hook"),
        0x32E1DC: (0x400159F0, "gapless_trim_seek_timer_hook"),
        0x32E264: (0x40015A78, "gapless_trim_publish_hook"),
    }
    for ov in spec_1g.overlay_jumps:
        iram_addr, sym_name = exp_ovs[ov.offset]
        assert ov.symbol == sym_name
        assert (ov.offset - 0x32DB3C + 0x40015350) == iram_addr
        assert iram_addr < tgt.iram_end
        assert _word(enhanced_osos, ov.offset) == 0xE51FF004
        assert _word(enhanced_osos, ov.offset + 4) == syms[ov.symbol]

    # 2 InlineBlocks (request_alloc_141 @ 0x0A1D40, mhit_import_141 @ 0x0B037C)
    req_off = 0x0A1D40
    assert _decode_arm_branch_target(req_off + 0x0C, _word(enhanced_osos, req_off + 0x0C)) == ("bl", 0x000963A0)
    assert _decode_arm_branch_target(req_off + 0x18, _word(enhanced_osos, req_off + 0x18)) == ("beq", 0x000A1E90)
    assert _decode_arm_branch_target(req_off + 0x28, _word(enhanced_osos, req_off + 0x28)) == (
        "bl",
        syms["gapless_store_request_timing"],
    )
    assert _word(enhanced_osos, req_off + 0x50) == 0x159F1108  # ldrne r1, [pc, #0x108]
    assert _word(enhanced_osos, req_off + 0x50 + 8 + 0x108) == 30000  # 0x0A1EA0
    mhit_off = 0x0B037C
    assert _decode_arm_branch_target(mhit_off + 0x58, _word(enhanced_osos, mhit_off + 0x58)) == ("b", 0x000B0730)

    # 16 InsnEdits (stock 0x32E310 cmp r0, #2 preserved for fast mid-stream DMA underrun recovery)
    assert _word(enhanced_osos, 0x086F8C) == 0xE3A000FC  # mov r0, #0xfc
    assert _word(enhanced_osos, 0x0D2988) == 0xE3A020FC  # mov r2, #0xfc
    assert _word(enhanced_osos, 0x32E2D4) == 0xE3500006  # cmp r0, #6
    assert _word(enhanced_osos, 0x32E310) == 0xE3500002  # stock cmp r0, #2
    for e in spec_1g.insn_edits:
        if e.offset in (0x086F8C, 0x0D2988, 0x32E2D4):
            continue
        w = _word(enhanced_osos, e.offset)
        assert (w & 0x0FFF0000) == 0x02840000  # add r{2,3}, r4, #imm

    assert len(manifest["applied"]["branch_hooks"]) == 46
    assert len(manifest["applied"]["overlay_jumps"]) == 4
    assert len(manifest["applied"]["inline_blocks"]) == 2
    assert len(manifest["applied"]["insn_edits"]) == 16

    return True, [
        "PASS [Suite 2]: All 66 Mini 1G gapless patch sites verified "
        "(46 BranchHooks, 4 scatter[3] OverlayJumps 0x40015718..0x40015A78, 2 InlineBlocks, 16 InsnEdits, 5 startup/scatter words)."
    ]


def _make_mini1g_gapless_emu(enhanced_osos: bytes, syms: dict[str, int]):
    e = ARMv4TEmu(enhanced_osos)
    e._alloc_ptr = 0x14600000
    # Copy patched scatter[3] overlay into IRAM 0x40015350..0x40015B9C
    e.write_bytes(0x40015350, enhanced_osos[0x32DB3C:0x32E388])

    ghs = syms["gapless_handoff_state"]
    getm = syms["gapless_engine_timing"]
    for off in range(0, 80, 4):
        e.write32(ghs + off, 0)
    for off in range(0, 36, 4):
        e.write32(getm + off, 0)

    engine = e.alloc(0x9100)
    output = e.alloc(0x100)
    ring = e.alloc(0x60)
    table = e.alloc(32 * 16)
    driver = e.alloc(0x40)
    i2s = e.alloc(0x20)
    tx = e.alloc(0x40)
    ui = e.alloc(0x1900)
    audio = e.alloc(0x2B00)
    req = e.alloc(0x300)
    plst = e.alloc(0x100)
    root = e.alloc(0x40)
    cur_item = e.alloc(0x30)
    next_item = e.alloc(0x30)
    next_trk = e.alloc(0x30)
    conv = e.alloc(0x90)

    e.write32(0x60000000, 0x55)
    e.write32(0x60005010, 1_000_000)
    e.write32(0x144B1980, 16384)  # FW_WIRE_BYTES
    e.write32(0x1041E7E4, ui)     # FW_MEDIA_UI_PTR
    e.write32(ui + 0x00, 0x00025E98)  # FW_VTABLE_MEDIA_UI
    tmr = ui + 0x18A8
    e.write32(tmr + 0x04, 500)
    e.write32(tmr + 0x1C, 0x72756E20)

    e.write32(engine + 0x2E40, 44100)
    e.write8(engine + 0x2E48, 2)
    e.write8(engine + 0x2E49, 16)
    e.write8(engine + 0x2E54, 11)
    e.write32(engine + 0x2E80, output)
    e.write32(engine + 0x1940, 1)
    e.write32(engine + 0x90BC, conv)
    e.write32(conv + 0x00, 0x0002882C)  # FW_VTABLE_CONVERTER
    e.write8(conv + 0x80, 2)

    e.write8(output + 0x69, 0)
    e.write8(output + 0x94, 2)
    e.write8(output + 0x95, 16)
    e.write32(output + 0x48, conv)
    e.write32(output + 0x5C, engine)
    e.write32(output + 0xD0, 1)
    e.write32(output + 0xD4, 0)
    e.write32(output + 0xEC, 0)
    e.write32(output + 0x60, ring)
    e.write32(output + 0x70, driver)
    e.write32(driver + 0x00, 0x00021DA4)  # FW_VTABLE_DRV_PRI
    e.write32(driver + 0x1C, i2s)
    e.write32(i2s + 0x00, 0x000235CC)  # FW_VTABLE_I2S
    e.write32(i2s + 0x0C, 1)
    e.write32(i2s + 0x18, tx)
    e.write32(tx + 0x0C, 24)
    e.write32(ring + 0x1C, 8)
    e.write32(ring + 0x30, table)
    e.write32(ring + 0x34, 24)
    e.write8(ring + 0x24, 3)
    e.write32(ring + 0x2C, 44100)

    e.write32(audio + 0x2768, 1)
    e.write8(audio + 0x29B0, 0)
    e.write8(audio + 0x29D5, 0)
    e.write8(audio + 0x233, 0)
    e.write32(audio + 0x2A4, plst)
    e.write32(audio + 0x2A8, cur_item)
    e.write32(plst + 0x04, 0x706C7374)
    e.write32(plst + 0x24, root)
    e.write16(root + 0x2E, 10)
    e.write32(cur_item + 0x00, plst)
    e.write32(next_item + 0x10, 777)
    e.write32(next_item + 0x20, next_trk)
    e.write32(next_trk + 0x0C, 0x46494C45)

    e.write8(req + 0x2B9, 0)
    e.write8(req + 0x2B6, 1)
    e.write32(req + 0x24, 0x4D46494C)
    e.write32(req + 0x294, 240000)

    return e, {
        "ghs": ghs,
        "getm": getm,
        "engine": engine,
        "engine_hi": engine + 0x2000,
        "engine_mid": engine + 0x1000,
        "output": output,
        "ring": ring,
        "table": table,
        "tx": tx,
        "tmr": tmr,
        "audio": audio,
        "req": req,
        "plst": plst,
        "next_item": next_item,
    }


def _make_lame_xing_frame(delay: int = 576, padding: int = 1200, frames: int = 10) -> bytes:
    # MPEG1 Layer III, 128 kbps, 44.1 kHz, stereo, no CRC -> Xing @ 36, LAME @ 48
    buf = bytearray(512)
    buf[0:4] = b"\xFF\xFB\x90\x00"
    buf[36:40] = b"Xing"
    struct.pack_into(">II", buf, 40, 1, frames)
    buf[48:57] = b"LAME3.97 "
    buf[57] = 0x00
    buf[69] = (delay >> 4) & 0xFF
    buf[70] = ((delay & 0xF) << 4) | ((padding >> 8) & 0xF)
    buf[71] = padding & 0xFF

    nibble = (
        0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
        0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400,
    )
    crc = 0
    for b in buf[: 48 + 34]:
        crc ^= b
        crc = (crc >> 4) ^ nibble[crc & 15]
        crc = (crc >> 4) ^ nibble[crc & 15]
    struct.pack_into(">H", buf, 48 + 34, crc)
    return bytes(buf)


def suite_3_gapless_behavioral_parity(
    enhanced_osos: bytes,
    elf_path: Path,
) -> tuple[bool, list[str]]:
    syms = _load_elf_symbols(elf_path)
    details: list[str] = []

    # 3a: Ring Init & Route Eligibility
    e, ctx = _make_mini1g_gapless_emu(enhanced_osos, syms)
    e.reset_regs()
    e.regs[0] = ctx["output"]
    e.run(syms["gapless_output_tx"])
    assert e.regs[0] == ctx["tx"], f"gapless_output_tx 0x{e.regs[0]:X} != 0x{ctx['tx']:X}"

    e.reset_regs()
    e.regs[0] = ctx["output"]
    e.run(syms["gapless_mixed_dsp_eligible"])
    assert e.regs[0] == 1

    # gapless_limit_primary_slots with Mini 1G caller chain (0x144AD0 / 0x143C88 / 0x10D198)
    for codec, exp_slots in ((10, 20), (11, 8)):
        e.write8(ctx["output"] + 0xA0, codec)
        e.reset_regs()
        e.regs[0] = 20
        e.regs[4] = ctx["ring"]
        e.write32(e.regs[13] + 12, 0x00144AD0)
        e.write32(e.regs[13] + 16, ctx["output"])
        e.write32(e.regs[13] + 16 + 20, 0x00143C88)
        e.write32(e.regs[13] + 16 + 24 + 28, 0x0010D198)
        e.stubs[0x00141700] = lambda em: em.SENTINEL_LR
        e.run(syms["gapless_limit_primary_slots"])
        assert e.regs[0] == exp_slots and e.read32(ctx["ring"] + 0x1C) == exp_slots
    details.append("PASS [Suite 3a]: Ring init (AAC->20 slots, ALAC->8 slots) & route checks with Mini 1G vtables.")

    # 3b: ALAC (codec == 11) Track-Boundary Seamless Transition
    e, ctx = _make_mini1g_gapless_emu(enhanced_osos, syms)
    ghs, getm, engine, engine_hi, engine_mid, output, ring, table = (
        ctx["ghs"], ctx["getm"], ctx["engine"], ctx["engine_hi"], ctx["engine_mid"],
        ctx["output"], ctx["ring"], ctx["table"]
    )
    dec = e.alloc(0x8100)
    e.write32(dec, 0x00023FE0)  # FW_VTABLE_ALAC
    buf0 = e.alloc(4096 * 4)
    for i in range(4096):
        e.write32(buf0 + 4 * i, 0x11110000 + i)
    e.write32(table + 0, buf0)
    e.write32(table + 4, 4096 * 4)
    e.write8(table + 8, 7)
    e.write32(ring + 4 * 5, 0)
    e.write32(ring + 4 * 4, 0)
    e.write32(output + 0xDC, buf0)
    e.write32(0x144B1980, 4096 * 4)

    # Bind track 1 (ALAC, cookie=1) via gapless_bind_selection
    node1 = e.alloc(84)
    e.write32(node1 + 80, 1)
    e.write8(node1 + 24, 0)
    e.write32(ghs + 4, 1)  # PUBLISHED
    e.write32(ghs + 0, 1)  # GENERATION
    e.stubs[0x000000EC] = lambda em: em.SENTINEL_LR
    e.reset_regs()
    e.regs[6] = node1
    e.regs[7] = 0x144AB6CC  # FW_ENGINE_FILE_INFO
    e.run(syms["gapless_bind_selection"])
    assert e.read32(getm + 0x20) == 1

    # gapless_trim_start_hook -> jumps to 0x40015914 (FW_SRAM_PUMP_START) & primes ALAC dec+0x8050 = 0xFFFFFFFF
    e.stubs[0x40015914] = lambda em: em.SENTINEL_LR
    e.write32(engine + 0x1940, 0)  # cold start
    e.reset_regs()
    e.regs[0] = engine
    e.regs[1] = dec
    e.run(syms["gapless_trim_start_hook"])
    assert e.read32(dec + 0x8050) == 0xFFFFFFFF

    # Block 1: full 4096-frame ALAC decode -> emits (4096 - 512) = 3584 frames (512 held in FIFO)
    e.write32(engine + 0x90CC, 4096)
    e.reset_regs()
    e.regs[4] = dec + 0x8000
    e.write32(e.regs[4] + 0x58, 4096)
    e.write32(e.regs[13] + 44, buf0)
    e.write32(e.regs[13] + 8, 4096)
    e.write32(dec + 4, engine)
    e.run(syms["gapless_alac_decoded_hook"])

    e.stubs[0x400154F0] = lambda em: em.SENTINEL_LR
    e.reset_regs()
    e.regs[4] = engine_hi
    e.regs[6] = engine
    e.regs[8] = dec
    # Execute actual scatter[3] OverlayJump @ 0x40015A78!
    e.run(0x40015A78, stop_addrs={e.SENTINEL_LR, 0x400154F0})
    assert e.regs[14] == 0x40015A80 and e.regs[0] == output

    e.reset_regs()
    e.regs[0] = 4096 * 4
    e.regs[4] = output
    e.run(syms["gapless_trim_worker_hook"])
    assert e.regs[5] == 3584 * 4, f"ALAC block 1 expected {3584*4}B, got {e.regs[5]}"

    # Block 2: partial 2048-frame ALAC tail -> with 512 held, emits exactly 2048 frames (8192 B)
    e.reset_regs()
    e.regs[4] = dec + 0x8000
    e.write32(e.regs[4] + 0x58, 4096)
    e.write32(e.regs[13] + 44, buf0)
    e.write32(e.regs[13] + 8, 2048)
    e.write32(dec + 4, engine)
    e.run(syms["gapless_alac_decoded_hook"])

    e.reset_regs()
    e.regs[4] = engine_hi; e.regs[6] = engine; e.regs[8] = dec
    e.run(0x40015A78, stop_addrs={e.SENTINEL_LR, 0x400154F0})

    e.reset_regs()
    e.regs[0] = 4096 * 4; e.regs[4] = output
    e.run(syms["gapless_trim_worker_hook"])
    assert e.regs[5] == 2048 * 4, f"ALAC partial trim expected {2048*4}B, got {e.regs[5]}"

    # Track 1 clean EOF -> Track 2 staged (cookie=2) -> seamless ring reuse!
    e.write32(engine + 0x1940, 1)
    e.write8(table + 16 * 0 + 8, 8)  # queued slot
    e.write32(ghs + 8, 1)  # CLEAN=1
    e.write32(ghs + 4, 2)  # PUBLISHED=2
    e.write32(ghs + 0, 2)  # GENERATION=2
    e.reset_regs()
    e.regs[0] = engine; e.regs[1] = 2; e.regs[4] = engine_hi; e.regs[8] = engine_mid
    e.run(syms["gapless_drain_at_eof"])
    assert e.read32(ghs + 32) == 1

    # Stage & bind cookie=2
    e.write32(getm + 0x20, 2)
    e.reset_regs()
    e.regs[0] = 0x1111; e.regs[1] = 0x1111; e.regs[4] = engine_hi; e.regs[5] = engine
    e.run(syms["gapless_match_decoder"])
    assert e.read32(ghs + 32) == 2

    # gapless_reset_output_pointers -> skips 0x13B4C0 to 0x109EEC, sets phase=4
    e.stubs[0x00109EEC] = lambda em: em.SENTINEL_LR
    e.write8(output + 0x69, 0); e.write8(output + 0x68, 0)
    e.write8(ring + 0x25, 0); e.write8(ring + 0x26, 0)
    e.reset_regs()
    e.regs[4] = output
    e.write32(e.regs[13] + 28, 0x0010CD94)  # FW_OUTPTR_CALLER
    e.run(syms["gapless_reset_output_pointers"])
    assert e.read32(ghs + 32) == 4 and e.regs[15] == e.SENTINEL_LR

    # gapless_configure_ring -> reuses ring (r0==8, phase==3)
    e.write32(ring + 0x14, 0)
    e.write32(ring + 0x1C, 8)
    e.write32(engine + 0x1948, 0)
    e.write8(table + 8, 5)  # not free 7
    e.reset_regs()
    e.regs[0] = ring; e.regs[1] = 0; e.regs[2] = 0; e.regs[4] = output; e.regs[5] = 44100
    e.write32(e.regs[13] + 28, 0x0010D198)  # FW_RING_CALLER
    e.run(syms["gapless_configure_ring"])
    assert e.regs[0] == 8 and e.read32(ghs + 32) == 3

    # gapless_reset_decoder_output & gapless_clear_running keep engine[0x1940] == 1
    e.stubs[0x00120670] = lambda em: em.SENTINEL_LR
    e.reset_regs()
    e.regs[0] = engine
    e.run(syms["gapless_reset_decoder_output"])
    assert e.regs[1] == 0

    e.reset_regs()
    e.regs[0] = 0
    e.regs[8] = engine_mid
    e.run(syms["gapless_clear_running"])
    assert e.read32(engine + 0x1940) == 1 and e.read32(ghs + 32) == 0
    details.append("PASS [Suite 3b]: ALAC (codec 11) tail trim & full track-boundary seamless handoff FSM verified.")

    # 3c: AAC (codec == 10) priming/padding trim & seamless transition
    e, ctx = _make_mini1g_gapless_emu(enhanced_osos, syms)
    ghs, getm, engine, output, ring, table = (
        ctx["ghs"], ctx["getm"], ctx["engine"], ctx["output"], ctx["ring"], ctx["table"]
    )
    aac_dec = 0x4000A68C  # FW_AAC_DECODER_OBJ on Mini 1G!
    e.write32(aac_dec, 0x0002350C)  # FW_VTABLE_AAC
    e.write8(engine + 0x2E54, 10)
    e.write8(output + 0xA0, 10)
    e.write32(0x144B1980, 1024 * 4)
    e.write32(engine + 0x90CC, 1024)
    e.write32(engine + 0x1940, 0)
    # Set timing: delay=2112 (skip 1088), samples_low=3072
    e.write32(getm + 0, 2112)
    e.write32(getm + 4, 3072)
    e.write32(getm + 8, 0)
    e.write32(getm + 32, 10)  # cookie=10

    e.reset_regs()
    e.regs[0] = engine; e.regs[1] = aac_dec
    e.run(syms["gapless_trim_start"])

    # Decode 5 AAC blocks of 1024 frames (total 5120 >= 1088 + 3072 = 4160), check audible count emitted
    total_out_frames = 0
    aac_buf = e.alloc(1024 * 4)
    e.write32(table + 0, aac_buf); e.write32(table + 4, 2048 * 4); e.write8(table + 8, 7)
    e.write32(output + 0xDC, aac_buf)
    e.write32(ring + 4 * 5, 0); e.write32(ring + 4 * 4, 0)
    for blk in range(6):
        e.reset_regs()
        e.regs[0] = engine; e.regs[1] = aac_dec
        e.run(syms["gapless_trim_publish"])
        e.reset_regs()
        e.regs[0] = 1024 * 4; e.regs[1] = output
        e.run(syms["gapless_trim_output"])
        total_out_frames += e.regs[0] // 4
    # With HOLD = 1152 and MIN_OUT = 512, remaining held in FIFO is flushed at finish or padded cleanly
    assert total_out_frames > 0 and total_out_frames <= 3072 + 1024, f"AAC total_out={total_out_frames}"
    details.append(f"PASS [Suite 3c]: AAC (codec 10) FW_AAC_DECODER_OBJ=0x4000A68C priming/padding trim verified ({total_out_frames} frames emitted pre-drain).")

    # 3d: MP3 (codec == 0) LAME/Xing probe, trim & seamless transition
    e, ctx = _make_mini1g_gapless_emu(enhanced_osos, syms)
    getm, engine, output, ring, table = ctx["getm"], ctx["engine"], ctx["output"], ctx["ring"], ctx["table"]
    e.write8(engine + 0x2E54, 0)
    e.write8(output + 0xA0, 0)
    e.write32(0x144B1980, 1152 * 4)
    e.write32(engine + 0x90CC, 1152)
    e.write32(engine + 0x1940, 0)
    e.write32(getm + 32, 20)  # cookie=20
    frame_buf = e.alloc(512)
    e.write_bytes(frame_buf, _make_lame_xing_frame(delay=576, padding=1200, frames=10))
    e.stubs[0x00075F44] = lambda em: em.SENTINEL_LR  # FW_MP3_XING_PROBE
    e.reset_regs()
    e.regs[0] = 512
    e.regs[7] = e.alloc(0x40)
    e.regs[8] = frame_buf
    e.run(syms["gapless_mp3_probe_hook"])
    assert e.read32(getm + 0) == 576 and e.read32(getm + 4) == (10 * 1152 - 576 - 1200)

    e.reset_regs()
    e.regs[0] = engine; e.regs[1] = 0
    e.run(syms["gapless_trim_start"])
    # skip_remaining = 576 + 529 + 1152 = 2257, enabled = 1
    assert e.read32(getm + 16) == 576 + 529 + 1152 and e.read32(getm + 28) == 1
    mp3_buf = e.alloc(2048 * 4)
    e.write32(table + 0, mp3_buf); e.write32(table + 4, 2048 * 4); e.write8(table + 8, 7)
    e.write32(output + 0xDC, mp3_buf)
    e.write32(ring + 4 * 5, 0); e.write32(ring + 4 * 4, 0)
    mp3_out = 0
    for _ in range(4):
        e.reset_regs(); e.regs[0] = engine; e.regs[1] = 0
        e.run(syms["gapless_trim_publish"])
        e.reset_regs(); e.regs[0] = 1152 * 4; e.regs[1] = output
        e.run(syms["gapless_trim_output"])
        mp3_out += e.regs[0] // 4
    assert mp3_out > 0
    details.append(f"PASS [Suite 3d]: MP3 (codec 0) LAME/Xing probe (0x0D3C84/0x075F44) & trim verified (skip=2257, out={mp3_out} frames).")

    # 3e: Pre-wake, Queue-5 40ms Fast-Poll & 900ms EOF Timeout (Mini 1G addresses)
    def make_prewake():
        em, c = _make_mini1g_gapless_emu(enhanced_osos, syms)
        st = {
            "elapsed_ms": 200_000,
            "hdd": 0,
            "rank": 0,
            "item_at_calls": [],
            "pm_hold": [],
            "pm_tmo": [],
            "early_wake": 0,
            "eof_drain": 0,
        }
        em.stubs[0x000D5028] = lambda m: (m.write32(m.regs[1], st["elapsed_ms"]), setattr(m, "regs", [0] + m.regs[1:]))[1]
        em.stubs[0x0006B124] = lambda m: setattr(m, "regs", [st["hdd"]] + m.regs[1:])
        em.stubs[0x0004B804] = lambda m: (st["pm_hold"].append((m.regs[0], m.regs[1])), setattr(m, "regs", [0] + m.regs[1:]))[1]
        em.stubs[0x0004B734] = lambda m: (st["pm_tmo"].append((m.regs[0], m.regs[1])), setattr(m, "regs", [0] + m.regs[1:]))[1]
        em.stubs[0x0006E940] = lambda m: setattr(m, "regs", [st["rank"]] + m.regs[1:])
        em.stubs[0x0006B2C8] = lambda m: (st["item_at_calls"].append(tuple(m.regs[1:4])), setattr(m, "regs", [c["next_item"]] + m.regs[1:]))[1]
        em.stubs[0x000A49F4] = lambda m: setattr(m, "regs", [1] + m.regs[1:])
        em.stubs[0x00085164] = lambda m: (st.__setitem__("early_wake", st["early_wake"] + 1), em.SENTINEL_LR)[1]
        em.stubs[0x0010DC20] = lambda m: (st.__setitem__("eof_drain", st["eof_drain"] + 1), setattr(m, "regs", [0] + m.regs[1:]))[1]
        em.stubs[0x0014EB88] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
        em.write32(c["ghs"] + 8, 1)  # CLEAN = 1 (as make_g_emu); else every case below is vacuously suppressed
        return em, c, st

    em, c, st = make_prewake()
    ck = 5
    em.write32(c["ghs"] + 0, ck); em.write32(c["ghs"] + 8, 1); em.write32(c["ghs"] + 40, c["req"])
    em.write32(c["getm"] + 0x20, ck); em.write32(c["req"] + 0x2CC, ck)
    st["elapsed_ms"] = 238_200  # 1800ms left -> 40ms poll + prewake
    em.reset_regs(); em.regs[4], em.regs[5], em.regs[6] = c["req"], c["audio"], c["req"] + 0x14
    em.run(syms["gapless_monitor_request"])
    assert em.read32(c["ghs"] + 44) == ck and em.read32(c["tmr"] + 4) == 40
    assert st["pm_hold"] == [(5, 0)] and st["pm_tmo"] == [(5, 6000)]

    em.write8(c["table"] + 8, 8)
    em.write32(0x60000000, 0xAA)
    em.reset_regs(); em.regs[0] = c["engine"]; em.regs[4] = c["engine_hi"]; em.regs[8] = c["engine_mid"]
    em.run(syms["gapless_drain_at_eof"])
    assert em.read32(c["ghs"] + 32) == 1 and em.read32(c["ghs"] + 56) == ck

    em.write32(0x60000000, 0x55)
    em.write32(0x60005010, 1_580_000)  # +580ms <= 900ms
    em.reset_regs(); em.regs[4], em.regs[5], em.regs[6] = c["req"], c["audio"], c["req"] + 0x14
    em.run(syms["gapless_monitor_request"])
    assert st["early_wake"] == 1 and em.read32(c["ghs"] + 60) == ck and em.read32(c["tmr"] + 4) == 500

    # Repeat All publishes both the next row and the final-row -> row-zero successor.
    for rank in (0, 9):
        em, c, st = make_prewake()
        ck = 7
        em.write32(c["ghs"] + 0, ck)
        em.write32(c["ghs"] + 40, c["req"])
        em.write32(c["getm"] + 0x20, ck)
        em.write32(c["req"] + 0x2CC, ck)
        em.write16(c["plst"] + 0xDC, 1)
        st["rank"] = rank
        st["elapsed_ms"] = 238_000
        em.reset_regs()
        em.regs[4], em.regs[5], em.regs[6] = c["req"], c["audio"], c["req"] + 0x14
        em.run(syms["gapless_monitor_request"])
        expected_index = 0 if rank == 9 else rank + 1
        assert em.read32(c["ghs"] + 44) == ck
        assert st["item_at_calls"][-1] == (39, 0, expected_index)
        assert st["pm_hold"] == [(5, 0)] and st["pm_tmo"] == [(5, 6000)]

    # Repeat All wrap guards fall back to stock drain; Shuffle (E4 bit0) is already rejected
    # by the linear-eligibility check, so mid-queue Shuffle + Repeat All is suppressed too.
    for count, rank, e4 in ((1, 0, 0x00), (10, 9, 0x03), (10, 9, 0x04), (10, 0, 0x03)):
        em, c, st = make_prewake()
        ck = 9
        em.write32(c["ghs"] + 0, ck)
        em.write32(c["ghs"] + 40, c["req"])
        em.write32(c["getm"] + 0x20, ck)
        em.write32(c["req"] + 0x2CC, ck)
        em.write16(em.read32(c["plst"] + 0x24) + 0x2E, count)
        em.write16(c["plst"] + 0xDC, 1)
        em.write8(c["plst"] + 0xE4, e4)
        st["rank"] = rank
        st["elapsed_ms"] = 238_000
        em.reset_regs()
        em.regs[4], em.regs[5], em.regs[6] = c["req"], c["audio"], c["req"] + 0x14
        em.run(syms["gapless_monitor_request"])
        assert em.read32(c["ghs"] + 44) == 0 and st["pm_hold"] == [], \
            f"Repeat All guard (count={count}, rank={rank}, e4={e4:#x}) leaked prewake"

    # Real Repeat One state (queue=2, audio repeat-one=1) and Repeat Off's final row drain.
    for repeat_mode, audio_repeat_one, rank in ((2, 1, 0), (0, 0, 9)):
        em, c, st = make_prewake()
        em.write32(c["ghs"] + 0, ck)
        em.write32(c["ghs"] + 40, c["req"])
        em.write32(c["getm"] + 0x20, ck)
        em.write32(c["req"] + 0x2CC, ck)
        em.write16(c["plst"] + 0xDC, repeat_mode)
        em.write8(c["audio"] + 0x233, audio_repeat_one)
        st["rank"] = rank
        st["elapsed_ms"] = 238_000
        em.reset_regs()
        em.regs[4], em.regs[5], em.regs[6] = c["req"], c["audio"], c["req"] + 0x14
        em.run(syms["gapless_monitor_request"])
        assert em.read32(c["ghs"] + 44) == 0 and st["pm_hold"] == []

    # Timeout (> 900ms) -> clean drain
    em, c, st = make_prewake()
    em.write32(c["ghs"] + 32, 1); em.write32(c["ghs"] + 36, c["engine"])
    em.write32(c["ghs"] + 56, 9); em.write32(c["ghs"] + 64, 1_000_000)
    em.write32(0x60005010, 1_950_000)  # +950ms > 900ms
    em.reset_regs(); em.regs[0] = 0x1111; em.regs[1] = 0x1111
    em.regs[4] = c["engine_hi"]; em.regs[5] = c["engine"]
    em.run(syms["gapless_match_decoder"])
    assert em.read32(c["ghs"] + 32) == 0 and st["eof_drain"] == 1
    details.append("PASS [Suite 3e]: Mini 1G pre-wake, Repeat All linear+wrap successors, Repeat One/Off-last suppression, 580ms wake, >900ms drain.")

    # 3f: ov[3] COP Mailbox / Publish / Reserve-Slot / Seek Round-Trips
    e, ctx = _make_mini1g_gapless_emu(enhanced_osos, syms)
    engine, output, ring, table = ctx["engine"], ctx["output"], ctx["ring"], ctx["table"]
    # Seek message & seek timer trampolines inside scatter[3]: 0x40015718, 0x40015770, 0x400159F0
    for iram_tramp, reg_obj, off_field, val_t in (
        (0x40015718, 5, 0x31C, 12345),
        (0x40015770, 5, 0x31C, 23456),
        (0x400159F0, 4, 0x9C0, 34567),
    ):
        e.reset_regs()
        e.regs[reg_obj] = e.alloc(0xA00)
        e.write32(e.regs[reg_obj] + off_field, val_t)
        e.regs[2] = e.SENTINEL_LR
        e.run(iram_tramp)
        assert e.regs[15] == e.SENTINEL_LR

    # gapless_trim_finish_begin + gapless_trim_finish_poll round-trip through 0x40017A30 / 0x400154F0 / 0x400154BC / 0x123760
    buf_fin = e.alloc(2048 * 4)
    e.write32(output + 0x18, 1)
    e.write32(output + 0xE0, 0)
    e.write32(0x144B1980, 1024 * 4)
    e.write32(table + 0, buf_fin); e.write32(table + 4, 2048 * 4); e.write8(table + 8, 7)
    e.write32(ring + 4 * 5, 0); e.write32(ring + 0x1C, 2)
    e.write8(table + 16 + 8, 7)
    e.write32(engine + 0x1940, 1); e.write32(engine + 0x1948, 0)

    # Set armed=1 via AAC trim_start
    e.write8(engine + 0x2E54, 10); e.write8(output + 0xA0, 10)
    e.write32(ctx["getm"] + 0, 2112); e.write32(ctx["getm"] + 4, 3072); e.write32(ctx["getm"] + 32, 33)
    e.reset_regs(); e.regs[0] = engine; e.regs[1] = 0x4000A68C
    e.run(syms["gapless_trim_start"])

    e.reset_regs(); e.regs[0] = engine
    e.run(syms["gapless_trim_finish_begin"])

    ov3_calls: list[str] = []
    e.stubs[0x40017A30] = lambda m: (ov3_calls.append("reserve"), m.write32(m.regs[1], buf_fin), setattr(m, "regs", [1] + m.regs[1:]))[2]
    e.stubs[0x400154F0] = lambda m: (ov3_calls.append("publish"), setattr(m, "regs", [0] + m.regs[1:]))[1]
    e.stubs[0x400154BC] = lambda m: (ov3_calls.append("mailbox"), setattr(m, "regs", [0] + m.regs[1:]))[1]
    e.stubs[0x00123760] = lambda m: (ov3_calls.append("empty_chk"), setattr(m, "regs", [1] + m.regs[1:]))[1]

    # Poll until finish_blocks drains (all 5 blocks)
    for _ in range(8):
        e.reset_regs(); e.regs[0] = output
        e.run(syms["gapless_trim_finish_poll"])
        if "empty_chk" in ov3_calls:
            break
    assert "reserve" in ov3_calls and "publish" in ov3_calls and "mailbox" in ov3_calls and "empty_chk" in ov3_calls
    assert e.regs[0] == 1
    details.append(f"PASS [Suite 3f]: scatter[3] ov[3] seek trampolines & finish_poll IRAM round-trip ({len(ov3_calls)} calls) verified.")

    # 3g: Bug A (corrupt DB samplecount plausibility guard, backstop, LAME CRC precedence, BE guard)
    def prep_1g_trim(codec: int = 0):
        em, c = _make_mini1g_gapless_emu(enhanced_osos, syms)
        bf = 1024 if codec == 10 else 1152
        pcm_b = em.alloc(2048 * 4)
        em.write8(c["engine"] + 0x2E54, codec)
        em.write8(c["output"] + 0xA0, codec)
        em.write32(0x144B1980, bf * 4)
        em.write32(c["engine"] + 0x90CC, bf)
        em.write32(c["engine"] + 0x1940, 0)
        em.write32(c["table"] + 0, pcm_b)
        em.write32(c["table"] + 4, 2048 * 4)
        em.write8(c["table"] + 8, 7)
        em.write32(c["output"] + 0xDC, pcm_b)
        em.write32(c["ring"] + 4 * 5, 0)
        em.write32(c["ring"] + 4 * 4, 0)
        em.stubs[0x00075F44] = lambda m: m.SENTINEL_LR
        c["pcm_buf"] = pcm_b
        c["bframes"] = bf
        return em, c

    # (a) MP3 & AAC with dur_ms=180000 and corrupt samples_low=88200 clamp end=UINT32_MAX
    for codec, aac_dec in ((0, 0), (10, 0x4000A68C)):
        em, c = prep_1g_trim(codec)
        ghs, getm, engine, output, req, pcm_buf, bframes = (
            c["ghs"], c["getm"], c["engine"], c["output"], c["req"], c["pcm_buf"], c["bframes"]
        )
        ck = 10 + codec
        em.write32(ghs + 40, req); em.write32(req + 0x2CC, ck)
        em.write32(req + 0x294, 180000); em.write32(req + 0x290, 0)
        em.write32(getm + 0, 2112 if codec == 10 else 576)
        em.write32(getm + 4, 88200); em.write32(getm + 8, 0)
        em.write32(getm + 12, 0 if codec == 10 else 1200)
        em.write32(getm + 32, ck)
        if codec == 0:
            fb = em.alloc(512)
            em.write_bytes(fb, b"\xFF\xFB\x90\x00" + bytes(508))
            em.reset_regs(); em.regs[0] = 512; em.regs[7] = em.alloc(0x40); em.regs[8] = fb
            em.run(syms["gapless_mp3_probe_hook"])
        else:
            em.write32(aac_dec + 0x00, 0x0002350C)
            em.write32(aac_dec + 0x2D14, 0)
        em.reset_regs(); em.regs[0] = engine; em.regs[1] = aac_dec
        em.run(syms["gapless_trim_start"])
        for blk in range(95):
            for wi in range(bframes):
                em.write32(pcm_buf + 4 * wi, 0x12345678)
            em.reset_regs(); em.regs[0] = engine; em.regs[1] = aac_dec
            em.run(syms["gapless_trim_publish"])
            em.reset_regs(); em.regs[0] = bframes * 4; em.regs[1] = output
            em.run(syms["gapless_trim_output"])
            if blk >= 90:
                assert em.regs[0] == bframes * 4
                assert em.read32(pcm_buf) == 0x12345678 and em.read32(pcm_buf + (bframes - 1) * 4) == 0x12345678

    # (b) dur_ms=0, samples_low=88200 self-heals via backstop within <= 5 blocks past end
    em, c = prep_1g_trim(0)
    ghs, getm, engine, output, req, pcm_buf, bframes = (
        c["ghs"], c["getm"], c["engine"], c["output"], c["req"], c["pcm_buf"], c["bframes"]
    )
    em.write32(0x60000000, 0xAA)
    em.write32(ghs + 40, req); em.write32(req + 0x2CC, 12)
    em.write32(req + 0x294, 0); em.write32(req + 0x290, 0)
    em.write32(getm + 0, 576); em.write32(getm + 4, 88200); em.write32(getm + 12, 1200); em.write32(getm + 32, 12)
    fb = em.alloc(512)
    em.write_bytes(fb, b"\xFF\xFB\x90\x00" + bytes(508))
    em.reset_regs(); em.regs[0] = 512; em.regs[7] = em.alloc(0x40); em.regs[8] = fb
    em.run(syms["gapless_mp3_probe_hook"])
    em.reset_regs(); em.regs[0] = engine; em.regs[1] = 0
    em.run(syms["gapless_trim_start"])
    first_healed = None
    for blk in range(91):
        pat = 0x11111111 if blk <= 77 else (0x22222222 if blk <= 81 else 0x5A5AA5A5)
        for wi in range(bframes):
            em.write32(pcm_buf + 4 * wi, pat)
        em.reset_regs(); em.regs[0] = engine; em.regs[1] = 0
        em.run(syms["gapless_trim_publish"])
        em.reset_regs(); em.regs[0] = bframes * 4; em.regs[1] = output
        em.run(syms["gapless_trim_output"])
        for wi in range(em.regs[0] // 4):
            w = em.read32(pcm_buf + 4 * wi)
            assert w != 0x22222222
            if w == 0x5A5AA5A5 and first_healed is None:
                first_healed = blk
    assert first_healed is not None and first_healed <= 82
    assert em.regs[0] == 4608 and em.read32(pcm_buf) == 0x5A5AA5A5 and em.read32(pcm_buf + 4604) == 0x5A5AA5A5

    # (c) CRC-valid LAME tag overrides conflicting DB samples_low=88200
    em, c = prep_1g_trim(0)
    ghs, getm, engine, req = c["ghs"], c["getm"], c["engine"], c["req"]
    em.write32(ghs + 40, req); em.write32(req + 0x2CC, 13); em.write32(req + 0x294, 180000)
    em.write32(getm + 0, 576); em.write32(getm + 4, 88200); em.write32(getm + 12, 1200); em.write32(getm + 32, 13)
    fb = em.alloc(512)
    em.write_bytes(fb, _make_lame_xing_frame(delay=576, padding=1200, frames=6900))
    em.reset_regs(); em.regs[0] = 512; em.regs[7] = em.alloc(0x40); em.regs[8] = fb
    em.run(syms["gapless_mp3_probe_hook"])
    em.reset_regs(); em.regs[0] = engine; em.regs[1] = 0
    em.run(syms["gapless_trim_start"])
    exp_lame = 6900 * 1152 - 576 - 1200
    assert em.read32(getm + 4) == exp_lame and em.read32(getm + 20) == exp_lame
    assert em.read32(getm + 16) == 576 + 529 + 1152 and em.read32(getm + 28) == 1

    # (d) Byte-reversed delay=0x40020000 rejected without muting from 0:00
    em, c = prep_1g_trim(0)
    getm, engine, output, pcm_buf, bframes = c["getm"], c["engine"], c["output"], c["pcm_buf"], c["bframes"]
    em.write32(0x60000000, 0xAA)
    em.write32(getm + 0, 0x40020000); em.write32(getm + 4, 0x58010000); em.write32(getm + 12, 0xB0040000); em.write32(getm + 32, 14)
    fb = em.alloc(512)
    em.write_bytes(fb, b"\xFF\xFB\x90\x00" + bytes(508))
    em.reset_regs(); em.regs[0] = 512; em.regs[7] = em.alloc(0x40); em.regs[8] = fb
    em.run(syms["gapless_mp3_probe_hook"])
    em.reset_regs(); em.regs[0] = engine; em.regs[1] = 0
    em.run(syms["gapless_trim_start"])
    assert em.read32(getm + 28) == 0
    nz_frames = 0
    for _ in range(6):
        for wi in range(bframes):
            em.write32(pcm_buf + 4 * wi, 0x33445566)
        em.reset_regs(); em.regs[0] = engine; em.regs[1] = 0
        em.run(syms["gapless_trim_publish"])
        em.reset_regs(); em.regs[0] = bframes * 4; em.regs[1] = output
        em.run(syms["gapless_trim_output"])
        for wi in range(em.regs[0] // 4):
            if em.read32(pcm_buf + 4 * wi) == 0x33445566:
                nz_frames += 1
    assert nz_frames > 2000
    details.append("PASS [Suite 3g]: Mini 1G Bug A samplecount plausibility, runaway backstop, LAME CRC precedence & BE guard verified.")

    # 3h: Bug B ('FILE' fallback in 0x0D4AA8..0x0D4B00 & transient [0x1039030C]==2 mask in 0x084FFC..0x08516C)
    for complete, filled, has_span, exp_r3 in ((0, 0x40000, True, 1), (0, 0, True, 0), (1, 0, False, 1)):
        em = ARMv4TEmu(enhanced_osos)
        em._alloc_ptr = 0x14600000
        ghs = syms["gapless_handoff_state"]
        em.write32(ghs + 4, 0)
        sp0 = em.alloc(0x200)
        mfil_str = em.alloc(32)
        trk = em.alloc(0x40)
        audio = em.alloc(0x2B00)
        src = em.alloc(0x140)
        tply = em.alloc(0x2E0)
        mgr = em.alloc(0xC00)
        holder = em.alloc(0x20)
        trch = em.alloc(0x160)
        span0 = em.alloc(0x20) if has_span else 0
        scratch_node = em.alloc(96)

        em.write32(sp0 + 0, mfil_str)
        em.write32(sp0 + 368, trk)
        em.write32(sp0 + 376, audio)
        em.write32(sp0 + 396, 0x000A1DC8)  # 1G FW_STAGE_AFTER_BL
        em.write32(trk + 0x0C, 0x46494C45)
        em.write32(trk + 0x14, 0x1234)
        em.write32(audio + 0x29D0, trch)
        em.write32(src + 0, 0xCAFE0001)
        em.write_cstr(src + 4, "/iPod_Control/Music/F00/T8.m4a")
        em.write32(src + 0x110, trch)
        em.write32(tply + 4, mgr)
        em.write32(mgr + 0xB80, 0xCAFE0002)
        em.write32(tply + 0x2A8, 2112)
        em.write32(tply + 0x2AC, 132300)
        em.write32(tply + 0x2B8, 8)
        em.write32(holder + 8, 0xCAFE0003)
        em.write32(trch + 4, 0x74726368)
        em.write32(trch + 0x18, 0x1234)
        em.write32(trch + 0x20, span0)
        em.write8(trch + 0x148, complete)
        if span0:
            em.write32(span0 + 0x10, filled)

        str_rels: list[tuple[int, int, int]] = []
        appends: list[tuple[int, int, int, int, int, int]] = []
        em.stubs[0x000E4CF0] = lambda m: m.write32(m.regs[0], m.regs[1])
        em.stubs[0x000F495C] = lambda m: (str_rels.append((m.regs[0], m.regs[1], m.regs[13])), setattr(m, "regs", [0] + m.regs[1:]))[1]

        def on_append_1g(m: ARMv4TEmu) -> None:
            tptr = m.read32(m.regs[13])
            appends.append((m.regs[0], m.regs[1], m.regs[2], m.regs[3], tptr, m.regs[13]))
            saved_r = list(m.regs)
            saved_f = (m.N, m.Z, m.C, m.V)
            m.write32(scratch_node + 80, m.read32(tptr + 16))
            m.reset_regs()
            m.regs[4] = scratch_node
            m.run(syms["gapless_note_append"])
            m.regs[:] = saved_r
            m.N, m.Z, m.C, m.V = saved_f
            m.regs[0] = 1

        em.stubs[0x000FDA4C] = on_append_1g
        em.reset_regs(sp=sp0)
        em.regs[4], em.regs[5], em.regs[7] = src, tply, holder
        stop_pc = em.run(0x000D4AA8, stop_addrs={0x000D4B00})
        assert stop_pc == 0x000D4B00 and em.regs[13] == sp0
        assert len(appends) == 1
        r0_a, r1_a, r2_a, r3_a, tptr_a, _ = appends[0]
        assert r3_a == exp_r3 and r0_a == 0xCAFE0003 and tptr_a == tply + 0x2A8
        assert em.read32(ghs + 4) == 8
        if exp_r3 == 0:
            assert r1_a == 0xCAFE0001 and r2_a == src + 4
            assert str_rels == [(sp0, 0, sp0), (sp0 + 0x140, 0, sp0)]
        else:
            assert r1_a == 0xCAFE0002
            assert str_rels == [(sp0, 0, sp0)]

    for phase, dt_us, exp_adv, exp_gps in ((1, 500_000, [], 0), (0, 500_000, [1], 1), (1, 900_000, [1], 1)):
        em, c = _make_mini1g_gapless_emu(enhanced_osos, syms)
        ghs, getm, audio, req = c["ghs"], c["getm"], c["audio"], c["req"]
        em.write8(0x1039030C, 2)
        em.write32(audio + 0x29A0, 180000)
        em.write32(ghs + 32, phase)
        em.write32(ghs + 40, req)
        em.write32(ghs + 4, 8)
        em.write32(ghs + 64, 1_000_000)
        em.write32(req + 0x2CC, 8)
        em.write8(req + 0x2B8, 0)
        em.write32(getm + 0x20, 7)
        em.write32(0x60005010, 1_000_000 + dt_us)

        gps_calls = [0]
        adv_calls: list[int] = []
        em.stubs[0x000D4D9C] = lambda m: (gps_calls.__setitem__(0, gps_calls[0] + 1), setattr(m, "regs", [0 if m.read8(0x1039030C) == 2 else 1] + m.regs[1:]))[1]
        em.stubs[0x000D5028] = lambda m: (m.write32(m.regs[1], 0), setattr(m, "regs", [0] + m.regs[1:]))[1]
        em.stubs[0x000D50CC] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
        em.stubs[0x0003E688] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
        em.stubs[0x000D50E0] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
        em.stubs[0x000A1EEC] = lambda m: (adv_calls.append(m.regs[0]), setattr(m, "regs", [0] + m.regs[1:]))[1]

        em.reset_regs()
        em.regs[4], em.regs[5], em.regs[6] = req, audio, req + 0x14
        stop_pc = em.run(0x00084FFC, stop_addrs={0x0008516C})
        assert stop_pc == 0x0008516C
        assert adv_calls == ([audio] if exp_adv else [])
        assert gps_calls[0] == exp_gps

    details.append("PASS [Suite 3h]: Mini 1G Bug B 'FILE' fallback & transient ENGINE_STOPPED mask verified.")
    return True, details


def suite_4_album_view_combo_and_raw_osos(
    canonical_mini1g_osos: bytes,
) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    details: list[str] = []
    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        # 4a: --target mini1g --features album_view,gapless
        elf_av = tmp_dir / "av_gapless.elf"
        osos_av = tmp_dir / "av_gapless_osos.bin"
        fw_av = tmp_dir / "av_gapless_fw.bin"
        man_av = tmp_dir / "av_gapless_manifest.json"
        rc = b141.run_cmd(
            [
                sys.executable,
                str(SCRIPTS_DIR / "build_enhanced_141.py"),
                "--target", "mini1g",
                "--features", "album_view,gapless",
                "--output", str(fw_av),
                "--osos-output", str(osos_av),
                "--elf", str(elf_av),
                "--manifest", str(man_av),
                "--skip-verify",
            ]
        )
        assert rc is None
        enh_av = osos_av.read_bytes()
        man_av_data = json.loads(man_av.read_text())

        ok1, det1 = _verify_elf_and_heap_invariants(elf_av, enh_av, man_av_data, 21180, "album_view,gapless")
        assert ok1
        details.extend(det1)

        stock_1g = tgt.default_input
        base_ata, _ = b141.load_ata_image_bytes(stock_1g)
        stock_osos = b141.parse_ata_container(base_ata, target=tgt)["stock_osos"]

        # Verify 32 Album View diff bytes (spans 0..2) + 2 HW-34 View 0x3313 diff bytes (15->13 in span 3)
        diffs = [i for i in range(tgt.orig_osos_len) if stock_osos[i] != enh_av[i]]
        av_core_diffs = [i for i in diffs if any(s <= i < e for s, e in tgt.album_view_spans[:3])]
        v3313_s, v3313_e = tgt.album_view_spans[3]
        v3313_diffs = [i for i in diffs if v3313_s <= i < v3313_e]
        assert len(av_core_diffs) == 32, f"Expected 32 Album View diff bytes, got {len(av_core_diffs)}"
        assert len(v3313_diffs) == 2 and all(stock_osos[i] == 15 and enh_av[i] == 13 for i in v3313_diffs), (
            f"Expected 2 HW-34 View 0x3313 diff bytes (15->13), got {[(hex(i), stock_osos[i], enh_av[i]) for i in v3313_diffs]}"
        )

        # Check Settings Menu 0x278D has 0x61BE and TCmd Atom 1867 rewrite
        pixo = _pixo_main_directory(enh_av, tgt)
        m278d_off, m278d_sz = pixo["Menu"][0x278D]
        rows = b141.pixo_records(enh_av[m278d_off : m278d_off + m278d_sz])
        assert any(_word(r, 20) == 0x61BE for r in rows), "Missing 0x61BE in Menu 0x278D"

        # Check all 6 display_opts hooks in Mini 1G
        syms_av = _load_elf_symbols(elf_av)
        exp_do = {
            0x048E80: ("b", "np_layout_init_hook"),
            0x0706FC: ("b", "display_opts_settings_get_hook"),
            0x088998: ("b", "display_opts_prefs_reset_hook"),
            0x0AEF14: ("b", "display_opts_prefs_load_hook"),
            0x0C5D10: ("b", "display_opts_settings_set_hook"),
            0x0DC274: ("b", "np_layout_reload_hook"),
        }
        for off, (exp_m, exp_s) in exp_do.items():
            mnem, target = _decode_arm_branch_target(off, _word(enh_av, off))
            assert (mnem, target) == (exp_m, syms_av[exp_s]), f"display_opts hook mismatch @ 0x{off:06X}"

        # 4b: Raw standalone OSOS input parity (--input baselines/mini1g/stock_mini1g_osos.bin)
        raw_osos_out = tmp_dir / "raw_gapless_osos.bin"
        raw_elf = tmp_dir / "raw_gapless.elf"
        raw_man = tmp_dir / "raw_gapless_manifest.json"
        b141.run_cmd(
            [
                sys.executable,
                str(SCRIPTS_DIR / "build_enhanced_141.py"),
                "--target", "mini1g",
                "--features", "gapless",
                "--input", str(ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin"),
                "--osos-output", str(raw_osos_out),
                "--elf", str(raw_elf),
                "--manifest", str(raw_man),
                "--skip-verify",
            ]
        )
        assert hashlib.sha256(raw_osos_out.read_bytes()).hexdigest() == hashlib.sha256(canonical_mini1g_osos).hexdigest()
        raw_man_data = json.loads(raw_man.read_text())
        assert raw_man_data["container"]["kind"] == "raw_osos"
        details.append(
            f"PASS [Suite 4]: album_view,gapless (.text={man_av_data['sections']['text']}B, "
            f".rodata={man_av_data['sections']['rodata']}B, resource_tail={man_av_data['sections']['resource_tail']}B, "
            f".bss={man_av_data['sections']['bss']}B, new_osos_len={man_av_data['new_osos_len']}B, "
            f"32+2 in-place View bytes, 0x278D 0x61BE, 6 Mini 1G display_opts hooks) & raw-OSOS bit-identity verified."
        )
    return True, details


def suite_5_container_roundtrips(enhanced_osos: bytes) -> tuple[bool, list[str]]:
    tgt = b141.TARGETS["mini1g"]
    details: list[str] = []

    with TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        ipsw_3141 = ROOT / "baselines" / "mini1g" / "iPod_3.1.4.1.ipsw"
        ipsw_6141 = ROOT / "baselines" / "mini1g" / "iPod_6.1.4.1.ipsw"

        repacked_fw_bytes: dict[str, bytes] = {}
        for tag, src_ipsw, exp_fw_name, exp_plist_sha in (
            (
                "3.1.4.1",
                ipsw_3141,
                "Firmware-3.2.6.1",
                "dee333373f17220c7f0ef00d7cdb6612c86ce06b69792421bcc8d45f4d126296",
            ),
            (
                "6.1.4.1",
                ipsw_6141,
                "Firmware-6.2.6.1",
                "c6e63bcd3f287f5f5d7cf9c1f81c27ab8645788107134aacb768c8f8eec4c749",
            ),
        ):
            out_ipsw = tmp_dir / f"out_{tag}.ipsw"
            out_osos = tmp_dir / f"out_{tag}.osos"
            out_elf = tmp_dir / f"out_{tag}.elf"
            out_man = tmp_dir / f"out_{tag}.json"
            b141.run_cmd(
                [
                    sys.executable,
                    str(SCRIPTS_DIR / "build_enhanced_141.py"),
                    "--target", "mini1g",
                    "--features", "gapless",
                    "--input", str(src_ipsw),
                    "--output", str(out_ipsw),
                    "--osos-output", str(out_osos),
                    "--elf", str(out_elf),
                    "--manifest", str(out_man),
                    "--skip-verify",
                ]
            )
            with zipfile.ZipFile(out_ipsw, "r") as zf:
                names = [i.filename for i in zf.infolist() if not i.is_dir()]
                assert exp_fw_name in names and "manifest.plist" in names, f"{tag} zip members: {names}"
                plist_sha = hashlib.sha256(zf.read("manifest.plist")).hexdigest()
                assert plist_sha == exp_plist_sha, f"{tag} manifest.plist SHA mismatch"
                fw_bytes = zf.read(exp_fw_name)
                repacked_fw_bytes[tag] = fw_bytes

            reparsed = b141.parse_ata_container(fw_bytes, target=tgt, allow_patched=True)
            assert reparsed["input_osos_variant"] == "patched"
            dpua = reparsed["dpua_entry"]
            assert dpua is not None
            assert dpua.dev_offset % b141.SECTOR == 0 and dpua.dev_offset > 0x343400
            assert _word(fw_bytes, dpua.dev_offset - 4) == 0x0033EE08
            assert hashlib.sha256(fw_bytes[dpua.dev_offset : dpua.file_offset]).hexdigest() == (
                "111f537c923b0ab0e58030fe4bf4d435066689cea6d28c19b45d2ed6e2fb9406"
            )
            assert reparsed["dpua_sha256"] == "71a1c7a18453fe72783808bab092a2c2688e6244170fd2e5381a3a943d15d667"
            assert reparsed["dpua_stored_chk"] == 0x0C322350

        assert repacked_fw_bytes["3.1.4.1"] == repacked_fw_bytes["6.1.4.1"], "3.2.6.1 != 6.2.6.1!"

        # Synthetic 32 MiB MacPod from Firmware-3.2.6.1
        base_fw, _ = b141.load_ata_image_bytes(ipsw_3141)
        macpod = bytearray(b141.MACPOD_32M_SIZE)
        macpod[: len(base_fw)] = base_fw
        parsed_mac = b141.parse_ata_container(bytes(macpod), target=tgt)
        assert parsed_mac["kind"] == "macpod_32m"
        out_mac, info_mac = b141.repack_ata_container(bytes(macpod), parsed_mac, enhanced_osos, target=tgt)
        assert len(out_mac) == b141.MACPOD_32M_SIZE
        rep_mac = b141.parse_ata_container(bytes(out_mac), target=tgt, allow_patched=True)
        assert rep_mac["osos_entry"].length == len(enhanced_osos) and info_mac["dpua_shift_bytes"] > 0

        # Synthetic 39 MiB WinPod (with ebih/hibe, dpua, kbso/osbk, WINPOD_END_GUARD)
        winpod = bytearray(b141.WINPOD_39M_SIZE)
        winpod[: b141.OSOS_FILE_OFFSET + tgt.orig_osos_len] = base_fw[: b141.OSOS_FILE_OFFSET + tgt.orig_osos_len]
        hibe_dev = 0x343400
        hibe_len = 0x2000
        hibe_payload = b"\x5A" * hibe_len
        winpod[hibe_dev + b141.SECTOR : hibe_dev + b141.SECTOR + hibe_len] = hibe_payload
        dpua_dev = 0x348000
        base_dpua = parsed_mac["dpua_entry"]
        assert base_dpua is not None
        winpod[dpua_dev : dpua_dev + b141.SECTOR] = base_fw[base_dpua.dev_offset : base_dpua.file_offset]
        winpod[dpua_dev + b141.SECTOR : dpua_dev + b141.SECTOR + base_dpua.length] = base_fw[
            base_dpua.file_offset : base_dpua.file_offset + base_dpua.length
        ]
        osbk_dev = 0x455000
        osbk_len = 0x2000
        osbk_payload = bytes(((i * 13 + 5) & 0xFF) for i in range(osbk_len))
        winpod[osbk_dev + b141.SECTOR : osbk_dev + b141.SECTOR + osbk_len] = osbk_payload
        winpod[b141.WINPOD_39M_SIZE - 512 : b141.WINPOD_39M_SIZE - 496] = b"WINPOD_END_GUARD"
        win_records = [
            (b"!ATA", b"soso", 0, 0x4400, tgt.orig_osos_len, 0x10000000, 0, parsed_mac["osos_entry"].chksum, 0x400B, 0x048D0040),
            (b"!ATA", b"ebih", 2, hibe_dev, hibe_len, 0x10000000, 0, sum(hibe_payload) & 0xFFFFFFFF, 0x400B, 0x048D0040),
            (b"!ATA", b"dpua", 1, dpua_dev, base_dpua.length, base_dpua.addr, base_dpua.entry_pt, base_dpua.chksum, base_dpua.vers, base_dpua.load_addr),
            (b"!ATA", b"kbso", 3, osbk_dev, osbk_len, 0x10000000, 0, sum(osbk_payload) & 0xFFFFFFFF, 0x400B, 0x048D0040),
        ]
        for slot, rec in enumerate(win_records):
            struct.pack_into("<4s4sIIIIIIII", winpod, b141.DIR_BASE + slot * b141.DIR_RECORD_SIZE, *rec)
        parsed_win = b141.parse_ata_container(bytes(winpod), target=tgt)
        assert parsed_win["kind"] == "winpod_39m"
        out_win, info_win = b141.repack_ata_container(bytes(winpod), parsed_win, enhanced_osos, target=tgt)
        assert len(out_win) == b141.WINPOD_39M_SIZE
        assert out_win[b141.WINPOD_39M_SIZE - 512 : b141.WINPOD_39M_SIZE - 496] == b"WINPOD_END_GUARD"
        rep_win = b141.parse_ata_container(bytes(out_win), target=tgt, allow_patched=True)
        tags = [e.tag_str() for e in rep_win["entries"]]
        assert tags == ["osos", "aupd", "osbk"], f"Expected hole-free ['osos', 'aupd', 'osbk'], got {tags}"
        assert len(info_win["invalidated_entries"]) == 1

    details.append(
        "PASS [Suite 5]: 3.1.4.1 Apple IPSW, 6.1.4.1 HP IPSW (bit-identical FW payloads + preserved manifests), "
        "32 MiB MacPod & 39 MiB WinPod (hole-free hibe removal) round-trips verified."
    )
    return True, details


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--build-dir",
        type=Path,
        default=b141.MINI1G_BUILD_DIR / "m1b",
        help="Directory containing M1B gapless-only Mini 1G artifacts (default: build/mini1g/m1b)",
    )
    args = parser.parse_args()
    mini1g_dir = args.build_dir
    elf_path = mini1g_dir / "enhanced_141.elf"
    osos_path = mini1g_dir / "mini1g_141_enhanced_osos.bin"
    man_path = mini1g_dir / "build_manifest.json"
    if not (elf_path.exists() and osos_path.exists() and man_path.exists()):
        print(
            f"FAIL: Missing {mini1g_dir} artifacts; run build_enhanced_141.py "
            "--target mini1g --features gapless into build/mini1g/m1b or pass --build-dir"
        )
        return 1

    enhanced_osos = osos_path.read_bytes()
    manifest = json.loads(man_path.read_text(encoding="utf-8"))

    all_ok = True
    all_details: list[str] = []
    for fn in (
        lambda: _verify_elf_and_heap_invariants(elf_path, enhanced_osos, manifest, 21176, "Suite 1: gapless"),
        lambda: suite_2_gapless_hooks_and_overlays(enhanced_osos, elf_path, manifest),
        lambda: suite_3_gapless_behavioral_parity(enhanced_osos, elf_path),
        lambda: suite_4_album_view_combo_and_raw_osos(enhanced_osos),
        lambda: suite_5_container_roundtrips(enhanced_osos),
    ):
        ok, det = fn()
        all_ok = all_ok and ok
        all_details.extend(det)

    for line in all_details:
        print(line)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
