#!/usr/bin/env python3
"""Phase 21.5B verification suite for Mini 2G WM8711LG Ceiling & PP5022 COP Shelving DSP."""

from __future__ import annotations

import math
from pathlib import Path
import re
import struct

BSS_BASE = 0x1452E670
WM8711_DRV = 0x14503D54

RATES = (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000)
T_FC = (8000.0, 4000.0, 10000.0)
K_HDB_Q15 = (
    32768, 30935, 29205, 27571, 26029,
    24573, 23198, 21900, 20675, 19519,
    18427, 17396, 16423, 15504, 14637,
    13818, 13045, 12315, 11627, 10976,
    10362, 9783,  9235,  8719,  8231,
)


def _word(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def _s16(val: int) -> int:
    val &= 0xFFFF
    return val - 0x10000 if (val & 0x8000) else val


def _decode_step(enc: int) -> int:
    if enc == 0 or enc >= 11:
        return 0
    return enc if enc <= 6 else (enc - 11)


def _analytical_mag(fs: int, freq: float, b_raw: int, t_raw: int) -> float:
    b_mode = (b_raw >> 4) & 3
    if b_mode >= 3:
        b_mode = 0
    t_freq = (t_raw >> 4) & 3
    if t_freq >= 3:
        t_freq = 0
    b_step = _decode_step(b_raw & 0x0F)
    t_step = _decode_step(t_raw & 0x0F)
    adap = 1 if (b_mode == 0 and b_step > 0) else 0
    eff_b = 0 if adap else b_step

    g_pre = 10.0 ** (-1.5 * max(0, eff_b, t_step) / 20.0)
    w = 2.0 * math.pi * freq / fs
    z1 = complex(math.cos(-w), math.sin(-w))

    hb = 1.0
    if eff_b != 0:
        b_fc = 200.0 if b_mode == 2 else 130.0
        kb = math.tan(math.pi * b_fc / fs)
        ab = 10.0 ** (1.5 * eff_b / 40.0)
        hb = ((1.0 + kb * ab) + (kb * ab - 1.0) * z1) / ((1.0 + kb / ab) + (kb / ab - 1.0) * z1)

    ht = 1.0
    if t_step != 0:
        kt = math.tan(math.pi * min(T_FC[t_freq], 0.42 * fs) / fs)
        at = 10.0 ** (1.5 * t_step / 40.0)
        ht = ((at + kt) + (kt - at) * z1) / ((1.0 / at + kt) + (kt - 1.0 / at) * z1)

    return abs(g_pre * hb * ht)


def _fit_sine_gain(samples: list[int], amp: float, fs: int, freq: float, settle: int) -> float:
    w = 2.0 * math.pi * freq / fs
    cc = ss = cs = yc = ys = 0.0
    for n in range(settle, len(samples)):
        c = math.cos(w * n)
        s = math.sin(w * n)
        y = float(samples[n])
        cc += c * c
        ss += s * s
        cs += c * s
        yc += y * c
        ys += y * s
    det = cc * ss - cs * cs
    ac = (yc * ss - ys * cs) / det
    as_ = (ys * cc - yc * cs) / det
    mag = math.hypot(ac, as_)
    return mag / amp


def _extract_elf_func_lines(elf_dis_stdout: str, func_name: str) -> list[tuple[int, int, str, str]]:
    hdr = f"<{func_name}>:"
    start = elf_dis_stdout.find(hdr)
    if start == -1:
        return []
    end = elf_dis_stdout.find("\n\n", start)
    block = elf_dis_stdout[start : (end if end != -1 else len(elf_dis_stdout))]
    out: list[tuple[int, int, str, str]] = []
    for ln in block.splitlines()[1:]:
        m = re.match(r"^\s*([0-9a-fA-F]+):\s+([0-9a-fA-F]{8})\s+(\S+)(?:\s+(.*))?$", ln)
        if m:
            out.append((int(m.group(1), 16), int(m.group(2), 16), m.group(3), (m.group(4) or "").strip()))
    return out


def _check_ma_static_and_rd_rm(
    enhanced_osos: bytes,
    manifest: dict,
    symbols: dict[str, int],
    elf_dis_stdout: str,
) -> tuple[bool, list[str]]:
    ok = True
    details: list[str] = []
    feat_set = set(manifest["features"])
    branch_hooks = {int(h["offset"], 16): (h["mnemonic"], h["symbol"]) for h in manifest["applied"]["branch_hooks"]}
    exp_bss = int(manifest["sections"]["bss"])

    # MA-1: Dynamic hook ownership & dead-site preservation + uncached .bss bounds
    try:
        assert _word(enhanced_osos, 0x1465A4) == 0xE92D43F8 and 0x1465A4 not in branch_hooks
        assert _word(enhanced_osos, 0x0EB210) == 0xEBFF2483 and 0x0EB210 not in branch_hooks
        assert _word(enhanced_osos, 0x12B078) == 0xEB003291 and 0x12B078 not in branch_hooks

        if "volume_limit" in feat_set:
            assert branch_hooks.get(0x088D68) == ("bl", "volume_load")
            for sym in ("g_vol_limit_cap", "g_eu_cap_state"):
                gaddr = symbols.get(sym, 0)
                assert BSS_BASE <= gaddr < BSS_BASE + exp_bss and (gaddr & 0x0C000000) == 0x04000000
        else:
            assert _word(enhanced_osos, 0x088D68) == 0xEB0098DB

        if "bt_accessory" in feat_set:
            assert branch_hooks.get(0x146440) == ("b", "bt_acc_wm8711_vol_hook")
        elif "iem_audio" in feat_set:
            assert branch_hooks.get(0x146440) == ("b", "iem_audio_wm8711_vol_hook")
        elif "volume_limit" in feat_set:
            assert branch_hooks.get(0x146440) == ("b", "volume_wm8711_vol_hook")
        else:
            assert _word(enhanced_osos, 0x146440) == 0xE92D407C

        if "hw_tone" in feat_set:
            assert branch_hooks.get(0x151424) == ("bl", "hw_tone_pcm_hook")
            assert branch_hooks.get(0x14E8B8) == ("b", "hw_tone_output_stop_hook")
            assert branch_hooks.get(0x13B504) == ("b", "hw_tone_reset_outptrs_hook")
            for sym in ("g_tone_bank", "g_tone_cfg", "g_tone_reset_seq", "g_tone_state"):
                addr = symbols.get(sym, 0)
                assert BSS_BASE <= addr < BSS_BASE + exp_bss and (addr & 0x0C000000) == 0x04000000
        elif "iem_audio" in feat_set:
            assert branch_hooks.get(0x151424) == ("bl", "iem_audio_pcm_hook")
            assert _word(enhanced_osos, 0x14E8B8) == 0xE92D4070
            assert _word(enhanced_osos, 0x13B504) == 0xE59F1010
        elif "bt_accessory" in feat_set:
            assert branch_hooks.get(0x151424) == ("bl", "bt_acc_pcm_hook")
            assert _word(enhanced_osos, 0x14E8B8) == 0xE92D4070
            assert _word(enhanced_osos, 0x13B504) == 0xE59F1010
        else:
            assert _word(enhanced_osos, 0x151424) == 0xEBFB3E19
            assert _word(enhanced_osos, 0x14E8B8) == 0xE92D4070
            assert _word(enhanced_osos, 0x13B504) == 0xE59F1010

        details.append(
            f"PASS: MA-1 static hook ownership & uncached 0x1452xxxx .bss verified "
            f"(vol={'ON' if 'volume_limit' in feat_set else 'OFF'}, "
            f"ht={'ON' if 'hw_tone' in feat_set else 'OFF'}, "
            f"iem={'ON' if 'iem_audio' in feat_set else 'OFF'}, "
            f"bt={'ON' if 'bt_accessory' in feat_set else 'OFF'}; 0x1465A4/0x0EB210/0x12B078 stock)."
        )
    except AssertionError as exc:
        ok = False
        details.append(f"FAIL: MA-1 static hook matrix: {exc}")

    # MA-2: ARMv4T machine-code Rd != Rm across ALL MUL/MLA/SMULL/SMLAL in linked ELF + Booth Rs order
    try:
        mul_re = re.compile(
            r"^(mul|mla|umull|umlal|smull|smlal)(?:eq|ne|cs|hs|cc|lo|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al)?s?$"
        )
        mul_count = 0
        violations: list[str] = []
        cur_fn = "<unknown>"
        for ln in elf_dis_stdout.splitlines():
            fm = re.match(r"^[0-9a-fA-F]+\s+<([^>]+)>:$", ln.strip())
            if fm:
                cur_fn = fm.group(1)
                continue
            m = re.match(r"^\s*([0-9a-fA-F]+):\s+([0-9a-fA-F]{8})\s+(\S+)(?:\s+(.*))?$", ln)
            if not m:
                continue
            addr = int(m.group(1), 16)
            insn = int(m.group(2), 16)
            mnem = m.group(3)
            if not mul_re.match(mnem):
                continue
            mul_count += 1
            if (insn & 0x0FC000F0) == 0x00000090:  # MUL / MLA
                rd = (insn >> 16) & 0xF
                rn = (insn >> 12) & 0xF
                rs = (insn >> 8) & 0xF
                rm = insn & 0xF
                if rd == rm or rd == 15 or rm == 15 or rs == 15 or ((insn & (1 << 21)) and rn == 15):
                    violations.append(f"{cur_fn}@0x{addr:06X}:{mnem} rd=r{rd} rm=r{rm}")
            elif (insn & 0x0F8000F0) == 0x00800090:  # UMULL / UMLAL / SMULL / SMLAL
                rdhi = (insn >> 16) & 0xF
                rdlo = (insn >> 12) & 0xF
                rs = (insn >> 8) & 0xF
                rm = insn & 0xF
                if rdhi == rdlo or rdhi == rm or rdlo == rm or 15 in (rdhi, rdlo, rs, rm):
                    violations.append(f"{cur_fn}@0x{addr:06X}:{mnem} rdhi=r{rdhi} rdlo=r{rdlo} rm=r{rm}")
        assert not violations, f"ARMv4T Rd==Rm multiply violations: {violations[:6]}"

        if "hw_tone" in feat_set:
            for fn, coeff_regs in (
                ("hw_tone_biquad_ch", (4, 5, 6, 7, 8)),
                ("hw_tone_biquad_mono", (4, 5, 6, 7, 8)),
                ("hw_tone_shelf1_ch", (4, 5, 6)),
            ):
                lines = _extract_elf_func_lines(elf_dis_stdout, fn)
                smlals = [x for x in lines if x[2] == "smlal"]
                assert smlals, f"No smlal in {fn}"
                for addr, insn, _, _ in smlals:
                    rm = insn & 0xF
                    rs = (insn >> 8) & 0xF
                    assert rm in coeff_regs, f"{fn}@0x{addr:06X} coeff not in Rm: r{rm}"
                    assert rs not in coeff_regs, f"{fn}@0x{addr:06X} sample not in Rs: r{rs}"
            for fn in ("hw_tone_adaptive_ch", "hw_tone_adaptive_mono"):
                lines = _extract_elf_func_lines(elf_dis_stdout, fn)
                mlas = [x for x in lines if x[2] == "mla"]
                muls = [x for x in lines if x[2] == "mul"]
                assert mlas and muls, f"Missing mla/mul in {fn}"
                for addr, insn, _, _ in mlas:
                    assert ((insn >> 8) & 0xF) == 7, f"{fn}@0x{addr:06X} k_lp1 not in Rs"
                for addr, insn, _, _ in muls:
                    assert ((insn >> 8) & 0xF) == 14, f"{fn}@0x{addr:06X} alpha_q14 not in Rs"

        for fn_pfx in ("volume_wm8711_vol", "hw_tone_", "iem_audio_", "bt_acc_"):
            for ln in elf_dis_stdout.splitlines():
                if "00014dcc" in ln.lower() and fn_pfx in ln:
                    raise AssertionError(f"Forbidden 0x14DCC call in {ln.strip()}")
            for sym_name in symbols:
                if sym_name.startswith(fn_pfx):
                    for _, _, mnem, ops in _extract_elf_func_lines(elf_dis_stdout, sym_name):
                        assert "00014dcc" not in ops.lower() and "14dcc" not in ops.lower(), (
                            f"Forbidden 0x14DCC reference in {sym_name}: {mnem} {ops}"
                        )

        details.append(
            f"PASS: MA-2 ARMv4T multiply audit ({mul_count} MUL/MLA/SMULL/SMLAL insns, 0 Rd==Rm violations, "
            "hw_tone_dsp.S Booth Rs placement & zero 0x14DCC calls verified)."
        )
    except AssertionError as exc:
        ok = False
        details.append(f"FAIL: MA-2 ARMv4T machine-code multiply/ABI audit: {exc}")

    return ok, details


def _check_volume_limit_emu(
    enhanced_osos: bytes,
    symbols: dict[str, int],
    feat_set: set[str],
    emu_cls: type,
) -> tuple[bool, list[str]]:
    if "volume_limit" not in feat_set:
        return True, ["PASS: Mini 2G VL-1..VL-4 skipped (volume_limit disabled)."]

    ok = True
    details: list[str] = []

    def call_abi(emu, pc: int, r0: int = 0, r1: int = 0, r2: int = 0, r3: int = 0) -> int:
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

    def make_vl_emu():
        emu = emu_cls(enhanced_osos)
        app = emu.alloc(0x200)
        ui = emu.alloc(0x2000)
        prefs = emu.alloc(0xC00)
        audio = emu.alloc(0x2800)
        renderer = emu.alloc(0x80)
        root = emu.alloc(0x40)
        root_vt = emu.alloc(0xE0)
        slider = emu.alloc(0x100)
        i2c_obj = emu.alloc(0x20)
        i2c_vt = emu.alloc(0x40)

        emu.write32(app + 0x18, ui)
        emu.write32(app + 0x124, prefs)
        emu.write32(ui + 0x18, prefs)
        emu.write32(prefs + 0x04, audio)
        emu.write32(audio + 0x00, prefs)
        emu.write32(audio + 0x2770, 220)
        emu.write32(audio + 0x2774, 220)
        emu.write32(renderer + 0x18, root)
        emu.write32(root + 0x00, root_vt)

        for idx, reg_num in ((8, 4), (10, 2), (11, 3), (12, 5), (13, 6), (14, 6), (17, 9), (18, 15)):
            emu.write8(WM8711_DRV + idx, reg_num)
        emu.write32(WM8711_DRV + 0x18, i2c_obj)
        emu.write32(WM8711_DRV + 0x1C, 0x14503CE0)
        emu.write32(WM8711_DRV + 0x60, 1)
        emu.write32(WM8711_DRV + 0x74, 0xFFFFFFFF)
        emu.write32(WM8711_DRV + 0x78, 0xFFFFFFFF)
        for reg_i, por_v in ((2, 0x079), (3, 0x079), (4, 0x010), (5, 0x000), (6, 0x067), (9, 0x001)):
            emu.write16(WM8711_DRV + 0x4C + reg_i * 2, por_v)

        st: dict[str, object] = {
            "i2c_writes": [],
            "set_vol_calls": [],
            "eu_region": 0,
            "disk_cap": None,
            "dirty_notify": 0,
        }

        find_ctrl_stub = 0x17000100
        i2c_send_stub = 0x17000200
        emu.write32(root_vt + 0xC8, (find_ctrl_stub - root_vt) & 0xFFFFFFFF)
        emu.write32(i2c_obj + 0x00, i2c_vt)
        emu.write32(i2c_vt + 0x10, (i2c_send_stub - i2c_vt) & 0xFFFFFFFF)
        emu.stubs[find_ctrl_stub] = lambda e: setattr(e, "regs", [slider] + e.regs[1:])

        def _stub_i2c_send(e) -> None:
            pkt = e.regs[1]
            b0, b1 = e.read8(pkt), e.read8(pkt + 1)
            st["i2c_writes"].append(((b0 >> 1) & 0x7F, ((b0 & 1) << 8) | b1))
            e.regs[0] = 0

        emu.stubs[i2c_send_stub] = _stub_i2c_send
        emu.stubs[0x0623FC] = lambda e: setattr(e, "regs", [app] + e.regs[1:])
        emu.stubs[0x05B224] = lambda e: setattr(e, "regs", [ui] + e.regs[1:])
        emu.stubs[0x075EFC] = lambda e: setattr(e, "regs", [int(st["eu_region"])] + e.regs[1:])
        emu.stubs[0x0AF0DC] = lambda e: (
            e.write32(e.regs[0] + 0xB48, 216 if st["eu_region"] else 256),
            setattr(e, "regs", [0] + e.regs[1:]),
        )[1]
        emu.stubs[0x09D37C] = lambda e: setattr(e, "regs", [0 if st["disk_cap"] is not None else 0xFFFFFFFF] + e.regs[1:])
        emu.stubs[0x09DA78] = lambda e: setattr(
            e, "regs", [(1 if (st["disk_cap"] is not None and e.read8(e.regs[1] + 31) == ord("0")) else (-12 & 0xFFFFFFFF))] + e.regs[1:]
        )
        emu.stubs[0x08E9EC] = lambda e: (e.write32(e.regs[1], 20), e.write32(e.regs[1] + 4, 0), setattr(e, "regs", [0] + e.regs[1:]))[2]
        def _stub_read_rec(e) -> None:
            buf = e.regs[1]
            cap = int(st["disk_cap"]) if st["disk_cap"] is not None else 256
            e.write32(buf + 0, 0x564C4D31)
            e.write32(buf + 4, 1)
            e.write32(buf + 8, (~1) & 0xFFFFFFFF)
            e.write32(buf + 12, cap)
            e.write32(buf + 16, (~cap) & 0xFFFFFFFF)
            e.write32(e.read32(e.regs[13]), 20)
            e.regs[0] = 0
        emu.stubs[0x08EAD4] = _stub_read_rec
        emu.stubs[0x08E9C8] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
        emu.stubs[0x0488B0] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
        emu.stubs[0x048A00] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
        emu.stubs[0x08EA68] = lambda e: (e.write32(e.regs[3], 2), setattr(e, "regs", [0] + e.regs[1:]))[1]
        emu.stubs[0x08ECDC] = lambda e: (e.write32(e.read32(e.regs[13]), 20), setattr(e, "regs", [0] + e.regs[1:]))[1]
        emu.stubs[0x09D250] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
        emu.stubs[0x0A4008] = lambda e: (
            st["set_vol_calls"].append((e.regs[0], e.regs[1], e.regs[2], e.regs[3])),
            setattr(e, "regs", [0] + e.regs[1:]),
        )[1]
        emu.stubs[0x0397C8] = lambda e: (st.__setitem__("dirty_notify", int(st["dirty_notify"]) + 1), None)[1]
        emu.stubs[0x112544] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
        emu.stubs[0x114D3C] = lambda e: setattr(e, "regs", [0] + e.regs[1:])
        emu.stubs[0x105B9C] = lambda e: setattr(e, "regs", [1] + e.regs[1:])
        emu.stubs[0x0831D4] = lambda e: setattr(e, "regs", [1] + e.regs[1:])
        emu.stubs[0x0992B0] = lambda e: setattr(e, "regs", [0] + e.regs[1:])

        def reset_hw() -> None:
            emu.write32(WM8711_DRV + 0x74, 0xFFFFFFFF)
            emu.write32(WM8711_DRV + 0x78, 0xFFFFFFFF)
            for reg_i, por_v in ((2, 0x079), (3, 0x079)):
                emu.write16(WM8711_DRV + 0x4C + reg_i * 2, por_v)
            emu.write16(0x10390514, 0)
            emu.write16(0x10412A20, 0)
            st["i2c_writes"].clear()

        return emu, {
            "prefs": prefs, "ui": ui, "audio": audio, "renderer": renderer, "slider": slider,
            "st": st, "reset_hw": reset_hw,
        }

    # VL-1: volume_load & volume_control mirror to g_vol_limit_cap and re-trigger 0x0A4008 on cap != previous
    try:
        emu, env = make_vl_emu()
        prefs, renderer, slider, st = env["prefs"], env["renderer"], env["slider"], env["st"]
        gcap = symbols["g_vol_limit_cap"]

        # Non-EU boot without disk record -> 256
        st["eu_region"] = 0
        st["disk_cap"] = None
        call_abi(emu, symbols["volume_load"], prefs)
        assert emu.read32(prefs + 0xB48) == 256, f"non-EU prefs={emu.read32(prefs + 0xB48)}"
        assert emu.read32(gcap) == (0x80000000 | 256), f"non-EU gcap=0x{emu.read32(gcap):08X}"

        # EU boot with disk record cap=160 -> 160
        st["eu_region"] = 1
        st["disk_cap"] = 160
        call_abi(emu, symbols["volume_load"], prefs)
        assert emu.read32(prefs + 0xB48) == 160, f"EU disk prefs={emu.read32(prefs + 0xB48)}"
        assert emu.read32(gcap) == (0x80000000 | 160), f"EU disk gcap=0x{emu.read32(gcap):08X}"

        # volume_control(op=-4): lower 160 -> 100 triggers 0x0A4008
        st["eu_region"] = 0
        emu.write32(slider + 0x6C, 100)
        st["set_vol_calls"].clear()
        rc_low = call_abi(emu, symbols["volume_control"], renderer, (-4) & 0xFFFFFFFF)
        assert rc_low == 1, f"lower rc={rc_low}"
        assert emu.read32(gcap) == (0x80000000 | 100), f"lower gcap=0x{emu.read32(gcap):08X}"
        assert len(st["set_vol_calls"]) == 1, f"lower set_vol_calls={st['set_vol_calls']}"

        # volume_control(op=-4): raise 100 -> 200 ALSO triggers 0x0A4008 (fixes Sound Check headroom!)
        emu.write32(slider + 0x6C, 200)
        st["set_vol_calls"].clear()
        rc_raise = call_abi(emu, symbols["volume_control"], renderer, (-4) & 0xFFFFFFFF)
        assert rc_raise == 1, f"raise rc={rc_raise}"
        assert emu.read32(gcap) == (0x80000000 | 200), f"raise gcap=0x{emu.read32(gcap):08X}"
        assert len(st["set_vol_calls"]) == 1, f"raise set_vol_calls={st['set_vol_calls']}"

        # volume_control(op=-4): unchanged 200 -> 200 skips 0x0A4008
        st["set_vol_calls"].clear()
        rc_same = call_abi(emu, symbols["volume_control"], renderer, (-4) & 0xFFFFFFFF)
        assert rc_same == 1, f"same rc={rc_same}"
        assert st["set_vol_calls"] == [], f"same set_vol_calls={st['set_vol_calls']}"
        details.append(
            "PASS: VL-1 (0x088D68 volume_load & 0x1C7DC8 volume_control mirror uncached g_vol_limit_cap; "
            "0x0A4008 triggered on both lowering and raising cap)."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: VL-1 (g_vol_limit_cap mirror & cap!=previous trigger): {exc}")

    # VL-2 & VL-3: 0x146440 post-trim ceiling, 0x141548 Sound Check, and strict Mute under positive trim
    try:
        emu, env = make_vl_emu()
        st, reset_hw = env["st"], env["reset_hw"]
        gcap = symbols["g_vol_limit_cap"]

        # Mode 0/1 pass-through
        reset_hw()
        assert call_abi(emu, 0x146440, WM8711_DRV, 0, 1, 1) == 0
        assert [r for r, _ in st["i2c_writes"]] == [4, 4]
        st["i2c_writes"].clear()
        assert call_abi(emu, 0x146440, WM8711_DRV, 1, 1, 1) == 0
        assert [r for r, _ in st["i2c_writes"]] == [5]

        # EU 216 (max_reg=114), User 160 (max_reg=101), Unlimited 256 (max_reg=127), Cold 0 (max_reg=127)
        for cap_word, raw_vol, trim, exp_reg in (
            (0x80000000 | 216, 127, 0, 114),
            (0x80000000 | 216, 127, 15, 114),
            (0x80000000 | 216, 250, 15, 114),
            (0x80000000 | 160, 127, 15, 101),
            (0x80000000 | 160, 50, 15, 101),
            (0x80000000 | 160, 40, 15, 96),
            (0x80000000 | 256, 127, 15, 127),
            (0x00000000,       127, 15, 127),
            # Strict mute checks (VL-3)
            (0x80000000 | 160, 0, 10, 47),
            (0x80000000 | 0, 100, 15, 47),
            (0x80000000 | 1, 100, 15, 47),
            (0x80000000 | 200, 20, -30, 47),
        ):
            reset_hw()
            if "iem_audio" in feat_set:
                emu.write32(symbols["g_iem_prefs_raw"], 0)
            emu.write32(gcap, cap_word)
            emu.write16(0x10412A20, trim & 0xFFFF)
            assert call_abi(emu, 0x146440, WM8711_DRV, 2, raw_vol, raw_vol) == 0
            assert emu.read32(WM8711_DRV + 0x74) == exp_reg
            assert emu.read32(WM8711_DRV + 0x78) == exp_reg

        # Real ROM 0x141548 Sound Check +15 dB re-triggers 0x146440 and respects cap=160 (max_reg=101)
        reset_hw()
        emu.write32(gcap, 0x80000000 | 160)
        emu.write16(0x10390514, 100)
        assert call_abi(emu, 0x141548, WM8711_DRV, 15) == 0
        assert emu.read32(WM8711_DRV + 0x74) == 101

        details.append(
            "PASS: VL-2/VL-3 (WM8711LG 0x146440 & 0x141548 enforce EU 216<=114, cap 160<=101, 256<=127 under "
            "trim=+15dB/+100% track gain, & strict Mute 47 when raw_vol==0 or raw_ceil==0 under positive trim)."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: VL-2/VL-3 (WM8711LG post-trim ceiling & mute): {exc}")

    # VL-4: Coexistence with iem_audio (IEM Curve + Balance + live reapply)
    if "iem_audio" in feat_set:
        try:
            emu, env = make_vl_emu()
            st, reset_hw = env["st"], env["reset_hw"]
            gcap = symbols["g_vol_limit_cap"]
            g_prefs = symbols["g_iem_prefs_raw"]
            g_cfg = symbols["g_iem_desired_cfg"]

            # IEM Curve, raw_ceil=8 (cap=16, ceil_hdb=91), raw_vol=100, trim=+15 dB -> R2=R3=48, dig_l=dig_r=5
            reset_hw()
            emu.write32(g_prefs, 0x0001)
            emu.write32(gcap, 0x80000000 | 16)
            emu.write16(0x10412A20, 15)
            assert call_abi(emu, 0x146440, WM8711_DRV, 2, 100, 100) == 0
            assert emu.read32(WM8711_DRV + 0x74) == 48 and emu.read32(WM8711_DRV + 0x78) == 48
            cfg = emu.read32(g_cfg)
            assert (cfg & 0x1F) == 5 and ((cfg >> 8) & 0x1F) == 5

            # Add Balance L 1.5 dB (bal_enc=3 -> bal_r_cut=3) -> dig_l=5, dig_r=8
            emu.write32(g_prefs, 0x0301)
            assert call_abi(emu, 0x146440, WM8711_DRV, 2, 100, 100) == 0
            cfg = emu.read32(g_cfg)
            assert (cfg & 0x1F) == 5 and ((cfg >> 8) & 0x1F) == 8

            # IEM Curve, cap=160 (raw_ceil=80 -> ceil_hdb=172), Balance R 2.0 dB (enc=10, bal_l_cut=4), trim=+15
            reset_hw()
            emu.write32(g_prefs, 0x0A01)
            emu.write32(gcap, 0x80000000 | 160)
            emu.write16(0x10412A20, 15)
            assert call_abi(emu, 0x146440, WM8711_DRV, 2, 127, 127) == 0
            assert emu.read32(WM8711_DRV + 0x74) == 84 and emu.read32(WM8711_DRV + 0x78) == 86
            assert emu.read32(g_cfg) == 0

            # Live settings toggle (iem_audio_set 0x6183) enforces g_vol_limit_cap
            settings = emu.alloc(0x100)
            bridge = emu.alloc(0x10)
            settings_vt = emu.alloc(0x80)
            val_buf = emu.alloc(4)
            emu.write32(settings + 0x00, settings_vt)
            emu.write32(settings + 0x58, bridge)
            emu.write32(bridge + 0x00, env["prefs"])
            emu.write32(settings_vt + 0x48, (0x17000300 - settings_vt) & 0xFFFFFFFF)
            emu.stubs[0x17000300] = lambda e: None
            emu.write8(env["prefs"] + 0xB3A, 0)
            emu.write8(env["prefs"] + 0xB3B, 0)
            emu.write16(val_buf, 0x283F)
            assert call_abi(emu, symbols["iem_audio_set"], settings, 0x70724944, 0x6183, val_buf) == 1
            assert emu.read32(WM8711_DRV + 0x74) == 86 and emu.read32(WM8711_DRV + 0x78) == 86
            details.append(
                "PASS: VL-4 (volume_limit + iem_audio coexistence: IEM Curve below-73dB tail cap=16, "
                "cap=160 + trim=+15dB + cut-only Balance, & live iem_audio_set ceiling enforcement)."
            )
        except (AssertionError, RuntimeError) as exc:
            ok = False
            details.append(f"FAIL: VL-4 (volume_limit + iem_audio coexistence): {exc}")

    return ok, details


def _check_hw_tone_dsp_emu(
    enhanced_osos: bytes,
    symbols: dict[str, int],
    feat_set: set[str],
    emu_cls: type,
) -> tuple[bool, list[str]]:
    if "hw_tone" not in feat_set:
        return True, ["PASS: Mini 2G HT-DSP-1..HT-DSP-7 skipped (hw_tone disabled)."]

    ok = True
    details: list[str] = []

    def call_abi(emu, pc: int, r0: int = 0, r1: int = 0, r2: int = 0, r3: int = 0) -> int:
        emu.reset_regs()
        saved = [0x99990000 + i for i in range(4, 12)]
        for i, v in enumerate(saved, start=4):
            emu.regs[i] = v
        sp0 = emu.regs[13]
        emu.regs[0], emu.regs[1], emu.regs[2], emu.regs[3] = r0, r1, r2, r3
        emu.run(pc, max_steps=1_000_000)
        assert emu.regs[13] == sp0, f"0x{pc:06X} unbalanced sp"
        for i, v in enumerate(saved, start=4):
            assert emu.regs[i] == v, f"0x{pc:06X} clobbered r{i}"
        return emu.regs[0]

    def make_dsp_emu():
        emu = emu_cls(enhanced_osos)
        prefs = emu.alloc(0xC00)
        queue = emu.alloc(0x200)
        pcm_addr = 0x10500000
        v020c90_calls: list[tuple[int, int, int, list[int]]] = []

        def _stub_020c90(e) -> None:
            v020c90_calls.append((e.regs[0], e.regs[13], e.regs[14], [e.regs[i] for i in range(4, 12)]))

        emu.stubs[0x020C90] = _stub_020c90

        def reset_dsp_state() -> None:
            emu.write32(symbols["g_tone_cfg"], 0)
            emu.write32(symbols["g_tone_reset_seq"], 0)
            for off in range(0, 372, 4):
                emu.write32(symbols["g_tone_state"] + off, 0)
            for off in range(0, 56, 4):
                emu.write32(symbols["g_tone_bank"] + off, 0)
            if "iem_audio" in feat_set:
                emu.write32(symbols["g_iem_desired_cfg"], 0)
                emu.write32(symbols["g_iem_hp_plugged"], 1)
            if "bt_accessory" in feat_set:
                emu.write32(symbols["g_bt_lo_cfg"], 0)
                if "iem_audio" not in feat_set:
                    emu.write32(symbols["g_bt_hp_plugged"], 1)

        def set_eq(b_raw: int, t_raw: int) -> None:
            emu.write8(prefs + 0xB17, 0)
            emu.write8(prefs + 0xB3D, b_raw)
            emu.write8(prefs + 0xB3E, t_raw)
            call_abi(emu, symbols["hw_tone_sync_prefs"], prefs)

        def run_pcm(
            frames_lr: list[tuple[int, int]],
            fs: int = 44100,
            chans: int = 2,
            buf_addr: int = pcm_addr,
        ) -> list[tuple[int, int]]:
            emu.write8(queue + 0x69, 0)
            emu.write32(queue + 0x8C, fs)
            emu.write8(queue + 0x94, chans)
            emu.write8(queue + 0x95, 16)
            emu.write32(queue + 0xDC, buf_addr)
            for i, (lv, rv) in enumerate(frames_lr):
                emu.write16(buf_addr + i * 4, lv & 0xFFFF)
                emu.write16(buf_addr + i * 4 + 2, rv & 0xFFFF)
            v020c90_calls.clear()
            emu.reset_regs()
            sp0 = emu.regs[13]
            saved_hi = [0x88880000 + i for i in range(4, 12)]
            saved_hi[0] = queue
            saved_hi[1] = len(frames_lr) * 4
            for i, v in enumerate(saved_hi, start=4):
                emu.regs[i] = v
            emu.regs[0] = queue
            assert emu.run(0x151424, stop_addrs={0x151428}, max_steps=2_000_000) == 0x151428
            assert len(v020c90_calls) == 1
            c_r0, c_sp, c_lr, c_hi = v020c90_calls[0]
            assert c_r0 == queue and c_sp == sp0 and c_lr == 0x00151428 and c_hi == saved_hi
            return [
                (_s16(emu.read16(buf_addr + i * 4)), _s16(emu.read16(buf_addr + i * 4 + 2)))
                for i in range(len(frames_lr))
            ]

        return emu, {
            "prefs": prefs, "queue": queue, "pcm_addr": pcm_addr,
            "reset_dsp_state": reset_dsp_state, "set_eq": set_eq, "run_pcm": run_pcm,
        }

    # HT-DSP-1: Exact frequency response (+/- 0.25 dB) across 44.1 / 48 / 22.05 / 8 kHz
    try:
        emu, env = make_dsp_emu()
        max_err_db = 0.0
        probe_cases = (
            (44100, 0x16, 0x06),  # Linear 130 Hz +9 / 8 kHz +9
            (44100, 0x12, 0x22),  # Linear 130 Hz +3 / 10 kHz +3
            (48000, 0x26, 0x16),  # Linear 200 Hz +9 / 4 kHz +9
            (48000, 0x00, 0x24),  # 10 kHz +6 @ 48 kHz
            (22050, 0x1A, 0x19),  # Linear 130 Hz -1.5 / 4 kHz -3.0
            (8000,  0x24, 0x06),  # 200 Hz +6 / 8 kHz -> Nyquist-clamped 3360 Hz +9
        )
        n_total, settle = 1792, 1280
        amp = 24000.0
        for fs, b_raw, t_raw in probe_cases:
            for freq in (40.0, 130.0, 200.0, 1000.0, 4000.0, 8000.0, 12000.0):
                if freq >= 0.45 * fs:
                    continue
                env["reset_dsp_state"]()
                env["set_eq"](b_raw, t_raw)
                w = 2.0 * math.pi * freq / fs
                frames = [(int(round(amp * math.sin(w * n))), int(round(amp * math.sin(w * n)))) for n in range(n_total)]
                out = env["run_pcm"](frames, fs=fs)
                meas_gain = _fit_sine_gain([x[0] for x in out], amp, fs, freq, settle)
                ref_gain = _analytical_mag(fs, freq, b_raw, t_raw)
                err_db = abs(20.0 * math.log10(meas_gain / ref_gain))
                if err_db > max_err_db:
                    max_err_db = err_db
                assert err_db <= 0.25, f"fs={fs} f={freq}Hz b=0x{b_raw:02X} t=0x{t_raw:02X}: err={err_db:.4f} dB"
        details.append(
            f"PASS: HT-DSP-1 (44.1/48/22.05/8 kHz incl. Nyquist clamp frequency response verified within "
            f"max error {max_err_db:.4f} dB <= 0.25 dB)."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-1 (COP shelving frequency response): {exc}")

    # HT-DSP-2: 0 dBFS non-clipping, saturation guard, and 0.0 dB cut-only midband loss
    try:
        emu, env = make_dsp_emu()
        # Check extreme linear combos with square wave + sudden 0->0 dBFS 80 Hz burst
        for b_raw, t_raw in ((0x16, 0x06), (0x26, 0x16), (0x1A, 0x1A), (0x26, 0x0A), (0x06, 0x06)):
            env["reset_dsp_state"]()
            env["set_eq"](b_raw, t_raw)
            sq = [((32767 if ((n // 16) % 2 == 0) else -32768), (-32768 if ((n // 16) % 2 == 0) else 32767)) for n in range(512)]
            out_sq = env["run_pcm"](sq, fs=44100)
            for idx, (lv, rv) in enumerate(out_sq):
                assert -32768 <= lv <= 32767 and -32768 <= rv <= 32767
                exp_sign = 1 if sq[idx][0] > 0 else -1
                if idx % 16 > 4:
                    assert (lv >= 0 and exp_sign > 0) or (lv <= 0 and exp_sign < 0), f"Wrap-around at {idx}: {lv}"
            env["reset_dsp_state"]()
            env["set_eq"](b_raw, t_raw)
            burst = [(0, 0)] * 128 + [
                (int(round(32767.0 * math.sin(2.0 * math.pi * 80.0 * k / 44100.0))),
                 int(round(32767.0 * math.sin(2.0 * math.pi * 80.0 * k / 44100.0))))
                for k in range(512)
            ]
            out_b = env["run_pcm"](burst, fs=44100)
            for lv, rv in out_b:
                assert -32768 <= lv <= 32767 and -32768 <= rv <= 32767
            assert max(abs(x[0]) for x in out_b[128:]) > 10000
            max_step = max(abs(out_b[i][0] - out_b[i - 1][0]) for i in range(129, len(out_b)))
            assert max_step < 10000, f"Wrap/glitch step {max_step} on 80Hz burst"

        # Cut-only -6/-6 dB preserves 0.0 dB midband gain at 1 kHz (within 0.1 dB)
        env["reset_dsp_state"]()
        env["set_eq"](0x1A, 0x1A)
        w1k = 2.0 * math.pi * 1000.0 / 44100.0
        s1k = [(int(round(20000.0 * math.sin(w1k * n))), int(round(20000.0 * math.sin(w1k * n)))) for n in range(1024)]
        out1k = env["run_pcm"](s1k, fs=44100)
        gain_db = 20.0 * math.log10(_fit_sine_gain([x[0] for x in out1k], 20000.0, 44100, 1000.0, 512))
        assert -0.25 <= gain_db <= 0.05, f"Cut-only 1kHz loss {gain_db:.3f} dB"
        details.append(
            f"PASS: HT-DSP-2 (0 dBFS +/-32767 square & transient bursts zero wraparound; cut-only -6/-6 dB 1 kHz gain={gain_db:+.3f} dB)."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-2 (0 dBFS clipping/saturation): {exc}")

    # HT-DSP-3: 30-bit error feedback limit-cycle elimination proof (130 Hz @ 48 kHz +9/+9 dB)
    try:
        emu, env = make_dsp_emu()
        zeros_blk = [(0, 0)] * 1024
        for imp in (32767, -32768):
            env["reset_dsp_state"]()
            env["set_eq"](0x16, 0x16)  # +9 dB @ 130 Hz + +9 dB @ 4 kHz
            out = env["run_pcm"]([(imp, imp)] + [(0, 0)] * 1023, fs=48000)
            for _ in range(7):
                out = env["run_pcm"](zeros_blk, fs=48000)
            assert out[-1] == (0, 0), f"Non-zero limit cycle for imp={imp}: {out[-1]}"
        details.append("PASS: HT-DSP-3 (130 Hz @ 48 kHz +9/+9 dB +/-32767/32768 impulse + 8,192 zeros -> exact 0 LSB DC limit cycle).")
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-3 (error feedback limit-cycle): {exc}")

    # HT-DSP-4: Adaptive mode contour + low-volume IEM Q15 invariance
    try:
        emu, env = make_dsp_emu()
        # 1. Quiet -24 dBFS 60 Hz gets full +9 dB boost; 1 kHz gets 0.0 dB mid loss when Treble == 0
        env["reset_dsp_state"]()
        env["set_eq"](0x06, 0x00)
        amp_q = 32767.0 * (10.0 ** (-24.0 / 20.0))
        w60 = 2.0 * math.pi * 60.0 / 44100.0
        q60 = [(int(round(amp_q * math.sin(w60 * n))), int(round(amp_q * math.sin(w60 * n)))) for n in range(2560)]
        out_q60 = env["run_pcm"](q60, fs=44100)
        boost_db = 20.0 * math.log10(_fit_sine_gain([x[0] for x in out_q60], amp_q, 44100, 60.0, 2048))
        assert boost_db > 8.0, f"Expected full Adaptive boost (~+8.28 dB @ 60 Hz), got {boost_db:.3f} dB"

        env["reset_dsp_state"]()
        env["set_eq"](0x06, 0x00)
        w1k = 2.0 * math.pi * 1000.0 / 44100.0
        q1k = [(int(round(amp_q * math.sin(w1k * n))), int(round(amp_q * math.sin(w1k * n)))) for n in range(1024)]
        out_q1k = env["run_pcm"](q1k, fs=44100)
        mid_db = 20.0 * math.log10(_fit_sine_gain([x[0] for x in out_q1k], amp_q, 44100, 1000.0, 512))
        assert -0.05 <= mid_db <= 0.55, f"Adaptive 1kHz gain={mid_db:.3f} dB"

        env["reset_dsp_state"]()
        env["set_eq"](0x06, 0x00)
        w4k = 2.0 * math.pi * 4000.0 / 44100.0
        q4k = [(int(round(amp_q * math.sin(w4k * n))), int(round(amp_q * math.sin(w4k * n)))) for n in range(1024)]
        out_q4k = env["run_pcm"](q4k, fs=44100)
        hi_db = 20.0 * math.log10(_fit_sine_gain([x[0] for x in out_q4k], amp_q, 44100, 4000.0, 512))
        assert -0.05 <= hi_db <= 0.15, f"Adaptive 4kHz gain={hi_db:.3f} dB"

        # 2. Loud -0.5 dBFS 60 Hz ducks cleanly without clipping
        env["reset_dsp_state"]()
        env["set_eq"](0x06, 0x00)
        amp_l = 32767.0 * (10.0 ** (-0.5 / 20.0))
        l60 = [(int(round(amp_l * math.sin(w60 * n))), int(round(amp_l * math.sin(w60 * n)))) for n in range(1024)]
        out_l60 = env["run_pcm"](l60, fs=44100)
        assert max(abs(x[0]) for x in out_l60) <= 32767
        duck_gain_db = 20.0 * math.log10(_fit_sine_gain([x[0] for x in out_l60], amp_l, 44100, 60.0, 512))
        assert duck_gain_db < 1.2, f"Loud 60 Hz failed to duck: {duck_gain_db:.3f} dB"

        # 3. Post-Adaptive IEM Q15 Scaling Invariance (when iem_audio active)
        if "iem_audio" in feat_set:
            for t_raw in (0x00, 0x04):  # Treble 0 dB AND Treble +6 dB
                env["reset_dsp_state"]()
                env["set_eq"](0x06, t_raw)
                emu.write32(symbols["g_iem_desired_cfg"], 0)
                base_out = env["run_pcm"](q60[:512], fs=44100)

                for iem_cfg, dl, dr in ((0x00000C0C, 12, 12), (0x00000600, 0, 6)):
                    env["reset_dsp_state"]()
                    env["set_eq"](0x06, t_raw)
                    emu.write32(symbols["g_iem_desired_cfg"], iem_cfg)
                    emu.write32(symbols["g_iem_hp_plugged"], 1)
                    scaled_out = env["run_pcm"](q60[:512], fs=44100)
                    for idx, (bl, br) in enumerate(base_out):
                        exp_l = (bl * K_HDB_Q15[dl] + 16384) >> 15
                        exp_r = (br * K_HDB_Q15[dr] + 16384) >> 15
                        assert scaled_out[idx] == (exp_l, exp_r), (
                            f"Adaptive Q15 mismatch t=0x{t_raw:02X} cfg=0x{iem_cfg:X} @{idx}: "
                            f"got {scaled_out[idx]} != {(exp_l, exp_r)}"
                        )

        details.append(
            f"PASS: HT-DSP-4 (Adaptive quiet -24dBFS 60Hz={boost_db:+.2f} dB, 1kHz={mid_db:+.2f} dB, "
            f"loud -0.5dBFS ducks to {duck_gain_db:+.2f} dB"
            f"{', exact post-Adaptive IEM Q15 bit-parity verified' if 'iem_audio' in feat_set else ''})."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-4 (Adaptive contour & IEM Q15 invariance): {exc}")

    # HT-DSP-5: 0x14E8B8 / 0x13B504 reset boundaries vs seamless gapless continuity & rate change
    try:
        emu, env = make_dsp_emu()
        w = 2.0 * math.pi * 100.0 / 44100.0
        blk = [(int(round(12000.0 * math.sin(w * n))), int(round(12000.0 * math.sin(w * n)))) for n in range(128)]

        # 1. Contiguous 128 frames vs two split 64-frame blocks without 0x14E8B8/0x13B504 (gapless continuity!)
        env["reset_dsp_state"]()
        env["set_eq"](0x16, 0x06)
        contig = env["run_pcm"](blk, fs=44100)

        env["reset_dsp_state"]()
        env["set_eq"](0x16, 0x06)
        p1 = env["run_pcm"](blk[:64], fs=44100)
        p2 = env["run_pcm"](blk[64:], fs=44100)
        assert p1 + p2 == contig, "Split blocks without flush hook diverged from contiguous stream!"

        # 2. 0x14E8B8 (seek/stop) increments g_tone_reset_seq while preserving r0..r3 & CPSR, and resets state
        emu.reset_regs()
        sp0 = emu.regs[13]
        emu.regs[0], emu.regs[1], emu.regs[2], emu.regs[3] = 0x111, 0x222, 0x333, 0x444
        emu.regs[4], emu.regs[5], emu.regs[6] = 0x555, 0x666, 0x777
        emu.N, emu.Z, emu.C, emu.V = 1, 0, 1, 0
        seq_before = emu.read32(symbols["g_tone_reset_seq"])
        assert emu.run(0x14E8B8, stop_addrs={0x14E8BC}) == 0x14E8BC
        assert emu.regs[0] == 0x111 and emu.regs[1] == 0x222 and emu.regs[2] == 0x333 and emu.regs[3] == 0x444
        assert emu.cpsr_flags == (1, 0, 1, 0)
        assert emu.regs[13] == sp0 - 16
        assert emu.read32(symbols["g_tone_reset_seq"]) == seq_before + 1

        after_stop = env["run_pcm"](blk[:64], fs=44100)
        assert after_stop == p1, "Filter state did not reset to cold-start after 0x14E8B8!"

        # 3. 0x13B504 (reset_output_pointers) zeroes 0x4001DEAC & 0x4001DEA8, preserves CPSR, and resets state
        emu.write32(0x4001DEAC, 0xCAFEBABE)
        emu.write32(0x4001DEA8, 0xDEADBEEF)
        emu.reset_regs()
        emu.N, emu.Z, emu.C, emu.V = 0, 1, 0, 1
        seq_before = emu.read32(symbols["g_tone_reset_seq"])
        assert emu.run(0x13B504) == emu.SENTINEL_LR
        assert emu.cpsr_flags == (0, 1, 0, 1)
        assert emu.read32(0x4001DEAC) == 0 and emu.read32(0x4001DEA8) == 0
        assert emu.read32(symbols["g_tone_reset_seq"]) == seq_before + 1

        after_outptrs = env["run_pcm"](blk[:64], fs=44100)
        assert after_outptrs == p1, "Filter state did not reset after 0x13B504!"

        # 4. Sample-rate change 44100 -> 22050 re-synthesizes & resets automatically
        env["run_pcm"](blk[:32], fs=22050)
        assert (emu.read32(symbols["g_tone_state"] + 68) & 0x0F) == 4  # fs_idx 4 = 22050 Hz

        details.append(
            "PASS: HT-DSP-5 (0x14E8B8 & 0x13B504 [0x4001DEAC/0x4001DEA8] reset filter state cleanly; "
            "omitting both preserves bit-identical gapless continuity; 44100->22050 auto-resynthesizes)."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-5 (reset boundaries & gapless continuity): {exc}")

    # HT-DSP-6: Dock Line-Out separation, Mono-before-biquad, fast-bypass & multi-domain buffers
    try:
        emu, env = make_dsp_emu()
        probe = [(20000, -10000), (15000, -5000), (-12000, 8000), (4000, -4000)]

        # Fast bypass (Flat EQ + IEM inactive) preserves samples bit-for-bit across all memory domains
        env["reset_dsp_state"]()
        env["set_eq"](0x00, 0x00)
        for dom in (0x00800000, 0x10500000, 0x14600000, 0x40010000):
            assert env["run_pcm"](probe, fs=44100, buf_addr=dom) == probe

        # Active EQ works identically across IRAM/SDRAM/MMAP domains
        env["reset_dsp_state"]()
        env["set_eq"](0x16, 0x06)
        out_eq = env["run_pcm"](probe, fs=44100, buf_addr=0x40010000)
        assert out_eq != probe and out_eq[0][0] != out_eq[0][1]

        # Mono source (queue[0x94] == 1)
        env["reset_dsp_state"]()
        env["set_eq"](0x16, 0x06)
        mono_in = [(8000, 8000)] * 8
        out_msrc = env["run_pcm"](mono_in, fs=44100, chans=1)
        assert all(lv == rv for lv, rv in out_msrc)

        if "iem_audio" in feat_set:
            # Dock Line-Out (hp=0): hw_tone EQ stays active while iem_audio Mono/Q15 is bypassed!
            env["reset_dsp_state"]()
            env["set_eq"](0x16, 0x06)
            emu.write32(symbols["g_iem_desired_cfg"], 0x00010C0C)  # Mono + -6 dB
            emu.write32(symbols["g_iem_hp_plugged"], 0)            # Dock Line Out!
            out_dock = env["run_pcm"](probe, fs=44100)
            assert out_dock == out_eq, "Dock Line-Out did not keep pure hw_tone stereo EQ!"

            # HP plugged (hp=1) + Mono Mix On: mono-before-biquad & L==R + st_r mirrors st_l
            env["reset_dsp_state"]()
            env["set_eq"](0x16, 0x06)
            emu.write32(symbols["g_iem_desired_cfg"], 0x00010000)
            emu.write32(symbols["g_iem_hp_plugged"], 1)
            out_hp_mono = env["run_pcm"](probe, fs=44100)
            assert all(lv == rv for lv, rv in out_hp_mono)
            st_l = [emu.read32(symbols["g_tone_state"] + i * 4) for i in range(5)]
            st_r = [emu.read32(symbols["g_tone_state"] + 20 + i * 4) for i in range(5)]
            assert st_l == st_r and any(x != 0 for x in st_l)

        details.append(
            "PASS: HT-DSP-6 (Flat fast-bypass, MMAP/IRAM buffers, mono source"
            f"{', Dock Line-Out keeps hw_tone active while bypassing iem_audio, HP Mono Mix mirrors L->R state' if 'iem_audio' in feat_set else ''})."
        )
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-6 (Dock Line-Out, Mono Mix & bypass): {exc}")

    # HT-DSP-7: Concurrent g_tone_cfg generation mismatch tear-free fallback
    try:
        emu, env = make_dsp_emu()
        probe = [(12000, -8000), (9000, -4000), (-7000, 6000), (3000, -2000)]

        env["reset_dsp_state"]()
        env["set_eq"](0x24, 0x15)  # clean target: 200Hz +6dB, 4kHz +7.5dB
        clean_cfg = emu.read32(symbols["g_tone_cfg"])
        clean_out = env["run_pcm"](probe, fs=48000)

        # Now start a fresh state where g_tone_cfg holds clean_cfg (200Hz +6 / 4kHz +7.5)
        # while bank[(clean_cfg>>1)&1] was corrupted and hook sees stale old_cfg != g_tone_cfg
        env["reset_dsp_state"]()
        emu.write32(symbols["g_tone_cfg"], clean_cfg)
        bank_slot = symbols["g_tone_bank"] + (((clean_cfg >> 1) & 1) * 28)
        for off in range(0, 28, 4):
            emu.write32(bank_slot + off, 0xDEADBEEF)

        # Call hw_tone_process_pcm directly passing stale tone_cfg != clean_cfg!
        emu.write8(env["queue"] + 0x69, 0)
        emu.write32(env["queue"] + 0x8C, 48000)
        emu.write8(env["queue"] + 0x94, 2)
        emu.write8(env["queue"] + 0x95, 16)
        emu.write32(env["queue"] + 0xDC, env["pcm_addr"])
        for i, (lv, rv) in enumerate(probe):
            emu.write16(env["pcm_addr"] + i * 4, lv & 0xFFFF)
            emu.write16(env["pcm_addr"] + i * 4 + 2, rv & 0xFFFF)
        call_abi(emu, symbols["hw_tone_process_pcm"], env["queue"], len(probe) * 4, clean_cfg ^ 0x01000000, 0)
        fallback_out = [
            (_s16(emu.read16(env["pcm_addr"] + i * 4)), _s16(emu.read16(env["pcm_addr"] + i * 4 + 2)))
            for i in range(len(probe))
        ]
        assert fallback_out == clean_out, f"Tear-free fallback mismatch: {fallback_out} != {clean_out}"
        details.append("PASS: HT-DSP-7 (Concurrent g_tone_cfg mismatch synthesizes tear-free bit-exact coefficients on stack).")
    except (AssertionError, RuntimeError) as exc:
        ok = False
        details.append(f"FAIL: HT-DSP-7 (concurrent g_tone_cfg fallback): {exc}")

    return ok, details


def run_mini2g_audio_verification(
    enhanced_osos: bytes,
    elf_path: Path,
    manifest: dict,
    emu_cls: type,
    load_symbols_fn,
    elf_dis_stdout: str,
) -> tuple[bool, list[str]]:
    """Run MA-1..MA-2, VL-1..VL-4, and HT-DSP-1..HT-DSP-7."""
    symbols = load_symbols_fn(elf_path) if elf_path.exists() else {}
    feat_set = set(manifest["features"])

    ma_ok, ma_details = _check_ma_static_and_rd_rm(enhanced_osos, manifest, symbols, elf_dis_stdout)
    vl_ok, vl_details = _check_volume_limit_emu(enhanced_osos, symbols, feat_set, emu_cls)
    ht_ok, ht_details = _check_hw_tone_dsp_emu(enhanced_osos, symbols, feat_set, emu_cls)
    return (ma_ok and vl_ok and ht_ok), (ma_details + vl_details + ht_details)


def main() -> int:
    import json
    import subprocess
    import sys

    root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import verify_build_141 as vb  # noqa: E402

    all_ok = True
    lines: list[str] = []

    m2_osos = root / "build" / "mini2g_141_enhanced_osos.bin"
    m2_elf = root / "build" / "enhanced_141.elf"
    m2_man = root / "build" / "build_manifest.json"
    if not (m2_osos.exists() and m2_elf.exists() and m2_man.exists()):
        print("FAIL: Missing build/mini2g_141_enhanced_osos.bin, build/enhanced_141.elf, or build/build_manifest.json")
        return 1
    manifest_2g = json.loads(m2_man.read_text(encoding="utf-8"))
    dis_2g = subprocess.run(
        ["arm-none-eabi-objdump", "-d", str(m2_elf)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    ok_2g, det_2g = run_mini2g_audio_verification(
        m2_osos.read_bytes(), m2_elf, manifest_2g, vb.ARMv4TEmu, vb._load_elf_symbols, dis_2g
    )
    all_ok = all_ok and ok_2g
    lines.extend(det_2g)

    ok_p40_2g, det_p40_2g = vb.verify_phase40b_eu_eq_rom_strict(
        m2_osos.read_bytes(), m2_elf, manifest_2g["features"], target_name="mini2g", manifest=manifest_2g
    )
    all_ok = all_ok and ok_p40_2g
    lines.extend(det_p40_2g)

    m1_osos = root / "build" / "mini1g" / "mini1g_141_enhanced_osos.bin"
    m1_elf = root / "build" / "mini1g" / "enhanced_141.elf"
    m1_man = root / "build" / "mini1g" / "build_manifest.json"
    if m1_osos.exists() and m1_elf.exists() and m1_man.exists():
        manifest_1g = json.loads(m1_man.read_text(encoding="utf-8"))
        ok_p40_1g, det_p40_1g = vb.verify_phase40b_eu_eq_rom_strict(
            m1_osos.read_bytes(), m1_elf, manifest_1g["features"], target_name="mini1g", manifest=manifest_1g
        )
        all_ok = all_ok and ok_p40_1g
        lines.extend(det_p40_1g)

    if any(ln.startswith("SKIP ") for ln in lines):
        all_ok = False
        lines.append("FAIL: Unexpected SKIP line in verify_mini2g_audio.py")

    for ln in lines:
        print(ln)
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
