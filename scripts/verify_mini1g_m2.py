#!/usr/bin/env python3
"""Phase M2B verifier for iPod Mini 1st Gen (PP5020, board_id == 4, 1.4.1) HAL/Audio/PMU/Battery stack."""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory

from elftools.elf.elffile import ELFFile

SCRIPTS_DIR = Path(__file__).resolve().parent
ROOT = SCRIPTS_DIR.parent
sys.path.insert(0, str(SCRIPTS_DIR))

import build_enhanced_141 as b141  # noqa: E402
from verify_build_141 import ARMv4TEmu, _load_elf_symbols  # noqa: E402
from verify_mini1g_m1b import _check_mul_rd_eq_rm, _decode_arm_branch_target, _word  # noqa: E402


FROZEN_MINI2G_V120_SHA256 = {
    "build/enhanced_141.elf": "33a777755aa74786407d8f8bd480001979f1ff7a32400f8c0bc5b40f2a4606c3",
    "build/mini2g_141_enhanced_osos.bin": "257506c88bf9b8bc3e8f1e90263fbaf5d61ad4f9f827fc90261d2d27f2f0167f",
    "build/mini2g_141_enhanced_mdfw.bin": "06c666f9af76449d939c6ef7630395de0967ebb0cd22d88e1f3570dae410325e",
}

FORBIDDEN_MINI2G_IRAM_WORDS = {
    0x4000C68C,
    0x4001B4BC,
    0x4001B4F0,
    0x4001B914,
    0x4001BA80,
    0x4001DA50,
    0x4001DEAC,
    0x40020000,
}


class TracingARMv4TEmu(ARMv4TEmu):
    """ARMv4TEmu subclass that logs top-level MMIO accesses for hardware safety checks."""

    def __init__(self, rom: bytes) -> None:
        super().__init__(rom)
        self.mmio_log: list[tuple[str, int, int, int]] = []
        self._trace_depth = 0

    def _log_mmio(self, op: str, width: int, addr: int, val: int) -> None:
        addr &= self.M32
        if self._trace_depth == 0 and 0x60000000 <= addr <= 0x7FFFFFFF:
            self.mmio_log.append((op, width, addr, val & ((1 << width) - 1)))

    def read8(self, addr: int) -> int:
        val = super().read8(addr)
        self._log_mmio("R", 8, addr, val)
        return val

    def write8(self, addr: int, val: int) -> None:
        self._log_mmio("W", 8, addr, val)
        super().write8(addr, val)

    def read16(self, addr: int) -> int:
        self._trace_depth += 1
        try:
            val = super().read16(addr)
        finally:
            self._trace_depth -= 1
        self._log_mmio("R", 16, addr, val)
        return val

    def write16(self, addr: int, val: int) -> None:
        self._log_mmio("W", 16, addr, val)
        self._trace_depth += 1
        try:
            super().write16(addr, val)
        finally:
            self._trace_depth -= 1

    def read32(self, addr: int) -> int:
        self._trace_depth += 1
        try:
            val = super().read32(addr)
        finally:
            self._trace_depth -= 1
        self._log_mmio("R", 32, addr, val)
        return val

    def write32(self, addr: int, val: int) -> None:
        self._log_mmio("W", 32, addr, val)
        self._trace_depth += 1
        try:
            super().write32(addr, val)
        finally:
            self._trace_depth -= 1

    def assert_no_pp5022_ext_gpio(self) -> None:
        bad = [
            (op, w, hex(addr), hex(val))
            for op, w, addr, val in self.mmio_log
            if (0x6000D100 <= addr <= 0x6000D7FF) or (0x6000D880 <= addr <= 0x6000DFFF)
        ]
        assert not bad, f"PP5022-only extended GPIO MMIO accessed on PP5020: {bad[:8]}"


def _init_mini1g_emu(osos_bytes: bytes) -> TracingARMv4TEmu:
    e = TracingARMv4TEmu(osos_bytes)
    e._alloc_ptr = 0x14600000
    # Copy real Mini 1G scatter[4] initialized .data (0x315BF4..0x323544 -> 0x10390004)
    e.write_bytes(0x10390004, osos_bytes[0x315BF4 : 0x315BF4 + 0xD950])
    # Seed board_id == 4 (iPod Mini 1G / PP5020)
    e.write32(0x10390294, 0x00040010)
    return e


def _load_elf_symbol_meta(elf_path: Path) -> dict[str, tuple[int, int]]:
    meta: dict[str, tuple[int, int]] = {}
    with elf_path.open("rb") as f:
        elf = ELFFile(f)
        symtab = elf.get_section_by_name(".symtab")
        assert symtab is not None
        for sym in symtab.iter_symbols():
            if sym.name:
                meta[sym.name] = (int(sym["st_value"]), int(sym["st_size"]))
    return meta


def _audit_mini1g_elf_and_osos(
    elf_path: Path,
    enhanced_osos: bytes,
    manifest: dict,
    expected_bss: int | None,
    label: str,
) -> tuple[dict[str, int], int, int]:
    tgt = b141.TARGETS["mini1g"]
    with elf_path.open("rb") as f:
        elf = ELFFile(f)
        text_sec = elf.get_section_by_name(".text")
        rodata_sec = elf.get_section_by_name(".rodata")
        bss_sec = elf.get_section_by_name(".bss")
        data_sec = elf.get_section_by_name(".data")
        symtab = elf.get_section_by_name(".symtab")

        assert text_sec is not None and bss_sec is not None and symtab is not None
        assert text_sec["sh_addr"] == tgt.text_base, f"{label}: text addr 0x{text_sec['sh_addr']:X}"
        rodata_sz = int(rodata_sec["sh_size"]) if rodata_sec is not None else 0
        payload_sz = int(text_sec["sh_size"]) + rodata_sz
        assert tgt.text_base + payload_sz + 4 <= tgt.text_limit, f"{label}: code exceeds text_limit"
        assert bss_sec["sh_addr"] == tgt.bss_base and bss_sec["sh_type"] == "SHT_NOBITS"
        bss_sz = int(bss_sec["sh_size"])
        if expected_bss is not None:
            assert bss_sz == expected_bss, f"{label}: bss {bss_sz} != {expected_bss}"
        assert bss_sz == int(manifest["sections"]["bss"])
        assert data_sec is None or data_sec["sh_size"] == 0, f"{label}: non-zero .data section"

        undefs, thumbs, libgcc = [], [], []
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
        assert not undefs, f"{label}: SHN_UNDEF symbols: {undefs}"
        assert not thumbs, f"{label}: Thumb symbols: {thumbs}"
        assert not libgcc, f"{label}: libgcc/helper symbols: {libgcc}"

        text_bytes = text_sec.data()
        rodata_bytes = rodata_sec.data() if rodata_sec is not None else b""

    dis = subprocess.run(
        ["arm-none-eabi-objdump", "-d", str(elf_path)],
        capture_output=True,
        text=True,
        check=True,
    )
    blx_hits = [ln.strip() for ln in dis.stdout.splitlines() if re.search(r"\bblx\b", ln)]
    assert not blx_hits, f"{label}: Found BLX: {blx_hits[:5]}"
    mul_hits = _check_mul_rd_eq_rm(dis.stdout)
    assert not mul_hits, f"{label}: Found ARMv4T MUL Rd==Rm hazards: {mul_hits[:5]}"

    # Scan ELF .text + .rodata and patched OSOS code tail for < 0x40018000 (96 KiB) IRAM safety
    for sec_name, base, sec_bytes in (
        (".text", tgt.text_base, text_bytes),
        (".rodata", int(rodata_sec["sh_addr"]) if rodata_sec is not None else 0, rodata_bytes),
    ):
        for off in range(0, len(sec_bytes) & ~3, 4):
            val = _word(sec_bytes, off)
            if 0x40000000 <= val <= 0x400FFFFF:
                assert val not in FORBIDDEN_MINI2G_IRAM_WORDS, (
                    f"{label}: Forbidden Mini 2G IRAM literal 0x{val:08X} in {sec_name}+0x{off:X}"
                )
                if val >= tgt.iram_end:
                    assert val == tgt.iram_end, f"{label}: IRAM literal 0x{val:08X} >= 0x40018000 in {sec_name}"
                    vaddr = base + off
                    refs = [ln.strip() for ln in dis.stdout.splitlines() if f"@ {vaddr:x}" in ln]
                    assert refs and all("ldr" in r for r in refs), f"{label}: Unexpected 0x40018000 ref: {refs}"

    for off in range(tgt.text_base, tgt.text_base + payload_sz, 4):
        val = _word(enhanced_osos, off)
        if 0x40000000 <= val <= 0x400FFFFF:
            assert val not in FORBIDDEN_MINI2G_IRAM_WORDS and val <= tgt.iram_end, (
                f"{label}: Illegal IRAM word 0x{val:08X} in code tail @ 0x{off:06X}"
            )

    # Dynamic Heap Floor via real ROM init helpers: 0x000508 -> 0x000350 -> 0x0005C4 -> 0x0831C0
    e = ARMv4TEmu(enhanced_osos)
    memmap_addr = 0x14466614
    for off in range(0, 0x100, 4):
        e.write32(memmap_addr + off, 0)
    for fn_addr, r1_val in ((0x000508, 7), (0x000350, 0), (0x0005C4, 0)):
        e.reset_regs()
        e.regs[0] = memmap_addr
        e.regs[1] = r1_val
        e.run(fn_addr)

    stack_total = e.read32(memmap_addr + 0x1C)
    iram_top = e.read32(memmap_addr + 0x6C)
    assert stack_total == 0x1D00 and iram_top == 0x40016CA4 and iram_top < tgt.iram_end
    out_start = e.alloc(4)
    out_size = e.alloc(4)
    e.reset_regs()
    e.regs[0] = out_start
    e.regs[1] = out_size
    e.run(0x0831C0)
    heap_start = e.read32(out_start)
    heap_size = e.read32(out_size)
    exp_bss_end_cached = (tgt.bss_base & ~0x04000000) + bss_sz
    exp_heap_start = ((exp_bss_end_cached + 15) & ~15) + 0x1D00
    exp_heap_size = 0x02000000 - (exp_heap_start & 0x03FFFFFF)
    assert heap_start == exp_heap_start and heap_size == exp_heap_size and heap_size > 26 * 1024 * 1024
    assert (heap_start | 0x04000000) > (tgt.bss_base + bss_sz)

    return _load_elf_symbols(elf_path), heap_start, heap_size


def _verify_hooks_in_osos(osos_bytes: bytes, syms: dict[str, int], expected_hooks: dict[int, tuple[str, str]], label: str) -> None:
    for off, (exp_mnem, exp_sym) in expected_hooks.items():
        mnem, target = _decode_arm_branch_target(off, _word(osos_bytes, off))
        assert (mnem, target) == (exp_mnem, syms[exp_sym]), (
            f"{label}: hook @ 0x{off:06X} got ({mnem}, 0x{target:08X}) != ({exp_mnem}, 0x{syms[exp_sym]:08X} [{exp_sym}])"
        )


def _build_temp_mini1g(tmp_dir: Path, tag: str, features: list[str]) -> tuple[Path, bytes, dict]:
    elf_p = tmp_dir / f"{tag}.elf"
    osos_p = tmp_dir / f"{tag}_osos.bin"
    fw_p = tmp_dir / f"{tag}_fw.bin"
    man_p = tmp_dir / f"{tag}_manifest.json"
    b141.run_cmd(
        [
            sys.executable,
            str(SCRIPTS_DIR / "build_enhanced_141.py"),
            "--target", "mini1g",
            "--features", ",".join(features),
            "--input", str(ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin"),
            "--output", str(fw_p),
            "--osos-output", str(osos_p),
            "--elf", str(elf_p),
            "--manifest", str(man_p),
            "--skip-verify",
        ]
    )
    return elf_p, osos_p.read_bytes(), json.loads(man_p.read_text(encoding="utf-8"))


def _setup_codec_i2c_harness(e: TracingARMv4TEmu) -> tuple[int, list[tuple[int, int]]]:
    drv = 0x14503D8C
    i2c_obj = e.alloc(0x20)
    i2c_vt = e.alloc(0x20)
    i2c_stub = 0x18800000
    i2c_writes: list[tuple[int, int]] = []

    e.write32(i2c_vt + 0x10, (i2c_stub - i2c_vt) & 0xFFFFFFFF)
    e.write32(i2c_obj + 0x00, i2c_vt)
    e.write8(drv + 10, 2)   # R2 Left HP Out
    e.write8(drv + 11, 3)   # R3 Right HP Out
    e.write8(drv + 14, 0)   # not sleeping -> 0x13C4E4 replays shadows
    e.write8(drv + 17, 0)
    e.write32(drv + 0x18, i2c_obj)
    e.write32(drv + 0x60, 1)
    e.write32(drv + 0x74, 0xFFFFFFFF)
    e.write32(drv + 0x78, 0xFFFFFFFF)

    def _i2c_cb(em: ARMv4TEmu) -> None:
        b0 = em.read8(em.regs[1])
        b1 = em.read8(em.regs[1] + 1)
        reg = b0 >> 1
        val9 = ((b0 & 1) << 8) | b1
        i2c_writes.append((reg, val9))
        em.regs[0] = 0

    e.stubs[i2c_stub] = _i2c_cb
    return drv, i2c_writes


def suite_m2_1_static_iram_heap_permutations(
    m2_elf: Path,
    m2_osos: bytes,
    m2_manifest: dict,
) -> tuple[bool, list[str]]:
    details: list[str] = []

    # 1. NON-NEGOTIABLE mini2g v1.2.0 zero-drift gate
    for rel_path, exp_sha in FROZEN_MINI2G_V120_SHA256.items():
        p = ROOT / rel_path
        assert p.exists(), f"Missing frozen mini2g v1.2.0 artifact: {rel_path}"
        got_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        assert got_sha == exp_sha, f"mini2g zero-drift violation on {rel_path}: {got_sha} != {exp_sha}"

    # 2. 8-feature Mini 1G M2 ELF/OSOS/IRAM/Heap audit
    syms, heap_start, heap_size = _audit_mini1g_elf_and_osos(
        m2_elf, m2_osos, m2_manifest, 21668, "M2-8feat"
    )
    meta = _load_elf_symbol_meta(m2_elf)
    hook_addr, hook_sz = meta["hw_tone_reset_outptrs_hook"]
    assert hook_sz >= 16
    with m2_elf.open("rb") as f:
        text_sec = ELFFile(f).get_section_by_name(".text")
        text_bytes = text_sec.data()
        rel_off = hook_addr - b141.TARGETS["mini1g"].text_base
        hook_words = {
            _word(text_bytes, off)
            for off in range(rel_off, rel_off + hook_sz, 4)
        }
        assert 0x40017E8C in hook_words and 0x0013B4C4 in hook_words, (
            f"hw_tone_reset_outptrs_hook literal pool mismatch: {[hex(x) for x in sorted(hook_words)]}"
        )
        assert 0x4001DEAC not in hook_words

    # Verify M2 hook chain heads, PtrEdit, and hw_tone InsnEdits
    expected_m2_hooks = {
        0x088A34: ("bl", "volume_load"),
        0x03BA5C: ("b", "header_battery_select_hook"),
        0x0DA6A0: ("b", "header_battery_update_all_hook"),
        0x099A18: ("b", "header_battery_notify_entry_hook"),
        0x099A84: ("b", "header_battery_notify_tail_hook"),
        0x0713DC: ("b", "header_battery_media_get_hook"),
        0x07A738: ("b", "jack_resume_jack_hook"),
        0x0A2ACC: ("b", "jack_resume_toggle_pause_hook"),
        0x0A2B8C: ("b", "jack_resume_play_item_hook"),
        0x0A3DD8: ("b", "jack_resume_stop_hook"),
        0x150064: ("b", "jack_resume_monitor_hook"),
        0x1500B0: ("bl", "jack_resume_post_hook"),
        0x07CDA0: ("bl", "jack_resume_reconcile_hook"),
        0x1516F4: ("bl", "hw_tone_pcm_hook"),
        0x14EB88: ("b", "hw_tone_output_stop_hook"),
        0x13B4C0: ("b", "hw_tone_reset_outptrs_hook"),
        0x150048: ("bl", "iem_audio_hp_init_hook"),
        0x150090: ("bl", "iem_audio_hp_change_hook"),
        0x105378: ("b", "bt_acc_power_hook"),
        0x0CA2AC: ("b", "bt_acc_do_sleep_hook"),
        0x0CA11C: ("b", "bt_acc_deep_sleep_hook"),
        0x0CC198: ("bl", "bt_acc_wake_hook"),
        0x146710: ("b", "bt_acc_wm8711_vol_hook"),
        0x0AEF14: ("b", "bt_acc_prefs_load_hook"),
        0x088998: ("b", "bt_acc_prefs_reset_hook"),
        0x0706FC: ("b", "bt_acc_settings_get_hook"),
        0x0C5D10: ("b", "bt_acc_settings_set_hook"),
    }
    _verify_hooks_in_osos(m2_osos, syms, expected_m2_hooks, "M2-8feat")
    assert _word(m2_osos, 0x1C80F8) == syms["volume_control"]
    assert _word(m2_osos, 0x0497BC) == 0xE3A01000  # mov r1, #0
    assert _word(m2_osos, 0x0A3918) == 0xE3A00000  # mov r0, #0
    assert _word(m2_osos, 0x0A3924) == 0xE3A00000  # mov r0, #0
    assert _decode_arm_branch_target(0x0A3988, _word(m2_osos, 0x0A3988)) == ("b", 0x000A3900)

    # 3. Batched conditional hook-chain standalone permutations in /tmp
    perm_summaries: list[str] = []
    with TemporaryDirectory(prefix="mini1g_m2_perm_") as tmp:
        tmp_dir = Path(tmp)

        # (a) about_battery standalone
        elf_ab, osos_ab, man_ab = _build_temp_mini1g(tmp_dir, "about_battery", ["about_battery"])
        syms_ab, _, _ = _audit_mini1g_elf_and_osos(elf_ab, osos_ab, man_ab, 8, "standalone:about_battery")
        _verify_hooks_in_osos(
            osos_ab,
            syms_ab,
            {
                0x0713DC: ("b", "about_battery_get_prop_hook"),
                0x099A84: ("b", "about_battery_notify_hook"),
            },
            "standalone:about_battery",
        )
        # Prove standalone about_battery_notify_hook calls batt_pct_poll_sample (not gated by header_battery)
        dis_ab = subprocess.run(
            ["arm-none-eabi-objdump", "-d", str(elf_ab)],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        idx_ab = dis_ab.find("<about_battery_notify_hook>:")
        end_ab = dis_ab.find("\n\n", idx_ab)
        assert idx_ab != -1 and "batt_pct_poll_sample" in dis_ab[idx_ab:end_ab]
        perm_summaries.append("about_battery(8B)")

        # (b) volume_limit standalone
        elf_vl, osos_vl, man_vl = _build_temp_mini1g(tmp_dir, "volume_limit", ["volume_limit"])
        syms_vl, _, _ = _audit_mini1g_elf_and_osos(elf_vl, osos_vl, man_vl, 8, "standalone:volume_limit")
        _verify_hooks_in_osos(
            osos_vl,
            syms_vl,
            {
                0x088A34: ("bl", "volume_load"),
                0x146710: ("b", "volume_wm8711_vol_hook"),
                0x0AEF14: ("b", "volume_prefs_load_hook"),
                0x088998: ("b", "volume_prefs_reset_hook"),
                0x0706FC: ("b", "volume_settings_get_hook"),
                0x0C5D10: ("b", "volume_settings_set_hook"),
            },
            "standalone:volume_limit",
        )
        assert _word(osos_vl, 0x1C80F8) == syms_vl["volume_control"]
        ev = _init_mini1g_emu(osos_vl)
        drv, writes = _setup_codec_i2c_harness(ev)
        ev.write32(syms_vl["g_vol_limit_cap"], 0x80000000 | 128)  # raw_ceil = 64 -> max_reg = 93
        ev.write16(0x10412A50, 4)  # +4 dB SoundCheck trim
        ev.reset_regs()
        ev.regs[0], ev.regs[1], ev.regs[2], ev.regs[3] = drv, 2, 100, 100
        ev.run(0x146710)
        assert ev.read32(drv + 0x74) == 93 and writes[-1] == (2, 0x180 | 93)
        ev.reset_regs()
        ev.regs[0], ev.regs[1], ev.regs[2], ev.regs[3] = drv, 2, 0, 0
        ev.run(0x146710)
        assert ev.read32(drv + 0x74) == 47 and writes[-1] == (2, 0x180 | 47)
        perm_summaries.append("volume_limit(8B)")

        # (c) iem_audio standalone
        elf_ia, osos_ia, man_ia = _build_temp_mini1g(tmp_dir, "iem_audio", ["iem_audio"])
        syms_ia, _, _ = _audit_mini1g_elf_and_osos(elf_ia, osos_ia, man_ia, 28, "standalone:iem_audio")
        _verify_hooks_in_osos(
            osos_ia,
            syms_ia,
            {
                0x146710: ("b", "iem_audio_wm8711_vol_hook"),
                0x1516F4: ("bl", "iem_audio_pcm_hook"),
                0x150048: ("bl", "iem_audio_hp_init_hook"),
                0x150090: ("bl", "iem_audio_hp_change_hook"),
                0x0AEF14: ("b", "iem_audio_prefs_load_hook"),
                0x088998: ("b", "iem_audio_prefs_reset_hook"),
                0x0706FC: ("b", "iem_audio_settings_get_hook"),
                0x0C5D10: ("b", "iem_audio_settings_set_hook"),
            },
            "standalone:iem_audio",
        )
        perm_summaries.append("iem_audio(28B)")

        # (d) bt_accessory standalone
        elf_bt, osos_bt, man_bt = _build_temp_mini1g(tmp_dir, "bt_accessory", ["bt_accessory"])
        syms_bt, _, _ = _audit_mini1g_elf_and_osos(elf_bt, osos_bt, man_bt, 12, "standalone:bt_accessory")
        _verify_hooks_in_osos(
            osos_bt,
            syms_bt,
            {
                0x105378: ("b", "bt_acc_power_hook"),
                0x0CA2AC: ("b", "bt_acc_do_sleep_hook"),
                0x0CA11C: ("b", "bt_acc_deep_sleep_hook"),
                0x0CC198: ("bl", "bt_acc_wake_hook"),
                0x146710: ("b", "bt_acc_wm8711_vol_hook"),
                0x1516F4: ("bl", "bt_acc_pcm_hook"),
                0x150048: ("bl", "bt_acc_hp_init_hook"),
                0x150090: ("bl", "bt_acc_hp_change_hook"),
                0x0AEF14: ("b", "bt_acc_prefs_load_hook"),
                0x088998: ("b", "bt_acc_prefs_reset_hook"),
                0x0706FC: ("b", "bt_acc_settings_get_hook"),
                0x0C5D10: ("b", "bt_acc_settings_set_hook"),
            },
            "standalone:bt_accessory",
        )
        eb = _init_mini1g_emu(osos_bt)
        eb.reset_regs()
        eb.regs[0] = 1
        eb.regs[5] = 0x10419790
        eb.run(0x150048, stop_addrs={0x15004C})
        assert eb.read32(0x10419794) == 1 and eb.read32(syms_bt["g_bt_hp_plugged"]) == 0x80000001
        eb.reset_regs()
        eb.regs[4] = 0
        eb.regs[5] = 0x10419790
        eb.run(0x150090, stop_addrs={0x150094})
        assert eb.read32(0x10419794) == 0 and eb.read32(syms_bt["g_bt_hp_plugged"]) == 0x80000000
        perm_summaries.append("bt_accessory(12B)")

    details.append(
        f"PASS [Suite M2-1]: mini2g v1.2.0 SHA-256 100% frozen; Mini 1G M2 (.data=0, .text={m2_manifest['sections']['text']}B, "
        f".rodata={m2_manifest['sections']['rodata']}B, .bss=21668B, 0x40017E8C+0x0013B4C4 IRAM < 0x40018000, "
        f"heap_floor=0x{heap_start:08X} free={heap_size:,}B); standalone permutations {', '.join(perm_summaries)} verified."
    )
    return True, details


def suite_m2_2_jack_resume_and_iem_hp(
    m2_osos: bytes,
    syms: dict[str, int],
) -> tuple[bool, list[str]]:
    e = _init_mini1g_emu(m2_osos)
    gp_addr = syms["g_jack_paused"]

    # 1. Real hp_obj construction (0x0EBD98(buf, 15) + 0x04CC7C(buf)) on GPIO A7
    sem_posts: list[int] = []
    sensor_posts: list[int] = []
    e.stubs[0x00083610] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
    e.stubs[0x000916E4] = lambda m: (sem_posts.append(m.regs[0]), setattr(m, "regs", [0] + m.regs[1:]))[1]
    e.stubs[0x00099930] = lambda m: (sensor_posts.append(m.regs[0]), setattr(m, "regs", [0] + m.regs[1:]))[1]
    e.stubs[0x00099EE8] = lambda m: None
    e.stubs[0x0009A528] = lambda m: None

    # Pre-init GPIO IRQ table slot for port 0 (GPIO A) so 0x0C99E8 -> 0x071A7C runs natively
    irq_tbl_0 = e.alloc(0x80)
    e.write32(0x10419618 + 4, 1)
    e.write32(0x10419638, irq_tbl_0)

    # Seed GPIO A7 = plugged (bit 7 = 0x80)
    e.write8(0x6000D030, 0x80)
    hp_buf = e.alloc(28)
    e.reset_regs()
    e.regs[0] = hp_buf
    e.regs[1] = 15  # GPIO A7
    e.run(0x000EBD98)
    assert e.read32(hp_buf + 0) == 0x00025E48
    assert e.read8(hp_buf + 4) == 0 and e.read8(hp_buf + 5) == 0x80

    e.write32(0x10419790, hp_buf)
    e.reset_regs()
    e.regs[0] = hp_buf
    e.run(0x0004CC7C, stop_addrs={0x0004CCE8})
    assert e.read8(hp_buf + 6) == 1
    assert any(op == "R" and addr == 0x6000D030 for op, _, addr, _ in e.mmio_log)
    assert any(op == "W" and addr == 0x6000D860 and val == 0x8000 for op, _, addr, val in e.mmio_log)
    assert any(op == "W" and addr == 0x6000D850 and val == 0x80FF for op, _, addr, val in e.mmio_log)
    e.assert_no_pp5022_ext_gpio()

    # 2. Critical board_id == 4 unplug/resume gate on 0x07A738 (jack_resume_jack_hook)
    ui = e.alloc(0x1A00)
    query = e.alloc(0x40)
    prefs = e.alloc(0xC00)
    e.write32(ui + 0x1C, query)
    e.write32(query + 0x00, prefs)
    e.write8(ui + 0x190A, 0)

    state = {"playing": 0, "paused": 0, "on_jack_calls": 0, "sleep": 0, "wait_calls": [], "bounce": 0}
    e.stubs[0x0008D94C] = lambda m: setattr(m, "regs", [state["playing"]] + m.regs[1:])
    e.stubs[0x0008D930] = lambda m: setattr(m, "regs", [state["paused"]] + m.regs[1:])

    def _on_jack_cb(em: ARMv4TEmu) -> None:
        state["on_jack_calls"] += 1
        if state["playing"]:
            state["playing"], state["paused"] = 0, 1
        elif state["paused"]:
            state["playing"], state["paused"] = 1, 0
        em.regs[0] = 0

    e.stubs[0x000D22F0] = _on_jack_cb
    for noop in (0x000C1000, 0x000946F4, 0x0005CCC4, 0x0002D940, 0x0003E64C):
        e.stubs[noop] = lambda m: setattr(m, "regs", [0] + m.regs[1:])

    # Mode 0 (Pause): unplug pauses, leaves JP_PAUSED == 0; plug-in does not resume
    e.write8(prefs + 0xB3F, 0)
    e.write32(gp_addr, 0)
    state["playing"], state["paused"], state["on_jack_calls"] = 1, 0, 0
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0
    e.run(0x0007A738)
    assert state["on_jack_calls"] == 1 and state["paused"] == 1 and e.read8(gp_addr) == 0
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 1
    e.run(0x0007A738)
    assert state["on_jack_calls"] == 1 and state["paused"] == 1

    # Mode 1 (Resume): unplug pauses & sets JP_PAUSED=1; plug-in resumes once & clears JP_PAUSED=0
    e.write8(prefs + 0xB3F, 1)
    state["playing"], state["paused"], state["on_jack_calls"] = 1, 0, 0
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0
    e.run(0x0007A738)
    assert state["on_jack_calls"] == 1 and state["paused"] == 1 and e.read8(gp_addr) == 1
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 1
    e.run(0x0007A738)
    assert state["on_jack_calls"] == 2 and state["playing"] == 1 and e.read8(gp_addr) == 0
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 1
    e.run(0x0007A738)
    assert state["on_jack_calls"] == 2

    # Manual clear hooks (0x0A2ACC, 0x0A2B8C, 0x0A3DD8) clear only byte lane [+0]
    for hook_addr, resume_addr in ((0x000A2ACC, 0x000A2AD0), (0x000A2B8C, 0x000A2B90), (0x000A3DD8, 0x000A3DDC)):
        e.write32(gp_addr, 0x5A810101)
        e.reset_regs()
        e.run(hook_addr, stop_addrs={resume_addr})
        assert e.read32(gp_addr) == 0x5A810100, f"Hook 0x{hook_addr:06X} clobbered adjacent JP lanes!"

    # Mode 2 (Off): unplug is ignored
    e.write8(prefs + 0xB3F, 2)
    e.write8(gp_addr, 1)
    state["playing"], state["paused"], state["on_jack_calls"] = 1, 0, 0
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0
    e.run(0x0007A738)
    assert state["on_jack_calls"] == 0 and state["playing"] == 1 and e.read8(gp_addr) == 0

    # 3. Asymmetric debounce (0x150064), sensor post (0x1500B0), reconcile (0x07CDA0), iem_audio HP cache
    e.stubs[0x00106700] = lambda m: setattr(m, "regs", [state["sleep"]] + m.regs[1:])

    def _sem_wait_cb(em: ARMv4TEmu) -> None:
        state["wait_calls"].append((em.regs[0], em.regs[1]))
        if state["bounce"] > 0:
            state["bounce"] -= 1
            em.regs[0] = 0
        else:
            em.regs[0] = 5

    e.stubs[0x000918CC] = _sem_wait_cb

    # Unplug debounce = 60 ms + one bounce retry (kicks 0x99)
    e.write8(0x6000D030, 0x00)
    state["wait_calls"].clear()
    state["bounce"] = 1
    sem_posts.clear()
    e.reset_regs(); e.regs[5] = 0x10419790
    e.run(0x00150064, stop_addrs={0x00150084})
    assert e.regs[4] == 0 and state["wait_calls"] == [(0x87, 60), (0x87, 60)]
    assert 0x99 in sem_posts and e.read8(gp_addr + 1) == 0 and e.read8(hp_buf + 6) == 0

    # Plug-in debounce = 280 ms
    e.write8(0x6000D030, 0x80)
    state["wait_calls"].clear()
    state["bounce"] = 0
    e.reset_regs(); e.regs[5] = 0x10419790
    e.run(0x00150064, stop_addrs={0x00150084})
    assert e.regs[4] == 1 and state["wait_calls"] == [(0x87, 280)] and e.read8(gp_addr + 1) == 0 and e.read8(hp_buf + 6) == 1

    # iem_audio HP init (0x150048) & change (0x150090) update 0x10419794 & g_iem_hp_plugged
    e.reset_regs(); e.regs[0] = 1; e.regs[5] = 0x10419790
    e.run(0x00150048, stop_addrs={0x0015004C})
    assert e.read32(0x10419794) == 1 and e.read32(syms["g_iem_hp_plugged"]) == 0x80000001
    e.reset_regs(); e.regs[4] = 0; e.regs[5] = 0x10419790
    e.run(0x00150090, stop_addrs={0x00150094})
    assert e.read32(0x10419794) == 0 and e.read32(syms["g_iem_hp_plugged"]) == 0x80000000

    # Sensor post (0x1500B0) sets sensor state & JP_PENDING
    e.write32(0x1041F1F4 + 12, 1)
    sensor_posts.clear()
    e.reset_regs(); e.regs[0] = 12; e.regs[4] = 0; e.regs[5] = 0x10419790
    e.run(0x001500B0, stop_addrs={0x001500B4})
    assert e.read8(0x1041F1F4 + 1) == 1 and e.read8(gp_addr + 2) == 0x80 and sensor_posts == [12]

    # Reconcile Path A: live (1) != cached (0) heals after 2 ticks
    e.write8(0x6000D030, 0x80)
    e.write32(0x10419794, 0)
    e.write8(gp_addr + 2, 0)
    e.write8(gp_addr + 3, 0)
    sem_posts.clear()
    for _ in range(2):
        e.reset_regs(); e.regs[0] = ui
        e.run(0x0007CDA0, stop_addrs={0x0007CDA4})
    assert 0x87 in sem_posts and e.read8(hp_buf + 6) == 1 and e.read8(gp_addr + 3) == 0

    # Reconcile Path B: unacknowledged JP_PENDING = 0x80 (live == cached == 0) heals after 2 ticks & pauses
    e.write8(0x6000D030, 0x00)
    e.write32(0x10419794, 0)
    e.write8(prefs + 0xB3F, 1)
    e.write8(gp_addr + 0, 0)
    e.write8(gp_addr + 2, 0x80)
    e.write8(gp_addr + 3, 0)
    state["playing"], state["paused"], state["on_jack_calls"] = 1, 0, 0
    for _ in range(2):
        e.reset_regs(); e.regs[0] = ui
        e.run(0x0007CDA0, stop_addrs={0x0007CDA4})
    assert e.read8(gp_addr + 2) == 0 and e.read8(gp_addr + 0) == 1 and state["paused"] == 1
    e.assert_no_pp5022_ext_gpio()

    return True, [
        "PASS [Suite M2-2]: GPIO A7 hp_obj (0x0EBD98/0x04CC7C, 0x6000D030/D850/D860, 0 PP5022-ext), "
        "board_id==4 0x07A738 Pause/Resume/Off gate + manual clears, 60ms/280ms debounce, Path A/B healing, "
        "and iem_audio 0x10419794 cache verified."
    ]


def suite_m2_3_battery_and_power(
    m2_osos: bytes,
    syms: dict[str, int],
) -> tuple[bool, list[str]]:
    e = _init_mini1g_emu(m2_osos)

    # 1. Verify real 0x103902A4 [282..472] 1G Li-Ion curve vs 0x103902C2 2G curve
    for adc, exp_pct in ((282, 0), (287, 7), (341, 50), (472, 100)):
        e.reset_regs(); e.regs[0] = adc << 4
        e.run(syms["batt_adc_q4_to_pct"])
        assert e.regs[0] == exp_pct, f"1G curve ADC={adc} got {e.regs[0]} != {exp_pct}"

    e.write32(0x10390294, 0x00070010)
    e.reset_regs(); e.regs[0] = 287 << 4
    e.run(syms["batt_adc_q4_to_pct"])
    assert e.regs[0] == 0
    e.write32(0x10390294, 0x00040010)

    # 2. Wire PowerService, FW/USB GPIO sense objs, and real 0x06EF20 / 0x06EEC8
    ui = e.alloc(0x1A00)
    query = e.alloc(0x40)
    prefs = e.alloc(0xC00)
    svc = e.alloc(0x20)
    svc_vt = e.alloc(0x100)
    fw_obj = e.alloc(0x20)
    usb_obj = e.alloc(0x20)
    e.write32(ui + 0x1C, query)
    e.write32(query + 0x00, prefs)
    e.write8(ui + 0x18A1, 1)  # awake (not wake_reset)
    e.write32(ui + 0x1820, svc)
    e.write32(svc + 0x00, svc_vt)
    e.write32(svc_vt + 0xA8, (0x0006EEE0 - svc_vt) & 0xFFFFFFFF)
    e.write32(svc_vt + 0xC0, (0x0006EE7C - svc_vt) & 0xFFFFFFFF)
    e.write32(0x10419778, fw_obj)
    e.write32(0x10419780, usb_obj)

    hw = {"adc": 351, "hdd": 0, "low_batt": 0, "batt_err": 0}
    e.stubs[0x00091468] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
    e.stubs[0x000917C8] = lambda m: setattr(m, "regs", [0] + m.regs[1:])
    e.stubs[0x0006B124] = lambda m: setattr(m, "regs", [hw["hdd"]] + m.regs[1:])
    e.stubs[0x000D8B28] = lambda m: setattr(m, "regs", [hw["low_batt"]] + m.regs[1:])
    e.stubs[0x00066E14] = lambda m: setattr(m, "regs", [hw["batt_err"]] + m.regs[1:])
    e.stubs[0x00105EAC] = lambda m: (m.write32(m.regs[0], hw["adc"]), setattr(m, "regs", [0] + m.regs[1:]))[1]

    def set_hw_power(c2: int, d3: int, b1: int, b2: int, b0: int, usb_100ma: bool = False) -> None:
        e.write8(fw_obj + 6, c2)
        e.write8(0x6000D038, c2 << 2)
        e.write8(usb_obj + 6, d3)
        e.write8(0x6000D024, (b1 << 1) | (b2 << 2))
        e.write8(0x6000D034, b0)
        e.write32(0x70000080, ((1 << 27) if usb_100ma else 0) | (1 << 6))

    def call_ext_chg() -> tuple[int, int]:
        e.reset_regs(); e.regs[0] = ui; e.run(0x0006EF20)
        ext = e.regs[0]
        e.reset_regs(); e.regs[0] = ui; e.run(0x0006EEC8)
        chg = e.regs[0]
        return ext, chg

    def select_idx(view_id: int = 0x334A) -> int:
        e.reset_regs(); e.regs[0] = ui; e.regs[1] = view_id
        e.run(syms["header_battery_select"])
        return e.regs[0]

    def reset_batt_state() -> None:
        for off in range(0, 12, 4):
            e.write32(syms["g_batt_state"] + off, 0)

    # (a) Unplugged discharging
    reset_batt_state()
    e.write8(prefs + 0xB43, 1)
    set_hw_power(c2=1, d3=0, b1=1, b2=0, b0=1)
    assert call_ext_chg() == (0, 0)
    hw["adc"] = 351  # 57%
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 57
    # Monotonic discharge ratchet & HDD blanker holdoff
    hw["adc"] = 367
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 57
    hw["hdd"] = 1
    hw["adc"] = 282
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 57
    hw["hdd"] = 0

    assert select_idx(0x334A) == 21
    e.write8(prefs + 0xB43, 0)
    assert select_idx(0x334A) == 13  # 4 + ((57*15 + 50)*41 >> 12) = 4 + 9 = 13
    hw["low_batt"] = 1
    assert select_idx(0x334A) == 20
    hw["low_batt"] = 0
    e.write8(prefs + 0xB43, 1)

    # about_battery_format + real MediaUI::get_property hook (0x0713DC) for 0x6181 and 0x61B1
    str_buf = e.alloc(16)
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = str_buf; e.run(syms["about_battery_format"])
    assert bytes(e.read8(str_buf + i) for i in range(4)) == b"57%\x00"

    for prop_id in (0x6181, 0x61B1):
        out_slot = e.alloc(4)
        e.reset_regs()
        frame = e.alloc(0x430)
        e.regs[13] = frame
        e.write32(frame + 0x404 + 24, e.SENTINEL_LR)
        e.regs[1] = 0x53747220
        e.regs[14] = prop_id
        e.regs[4] = out_slot
        e.regs[5] = ui
        e.regs[6] = ui + 0x1520
        e.regs[7] = 1
        e.run(0x000713DC)
        assert e.regs[0] == 1 and e.read32(out_slot) == ui + 0x1520
        assert bytes(e.read8(ui + 0x1520 + i) for i in range(4)) == b"57%\x00"

    # (b1) FireWire charging -> 99% CV-taper cap + bolt (22) / anim (0)
    reset_batt_state()
    set_hw_power(c2=0, d3=0, b1=0, b2=0, b0=0)
    assert call_ext_chg() == (1, 1)
    hw["adc"] = 472
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 99 and select_idx(0x334A) == 22
    hw["adc"] = 400
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 99  # non-decreasing charging ratchet
    e.write8(prefs + 0xB43, 0)
    assert select_idx(0x334A) == 0
    e.write8(prefs + 0xB43, 1)
    assert select_idx(0x334B) == 0

    # (b2) USB 500 mA charging
    set_hw_power(c2=1, d3=1, b1=0, b2=0, b0=0, usb_100ma=False)
    assert call_ext_chg() == (1, 1) and select_idx(0x334A) == 22

    # (b3) USB 100 mA trickle edge -> ext_raw=0, chg=1 -> batt_pct_get_state promotes ext_or_chg=1
    set_hw_power(c2=1, d3=1, b1=0, b2=0, b0=0, usb_100ma=True)
    assert call_ext_chg() == (0, 1)
    p_ext, p_chg = e.alloc(4), e.alloc(4)
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = p_ext; e.regs[2] = p_chg
    e.run(syms["batt_pct_get_state"])
    assert (e.read32(p_ext), e.read32(p_chg)) == (1, 1) and select_idx(0x334A) == 22

    # (c1) Charged-full >=88% snaps to 100% + plug (23 / 2); <88% early blip demotes to chg=1 (22)
    set_hw_power(c2=0, d3=0, b1=0, b2=0, b0=1)
    assert call_ext_chg() == (1, 3)
    hw["adc"] = 450
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 100 and select_idx(0x334A) == 23
    e.write8(prefs + 0xB43, 0)
    assert select_idx(0x334A) == 2
    e.write8(prefs + 0xB43, 1)

    reset_batt_state()
    set_hw_power(c2=1, d3=1, b1=0, b2=0, b0=1, usb_100ma=False)
    assert call_ext_chg() == (1, 3)
    hw["adc"] = 351  # 57% < 88% -> early chg=3 blip demoted to 1
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] == 57 and select_idx(0x334A) == 22

    # (c2) External idle (b1=1) tracks cand_pct without falsely forcing 100%
    set_hw_power(c2=0, d3=0, b1=1, b2=0, b0=1)
    assert call_ext_chg() == (1, 0)
    hw["adc"] = 367
    e.reset_regs(); e.regs[0] = ui; e.regs[1] = 0; e.run(syms["batt_pct_poll_sample"])
    assert e.regs[0] < 100 and select_idx(0x334A) == 22

    e.assert_no_pp5022_ext_gpio()
    return True, [
        "PASS [Suite M2-3]: 0x103902A4 [282..472] 1G curve (287->7%), real 0x06EF20/0x06EEC8 across unplugged, "
        "FireWire, USB 500mA, USB 100mA trickle, full>=88% snap, <88% blip demotion, header_battery (21/22/23/stock), "
        "and about_battery (0x6181/0x61B1) verified."
    ]


def suite_m2_4_bt_accessory(
    m2_osos: bytes,
    syms: dict[str, int],
) -> tuple[bool, list[str]]:
    e = _init_mini1g_emu(m2_osos)

    i2c_writes: list[tuple[int, int, int]] = []
    mutex_balance = {"cnt": 0}
    fw_phy_calls = {"cnt": 0}
    wake_notify_calls: list[int] = []

    e.stubs[0x0014BE08] = lambda m: (m.write8(m.regs[2], 0x06), setattr(m, "regs", [0] + m.regs[1:]))[1]
    e.stubs[0x0014BEFC] = lambda m: (
        i2c_writes.append((m.regs[0], m.regs[1], m.read8(m.regs[2]))),
        setattr(m, "regs", [0] + m.regs[1:]),
    )[1]
    e.stubs[0x00091468] = lambda m: (
        mutex_balance.__setitem__("cnt", mutex_balance["cnt"] + 1),
        setattr(m, "regs", [0] + m.regs[1:]),
    )[1]
    e.stubs[0x000917C8] = lambda m: (
        mutex_balance.__setitem__("cnt", mutex_balance["cnt"] - 1),
        setattr(m, "regs", [0] + m.regs[1:]),
    )[1]
    e.stubs[0x00106020] = lambda m: (
        fw_phy_calls.__setitem__("cnt", fw_phy_calls["cnt"] + 1),
        setattr(m, "regs", [0] + m.regs[1:]),
    )[1]
    e.stubs[0x00099A18] = lambda m: (wake_notify_calls.append(m.regs[0]), setattr(m, "regs", [0] + m.regs[1:]))[1]

    # 1. Direct 0x105378(1/2/3) PCF50606 D2REGC1 & PP5020 0x7000008C / GPIOD mux proof
    e.write32(0x7000008C, 0xFFFFFFFF)
    e.write32(0x70000084, 0xFFFFFFFF)
    e.write32(syms["g_bt_flags"], 0)
    for st in (1, 2, 3):
        e.reset_regs(); e.regs[0] = st
        e.run(0x00105378)
    assert i2c_writes == [(0x25, 1, 0x18), (0x25, 1, 0x58), (0x25, 1, 0xF8)]
    assert (e.read32(0x7000008C) & 0x0C) == 0 and (e.read32(0x70000084) & 0x0C) == 0
    gpiod_writes = [(w, val) for op, w, addr, val in e.mmio_log if op == "W" and addr == 0x6000D80C]
    assert (16, 0x0200) in gpiod_writes and (16, 0x0400) in gpiod_writes
    assert mutex_balance["cnt"] == 0 and fw_phy_calls["cnt"] == 0
    e.assert_no_pp5022_ext_gpio()

    # Check AccessoryServer board[4] == board[7] == (0x3F, 0x07)
    tbl = 0x10391BB8
    assert (e.read32(tbl + 4 * 8), e.read32(tbl + 4 * 8 + 4)) == (0x3F, 0x07)
    assert (e.read32(tbl + 7 * 8), e.read32(tbl + 7 * 8 + 4)) == (0x3F, 0x07)

    # 2. prefs[0xB39]=0x03, 0x0C6A34 probe-timeout override, 0x0CA2AC/0x0CA11C sleep cutoff, 0x0CC198 wake
    prefs = e.alloc(0xC00)
    e.write8(prefs + 0xB39, 0x03)
    i2c_writes.clear()
    e.reset_regs(); e.regs[0] = prefs
    e.run(syms["bt_acc_sync_prefs"])
    flags_addr = syms["g_bt_flags"]
    assert (e.read8(flags_addr), e.read8(flags_addr + 1), e.read8(flags_addr + 2)) == (1, 1, 0)
    assert i2c_writes[-1] == (0x25, 1, 0xF8)

    acc_mgr = e.alloc(0x80)
    i2c_writes.clear()
    e.reset_regs(); e.regs[0] = acc_mgr
    e.run(0x000C6A34)  # stock computes 2 (ECO), bt_acc_power_hook overrides to 3 (0xF8)
    assert i2c_writes[-1] == (0x25, 1, 0xF8)

    # Sleep path 1: App::do_sleep_expire (0x0CA2AC)
    i2c_writes.clear()
    e.reset_regs()
    e.run(0x000CA2AC, stop_addrs={0x000CA2B0})
    assert e.read8(flags_addr + 2) == 1 and i2c_writes[-1] == (0x25, 1, 0x18)
    i2c_writes.clear()
    e.reset_regs(); e.regs[0] = acc_mgr
    e.run(0x000C6A34)  # stays OFF while asleep
    assert i2c_writes[-1] == (0x25, 1, 0x18)

    # Wake restore (0x0CC198 -> chains to 0x099A18)
    ui = e.alloc(0x100)
    i2c_writes.clear()
    e.reset_regs(); e.regs[0] = ui
    e.run(0x000CC198, stop_addrs={0x000CC19C})
    assert e.read8(flags_addr + 2) == 0 and i2c_writes[-1] == (0x25, 1, 0xF8) and wake_notify_calls == [ui]

    # Sleep path 2: hal_deep_sleep (0x0CA11C)
    i2c_writes.clear()
    e.reset_regs()
    e.run(0x000CA11C, stop_addrs={0x000CA120})
    assert e.read8(flags_addr + 2) == 1 and i2c_writes[-1] == (0x25, 1, 0x18)

    assert fw_phy_calls["cnt"] == 0 and mutex_balance["cnt"] == 0
    e.assert_no_pp5022_ext_gpio()
    return True, [
        "PASS [Suite M2-4]: PCF50606 D2REGC1 (reg 0x25: 0x18/0x58/0xF8), PP5020 0x7000008C bits 2:3 + 0x6000D80C GPIOD[1:2], "
        "0x0C6A34 override (2->3), 0x0CA2AC/0x0CA11C sleep cutoff (0 uA), 0x0CC198 wake restore, and 0 FireWire PHY impact verified."
    ]


def _synth_pcm_bytes(frames: int = 256) -> bytes:
    buf = bytearray(frames * 4)
    for n in range(frames):
        t = n / 44100.0
        l_s = int(round(14000.0 * math.sin(2.0 * math.pi * 80.0 * t) + 7000.0 * math.sin(2.0 * math.pi * 1000.0 * t)))
        r_s = int(round(10000.0 * math.sin(2.0 * math.pi * 80.0 * t) + 9000.0 * math.sin(2.0 * math.pi * 10000.0 * t)))
        struct.pack_into("<hh", buf, n * 4, max(-32768, min(32767, l_s)), max(-32768, min(32767, r_s)))
    return bytes(buf)


def suite_m2_5_codec_and_cop_pipeline(
    m2_osos: bytes,
    syms_1g: dict[str, int],
) -> tuple[bool, list[str]]:
    e = _init_mini1g_emu(m2_osos)

    # 1. get_codec_drv (0x129944) selects WM8711_DRV (0x14503D8C) on board_id == 4
    e.reset_regs()
    e.run(0x00129944)
    assert e.regs[0] == 0x14503D8C

    # 2. Chained 0x146710 (bt_acc -> iem_audio -> real 0x157128) + real 0x13C4E4 shadow replay
    drv, i2c_writes = _setup_codec_i2c_harness(e)
    e.write8(syms_1g["g_bt_flags"] + 1, 1)               # Wheel Line-Out Vol ON
    e.write32(syms_1g["g_vol_limit_cap"], 0x80000000 | 160)  # raw_ceil = 80
    e.write32(syms_1g["g_iem_prefs_raw"], 0x00000201)     # curve=1, mono=0, bal=L 1.0 dB
    e.write16(0x10412A50, 2)                              # ADDR_SC_TRIM = +2 dB

    e.reset_regs(); e.regs[0], e.regs[1], e.regs[2], e.regs[3] = drv, 2, 100, 100
    e.run(0x00146710)
    assert e.read16(0x10390514) == 100
    assert e.read8(syms_1g["g_bt_flags"] + 3) == (0x80 | 100)
    assert (e.read32(syms_1g["g_bt_lo_cfg"]) & 0x80000000) != 0
    l_reg = e.read32(drv + 0x74)
    r_reg = e.read32(drv + 0x78)
    assert l_reg != r_reg and 47 <= l_reg <= 127 and 47 <= r_reg <= 127
    assert (2, 0x080 | l_reg) in i2c_writes and (3, 0x080 | r_reg) in i2c_writes
    assert e.read16(drv + 0x4C + 4) == (0x080 | l_reg) and e.read16(drv + 0x4C + 6) == (0x080 | r_reg)

    # Real 0x13C4E4(drv, 0) replays exact R2/R3 shadow halfwords over I2C
    i2c_writes.clear()
    e.reset_regs(); e.regs[0] = drv; e.regs[1] = 0
    e.run(0x0013C4E4)
    assert (2, 0x080 | l_reg) in i2c_writes and (3, 0x080 | r_reg) in i2c_writes

    # Strict mute at raw_vol=0 even under positive +4 dB trim
    e.write16(0x10412A50, 4)
    i2c_writes.clear()
    e.reset_regs(); e.regs[0], e.regs[1], e.regs[2], e.regs[3] = drv, 2, 0, 0
    e.run(0x00146710)
    assert e.read32(drv + 0x74) == 47 and e.read32(drv + 0x78) == 47
    assert i2c_writes == [(2, 0x180 | 47)] and e.read32(syms_1g["g_bt_lo_cfg"]) == 0x80000000

    # mode=0 passthrough reaches 0x146714 cleanly
    e.reset_regs(); e.regs[0], e.regs[1], e.regs[2], e.regs[3] = drv, 0, 10, 10
    e.run(0x00146710, stop_addrs={0x00146714})
    assert e.regs[15] == 0x00146714

    # 3. 0x13B4C0 (hw_tone_reset_outptrs_hook) & 0x14EB88 (hw_tone_output_stop_hook)
    e.write32(0x40017E8C, 0xDEADBEEF)
    e.write32(0x40017E88, 0xCAFEBABE)
    e.write32(syms_1g["g_tone_reset_seq"], 10)
    e.reset_regs()
    e.run(0x0013B4C0)
    assert e.read32(0x40017E8C) == 0 and e.read32(0x40017E88) == 0 and e.read32(syms_1g["g_tone_reset_seq"]) == 11

    e.reset_regs(); e.regs[0], e.regs[1], e.regs[2], e.regs[3] = 0x11, 0x22, 0x33, 0x44
    e.run(0x0014EB88, stop_addrs={0x0014EB8C})
    assert (e.regs[0], e.regs[1], e.regs[2], e.regs[3]) == (0x11, 0x22, 0x33, 0x44)
    assert e.read32(syms_1g["g_tone_reset_seq"]) == 12

    # 4. Bit-exact COP PCM parity against Mini 2G (0x1516F4 vs 0x151424)
    osos_2g = (ROOT / "build" / "mini2g_141_enhanced_osos.bin").read_bytes()
    syms_2g = _load_elf_symbols(ROOT / "build" / "enhanced_141.elf")
    src_pcm = _synth_pcm_bytes(256)

    def run_cop_pipeline(osos_bin: bytes, syms: dict[str, int], hook_addr: int, resume_addr: int, veneer_addr: int, mode: str) -> bytes:
        em = TracingARMv4TEmu(osos_bin) if hook_addr == 0x001516F4 else ARMv4TEmu(osos_bin)
        em._alloc_ptr = 0x14600000
        if hook_addr == 0x001516F4:
            em.write_bytes(0x10390004, osos_bin[0x315BF4 : 0x315BF4 + 0xD950])
            em.write32(0x10390294, 0x00040010)
        else:
            em.write_bytes(0x10390004, osos_bin[0x315DF4 : 0x315DF4 + 0xD910])
            em.write32(0x10390294, 0x00070010)

        for bss_sym, sz in (("g_tone_bank", 56), ("g_tone_state", 372)):
            for off in range(0, sz, 4):
                em.write32(syms[bss_sym] + off, 0)
        for s in ("g_tone_cfg", "g_tone_reset_seq", "g_iem_desired_cfg", "g_iem_hp_plugged", "g_bt_lo_cfg"):
            em.write32(syms[s], 0)
        em.write32(syms["g_bt_flags"], 0)

        prefs = em.alloc(0xC00)
        queue = em.alloc(0x100)
        pcm_buf = em.alloc(len(src_pcm))
        em.write_bytes(pcm_buf, src_pcm)
        em.write8(queue + 0x69, 0)
        em.write32(queue + 0x8C, 44100)
        em.write8(queue + 0x94, 2)
        em.write8(queue + 0x95, 16)
        em.write32(queue + 0xDC, pcm_buf)

        if mode == "tone_iem_stereo":
            em.write8(prefs + 0xB3D, 0x13); em.write8(prefs + 0xB3E, 0x09)
            em.reset_regs(); em.regs[0] = prefs; em.run(syms["hw_tone_sync_prefs"])
            em.write32(syms["g_iem_hp_plugged"], 0x80000001)
            em.write32(syms["g_iem_desired_cfg"], 0x00000503)
        elif mode == "tone_iem_mono":
            em.write8(prefs + 0xB3D, 0x13); em.write8(prefs + 0xB3E, 0x09)
            em.reset_regs(); em.regs[0] = prefs; em.run(syms["hw_tone_sync_prefs"])
            em.write32(syms["g_iem_hp_plugged"], 0x80000001)
            em.write32(syms["g_iem_desired_cfg"], 0x00010503)
        elif mode == "tone_bt_lo":
            em.write8(prefs + 0xB3D, 0x04); em.write8(prefs + 0xB3E, 0x00)
            em.reset_regs(); em.regs[0] = prefs; em.run(syms["hw_tone_sync_prefs"])
            em.write32(syms["g_iem_hp_plugged"], 0x80000000)
            em.write8(syms["g_bt_flags"] + 1, 1)
            em.reset_regs(); em.regs[0] = 64; em.run(syms["bt_acc_on_vol_change"])
        elif mode == "flat_iem":
            em.write32(syms["g_iem_hp_plugged"], 0x80000001)
            em.write32(syms["g_iem_desired_cfg"], 0x00000602)
        elif mode == "flat_bt":
            em.write32(syms["g_iem_hp_plugged"], 0x80000000)
            em.write8(syms["g_bt_flags"] + 1, 1)
            em.reset_regs(); em.regs[0] = 56; em.run(syms["bt_acc_on_vol_change"])
        elif mode == "unity":
            em.write32(syms["g_iem_hp_plugged"], 0x80000001)

        veneer_hit = {"n": 0}
        em.stubs[veneer_addr] = lambda m: (veneer_hit.__setitem__("n", veneer_hit["n"] + 1), None)[1]
        em.reset_regs()
        em.regs[0] = queue
        em.regs[4] = queue
        em.regs[5] = len(src_pcm)
        em.regs[14] = resume_addr
        em.run(hook_addr, stop_addrs={resume_addr})
        assert veneer_hit["n"] == 1
        return bytes(em.read8(pcm_buf + i) for i in range(len(src_pcm)))

    for mode in ("tone_iem_stereo", "tone_iem_mono", "tone_bt_lo", "flat_iem", "flat_bt", "unity"):
        out_1g = run_cop_pipeline(m2_osos, syms_1g, 0x001516F4, 0x001516F8, 0x00020810, mode)
        out_2g = run_cop_pipeline(osos_2g, syms_2g, 0x00151424, 0x00151428, 0x00020C90, mode)
        assert out_1g == out_2g, f"COP PCM mismatch vs Mini 2G in mode {mode}!"
        if mode == "unity":
            assert out_1g == src_pcm
        else:
            assert out_1g != src_pcm

    return True, [
        "PASS [Suite M2-5]: 0x129944()==0x14503D8C, chained 0x146710 + 0x13C4E4 R2/R3 shadow replay, "
        "0x13B4C0/0x14EB88 zeroing 0x40017E8C & 0x40017E88, and bit-exact 0x1516F4 vs 0x151424 COP PCM parity "
        "(6 modes) verified."
    ]


def main() -> int:
    m2_dir = b141.MINI1G_BUILD_DIR / "m2"
    m2_elf = m2_dir / "enhanced_141.elf"
    m2_osos_path = m2_dir / "mini1g_141_m2_osos.bin"
    m2_man_path = m2_dir / "build_manifest.json"
    if not (m2_elf.exists() and m2_osos_path.exists() and m2_man_path.exists()):
        print(
            "FAIL: Missing build/mini1g/m2 artifacts; build with "
            "--target mini1g --features gapless,volume_limit,about_battery,header_battery,jack_resume,hw_tone,iem_audio,bt_accessory first"
        )
        return 1

    m2_osos = m2_osos_path.read_bytes()
    m2_manifest = json.loads(m2_man_path.read_text(encoding="utf-8"))
    syms_1g = _load_elf_symbols(m2_elf)

    all_ok = True
    all_details: list[str] = []
    for fn in (
        lambda: suite_m2_1_static_iram_heap_permutations(m2_elf, m2_osos, m2_manifest),
        lambda: suite_m2_2_jack_resume_and_iem_hp(m2_osos, syms_1g),
        lambda: suite_m2_3_battery_and_power(m2_osos, syms_1g),
        lambda: suite_m2_4_bt_accessory(m2_osos, syms_1g),
        lambda: suite_m2_5_codec_and_cop_pipeline(m2_osos, syms_1g),
    ):
        ok, det = fn()
        all_ok = all_ok and ok
        all_details.extend(det)

    for line in all_details:
        print(line)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
