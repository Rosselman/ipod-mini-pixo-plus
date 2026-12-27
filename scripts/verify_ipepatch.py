#!/usr/bin/env python3
"""Verify dist/*.ipepatch (v1.4.0 dual-target 1G & 2G). Works only in a temp dir that is always removed.

Checks:
  - v1.1.0, v1.2.0, v1.3.0, v1.3.1 & v1.3.2 patches removed; both v1.4.0 mini2g & mini1g patches valid
  - Zero >=64B stock Apple ROM spans across BOTH 2G & 1G stock ROMs for both patches
  - Mini 2G: MacPod / album MacPod / WinPod (+high dpua + album) / compact / .ipsw / raw osos
  - Mini 1G: Apple 3.1.4.1 IPSW / HP 6.1.4.1 IPSW / compact Firmware-3.2.6.1 / synthetic 32M MacPod
             (+ 1G album) / synthetic 39M WinPod (+high dpua) / raw osos (stock + 1G album)
  - Cross-generation mismatch rejection (API + CLI), auto-detect CLI + pixo_patcher + web/glue.py
Read-only on baselines/, build/, extracted/.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "web"))
import apply_patch as ap  # noqa: E402
import build_enhanced_141 as b141  # noqa: E402
import glue as web_glue  # noqa: E402
import make_ipepatch as mk  # noqa: E402
import verify_containers_and_album_view as vc  # noqa: E402

PATCH_2G = mk.OUT
PATCH_1G = mk.OUT_1G
LEGACY_PATCH = ROOT / "dist" / "pixo141plus-v1.1.0.ipepatch"
LEGACY_PATCH_120_2G = ROOT / "dist" / "pixo141plus-v1.2.0-mini2g.ipepatch"
LEGACY_PATCH_120_1G = ROOT / "dist" / "pixo141plus-v1.2.0-mini1g.ipepatch"
LEGACY_PATCH_130_2G = ROOT / "dist" / "pixo141plus-v1.3.0-mini2g.ipepatch"
LEGACY_PATCH_130_1G = ROOT / "dist" / "pixo141plus-v1.3.0-mini1g.ipepatch"
LEGACY_PATCH_131_2G = ROOT / "dist" / "pixo141plus-v1.3.1-mini2g.ipepatch"
LEGACY_PATCH_131_1G = ROOT / "dist" / "pixo141plus-v1.3.1-mini1g.ipepatch"
LEGACY_PATCH_132_2G = ROOT / "dist" / "pixo-plus-v1.3.2-mini2g.ipepatch"
LEGACY_PATCH_132_1G = ROOT / "dist" / "pixo-plus-v1.3.2-mini1g.ipepatch"

H_MDFW_2G, H_OSOS_2G = mk.H_MDFW, mk.H_FINAL
H_FW_1G, H_OSOS_1G = mk.H_FW_1G, mk.H_FINAL_1G
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
fails: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(name)


def osos_of(ata: bytes) -> bytes:
    ln = ap.struct.unpack_from("<I", ata, 0x4200 + 16)[0]
    return ata[0x4600 : 0x4600 + ln]


def parse_ata_slots(ata: bytes) -> list[dict]:
    out = []
    for slot in range(ap.DIR_SLOTS):
        ro = 0x4200 + slot * ap.DIR_RECORD_SIZE
        f = ap.struct.unpack_from("<4s4sIIIIIIII", ata, ro)
        if f[0] == b"!ATA":
            out.append(dict(slot=slot, tag=f[1], id=f[2], dev=f[3], len=f[4], chk=f[7], vers=f[8]))
    return out


def build_synthetic_1g_macpod(base_fw: bytes, osos_bytes: bytes) -> bytes:
    raw = bytearray(ap.MACPOD_32M_SIZE)
    raw[: len(base_fw)] = base_fw
    raw[0x4600 : 0x4600 + len(osos_bytes)] = osos_bytes
    ap.struct.pack_into("<I", raw, 0x4200 + 28, sum(osos_bytes) & 0xFFFFFFFF)
    return bytes(raw)


def build_synthetic_1g_winpod(base_fw: bytes, stock_osos_1g: bytes, *, high_dpua: bool) -> bytes:
    raw = bytearray(ap.WINPOD_39M_SIZE)
    raw[:0x4600] = base_fw[:0x4600]
    for s in range(ap.DIR_SLOTS):
        off = 0x4200 + s * ap.DIR_RECORD_SIZE
        raw[off : off + ap.DIR_RECORD_SIZE] = ap.EMPTY_DIR_SLOT if s < 10 else bytes(40)

    raw[0x4600 : 0x4600 + len(stock_osos_1g)] = stock_osos_1g
    # Preserve Apple 1G trailer at 0x3433FC
    raw[0x3433FC : 0x343400] = base_fw[0x3433FC : 0x343400]
    osos_chk = sum(stock_osos_1g) & 0xFFFFFFFF

    hibe_dev, hibe_len = 0x343400, 0x4000
    hibe_payload = (b"HIBERNATE_TEST_1G_" * (hibe_len // 18 + 1))[:hibe_len]
    raw[hibe_dev + ap.SECTOR : hibe_dev + ap.SECTOR + hibe_len] = hibe_payload
    hibe_chk = sum(hibe_payload) & 0xFFFFFFFF

    base_dpua_chk = ap.struct.unpack_from("<I", base_fw, 0x4200 + ap.DIR_RECORD_SIZE + 28)[0]
    base_dpua_len = ap.struct.unpack_from("<I", base_fw, 0x4200 + ap.DIR_RECORD_SIZE + 16)[0]
    dpua_dev = 0x1000000 if high_dpua else 0x348000
    raw[dpua_dev : dpua_dev + ap.SECTOR + base_dpua_len] = base_fw[0x343400 : 0x343600 + base_dpua_len]

    osbk_dev, osbk_len = (0x1200000 if high_dpua else 0x455000), 0x2000
    osbk_hdr = bytes((i * 7 + 3) & 0xFF for i in range(ap.SECTOR))
    osbk_payload = bytes((i * 13 + 5) & 0xFF for i in range(osbk_len))
    raw[osbk_dev : osbk_dev + ap.SECTOR] = osbk_hdr
    raw[osbk_dev + ap.SECTOR : osbk_dev + ap.SECTOR + osbk_len] = osbk_payload

    records = [
        (b"!ATA", b"soso", 0, 0x4400, len(stock_osos_1g), 0x10000000, 0, osos_chk, 0x400B, 0xFFFFFFFF),
        (b"!ATA", b"ebih", 2, hibe_dev, hibe_len, 0x10000000, 0, hibe_chk, 0x400B, 0xFFFFFFFF),
        (b"!ATA", b"dpua", 0, dpua_dev, base_dpua_len, 0x10000000, 0, base_dpua_chk, 0x400B, 0xFFFFFFFF),
        (b"!ATA", b"kbso", 3, osbk_dev, osbk_len, 0x10000000, 0, sum(osbk_payload) & 0xFFFFFFFF, 0x400B, 0xFFFFFFFF),
    ]
    for slot, rec in enumerate(records):
        ap.struct.pack_into("<4s4sIIIIIIII", raw, 0x4200 + slot * ap.DIR_RECORD_SIZE, *rec)
    raw[-512:-496] = b"WINPOD_END_GUARD"
    return bytes(raw)


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ipepatch_verify_", dir="/tmp"))
    try:
        check(
            "superseded v1.1.0/v1.2.0/v1.3.0/v1.3.1/v1.3.2 patches removed",
            not LEGACY_PATCH.exists()
            and not LEGACY_PATCH_120_2G.exists()
            and not LEGACY_PATCH_120_1G.exists()
            and not LEGACY_PATCH_130_2G.exists()
            and not LEGACY_PATCH_130_1G.exists()
            and not LEGACY_PATCH_131_2G.exists()
            and not LEGACY_PATCH_131_1G.exists()
            and not LEGACY_PATCH_132_2G.exists()
            and not LEGACY_PATCH_132_1G.exists(),
        )
        check("v1.4.0 mini2g & mini1g patches exist", PATCH_2G.is_file() and PATCH_1G.is_file())

        meta2, blob2 = ap.read_patch(PATCH_2G)
        meta1, blob1 = ap.read_patch(PATCH_1G)

        check(
            "mini2g patch metadata v1.4.0",
            meta2.get("version") == "1.4.0"
            and meta2.get("name") == "Pixo Plus"
            and meta2.get("target") == "mini2g"
            and meta2.get("experimental") is False
            and meta2.get("tail") == [0x33EC3C, 0x38CEA8]
            and meta2.get("dpua_shift_bytes") == 320512
            and meta2.get("dpua_dev_offset") == "0x391800"
            and meta2.get("dst_osos_sha256") == H_OSOS_2G,
        )
        check(
            "mini1g patch metadata v1.4.0",
            meta1.get("version") == "1.4.0"
            and meta1.get("name") == "Pixo Plus"
            and meta1.get("target") == "mini1g"
            and meta1.get("experimental") is True
            and meta1.get("tail") == [0x33ECE4, 0x38CF24]
            and meta1.get("dpua_shift_bytes") == 320512
            and meta1.get("dpua_dev_offset") == "0x391800"
            and meta1.get("dst_osos_sha256") == H_OSOS_1G,
        )

        # Baselines
        stock_mdfw_2g = (ROOT / "baselines" / "stock_mdfw.bin").read_bytes()
        stock_osos_2g = mk.STOCK.read_bytes()
        album_osos_2g = mk.ALBUM.read_bytes()
        final_osos_2g = mk.FINAL.read_bytes()

        ipsw_3141 = ROOT / "baselines" / "mini1g" / "iPod_3.1.4.1.ipsw"
        ipsw_6141 = ROOT / "baselines" / "mini1g" / "iPod_6.1.4.1.ipsw"
        fw_3261 = (ROOT / "baselines" / "mini1g" / "3.1.4.1" / "Firmware-3.2.6.1").read_bytes()
        stock_osos_1g = mk.STOCK_1G.read_bytes()
        final_osos_1g = mk.FINAL_1G.read_bytes()
        album_osos_1g = mk.derive_1g_album_osos(stock_osos_1g, final_osos_1g)

        # ---- 1. Mini 2G container round-trips ----
        out2, kind2 = ap.patch_bytes(meta2, blob2, stock_mdfw_2g)
        check("2G stock_mdfw.bin -> mdfw SHA-256", sha(out2) == H_MDFW_2G and kind2 == "macpod_32m", sha(out2))
        check("2G stock_mdfw.bin -> osos SHA-256", sha(osos_of(out2)) == H_OSOS_2G)
        p2 = b141.parse_ata_container(stock_mdfw_2g)
        ref2, _ = b141.repack_ata_container(stock_mdfw_2g, p2, final_osos_2g)
        check("2G MacPod bit-identical to builder oracle", bytes(ref2) == out2)

        alb2 = ROOT / "baselines" / "clean_album_mdfw.bin"
        if alb2.exists():
            a2_raw = alb2.read_bytes()
            out_a2, _ = ap.patch_bytes(meta2, blob2, a2_raw)
            check("2G clean_album_mdfw.bin -> osos SHA-256", sha(osos_of(out_a2)) == H_OSOS_2G)
            ap_p2 = b141.parse_ata_container(a2_raw)
            a_ref2, _ = b141.repack_ata_container(a2_raw, ap_p2, final_osos_2g)
            check(f"2G clean_album_mdfw.bin bit-identical to oracle ({ap_p2['dpua_variant']} dpua)", bytes(a_ref2) == out_a2)
            check("2G clean_album_mdfw.bin osos == stock-path osos", osos_of(out_a2) == osos_of(out2))

        for label, src in (("stock", stock_osos_2g), ("album", album_osos_2g)):
            o, k = ap.patch_bytes(meta2, blob2, src)
            check(f"2G raw osos ({label}) -> SHA-256", sha(o) == H_OSOS_2G and k == "raw_osos")

        for high in (False, True):
            win, _ = vc._build_synthetic_winpod(stock_mdfw_2g, p2["stock_osos"], high_dpua=high)
            wo, wk = ap.patch_bytes(meta2, blob2, win)
            wp = b141.parse_ata_container(win)
            wref, winfo = b141.repack_ata_container(win, wp, final_osos_2g)
            tag = "high-dpua" if high else "colliding"
            check(f"2G WinPod 41,094,144 B ({tag}) size/kind", len(wo) == 41_094_144 and wk == "winpod_39m")
            check(f"2G WinPod ({tag}) osos SHA-256", sha(osos_of(wo)) == H_OSOS_2G)
            check(f"2G WinPod ({tag}) bit-identical to oracle", bytes(wref) == wo)
            check(f"2G WinPod ({tag}) guard sentinel + hibe dropped",
                  wo[-512:-496] == b"WINPOD_END_GUARD" and winfo["invalidated_entries"][0]["tag"] == "hibe")
            if not high:
                wa = bytearray(win)
                wa[0x4600 : 0x4600 + len(album_osos_2g)] = album_osos_2g
                ap.struct.pack_into("<I", wa, 0x4200 + 28, sum(album_osos_2g) & 0xFFFFFFFF)
                wao, _ = ap.patch_bytes(meta2, blob2, bytes(wa))
                check("2G WinPod Album View input bit-identical to stock-input output", wao == wo)

        tight_size = b141.align512(b141.ORIG_AUPD_FILE_OFF + p2["dpua_entry"].length)
        tight = bytearray(stock_mdfw_2g[:tight_size])
        for nm, raw in (("2G compact tight", bytes(tight)), ("2G compact 4,700,000 B", bytes(tight) + bytes(4_700_000 - tight_size))):
            co, ck = ap.patch_bytes(meta2, blob2, raw)
            cp = b141.parse_ata_container(raw)
            cref, _ = b141.repack_ata_container(raw, cp, final_osos_2g)
            check(f"{nm} bit-identical to oracle ({ck})", bytes(cref) == co and sha(osos_of(co)) == H_OSOS_2G)

        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Firmware-7.1.4.1", stock_mdfw_2g)
            z.writestr("manifest.plist", b"<plist/>")
        (tmp / "in_2g.ipsw").write_bytes(zb.getvalue())
        k2 = ap.patch_file(meta2, blob2, tmp / "in_2g.ipsw", tmp / "out_2g.ipsw")
        with zipfile.ZipFile(tmp / "out_2g.ipsw") as z:
            check("2G .ipsw -> Firmware member SHA-256",
                  sha(z.read("Firmware-7.1.4.1")) == H_MDFW_2G and z.read("manifest.plist") == b"<plist/>" and k2.startswith("ipsw/"))

        # ---- 2. Mini 1G container round-trips ----
        fw1_out, fw1_kind = ap.patch_bytes(meta1, blob1, fw_3261)
        check("1G Firmware-3.2.6.1 -> compact_ata SHA-256",
              sha(fw1_out) == H_FW_1G and fw1_kind == "compact_ata" and len(fw1_out) == 4_829_184, sha(fw1_out))
        check("1G Firmware-3.2.6.1 -> osos SHA-256 & trailer",
              sha(osos_of(fw1_out)) == H_OSOS_1G and fw1_out[0x3917FC:0x391800] == fw_3261[0x3433FC:0x343400])

        for label, ipsw_path, inner_name in (
            ("Apple 3.1.4.1", ipsw_3141, "Firmware-3.2.6.1"),
            ("HP 6.1.4.1", ipsw_6141, "Firmware-6.2.6.1"),
        ):
            with zipfile.ZipFile(ipsw_path) as zin:
                orig_plist = zin.read("manifest.plist")
            out_ipsw = tmp / f"out_{inner_name}.ipsw"
            ik = ap.patch_file(meta1, blob1, ipsw_path, out_ipsw)
            with zipfile.ZipFile(out_ipsw) as zout:
                names = [n for n in zout.namelist() if not n.endswith("/")]
                fw_bytes = zout.read(inner_name)
                check(f"1G {label} .ipsw -> {inner_name} + manifest.plist",
                      ik == "ipsw/compact_ata" and set(names) == {inner_name, "manifest.plist"}
                      and sha(fw_bytes) == H_FW_1G and sha(osos_of(fw_bytes)) == H_OSOS_1G
                      and zout.read("manifest.plist") == orig_plist)

        for label, src in (("stock", stock_osos_1g), ("album", album_osos_1g)):
            o1, k1 = ap.patch_bytes(meta1, blob1, src)
            check(f"1G raw osos ({label}) -> SHA-256", sha(o1) == H_OSOS_1G and k1 == "raw_osos")

        mac1_stock = build_synthetic_1g_macpod(fw_3261, stock_osos_1g)
        mac1_album = build_synthetic_1g_macpod(fw_3261, album_osos_1g)
        mo1s, mk1s = ap.patch_bytes(meta1, blob1, mac1_stock)
        mo1a, mk1a = ap.patch_bytes(meta1, blob1, mac1_album)
        slots_m1 = parse_ata_slots(mo1s)
        check("1G synthetic 32M MacPod (stock & album -> bit-identical)",
              mk1s == "macpod_32m" and mk1a == "macpod_32m" and len(mo1s) == ap.MACPOD_32M_SIZE
              and mo1s == mo1a and sha(osos_of(mo1s)) == H_OSOS_1G
              and [e["tag"] for e in slots_m1] == [b"soso", b"dpua"]
              and slots_m1[1]["dev"] == 0x391800 and mo1s[0x3917FC:0x391800] == fw_3261[0x3433FC:0x343400]
              and mo1s[0x391A00 : 0x391A00 + 0x109448] == fw_3261[0x343600 : 0x343600 + 0x109448])

        for high in (False, True):
            win1 = build_synthetic_1g_winpod(fw_3261, stock_osos_1g, high_dpua=high)
            wo1, wk1 = ap.patch_bytes(meta1, blob1, win1)
            slots_w1 = parse_ata_slots(wo1)
            tags_w1 = [e["tag"] for e in slots_w1]
            dpua_w1 = next(e for e in slots_w1 if e["tag"] == b"dpua")
            kbso_w1 = next(e for e in slots_w1 if e["tag"] == b"kbso")
            tag = "high-dpua" if high else "colliding"
            check(f"1G synthetic 39M WinPod ({tag})",
                  len(wo1) == ap.WINPOD_39M_SIZE and wk1 == "winpod_39m"
                  and sha(osos_of(wo1)) == H_OSOS_1G
                  and tags_w1 == [b"soso", b"dpua", b"kbso"]
                  and wo1[-512:-496] == b"WINPOD_END_GUARD"
                  and dpua_w1["dev"] == (0x1000000 if high else 0x391600)
                  and kbso_w1["dev"] >= 0x49A200)

        # ---- 3. Cross-generation mismatch & negative rejections ----
        mismatch_cases = [
            ("2G patch rejects 1G raw osos", meta2, blob2, stock_osos_1g, "1st Gen", "pixo-plus-v1.4.0-mini1g.ipepatch"),
            ("2G patch rejects 1G Firmware-3.2.6.1", meta2, blob2, fw_3261, "1st Gen", "pixo-plus-v1.4.0-mini1g.ipepatch"),
            ("1G patch rejects 2G raw osos", meta1, blob1, stock_osos_2g, "2nd Gen", "pixo-plus-v1.4.0-mini2g.ipepatch"),
            ("1G patch rejects 2G stock_mdfw.bin", meta1, blob1, stock_mdfw_2g, "2nd Gen", "pixo-plus-v1.4.0-mini2g.ipepatch"),
        ]
        for nm, m, b, data, exp_gen, exp_fn in mismatch_cases:
            try:
                ap.patch_bytes(m, b, data)
                check(nm, False, "did not raise ValueError")
            except ValueError as exc:
                msg = str(exc)
                check(nm, (exp_gen in msg and exp_fn in msg), msg)

        # IPSW cross-gen rejection via patch_file
        try:
            ap.patch_file(meta2, blob2, ipsw_3141, tmp / "bad_cross.ipsw")
            check("2G patch rejects 1G iPod_3.1.4.1.ipsw", False)
        except ValueError as exc:
            check("2G patch rejects 1G iPod_3.1.4.1.ipsw",
                  "1st Gen" in str(exc) and "pixo-plus-v1.4.0-mini1g.ipepatch" in str(exc) and not (tmp / "bad_cross.ipsw").exists())
        try:
            ap.patch_file(meta1, blob1, tmp / "in_2g.ipsw", tmp / "bad_cross2.ipsw")
            check("1G patch rejects 2G .ipsw", False)
        except ValueError as exc:
            check("1G patch rejects 2G .ipsw",
                  "2nd Gen" in str(exc) and "pixo-plus-v1.4.0-mini2g.ipepatch" in str(exc) and not (tmp / "bad_cross2.ipsw").exists())

        bad2 = bytearray(stock_osos_2g); bad2[1000] ^= 1
        bad1 = bytearray(stock_osos_1g); bad1[1000] ^= 1
        for nm, fn in (
            ("2G corrupt osos rejected", lambda: ap.patch_bytes(meta2, blob2, bytes(bad2))),
            ("1G corrupt osos rejected", lambda: ap.patch_bytes(meta1, blob1, bytes(bad1))),
            ("2G patched osos re-patch rejected", lambda: ap.patch_bytes(meta2, blob2, final_osos_2g)),
            ("1G patched osos re-patch rejected", lambda: ap.patch_bytes(meta1, blob1, final_osos_1g)),
            ("1G patched container re-patch rejected", lambda: ap.patch_bytes(meta1, blob1, fw1_out)),
            ("non-firmware rejected", lambda: ap.patch_bytes(meta2, blob2, bytes(5_000_000))),
        ):
            try:
                fn()
                check(nm, False)
            except ValueError:
                check(nm, True)

        # ---- 4. CLI explicit, CLI auto-detect, pixo_patcher & web/glue.py ----
        outp = tmp / "cli_mdfw.bin"
        r = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), str(PATCH_2G),
                            str(ROOT / "baselines" / "stock_mdfw.bin"), str(outp)], capture_output=True, text=True)
        check("CLI explicit 2G apply_patch.py", r.returncode == 0 and sha(outp.read_bytes()) == H_MDFW_2G)
        r2 = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), str(PATCH_2G),
                             str(ROOT / "baselines" / "stock_mdfw.bin"), str(outp)], capture_output=True, text=True)
        check("CLI refuses to overwrite", r2.returncode != 0)

        r_cross = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), str(PATCH_2G),
                                  str(ipsw_3141), str(tmp / "cli_bad.ipsw")], capture_output=True, text=True)
        check("CLI cross-gen mismatch fails closed with hint",
              r_cross.returncode != 0 and "1st Gen" in r_cross.stderr and "pixo-plus-v1.4.0-mini1g.ipepatch" in r_cross.stderr)

        # Legacy pixo141plus-* filename compatibility check (read via fallback & explicit path)
        leg_dir = tmp / "legacy_dist"
        leg_dir.mkdir()
        leg_2g = leg_dir / "pixo141plus-v1.3.1-mini2g.ipepatch"
        shutil.copy2(PATCH_2G, leg_2g)
        leg_patches = ap.find_default_patches([leg_dir])
        leg_out = tmp / "legacy_out.bin"
        leg_kind = ap.patch_file(leg_patches["mini2g"][0], leg_patches["mini2g"][1],
                                 ROOT / "baselines" / "stock_mdfw.bin", leg_out)
        check("legacy pixo141plus-* filename accepted via fallback",
              leg_kind == "macpod_32m" and sha(leg_out.read_bytes()) == H_MDFW_2G)

        auto_2g = tmp / "auto_2g.bin"
        auto_1g = tmp / "auto_1g.ipsw"
        ra2 = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), "auto",
                              str(ROOT / "baselines" / "stock_mdfw.bin"), str(auto_2g)], capture_output=True, text=True)
        ra1 = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), str(ROOT / "dist"),
                              str(ipsw_3141), str(auto_1g)], capture_output=True, text=True)
        with zipfile.ZipFile(auto_1g) as z1:
            check("CLI auto-detect 2G & 1G",
                  ra2.returncode == 0 and sha(auto_2g.read_bytes()) == H_MDFW_2G
                  and ra1.returncode == 0 and sha(z1.read("Firmware-3.2.6.1")) == H_FW_1G)

        pp_2g = tmp / "pp_2g.bin"
        pp_1g = tmp / "pp_1g.ipsw"
        rp2 = subprocess.run([sys.executable, str(HERE / "pixo_patcher.py"),
                              str(ROOT / "baselines" / "stock_mdfw.bin"), str(pp_2g)], capture_output=True, text=True)
        rp1 = subprocess.run([sys.executable, str(HERE / "pixo_patcher.py"),
                              str(ipsw_6141), str(pp_1g)], capture_output=True, text=True)
        with zipfile.ZipFile(pp_1g) as z6:
            check("pixo_patcher.py CLI auto-detect 2G & HP 1G",
                  rp2.returncode == 0 and sha(pp_2g.read_bytes()) == H_MDFW_2G
                  and rp1.returncode == 0 and sha(z6.read("Firmware-6.2.6.1")) == H_FW_1G
                  and "Experimental" in rp1.stdout)

        # web/glue.py auto-detect smoke tests
        g_patches = [str(PATCH_2G), str(PATCH_1G)]
        g2_out = tmp / "glue_2g.bin"
        g2_res = json.loads(web_glue.patch(g_patches, str(ROOT / "baselines" / "stock_mdfw.bin"), str(g2_out)))
        check("web/glue.py auto-detect 2G stock_mdfw.bin",
              g2_res["target"] == "mini2g" and g2_res["experimental"] is False
              and g2_res["sha256"] == H_MDFW_2G and sha(g2_out.read_bytes()) == H_MDFW_2G)

        for label, ipsw_in, inner in (("Apple 3.1.4.1", ipsw_3141, "Firmware-3.2.6.1"), ("HP 6.1.4.1", ipsw_6141, "Firmware-6.2.6.1")):
            g1_out = tmp / f"glue_{inner}.ipsw"
            g1_res = json.loads(web_glue.patch(g_patches, str(ipsw_in), str(g1_out)))
            with zipfile.ZipFile(g1_out) as zg:
                check(f"web/glue.py auto-detect 1G {label}",
                      g1_res["target"] == "mini1g" and g1_res["experimental"] is True
                      and g1_res["dst_osos_sha256"] == H_OSOS_1G and sha(zg.read(inner)) == H_FW_1G)

        # ---- 5. Cross-ROM zero Apple bytes audit ----
        for p_name, blob in (("mini2g", blob2), ("mini1g", blob1)):
            for r_name, stk, lim in (("2G", stock_osos_2g, mk.TAIL_START), ("1G", stock_osos_1g, mk.TAIL_START_1G)):
                check(f"{p_name} payload == 0 >=64B spans vs {r_name} stock[0:0x{lim:X}]",
                      mk.audit(blob, stk, limit=lim) == 0)

        check("both patches declare only 'c'/'d' ops",
              all(o[0] in "cd" for o in meta2["ops"]) and all(o[0] in "cd" for o in meta1["ops"]))
        p2_raw, p1_raw = PATCH_2G.read_bytes(), PATCH_1G.read_bytes()
        check("patch files contain no stock directory/dpua bytes",
              stock_mdfw_2g[0x4200:0x4400] not in p2_raw and stock_mdfw_2g[0x343600:0x343640] not in p2_raw
              and fw_3261[0x4200:0x4400] not in p1_raw and fw_3261[0x343600:0x343640] not in p1_raw)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
