#!/usr/bin/env python3
"""Phase 22.5B verification suite (BP-1..BP-7):
1% PCF50606 curve interpolation, zero-I2C UI reads, 6-poll HDD blanker,
Q4 EMA & monotonic discharge ratchet, charging safeguards, single-truth sync,
and coupled ScriptVM + ARMv4TEmu Settings -> About auto-deduplication.
"""

from __future__ import annotations

import json
from pathlib import Path
import struct
import sys

from elftools.elf.elffile import ELFFile

TAG_STR = 0x53747220
TAG_PRID = 0x70724944
TAG_NONE = 0x4E6F6E65
TAG_UI32 = 0x55693332


def load_elf_symbols(elf_path: Path) -> dict[str, int]:
    with elf_path.open("rb") as f:
        symtab = ELFFile(f).get_section_by_name(".symtab")
        return {s.name: int(s["st_value"]) for s in symtab.iter_symbols() if s.name}


def read_cstr(emu, addr: int) -> bytes:
    out = bytearray()
    for i in range(64):
        b = emu.read8(addr + i)
        if b == 0:
            return bytes(out)
        out.append(b)
    raise AssertionError(f"Unterminated C string at 0x{addr:08X}")


def ref_q4_to_pct(q4: int, tbl: tuple[int, ...]) -> int:
    lo0 = tbl[0] << 4
    hi14 = tbl[14] << 4
    if lo0 == 0 or hi14 <= lo0 or q4 <= lo0:
        return 0
    if q4 >= hi14:
        return 100
    for k in range(14):
        lo = tbl[k] << 4
        hi = tbl[k + 1] << 4
        if q4 < hi:
            if hi <= lo:
                return (k * 100 + 7) // 14
            span = hi - lo
            pct = ((k * span + (q4 - lo)) * 100 + 7 * span) // (14 * span)
            return min(100, pct)
    return 100


def make_batt_emu(enhanced_osos: bytes, elf_path: Path, emu_cls):
    syms = load_elf_symbols(elf_path)
    for req_sym in ("g_batt_state", "batt_adc_q4_to_pct", "batt_pct_poll_sample", "batt_pct_get_current"):
        assert req_sym in syms, f"Missing {req_sym} symbol in ELF"
    assert "g_hb_state" not in syms, "Legacy g_hb_state symbol still present in ELF"

    tbl_raw = enhanced_osos[0x315B50:0x315B90]
    tbl_1g = struct.unpack_from("<15H", tbl_raw, 0x00)
    tbl_2g = struct.unpack_from("<15H", tbl_raw, 0x1E)
    assert tbl_1g == (282, 287, 305, 315, 319, 324, 331, 341, 351, 367, 388, 400, 423, 450, 472)
    assert tbl_2g == (287, 292, 312, 322, 325, 329, 335, 343, 358, 376, 393, 407, 422, 456, 475)

    emu = emu_cls(enhanced_osos)
    emu.write_bytes(0x103902A4, tbl_raw)

    ui = emu.alloc(0x1900)
    query = emu.alloc(0x100)
    prefs = emu.alloc(0xC00)
    settings = emu.alloc(0x100)
    bridge = emu.alloc(0x10)
    app = emu.alloc(0x140)
    top_node = emu.alloc(0x28)
    vm = emu.alloc(0x40)
    focus_view = emu.alloc(0x40)
    mgr = emu.alloc(0x20)
    mgr_vt = emu.alloc(0x20)
    ui_vt = emu.alloc(0x80)
    w334a = emu.alloc(0x80)
    w334b = emu.alloc(0x80)
    out_buf = emu.alloc(16)
    val_buf = emu.alloc(8)

    emu.write32(0x10419D18, app)
    emu.write32(ui + 0x00, ui_vt)
    emu.write32(ui + 0x1C, query)
    emu.write32(query + 0x00, prefs)
    emu.write8(ui + 0x18A1, 1)  # awake
    emu.write8(prefs + 0xB43, 1)
    emu.write32(settings + 0x58, bridge)
    emu.write32(bridge + 0x00, prefs)
    emu.write32(app + 0x18, ui)
    emu.write32(app + 0x104, top_node)
    emu.write8(app + 0x108, 0)
    emu.write32(top_node + 0x08, 0)
    emu.write32(vm + 0x24, focus_view)
    emu.write16(focus_view + 0x1C, 0)
    emu.write32(mgr + 0x00, mgr_vt)
    emu.write32(w334a + 0x14, mgr)
    emu.write32(w334a + 0x10, 0x334A)
    emu.write16(w334a + 0x1C, 0x334A)
    emu.write32(w334b + 0x14, mgr)
    emu.write32(w334b + 0x10, 0x334B)
    emu.write16(w334b + 0x1C, 0x334B)

    g_batt_addr = syms["g_batt_state"]
    emu.write_bytes(g_batt_addr, b"\x00" * 8)
    emu.write8(0x10419796, 0)

    st: dict[str, int] = {
        "hw_id": 0x00070000,
        "ext": 0,
        "charge": 0,
        "susp": 0,
        "hdd": 0,
        "adc": 393,
        "adc_err": 0,
        "adc_reads": 0,
    }
    notified: list[tuple[int, int, int]] = []
    calls: list[tuple] = []

    ui_notify_stub = 0x17000000
    mgr_get_stub = 0x17000010
    emu.write32(ui_vt + 0x48, (ui_notify_stub - ui_vt) & 0xFFFFFFFF)
    emu.write32(mgr_vt + 0x10, (mgr_get_stub - mgr_vt) & 0xFFFFFFFF)

    def _s_notify(e) -> None:
        notified.append((e.regs[0], e.regs[1], e.regs[2]))
        e.regs[0], e.regs[1], e.regs[2], e.regs[3], e.regs[12] = (
            0xDEAD0000, 0xDEAD0001, 0xDEAD0002, 0xDEAD0003, 0xDEAD000C
        )

    def _s_mgr_get(e) -> None:
        assert e.regs[1] == 0x3300, f"Unexpected service ID 0x{e.regs[1]:X}"
        e.regs[0] = ui

    def _s_adc_read(e) -> None:
        st["adc_reads"] += 1
        calls.append(("adc", e.regs[0], st["adc"], st["adc_err"]))
        if st["adc_err"] != 0:
            e.regs[0] = st["adc_err"]
            return
        e.write32(e.regs[0], st["adc"])
        e.regs[0] = 0

    hb_enabled = struct.unpack_from("<I", enhanced_osos, 0x03BEB4)[0] != 0xE92D4038

    def _trap_67140(e) -> None:
        if not hb_enabled and e.regs[14] == 0x0003BF44:  # untouched stock ROM when header_battery disabled
            e.regs[0] = 0
            return
        raise AssertionError(f"Forbidden call to 0x067140 (MediaUI::get_battery_step) from lr=0x{e.regs[14]:08X}")

    def _poison(name: str):
        def _trap(e) -> None:
            raise AssertionError(f"Forbidden call to {name} from lr=0x{e.regs[14]:08X}")
        return _trap

    emu.stubs[ui_notify_stub] = _s_notify
    emu.stubs[mgr_get_stub] = _s_mgr_get
    emu.stubs[0x1056F4] = lambda e: setattr(e, "regs", [st["hw_id"]] + e.regs[1:])
    emu.stubs[0x06B470] = lambda e: (calls.append(("hdd",)), setattr(e, "regs", [st["hdd"]] + e.regs[1:]))[1]
    emu.stubs[0x10600C] = _s_adc_read
    emu.stubs[0x06F26C] = lambda e: (calls.append(("ext", e.regs[0])), setattr(e, "regs", [st["ext"]] + e.regs[1:]))[1]
    emu.stubs[0x06F214] = lambda e: (calls.append(("charge", e.regs[0])), setattr(e, "regs", [st["charge"]] + e.regs[1:]))[1]
    emu.stubs[0x067160] = lambda e: setattr(e, "regs", [st["susp"]] + e.regs[1:])
    emu.stubs[0x06D27C] = lambda e: setattr(e, "regs", [app] + e.regs[1:])
    emu.stubs[0x06966C] = lambda e: setattr(e, "regs", [vm] + e.regs[1:])
    emu.stubs[0x0630AC] = lambda e: (calls.append(("set_view", e.regs[0], e.regs[1])), setattr(e, "regs", [0] + e.regs[1:]))[1]
    emu.stubs[0x01BBAC] = lambda e: (calls.append(("focus_view", e.regs[0], e.regs[1])), setattr(e, "regs", [0] + e.regs[1:]))[1]
    emu.stubs[0x069B2C] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
    emu.stubs[0x073898] = lambda e: setattr(e, "regs", [0x18000000 + e.regs[1]] + e.regs[1:])
    emu.stubs[0x0D9398] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
    emu.stubs[0x0C4358] = lambda e: (emu.write32(emu.read32(e.regs[0]) + 0xB34, e.regs[1]), None)[1]
    emu.stubs[0x067140] = _trap_67140
    emu.stubs[0x00014DCC] = _poison("0x00014DCC (ADS division)")

    def call_abi(pc: int, r0: int = 0, r1: int = 0, r2: int = 0, r3: int = 0) -> int:
        emu.reset_regs()
        saved = [0x99990000 + i for i in range(4, 12)]
        for i, v in enumerate(saved, start=4):
            emu.regs[i] = v
        sp0 = emu.regs[13]
        emu.regs[0], emu.regs[1], emu.regs[2], emu.regs[3] = r0, r1, r2, r3
        emu.run(pc)
        assert emu.regs[13] == sp0, f"0x{pc:06X} unbalanced sp"
        for i, v in enumerate(saved, start=4):
            assert emu.regs[i] == v, f"0x{pc:06X} clobbered r{i}"
        return emu.regs[0]

    def clear_state() -> None:
        emu.write_bytes(g_batt_addr, b"\x00" * 8)

    def read_state() -> tuple[int, int, int, int, int, int]:
        raw = bytes(emu.read8(g_batt_addr + i) for i in range(8))
        return struct.unpack("<HHBBBB", raw)

    def call_notify() -> list[tuple[int, int, int]]:
        notified.clear()
        call_abi(0x099D4C, ui)
        return list(notified)

    def call_media_get(tag: int, prop: int, out_arg: int) -> int:
        if out_arg:
            emu.write32(out_arg, 0xCAFEBABE)
        return call_abi(0x070FA8, ui, tag, prop, out_arg)

    def call_select(widget: int) -> int:
        return call_abi(0x03BEB4, widget)

    def call_settings_get(prop: int, tag: int) -> tuple[int, int]:
        emu.write32(out_buf, 0xCAFEBABE)
        rc = call_abi(0x06FEE0, settings, tag, prop, out_buf)
        return rc, emu.read32(out_buf)

    def call_settings_set(prop: int, tag: int, val: int) -> int:
        emu.write32(val_buf, val)
        return call_abi(0x0C5230, settings, tag, prop, val_buf)

    return emu, {
        "syms": syms,
        "g_batt": g_batt_addr,
        "tbl_1g": tbl_1g,
        "tbl_2g": tbl_2g,
        "ui": ui,
        "app": app,
        "top_node": top_node,
        "vm": vm,
        "focus_view": focus_view,
        "prefs": prefs,
        "settings": settings,
        "w334a": w334a,
        "w334b": w334b,
        "out_buf": out_buf,
        "st": st,
        "notified": notified,
        "calls": calls,
        "call_abi": call_abi,
        "clear_state": clear_state,
        "read_state": read_state,
        "call_notify": call_notify,
        "call_media_get": call_media_get,
        "call_select": call_select,
        "call_settings_get": call_settings_get,
        "call_settings_set": call_settings_set,
    }


def run_bp1_curve_interpolation(enhanced_osos: bytes, elf_path: Path, emu_cls) -> str:
    emu, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    fn_q4 = env["syms"]["batt_adc_q4_to_pct"]
    for label, hw_id, tbl in (
        ("Mini2G", 0x00070000, env["tbl_2g"]),
        ("Mini1G", 0x00040000, env["tbl_1g"]),
    ):
        env["st"]["hw_id"] = hw_id
        seen: set[int] = set()
        prev = -1
        for q4 in range((tbl[0] - 1) << 4, ((tbl[14] + 1) << 4) + 1):
            got = env["call_abi"](fn_q4, q4)
            exp = ref_q4_to_pct(q4, tbl)
            assert got == exp, f"{label} q4={q4}: got {got}, exp {exp}"
            assert got >= prev, f"{label} non-monotonic at q4={q4}: {got} < {prev}"
            prev = got
            seen.add(got)
        for q4 in (0, 1023 << 4, 0xFFFF):
            got = env["call_abi"](fn_q4, q4)
            exp = ref_q4_to_pct(q4, tbl)
            assert got == exp, f"{label} extreme q4={q4}: got {got}, exp {exp}"
            seen.add(got)
        assert seen == set(range(101)), f"{label} reached {len(seen)}/101 percentages"

    if "batt_pct_format_buf" in env["syms"]:
        fn_fmt = env["syms"]["batt_pct_format_buf"]
        buf = env["out_buf"]
        for pct in list(range(101)) + [101, 255]:
            env["call_abi"](fn_fmt, pct, buf)
            exp = f"{min(pct, 100)}%".encode("ascii")
            got = read_cstr(emu, buf)
            assert got == exp, f"format_buf({pct}): got {got!r}, exp {exp!r}"

    return "PASS: BP-1 exhaustive Q4 curve interpolation (101/101 values, 0 mismatches, strict monotonicity on Mini 2G & Mini 1G)."


def run_bp2_seed_zero_i2c_skip_guard(enhanced_osos: bytes, elf_path: Path, features: list[str], emu_cls) -> str:
    feat_set = set(features)
    emu, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    ui, prefs, out_buf, st = env["ui"], env["prefs"], env["out_buf"], env["st"]
    fn_poll = env["syms"]["batt_pct_poll_sample"]
    fn_skip = env["syms"].get("batt_pct_mark_skip_adc_once")

    # Cold boot immediate seed via 0x099D4C
    st.update(ext=0, charge=0, hdd=0, adc=393, adc_err=0, adc_reads=0)
    env["call_notify"]()
    assert st["adc_reads"] == 1, f"cold boot expected 1 ADC read, got {st['adc_reads']}"
    ema, _, seeded, disp, last_ext, _ = env["read_state"]()
    assert seeded == 1 and disp == 71 and ema == (393 << 4) and last_ext == 0

    # 10x repeated UI draws perform ZERO 0x10600C reads
    st["adc_reads"] = 0
    for _ in range(10):
        if "about_battery" in feat_set:
            emu.write_bytes(ui + 0x1520, b"\xAA" * 16)
            assert env["call_media_get"](TAG_STR, 0x6181, out_buf) == 1
            assert emu.read32(out_buf) == ui + 0x1520
            assert read_cstr(emu, ui + 0x1520) == b"71%"
        if "header_battery" in feat_set:
            emu.write_bytes(ui + 0x1520, b"\xAA" * 16)
            assert env["call_media_get"](TAG_STR, 0x61B1, out_buf) == 1
            assert read_cstr(emu, ui + 0x1520) == b"71%"
            assert env["call_select"](env["w334a"]) == 21
    assert st["adc_reads"] == 0, f"UI draws triggered {st['adc_reads']} ADC reads"

    # NULL out pointer & non-matching properties remain safe with 0 I2C reads
    for prop in ((0x6181,) if "about_battery" in feat_set else ()) + ((0x61B1,) if "header_battery" in feat_set else ()):
        emu.write_bytes(ui + 0x1520, b"\xAA" * 16)
        assert env["call_media_get"](TAG_STR, prop, 0) == 1
        assert 0 not in emu.ram and read_cstr(emu, ui + 0x1520) == b"71%"
        for t, p in ((TAG_STR, 0x3399), (TAG_UI32, prop)):
            emu.write_cstr(ui + 0x1520, "KEEP")
            assert env["call_media_get"](t, p, out_buf) == 0
            assert emu.read32(out_buf) == 0xCAFEBABE and read_cstr(emu, ui + 0x1520) == b"KEEP"
    assert st["adc_reads"] == 0

    # Settings 0x61B0 toggle triggers 0 I2C reads when already seeded
    if "header_battery" in feat_set:
        emu.write8(prefs + 0xB44, 0)
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x283F) == 1
        assert emu.read8(prefs + 0xB43) == 0 and emu.read8(prefs + 0xB44) == 1
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x27A1) == 1
        assert emu.read8(prefs + 0xB43) == 1
        assert st["adc_reads"] == 0, f"Settings toggle triggered {st['adc_reads']} ADC reads"

        # Safeguard B (via Settings toggle while unseeded)
        env["clear_state"]()
        st.update(ext=0, adc=393, adc_reads=0)
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x283F) == 1
        assert st["adc_reads"] == 1
        _, _, seeded, disp, _, flags_ho = env["read_state"]()
        assert seeded == 1 and disp == 71 and (flags_ho & 0x80) == 0
        emu.write8(prefs + 0xB43, 1)

    # Safeguard B direct (unseeded skip_adc_once never returns 0%)
    env["clear_state"]()
    if fn_skip is not None:
        env["call_abi"](fn_skip)
    else:
        emu.write8(env["g_batt"] + 7, 0x80)
    st.update(ext=0, adc=393, adc_reads=0)
    rc = env["call_abi"](fn_poll, ui, 0)
    assert rc == 71 and st["adc_reads"] == 1
    _, _, seeded, disp, last_ext, flags_ho = env["read_state"]()
    assert seeded == 1 and disp == 71 and last_ext == 0 and (flags_ho & 0x80) == 0

    # Safeguard B (seeded ext=0, then ext flips to 1 with skip_adc_once set -> resamples!)
    st.update(ext=1, charge=1, adc=456, adc_reads=0)
    if fn_skip is not None:
        env["call_abi"](fn_skip)
    else:
        emu.write8(env["g_batt"] + 7, 0x80)
    rc = env["call_abi"](fn_poll, ui, 0)
    assert st["adc_reads"] == 1 and rc > 71
    assert env["read_state"]()[4] == 1 and (env["read_state"]()[5] & 0x80) == 0

    # ADC error fallback: seeded keeps disp_pct (guarded < 88% on charge==3, 100% if >= 88%), unseeded returns 100 without seeding
    st.update(ext=0, charge=0, adc=393, adc_err=0, adc_reads=0)
    env["clear_state"]()
    assert env["call_abi"](fn_poll, ui, 0) == 71
    st["adc_err"] = 1
    assert env["call_abi"](fn_poll, ui, 0) == 71
    st.update(ext=1, charge=3)
    assert env["call_abi"](fn_poll, ui, 0) == 71  # < 88% transient guard keeps 71%
    env["clear_state"]()
    st.update(ext=0, charge=0, adc=456, adc_err=0)
    assert env["call_abi"](fn_poll, ui, 0) == 93
    st.update(ext=1, charge=3, adc_err=1)
    assert env["call_abi"](fn_poll, ui, 0) == 100
    env["clear_state"]()
    assert env["call_abi"](fn_poll, ui, 0) == 100
    assert env["read_state"]()[2] == 0

    return "PASS: BP-2 cold-boot seed, zero-I2C UI draws & Settings toggle, Safeguard B unseeded/edge guard, and I2C error fallback."


def run_bp3_hdd_blanker(enhanced_osos: bytes, elf_path: Path, emu_cls) -> str:
    _, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    st = env["st"]

    # Seed idle at 71%
    st.update(ext=0, charge=0, hdd=0, adc=393, adc_err=0, adc_reads=0)
    env["call_notify"]()
    assert st["adc_reads"] == 1 and env["read_state"]()[3] == 71

    # 6 ticks with HDD active: 0 ADC reads, holdoff 1..6, cached 71%
    st.update(hdd=1, adc=300, adc_reads=0)
    for tick in range(1, 7):
        env["call_notify"]()
        assert st["adc_reads"] == 0, f"HDD blanker tick {tick} read ADC"
        _, _, _, disp, _, flags_ho = env["read_state"]()
        assert disp == 71 and (flags_ho & 0x0F) == tick, f"tick={tick}: disp={disp}, ho={flags_ho}"

    # 7th consecutive HDD-active poll resumes sampling
    env["call_notify"]()
    assert st["adc_reads"] == 1
    assert env["read_state"]()[3] < 71

    # Spin-down resets holdoff -> next HDD active poll blanks again
    st["hdd"] = 0
    env["call_notify"]()
    assert (env["read_state"]()[5] & 0x0F) == 0
    st.update(hdd=1, adc_reads=0)
    env["call_notify"]()
    assert st["adc_reads"] == 0 and (env["read_state"]()[5] & 0x0F) == 1

    # Even while blanked, ext_bit==1 & charge_st==3 promotes to 100% with 0 ADC reads when disp_pct >= 88%
    env["clear_state"]()
    st.update(ext=1, charge=1, hdd=0, adc=456, adc_reads=0)
    env["call_notify"]()
    st.update(hdd=1, charge=3, adc_reads=0)
    env["call_notify"]()
    assert st["adc_reads"] == 0 and env["read_state"]()[3] == 100

    return "PASS: BP-3 6-tick Microdrive spin-up blanker (0 ADC reads ticks 1..6, resumes tick 7, resets on spin-down, top-off 100%)."


def run_bp4_ema_ratchet_resets(enhanced_osos: bytes, elf_path: Path, features: list[str], emu_cls) -> str:
    feat_set = set(features)
    emu, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    ui, st = env["ui"], env["st"]

    # Seed 393 -> ema_q4 = 6288, disp = 71
    st.update(ext=0, charge=0, hdd=0, adc=393, adc_err=0, adc_reads=0)
    env["call_notify"]()
    assert env["read_state"]()[0] == 6288 and env["read_state"]()[3] == 71

    # Downward Q4 EMA: step 1 at adc=376 -> (6288*3 + 6016)//4 = 6220 (70%)
    st["adc"] = 376
    env["call_notify"]()
    assert env["read_state"]()[0] == 6220 and env["read_state"]()[3] == 70
    for _ in range(32):
        env["call_notify"]()
    assert env["read_state"]()[0] == (376 << 4) and env["read_state"]()[3] == 64

    # Upward Q4 EMA convergence (+3 rounding) + strict monotonic discharge ratchet
    st["adc"] = 422
    for i in range(32):
        seq = env["call_notify"]()
        if "header_battery" in feat_set:
            assert seq == [], f"rebound emitted notification at step {i}: {seq}"
    assert env["read_state"]()[0] == (422 << 4), f"upward EMA deadband: {env['read_state']()[0]}"
    assert env["read_state"]()[3] == 64, "unplugged rebound leaked past ratchet"

    # Plug in then unplug: immediate surface-charge re-seed
    st.update(ext=1, charge=1, adc=456)
    env["call_notify"]()
    assert env["read_state"]()[4] == 1 and env["read_state"]()[3] > 64

    if "header_battery" in feat_set:
        st.update(ext=0, charge=0, adc=376)
        assert env["call_select"](env["w334a"]) == 21
        assert env["read_state"]()[0] == (376 << 4) and env["read_state"]()[3] == 64 and env["read_state"]()[4] == 0
        seq_unplug = env["call_notify"]()
        assert (ui, TAG_STR, 0x61B1) in seq_unplug
    else:
        st.update(ext=0, charge=0, adc=376)
        env["call_notify"]()
        assert env["read_state"]()[0] == (376 << 4) and env["read_state"]()[3] == 64 and env["read_state"]()[4] == 0

    # Deep-sleep wake reset (ui[0x18A1] == 0)
    st.update(ext=0, charge=0, adc=343)
    for _ in range(32):
        env["call_notify"]()
    assert env["read_state"]()[3] == 50
    emu.write8(ui + 0x18A1, 0)
    st["adc"] = 407
    env["call_notify"]()
    assert env["read_state"]()[0] == (407 << 4) and env["read_state"]()[3] == 79
    emu.write8(ui + 0x18A1, 1)

    return "PASS: BP-4 Q4 directional EMA convergence, strict unplugged ratchet, unplug surface-charge reset & sleep-wake reset."


def run_bp5_charging_safeguard_a(enhanced_osos: bytes, elf_path: Path, emu_cls) -> str:
    emu, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    st = env["st"]
    fn_q4 = env["syms"]["batt_adc_q4_to_pct"]

    # 1. Seed unplugged at 86%, then charge at adc=480 (> tbl[14]=475) -> capped at 99% while charge_st==1
    st.update(ext=0, charge=0, hdd=0, adc=422, adc_err=0)
    env["call_notify"]()
    assert env["read_state"]()[3] == 86
    st.update(ext=1, charge=1, adc=480)
    for _ in range(32):
        env["call_notify"]()
    ema = env["read_state"]()[0]
    assert env["call_abi"](fn_q4, ema) == 100
    assert env["read_state"]()[3] == 99, f"CV taper leaked 100%: {env['read_state']()[3]}"

    # 2. Cold-boot seed while actively charging at adc=480 -> capped at 99%
    env["clear_state"]()
    st.update(ext=1, charge=1, hdd=0, adc=480)
    env["call_notify"]()
    assert env["read_state"]()[3] == 99

    # 3. Charging non-decreasing ratchet across transient load dip
    env["clear_state"]()
    st.update(ext=1, charge=1, adc=422)
    env["call_notify"]()
    assert env["read_state"]()[3] == 86
    st["adc"] = 456
    for _ in range(10):
        env["call_notify"]()
    disp_high = env["read_state"]()[3]
    assert disp_high > 86
    st["adc"] = 358  # transient heavy load dip
    for _ in range(10):
        env["call_notify"]()
    assert env["read_state"]()[3] == disp_high, f"charging dipped {env['read_state']()[3]} < {disp_high}"

    # 4. Charge termination (charge_st == 3) promotes cleanly to 100%
    st.update(ext=1, charge=3, adc=456)
    env["call_notify"]()
    assert env["read_state"]()[3] == 100

    # 5. External idle (charge_st == 0) allows 100% without 99% active-charge cap
    env["clear_state"]()
    st.update(ext=1, charge=0, adc=480)
    env["call_notify"]()
    assert env["read_state"]()[3] == 100

    # 6. Mini 2G (hw_ver==7) GPIO truth: ext=0,charge=1 is active charging; ext=0,charge=3 is UNPLUGGED!
    env["clear_state"]()
    st.update(ext=0, charge=1, hdd=0, adc=480)
    env["call_notify"]()
    assert env["read_state"]()[3] == 99 and env["read_state"]()[4] == 1
    env["clear_state"]()
    st.update(ext=0, charge=3, hdd=0, adc=393)
    env["call_notify"]()
    assert env["read_state"]()[3] == 71 and env["read_state"]()[4] == 0

    # 7. Seeded < 88% USB plug-in transient guard + cold-boot full at >= 88%
    env["clear_state"]()
    st.update(ext=0, charge=3, hdd=0, adc=378)  # 65% unplugged (Mini 2G truth)
    env["call_notify"]()
    assert env["read_state"]()[3] == 65 and env["read_state"]()[4] == 0
    # USB attach transient: ext=1, charge_st=3 while ADC=388 (~69% < 88%) -> must downgrade to cs=1, never 100%!
    st.update(ext=1, charge=3, hdd=0, adc=388)
    env["call_notify"]()
    assert env["read_state"]()[3] < 88 and env["read_state"]()[4] == 1, f"transient snapped to {env['read_state']()[3]}%"
    out_e = env["out_buf"]
    out_c = env["out_buf"] + 4
    env["call_abi"](env["syms"]["batt_pct_get_state"], env["ui"], out_e, out_c)
    assert emu.read32(out_e) == 1 and emu.read32(out_c) == 1
    if "header_battery_select" in env["syms"]:
        assert env["call_select"](env["w334a"]) == 22  # [Bolt], NOT [Plug]!
    # Cold-boot already plugged in & full (!seeded, ext=1, charge=3, adc=456 >= 88%) -> 100% [Plug]
    env["clear_state"]()
    st.update(ext=1, charge=3, hdd=0, adc=456)
    env["call_notify"]()
    assert env["read_state"]()[3] == 100 and env["read_state"]()[4] == 1
    if "header_battery_select" in env["syms"]:
        assert env["call_select"](env["w334a"]) == 23

    return "PASS: BP-5 Safeguard A (99% CV-taper cap, charge ratchet, <88% USB transient guard, Mini 2G unplugged charge=3 truth, & cold-boot 100%)."


def run_bp6_parity_and_modes(
    enhanced_osos: bytes,
    elf_path: Path,
    features: list[str],
    emu_cls,
    *,
    word_fn,
    pixo_loc_fn,
    pixo_root: int,
    check_about: bool = True,
    check_header: bool = True,
) -> str:
    feat_set = set(features)
    emu, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    ui, prefs, settings, out_buf, st = env["ui"], env["prefs"], env["settings"], env["out_buf"], env["st"]
    parts: list[str] = []

    # Parity across all states when both features enabled
    if "about_battery" in feat_set and "header_battery" in feat_set:
        def assert_sync(exp_s: bytes, label: str) -> None:
            st["adc_reads"] = 0
            assert env["call_media_get"](TAG_STR, 0x6181, out_buf) == 1
            s_ab = read_cstr(emu, emu.read32(out_buf))
            assert env["call_media_get"](TAG_STR, 0x61B1, out_buf) == 1
            s_hb = read_cstr(emu, emu.read32(out_buf))
            assert s_ab == s_hb == exp_s, f"parity {label}: 0x6181={s_ab!r}, 0x61B1={s_hb!r}, exp={exp_s!r}"
            assert st["adc_reads"] == 0

        st.update(ext=0, charge=0, hdd=0, adc=393)
        env["call_notify"]()
        assert_sync(b"71%", "seed")
        st["adc"] = 376
        env["call_notify"]()
        assert_sync(b"70%", "discharge")
        st["adc"] = 422
        env["call_notify"]()
        assert_sync(b"70%", "ratchet")
        st.update(ext=1, charge=1, adc=480)
        for _ in range(32):
            env["call_notify"]()
        assert_sync(b"99%", "cv_taper")
        st["adc"] = 358
        for _ in range(6):
            env["call_notify"]()
        assert_sync(b"99%", "charge_dip")
        st["charge"] = 3
        env["call_notify"]()
        assert_sync(b"100%", "topoff")
        st.update(ext=0, charge=0, adc=407)
        env["call_notify"]()
        assert_sync(b"79%", "unplug")
        emu.write8(ui + 0x18A1, 0)
        st["adc"] = 343
        env["call_notify"]()
        emu.write8(ui + 0x18A1, 1)
        assert_sync(b"50%", "wake")
        parts.append("0x6181==0x61B1 parity(8 states)")

    if check_about and "about_battery" in feat_set:
        st.update(ext=0, charge=0, hdd=0, adc=393, adc_reads=0)
        for diag_flag, tail_seq in ((0, []), (1, [(ui, TAG_STR, 0x3349)])):
            env["clear_state"]()
            st["adc_reads"] = 0
            emu.write8(0x10419796, diag_flag)
            seq = env["call_notify"]()
            exp_seq = [(ui, TAG_NONE, 0x334A), (ui, TAG_NONE, 0x334B), (ui, TAG_STR, 0x334B)]
            if "header_battery" in feat_set:
                exp_seq.append((ui, TAG_STR, 0x61B1))
            exp_seq.append((ui, TAG_STR, 0x6181))
            exp_seq.extend(tail_seq)
            assert seq == exp_seq, f"notify diag={diag_flag}: got {seq}, exp {exp_seq}"
            assert st["adc_reads"] == 1
        emu.write8(0x10419796, 0)
        parts.append("about_notify(diag=0/1)")

    if check_header and "header_battery" in feat_set:
        # 1. With prefs[0xB43]==1 (Battery %: On):
        #    unplugged (incl. Mini 2G ext=0,charge=3) -> 21 ([Battery] XX%),
        #    charging -> 22 ([Bolt] XX%),
        #    charged (ext==1 & charge_st==2/3 at >=88%, or ext==1 & pct==100) -> 23 ([Plug] 100%),
        #    fault -> 3, critical -> 20.
        emu.write8(prefs + 0xB43, 1)
        for chg_u in (0, 3):
            env["clear_state"]()
            st.update(ext=0, susp=0, charge=chg_u, adc=393)
            env["call_notify"]()
            out_e, out_c = out_buf, out_buf + 4
            env["call_abi"](env["syms"]["batt_pct_get_state"], ui, out_e, out_c)
            assert emu.read32(out_e) == 0 and emu.read32(out_c) == 0
            assert env["read_state"]()[3] == 71
            assert env["call_select"](env["w334a"]) == 21

        for ext_p, charge, exp_b in ((1, 1, 0), (0, 1, 0)):
            st.update(ext=ext_p, susp=0, charge=charge, adc=456)
            env["call_notify"]()
            assert env["call_select"](env["w334a"]) == 22, f"charging ({ext_p},{charge}) != 22"
            assert env["call_select"](env["w334b"]) == exp_b

        for ext_p, charge, adc_v, exp_b in ((1, 3, 456, 2), (1, 2, 456, 1), (1, 0, 480, 0)):
            if charge == 0:
                env["clear_state"]()
            st.update(ext=ext_p, susp=0, charge=charge, adc=adc_v)
            env["call_notify"]()
            assert env["call_select"](env["w334a"]) == 23, f"charged ({ext_p},{charge}) != 23"
            assert env["call_select"](env["w334b"]) == exp_b

        for ext_p, charge in ((1, 0), (0, 1)):
            st.update(ext=ext_p, susp=1, charge=charge, adc=456)
            assert env["call_select"](env["w334a"]) == 3
            assert env["call_select"](env["w334b"]) == 3

        st.update(ext=0, susp=0, charge=0)
        emu.write8(0x10419796, 1)
        assert env["call_select"](env["w334a"]) == 20
        emu.write8(0x10419796, 0)

        # 1b. 0x0DA800 (header_battery_update_all) evaluates 0x03BEB4 per widget
        vec_slots = emu.alloc(8)
        emu.write32(vec_slots + 0, env["w334a"])
        emu.write32(vec_slots + 4, env["w334b"])
        emu.write32(0x1041F134 + 4, 2)
        upd_calls: list[tuple[int, int]] = []
        emu.stubs[0x060514] = lambda e: setattr(e, "regs", [vec_slots + 4 * e.regs[1]] + e.regs[1:])
        emu.stubs[0x0C94C8] = lambda e: (upd_calls.append((e.regs[0], e.regs[1])), setattr(e, "regs", [0] + e.regs[1:]))[1]

        emu.write8(prefs + 0xB43, 1)
        for ext_v, chg_v, adc_v, exp_a, exp_b in ((1, 1, 456, 22, 0), (1, 3, 456, 23, 2), (0, 3, 393, 21, 15)):
            upd_calls.clear()
            env["clear_state"]()
            st.update(ext=ext_v, susp=0, charge=chg_v, adc=adc_v)
            env["call_notify"]()
            env["call_abi"](0x0DA800, env["w334a"])
            assert upd_calls == [(env["w334a"], exp_a), (env["w334b"], exp_b)], (
                f"0x0DA800 ({ext_v},{chg_v}): got {upd_calls}, exp [(w334a,{exp_a}), (w334b,{exp_b})]"
            )

        # 2. With prefs[0xB43]==0 (Battery %: Off): stock 0..3 external + 4..19 unplugged (incl. ext=0,charge=3)
        emu.write8(prefs + 0xB43, 0)
        for ext_p, susp, charge, exp_idx in (
            (1, 0, 1, 0),
            (1, 0, 2, 1),
            (1, 0, 3, 2),
            (1, 1, 0, 3),
            (0, 0, 1, 0),
        ):
            env["clear_state"]()
            st.update(ext=ext_p, susp=susp, charge=charge, adc=456)
            assert env["call_select"](env["w334a"]) == exp_idx
            assert env["call_select"](env["w334b"]) == exp_idx
        env["clear_state"]()
        st.update(ext=0, susp=0, charge=3, adc=393)
        env["call_notify"]()
        assert env["call_select"](env["w334a"]) == 4 + ((71 * 15 + 50) // 100) == 15
        st.update(ext=0, susp=0, charge=0, adc_reads=0)
        for p in range(101):
            emu.write_bytes(env["g_batt"], struct.pack("<HHBBBB", 393 << 4, 0, 1, p, 0, 0))
            got_idx = env["call_select"](env["w334a"])
            exp_idx = 4 + ((p * 15 + 50) // 100)
            assert got_idx == exp_idx, f"BMap Off pct={p}: got {got_idx}, exp {exp_idx}"
        assert st["adc_reads"] == 0

        # 3. last_sig dirty-rect gate ((en<<10)|(charge<<8)|(ext<<7)|pct) & charge 1->3 transition
        env["clear_state"]()
        emu.write8(prefs + 0xB43, 1)
        st.update(ext=0, charge=0, hdd=0, adc=393)
        seq1 = env["call_notify"]()
        assert (ui, TAG_STR, 0x61B1) in seq1
        assert env["read_state"]()[1] == 1 + ((1 << 10) | (0 << 8) | (0 << 7) | 71) == 1096
        assert env["call_notify"]() == []
        st["adc"] = 376  # 71% -> 70% (sig 1096 -> 1095)
        seq2 = env["call_notify"]()
        assert (ui, TAG_STR, 0x61B1) in seq2 and env["read_state"]()[1] == 1095

        env["clear_state"]()
        st.update(ext=1, charge=1, hdd=0, adc=472)  # USB 99% -> charge 1
        seq_chg1 = env["call_notify"]()
        assert (ui, TAG_NONE, 0x334A) in seq_chg1 and (ui, TAG_STR, 0x61B1) in seq_chg1
        st.update(ext=1, charge=3, hdd=0, adc=456)  # 99% charge=1 -> 100% charge=3
        seq_chg3 = env["call_notify"]()
        assert (ui, TAG_NONE, 0x334A) in seq_chg3 and (ui, TAG_STR, 0x61B1) in seq_chg3

        # Settings get/set & 0x0992B0 dirty flag
        env["clear_state"]()
        st.update(ext=0, charge=0, adc=393)
        env["call_notify"]()
        rc, p = env["call_settings_get"](0x61B0, TAG_PRID)
        assert rc == 1 and emu.read16(p) == 0x27A1
        rc, s = env["call_settings_get"](0x61B0, TAG_STR)
        assert rc == 1 and (s - 0x18000000) == 0x27A1

        emu.write8(prefs + 0xB44, 0)
        env["notified"].clear()
        st["adc_reads"] = 0
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x283F) == 1
        assert st["adc_reads"] == 0
        assert emu.read8(prefs + 0xB43) == 0 and emu.read8(prefs + 0xB44) == 1
        assert (ui, TAG_NONE, 0x334A) in env["notified"]
        assert (ui, TAG_STR, 0x61B1) not in env["notified"]
        assert env["call_select"](env["w334a"]) == 4 + ((71 * 15 + 50) // 100)  # 15

        emu.write8(prefs + 0xB44, 0)
        env["notified"].clear()
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x27A1) == 1
        assert emu.read8(prefs + 0xB43) == 1 and emu.read8(prefs + 0xB44) == 1
        assert (ui, TAG_STR, 0x61B1) in env["notified"]
        assert env["call_select"](env["w334a"]) == 21

        emu.write8(prefs + 0xB44, 0)
        env["notified"].clear()
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x27A1) == 1
        assert emu.read8(prefs + 0xB44) == 0 and env["notified"] == []
        assert env["call_settings_set"](0x61B0, TAG_PRID, 0x9999) == 0
        assert env["call_settings_set"](0x61B0, TAG_STR, 0x283F) == 0

        # Downstream Settings chains
        chained = []
        if "skip_guard" in feat_set:
            chained.append("skip_guard:0x6178")
            emu.write8(prefs + 0xB41, 2)
            rc, p = env["call_settings_get"](0x6178, TAG_PRID)
            assert rc == 1 and emu.read16(p) == 0x617B
            assert env["call_settings_set"](0x6178, TAG_PRID, 0x283F) == 1 and emu.read8(prefs + 0xB41) == 3
        if "media_actions" in feat_set:
            chained.append("repeat_one:0x6168")
            emu.write8(settings + 0x1D, 0)
            emu.write32(prefs + 0x1C, 0)
            assert env["call_settings_set"](0x6168, TAG_PRID, 0x283F) == 1 and emu.read8(settings + 0x1D) == 1
        if "alarm_light" in feat_set:
            chained.append("alarm_light:0x6150")
            emu.write32(prefs + 0xB34, 0)
            assert env["call_settings_set"](0x6150, TAG_PRID, 0x283F) == 1 and emu.read32(prefs + 0xB34) == 0x01000000
        assert env["call_settings_get"](0x9999, TAG_PRID)[0] == 0
        assert env["call_settings_set"](0x9999, TAG_PRID, 0x283F) == 0

        # Native 0x077338 Str 0x61B0 lookup
        locales = pixo_loc_fn(enhanced_osos)
        size_out = emu.alloc(4)

        def make_rf(root_addr: int, block_size: int) -> int:
            rf = emu.alloc(20)
            emu.write32(rf + 0x00, root_addr)
            emu.write32(rf + 0x04, block_size)
            emu.write32(rf + 0x08, root_addr + word_fn(enhanced_osos, root_addr + 4))
            emu.write32(rf + 0x0C, word_fn(enhanced_osos, root_addr + 8))
            emu.write32(rf + 0x10, root_addr + 12)
            return rf

        def lookup(rf: int, key: int) -> tuple[int, int]:
            emu.write32(size_out, 0xDEADDEAD)
            rc_l = env["call_abi"](0x077338, rf, TAG_STR, key, size_out)
            return rc_l, emu.read32(size_out)

        p_m, sz_m = lookup(make_rf(pixo_root, 0x26E80), 0x61B0)
        assert p_m and sz_m == 10 and read_cstr(emu, p_m) == b"Battery %"
        p_nl, sz_nl = lookup(make_rf(locales["nlNL"]["root"], locales["nlNL"]["size"]), 0x61B0)
        assert p_nl == 0 and sz_nl == 0
        hb_loc_exp = (
            ("esES", "% bater\u00eda".encode("utf-8")),
            ("deDE", b"Batterie %"),
            ("frFR", b"% batterie"),
            ("itIT", b"% batt."),
        )
        if "i18n" in feat_set:
            for lcode, exp_b in hb_loc_exp:
                p_loc, sz_loc = lookup(make_rf(locales[lcode]["root"], locales[lcode]["size"]), 0x61B0)
                assert p_loc and sz_loc == len(exp_b) + 1 and read_cstr(emu, p_loc) == exp_b, (
                    f"{lcode} 0x61B0 mismatch: ptr=0x{p_loc:X} sz={sz_loc}"
                )
        else:
            for lcode, _ in hb_loc_exp:
                p_loc, sz_loc = lookup(make_rf(locales[lcode]["root"], locales[lcode]["size"]), 0x61B0)
                assert p_loc == 0 and sz_loc == 0, f"{lcode} leaked 0x61B0 when i18n disabled"
        parts.append(f"header(0x03BEB4+0x0DA800 0..3/20/4..19/21..23, sig=1096/charge_1->3, 0x61B0, chains={chained}, 0x077338)")

    return "PASS: BP-6 " + " & ".join(parts) + "."


def run_bp7_about_dedup(
    enhanced_osos: bytes,
    elf_path: Path,
    emu_cls,
    *,
    word_fn,
    pixo_dir_fn,
    parse_tcmd_fn,
) -> str:
    emu, env = make_batt_emu(enhanced_osos, elf_path, emu_cls)
    groups = pixo_dir_fn(enhanced_osos)
    t_off, t_sz = groups["TCmd"][2][0x2380]
    _, _, _, _, _, funcs, _ = parse_tcmd_fn(enhanced_osos[t_off : t_off + t_sz])
    weiv = groups["View"][2]

    vm_state: dict[str, object] = {
        "header_view": 0,
        "active_view": 0,
        "focus_view": 0,
        "top_screen": 1755,
        "g2236": 0,
        "g2237": 0,
        "events": [],
    }

    def run_vm(atom: int, *args: int) -> int:
        argc, _, max_stk, raw_code = funcs[atom]
        code = raw_code.rstrip(b"\x00")
        assert len(args) == argc
        stk: list[int] = []
        pc = 0
        while pc < len(code):
            op = code[pc]
            if op == 0x02:
                stk.pop()
                pc += 1
            elif op == 0x05:
                return stk.pop()
            elif op == 0x07:
                off = struct.unpack_from(">h", code, pc + 1)[0]
                pc += 3 if stk.pop() else off
            elif op == 0x12:
                b = stk.pop()
                a = stk.pop()
                stk.append(1 if a == b else 0)
                pc += 1
            elif op == 0x20:
                stk.append(0 if stk.pop() else 1)
                pc += 1
            elif op == 0x35:
                sel = struct.unpack_from(">H", code, pc + 1)[0]
                obj = stk.pop()
                stk.append(("method", obj, sel))
                pc += 3
            elif op == 0x39:
                stk.append(("frame",))
                pc += 1
            elif op == 0x3A:
                n = struct.unpack_from(">H", code, pc + 1)[0]
                cargs = [stk.pop() for _ in range(n)][::-1]
                frm = stk.pop()
                assert frm == ("frame",)
                fn = stk.pop()
                res = 0
                if isinstance(fn, tuple) and fn[0] == "method":
                    _, owner, sel = fn
                    if owner == 0x8AA:
                        if sel == 0x88:
                            vm_state["header_view"] = int(cargs[0])
                        elif sel == 0x96:
                            vm_state["focus_view"] = int(cargs[0])
                    elif owner == 0x8C6 and sel == 0x13F:
                        rc, ptr = env["call_settings_get"](int(cargs[0]), TAG_PRID)
                        assert rc == 1
                        res = emu.read16(ptr)
                    elif owner == 0x8B9 and sel == 0x12A:
                        res = env["call_abi"](0x06F26C, env["ui"])
                    elif owner == 0x8B9 and sel == 0x120:
                        vm_state["events"].append(("set_dock", int(cargs[0])))
                    elif owner == 0x8A9 and sel in (0x7E, 0x7F):
                        res = 1 if int(cargs[0]) == int(vm_state["top_screen"]) else 0
                    elif owner == 0x8B8:
                        vm_state["events"].append(("call_8B8", sel))
                else:
                    sym = int(fn)
                    if sym == 1718:
                        vm_state["active_view"] = int(cargs[0])
                    elif sym == 1720:
                        tgt = int(cargs[0])
                        vm_state["events"].append(("atom_1720", tgt))
                        run_vm(tgt, 0)
                    elif sym == 1856:
                        vm_state["events"].append(("show_charging",))
                    elif sym in (1836, 1852, 1857, 1860):
                        vm_state["events"].append(("stock_helper", sym))
                    elif sym in funcs:
                        res = run_vm(sym, *cargs)
                stk.append(res)
                pc += 3
            elif op == 0x3B:
                sym_id = struct.unpack_from(">H", code, pc + 1)[0]
                if sym_id == 2236:
                    stk.append(int(vm_state["g2236"]))
                elif sym_id == 2237:
                    stk.append(int(vm_state["g2237"]))
                else:
                    stk.append(sym_id)
                pc += 3
            elif op == 0x42:
                stk.append(0)
                pc += 1
            elif op == 0x43:
                stk.append(1)
                pc += 1
            elif op == 0x58:
                stk.append(struct.unpack_from(">H", code, pc + 1)[0])
                pc += 3
            else:
                raise AssertionError(f"Unsupported ScriptVM opcode 0x{op:02X} in atom {atom}")
            assert len(stk) <= max_stk, f"ScriptVM stack overflow in atom {atom}"
        raise AssertionError(f"ScriptVM fell off end of atom {atom}")

    # Clean About de-duplication:
    #   Battery %: On  (prefs[0xB43]==1) -> ALWAYS 0x61B2/0x61B5 (13 children, Battery row hidden)
    #   Battery %: Off (prefs[0xB43]==0) -> ALWAYS 0x2630/0x2633 (15 children, Battery row shown)
    for bat_on, ext_p, chg_p, exp_top, exp_focus, exp_children in (
        (1, 0, 0, 0x61B2, 0x61B5, 13),
        (1, 0, 3, 0x61B2, 0x61B5, 13),
        (1, 1, 0, 0x61B2, 0x61B5, 13),
        (1, 1, 1, 0x61B2, 0x61B5, 13),
        (1, 1, 3, 0x61B2, 0x61B5, 13),
        (0, 0, 0, 0x2630, 0x2633, 15),
        (0, 0, 3, 0x2630, 0x2633, 15),
        (0, 1, 0, 0x2630, 0x2633, 15),
        (0, 1, 1, 0x2630, 0x2633, 15),
        (0, 1, 3, 0x2630, 0x2633, 15),
    ):
        emu.write8(env["prefs"] + 0xB43, bat_on)
        env["st"]["ext"] = ext_p
        env["st"]["charge"] = chg_p
        assert run_vm(1755, 0) == 1
        assert vm_state["header_view"] == 0x261D
        assert vm_state["active_view"] == exp_top and vm_state["focus_view"] == exp_focus
        assert word_fn(enhanced_osos, weiv[exp_focus][0]) == exp_children

    env["st"]["charge"] = 0
    for bat_on, exp_top, exp_focus in ((1, 0x61B2, 0x61B5), (0, 0x2630, 0x2633)):
        emu.write8(env["prefs"] + 0xB43, bat_on)
        for aid, new_ext in ((1825, 1), (1826, 0), (1830, 1), (1831, 0)):
            env["st"]["ext"] = new_ext
            vm_state["g2236"] = 1 if aid in (1825, 1830) else 0
            vm_state["g2237"] = 1 if aid in (1825, 1826, 1831) else 0
            vm_state["top_screen"] = 1755
            vm_state["events"].clear()
            assert run_vm(aid, 0) == 0
            assert ("atom_1720", 1755) in vm_state["events"]
            assert vm_state["active_view"] == exp_top and vm_state["focus_view"] == exp_focus

            vm_state["top_screen"] = 1734
            vm_state["events"].clear()
            assert run_vm(aid, 0) == 0
            assert ("atom_1720", 1755) not in vm_state["events"]

    # Live scroll-safe About sync on 0x099DB8 (header_battery_sync_about) with tagged 0x1B6E ((1755<<2)|2):
    #   Battery %: Off (0) -> swaps 0x61B5 -> 0x2630/0x2633; preserves scroll when already 0x2633.
    #   Battery %: On  (1) -> swaps 0x2633 -> 0x61B2/0x61B5 even while charging; preserves scroll when 0x61B5.
    #   Untagged 1755 -> ignored.
    app, top_node, vm, focus_view = env["app"], env["top_node"], env["vm"], env["focus_view"]
    emu.write8(app + 0x108, 0)
    emu.write32(top_node + 0x08, (1755 << 2) | 2)  # 0x1B6E tagged ScriptVM symbol
    emu.write8(env["prefs"] + 0xB43, 0)
    emu.write16(focus_view + 0x1C, 0x61B5)
    env["clear_state"]()
    env["calls"].clear()
    env["st"].update(ext=0, charge=0, hdd=0, adc=393)
    env["call_notify"]()
    assert ("set_view", vm, 0x2630) in env["calls"] and ("focus_view", vm, 0x2633) in env["calls"]

    emu.write16(focus_view + 0x1C, 0x2633)
    env["calls"].clear()
    env["st"].update(ext=1, charge=1, adc=456)
    seq_same = env["call_notify"]()
    assert (env["ui"], TAG_STR, 0x6181) in seq_same
    assert not any(c[0] in ("set_view", "focus_view") for c in env["calls"])

    emu.write8(env["prefs"] + 0xB43, 1)
    env["calls"].clear()
    env["st"].update(ext=1, charge=1, adc=458)
    env["call_notify"]()
    assert ("set_view", vm, 0x61B2) in env["calls"] and ("focus_view", vm, 0x61B5) in env["calls"]

    emu.write16(focus_view + 0x1C, 0x61B5)
    env["calls"].clear()
    env["st"].update(ext=0, charge=3, adc=393)
    env["call_notify"]()
    assert not any(c[0] in ("set_view", "focus_view") for c in env["calls"])

    emu.write32(top_node + 0x08, 1755)  # untagged -> must NOT trigger swap
    emu.write16(focus_view + 0x1C, 0x2633)
    env["calls"].clear()
    env["st"].update(ext=0, charge=0, adc=376)
    env["call_notify"]()
    assert not any(c[0] in ("set_view", "focus_view") for c in env["calls"])

    return (
        "PASS: BP-7 coupled ScriptVM + ARMv4TEmu About dedup "
        "(Battery %=On->0x61B2/0x61B5 13ch across all power states, Off->0x2630/0x2633 15ch, "
        "tagged 0x1B6E sync on 0x099DB8, & Atoms 1825/1826/1830/1831)."
    )


def verify_about_battery(enhanced_osos: bytes, elf_path: Path, features: list[str], *, emu_cls) -> tuple[bool, list[str]]:
    details: list[str] = []
    ok = True
    for fn in (
        lambda: run_bp1_curve_interpolation(enhanced_osos, elf_path, emu_cls),
        lambda: run_bp2_seed_zero_i2c_skip_guard(enhanced_osos, elf_path, features, emu_cls),
        lambda: run_bp3_hdd_blanker(enhanced_osos, elf_path, emu_cls),
        lambda: run_bp4_ema_ratchet_resets(enhanced_osos, elf_path, features, emu_cls),
        lambda: run_bp5_charging_safeguard_a(enhanced_osos, elf_path, emu_cls),
        lambda: run_bp6_parity_and_modes(
            enhanced_osos, elf_path, features, emu_cls,
            word_fn=None, pixo_loc_fn=None, pixo_root=0,
            check_about=True, check_header=False,
        ),
    ):
        try:
            details.append(fn())
        except (AssertionError, RuntimeError) as exc:
            ok = False
            details.append(f"FAIL: about_battery precision check: {exc}")
    return ok, details


def verify_header_battery(
    enhanced_osos: bytes,
    elf_path: Path,
    features: list[str],
    *,
    emu_cls,
    word_fn,
    pixo_dir_fn,
    pixo_loc_fn,
    parse_tcmd_fn,
    pixo_root: int,
) -> tuple[bool, list[str]]:
    feat_set = set(features)
    details: list[str] = []
    ok = True
    checks = []
    if "about_battery" not in feat_set:
        checks.extend([
            lambda: run_bp1_curve_interpolation(enhanced_osos, elf_path, emu_cls),
            lambda: run_bp2_seed_zero_i2c_skip_guard(enhanced_osos, elf_path, features, emu_cls),
            lambda: run_bp3_hdd_blanker(enhanced_osos, elf_path, emu_cls),
            lambda: run_bp4_ema_ratchet_resets(enhanced_osos, elf_path, features, emu_cls),
            lambda: run_bp5_charging_safeguard_a(enhanced_osos, elf_path, emu_cls),
        ])
    checks.append(
        lambda: run_bp6_parity_and_modes(
            enhanced_osos, elf_path, features, emu_cls,
            word_fn=word_fn, pixo_loc_fn=pixo_loc_fn, pixo_root=pixo_root,
            check_about=False, check_header=True,
        )
    )
    if "about_battery" in feat_set:
        checks.append(
            lambda: run_bp7_about_dedup(
                enhanced_osos, elf_path, emu_cls,
                word_fn=word_fn, pixo_dir_fn=pixo_dir_fn, parse_tcmd_fn=parse_tcmd_fn,
            )
        )
    for fn in checks:
        try:
            details.append(fn())
        except (AssertionError, RuntimeError) as exc:
            ok = False
            details.append(f"FAIL: header_battery precision check: {exc}")
    return ok, details


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root / "scripts"))
    import verify_build_141 as vb  # noqa: E402

    build_dir = root / "build"
    osos_path = build_dir / "mini2g_141_enhanced_osos.bin"
    elf_path = build_dir / "enhanced_141.elf"
    manifest_path = build_dir / "build_manifest.json"
    enhanced_osos = osos_path.read_bytes()
    manifest = json.loads(manifest_path.read_text())
    features = manifest["features"]

    results = [
        run_bp1_curve_interpolation(enhanced_osos, elf_path, vb.ARMv4TEmu),
        run_bp2_seed_zero_i2c_skip_guard(enhanced_osos, elf_path, features, vb.ARMv4TEmu),
        run_bp3_hdd_blanker(enhanced_osos, elf_path, vb.ARMv4TEmu),
        run_bp4_ema_ratchet_resets(enhanced_osos, elf_path, features, vb.ARMv4TEmu),
        run_bp5_charging_safeguard_a(enhanced_osos, elf_path, vb.ARMv4TEmu),
        run_bp6_parity_and_modes(
            enhanced_osos, elf_path, features, vb.ARMv4TEmu,
            word_fn=vb.word, pixo_loc_fn=vb.pixo_locale_directory, pixo_root=vb.PIXO_ROOT,
        ),
    ]
    if "about_battery" in features and "header_battery" in features:
        results.append(
            run_bp7_about_dedup(
                enhanced_osos, elf_path, vb.ARMv4TEmu,
                word_fn=vb.word, pixo_dir_fn=vb.pixo_directory, parse_tcmd_fn=vb._parse_tcmd_blob,
            )
        )
    for line in results:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
