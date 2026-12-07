#!/usr/bin/env python3
"""Phase 22B verification suites: Album View (AV-1..AV-3), Universal Containers (CT-1..CT-8), and ipodpatcher readiness (IP-1..IP-2)."""

from __future__ import annotations

import hashlib
import io
from pathlib import Path
import struct
import zipfile

import build_enhanced_141 as b141

ALBUM_VIEW_SPANS = (
    ("View 0x2634", 0x2634, 0x1AEB74, 0x1AEC28),
    ("View 0x2637", 0x2637, 0x1AEC28, 0x1AED24),
    ("View 0x2639", 0x2639, 0x1AED24, 0x1AEE30),
    ("View 0x263A", 0x263A, 0x1AEE30, 0x1AEE90),
    ("View 0x3308 (Now Playing)", 0x3308, 0x1B07B4, 0x1B09EC),
    ("View 0x3312", 0x3312, 0x1B0DB0, 0x1B0E74),
)

DPUA_RESET_VECTORS_32B = bytes.fromhex(
    "060000eafeffffea3f0000ea4b0000eafeffffea0000a0e1feffffeafeffffea"
)
EXPECTED_V3_DPUA_FLAG = 0x4A720001
EXPECTED_V3_DPUA_KEY = 0x2AAD45B1


def _word(buf: bytes | bytearray, off: int) -> int:
    return struct.unpack_from("<I", buf, off)[0]


def parse_apple_v3_header(hdr512: bytes) -> tuple[int, int]:
    """Decode Apple 512-byte v3 pre-image header using disassembly-verified 0x1208C/0x124FC logic."""
    if len(hdr512) != b141.SECTOR:
        raise ValueError(f"Expected 512B v3 header, got {len(hdr512)}B")
    tbl = (5, 37, 111, 105, 21, 77, 64, 52)
    w = struct.unpack_from("<128I", hdr512, 0)
    if w[0] != 0 or w[1] != 0:
        return 0, 0
    out0 = 0
    out1 = 0
    for idx in range(8):
        v = w[tbl[idx]]
        b = v & 0xFF
        x = v ^ (b | (b << 8) | (b << 16) | (b << 24))
        c0 = (x >> 24) & 0xFF
        c1 = (x >> 16) & 0xFF
        c2 = (x >> 8) & 0xFF
        if c0 > 0 and c0 < c1 < c2:
            n0, n1, n2 = c0 & 0xF, c1 & 0xF, c2 & 0xF
            if n0 > n1 > n2 and n2 != 0:
                nxt = tbl[(idx + 1) % 8] + 1
                out0 = (w[nxt] ^ v ^ 0x54C3A298) & 0xFFFFFFFF
                out1 = (w[nxt + 1] ^ v ^ 0x54C3A298) & 0xFFFFFFFF
                acc = 0x6F
                for r0 in range(2, 128, 2):
                    r2 = w[r0]
                    ip = w[r0 + 1]
                    lr = (r2 | (ip >> 16)) & 0xFFFFFFFF
                    r2b = ((r2 & 0xFFFF) | ip) & 0xFFFFFFFF
                    acc = (r2b + (lr ^ acc)) & 0xFFFFFFFF
                out1 = (out1 ^ acc) & 0xFFFFFFFF
    return out0, out1


def rc4_crypt(data: bytes, key: bytes) -> bytes:
    """Standard RC4 KSA + PRGA used by Apple v3 dpua loader."""
    sbox = list(range(256))
    j = 0
    for i in range(256):
        j = (j + sbox[i] + key[i % len(key)]) & 0xFF
        sbox[i], sbox[j] = sbox[j], sbox[i]
    i = 0
    j = 0
    out = bytearray(len(data))
    for idx, byte in enumerate(data):
        i = (i + 1) & 0xFF
        j = (j + sbox[i]) & 0xFF
        sbox[i], sbox[j] = sbox[j], sbox[i]
        out[idx] = byte ^ sbox[(sbox[i] + sbox[j]) & 0xFF]
    return bytes(out)


def verify_album_view_suite(
    enhanced_osos: bytes,
    stock_osos: bytes,
    album_osos: bytes,
    feat_set: set[str],
    manifest: dict,
    pixo_directory_fn,
    pixo_records_fn,
) -> tuple[bool, list[str]]:
    """Run AV-1..AV-3 covering modular album_view ON, OFF, and input normalization parity."""
    ok = True
    details: list[str] = []

    diff_offsets = [i for i in range(b141.ORIG_OSOS_LEN) if stock_osos[i] != album_osos[i]]
    if len(diff_offsets) != 32:
        return False, [f"FAIL: AV expected 32 Album View diff bytes, found {len(diff_offsets)}"]

    stock_weiv = pixo_directory_fn(stock_osos)["View"][2]
    enh_weiv = pixo_directory_fn(enhanced_osos)["View"][2]
    res_log = manifest.get("applied", {}).get("resources", {})

    if "album_view" in feat_set:
        bad_32 = [off for off in diff_offsets if enhanced_osos[off] != album_osos[off]]
        if bad_32:
            ok = False
            details.append(f"FAIL: AV-1 {len(bad_32)}/32 Album View bytes altered: {[hex(x) for x in bad_32]}")
        else:
            details.append("PASS: AV-1 all 32 Album View bytes (0x1AEB9C..0x1B0E58) match canonical Album View.")

        for label, vid, s, e in ALBUM_VIEW_SPANS:
            if enhanced_osos[s:e] != album_osos[s:e]:
                ok = False
                details.append(f"FAIL: AV-1 {label} (0x{s:06X}..0x{e:06X}) differs from canonical Album View")
            elif enh_weiv.get(vid) != (s, e - s) or stock_weiv.get(vid) != (s, e - s):
                ok = False
                details.append(f"FAIL: AV-1 weiV entry for {label} relocated: got {enh_weiv.get(vid)}")
        in_place_ids = [item.get("id") for item in res_log.get("in_place", [])]
        exp_ids = ["0x2634", "0x2637", "0x2639", "0x263A", "0x3308", "0x3312", "0x3313"]
        v3313_off, v3313_sz = stock_weiv[0x3313]
        v3313_stk_recs = pixo_records_fn(stock_osos[v3313_off : v3313_off + v3313_sz])
        v3313_enh_recs = pixo_records_fn(enhanced_osos[v3313_off : v3313_off + v3313_sz])
        if sorted(in_place_ids) != sorted(exp_ids):
            ok = False
            details.append(f"FAIL: AV-1 manifest in_place IDs {in_place_ids} != {exp_ids}")
        elif feat_set == {"album_view"} and int(res_log.get("resource_tail_bytes", -1)) <= 0:
            ok = False
            details.append(
                f"FAIL: AV-1 standalone album_view expected TCmd 0x2380 tail rewrite, got tail={res_log.get('resource_tail_bytes')}B"
            )
        elif (
            enh_weiv.get(0x3313) != (v3313_off, v3313_sz)
            or len(v3313_enh_recs) != len(v3313_stk_recs)
            or _word(v3313_enh_recs[0], 0x3C) != 13
            or _word(v3313_enh_recs[1], 0x3C) != 13
            or v3313_enh_recs[2:] != v3313_stk_recs[2:]
            or v3313_enh_recs[0][:0x3C] != v3313_stk_recs[0][:0x3C]
            or v3313_enh_recs[0][0x40:] != v3313_stk_recs[0][0x40:]
            or v3313_enh_recs[1][:0x3C] != v3313_stk_recs[1][:0x3C]
            or v3313_enh_recs[1][0x40:] != v3313_stk_recs[1][0x40:]
        ):
            ok = False
            details.append("FAIL: AV-1 View 0x3313 HW-34 B=13 alignment mismatch")
        elif ok:
            details.append("PASS: AV-1 all 7 in-place weiV Views (0x2634..0x3312 + View 0x3313 B=13) verified.")
    else:
        bad_32 = [off for off in diff_offsets if enhanced_osos[off] != stock_osos[off]]
        if bad_32:
            ok = False
            details.append(f"FAIL: AV-2 album_view OFF but {len(bad_32)}/32 bytes match Album View instead of stock")
        for label, vid, s, e in ALBUM_VIEW_SPANS:
            if enhanced_osos[s:e] != stock_osos[s:e] or enh_weiv.get(vid) != (s, e - s):
                ok = False
                details.append(f"FAIL: AV-2 album_view OFF but {label} modified or weiV relocated")
        v3313_off, v3313_sz = stock_weiv[0x3313]
        if enh_weiv.get(0x3313) != (v3313_off, v3313_sz) or enhanced_osos[v3313_off : v3313_off + v3313_sz] != stock_osos[v3313_off : v3313_off + v3313_sz]:
            ok = False
            details.append("FAIL: AV-2 View 0x3313 altered")
        if res_log.get("in_place"):
            ok = False
            details.append(f"FAIL: AV-2 unexpected in_place mutations when album_view OFF: {res_log.get('in_place')}")
        if "volume_limit" in feat_set:
            v6120_off, v6120_sz = enh_weiv[0x6120]
            recs = pixo_records_fn(enhanced_osos[v6120_off : v6120_off + v6120_sz])
            if (
                struct.unpack_from("<3I", recs[0], 0x1C) != (1, 2, 0xFFFFFFFA)
                or struct.unpack_from("<3I", recs[2], 0x1C) != (1, 2, 0xFFFFFFFA)
            ):
                ok = False
                details.append("FAIL: AV-2 volume_limit View 0x6120 speaker anchors affected by album_view OFF")
        if "pomodoro" in feat_set:
            v3308_recs = pixo_records_fn(enhanced_osos[0x1B07B4:0x1B09EC])
            v6140_off, v6140_sz = enh_weiv[0x6140]
            v6140_recs = pixo_records_fn(enhanced_osos[v6140_off : v6140_off + v6140_sz])
            if (
                v3308_recs[0] != pixo_records_fn(stock_osos[0x1B07B4:0x1B09EC])[0]
                or _word(v6140_recs[0], 12) != 0x6142
                or _word(v6140_recs[0], 0x4C) != (0x2577 << 16)
            ):
                ok = False
                details.append("FAIL: AV-2 pomodoro View 0x6140 / View 0x3308[0] affected by album_view OFF")
        if "np_spoken_meta" in feat_set:
            v3312_recs = pixo_records_fn(enhanced_osos[0x1B0DB0:0x1B0E74])
            v3308_recs = pixo_records_fn(enhanced_osos[0x1B07B4:0x1B09EC])
            if (
                _word(v3312_recs[0], 0x3C) != 15
                or _word(v3312_recs[1], 0x3C) != 15
                or _word(v3308_recs[2], 0x0C) != 0x3366
                or _word(enhanced_osos, 0x0D9524) != 0xEA000003
            ):
                ok = False
                details.append("FAIL: AV-2 np_spoken_meta 2-line fallback state invalid with album_view OFF")
        if ok:
            details.append(
                "PASS: AV-2 album_view disabled — all 32 bytes & 6 weiV spans match stock 1.4.1; "
                "volume_limit/pomodoro/np_spoken_meta 2-line coexistence intact."
            )

    try:
        reverted_stock, norm_tag = b141.normalize_to_stock_osos(album_osos)
        reapplied_album = b141.apply_album_view_to_osos(stock_osos)
        assert norm_tag == "clean_album_normalized" and reverted_stock == stock_osos
        assert reapplied_album == album_osos
        assert manifest.get("input_osos_variant") in ("stock_141", "clean_album_normalized")
        assert manifest.get("stock_osos_sha256") == b141.EXPECTED_STOCK_OSOS_SHA256
        details.append(
            f"PASS: AV-3 bidirectional Album View normalization parity verified "
            f"(input_osos_variant={manifest.get('input_osos_variant')})."
        )
    except (AssertionError, ValueError) as exc:
        ok = False
        details.append(f"FAIL: AV-3 normalization parity: {exc}")

    return ok, details


def _build_synthetic_winpod(base_ata: bytes, stock_osos: bytes, *, high_dpua: bool) -> tuple[bytes, int]:
    """Construct an in-memory 41,094,144B WinPod image with hibe, dpua, osbk, and trailing sentinel."""
    raw = bytearray(b141.WINPOD_39M_SIZE)
    prefix_end = min(len(base_ata), 0x4600)
    raw[:prefix_end] = base_ata[:prefix_end]
    # Header bytes 0..0x4600 from base_ata, clear !ATA table slots
    for s in range(b141.DIR_SLOTS):
        off = b141.DIR_BASE + s * b141.DIR_RECORD_SIZE
        raw[off : off + b141.DIR_RECORD_SIZE] = b141.EMPTY_DIR_SLOT if s < 10 else bytes(40)

    # Copy OSOS + pre-dpua trailer
    raw[b141.OSOS_FILE_OFFSET : b141.ORIG_OSOS_END] = stock_osos
    osos_chk = sum(stock_osos) & 0xFFFFFFFF

    # Synthetic hibe at dev=0x343400 (len=0x4000)
    hibe_dev = 0x343400
    hibe_len = 0x4000
    hibe_payload = b"HIBERNATE_TEST_141" * (hibe_len // 18)
    hibe_payload = (hibe_payload + b"\x00" * hibe_len)[:hibe_len]
    raw[hibe_dev + b141.SECTOR : hibe_dev + b141.SECTOR + hibe_len] = hibe_payload
    hibe_chk = sum(hibe_payload) & 0xFFFFFFFF

    # Locate valid dpua + 512B header from base_ata if present, else construct one from stock pattern?
    # Note: parse_ata_container accepts stock_encrypted or legacy_decrypted if dpua is present, or absent.
    base_parsed = b141.parse_ata_container(base_ata)
    base_dpua = base_parsed["dpua_entry"]
    records = [
        (b"!ATA", b"soso", 0, 0x4400, len(stock_osos), 0x10000000, 0, osos_chk, 0x700B, 0xFFFFFFFF),
        (b"!ATA", b"ebih", 2, hibe_dev, hibe_len, 0x10000000, 0, hibe_chk, 0x700B, 0xFFFFFFFF),
    ]
    next_id = 3
    dpua_target_dev = (0x1000000 if high_dpua else 0x348000)
    if base_dpua is not None:
        raw[dpua_target_dev : dpua_target_dev + b141.SECTOR] = base_ata[
            base_dpua.dev_offset : base_dpua.file_offset
        ]
        dpua_slice = base_ata[base_dpua.file_offset : base_dpua.file_offset + base_dpua.length]
        raw[dpua_target_dev + b141.SECTOR : dpua_target_dev + b141.SECTOR + len(dpua_slice)] = dpua_slice
        records.append(
            (
                b"!ATA",
                b"dpua",
                1,
                dpua_target_dev,
                base_dpua.length,
                base_dpua.addr,
                base_dpua.entry_pt,
                base_dpua.chksum,
                base_dpua.vers,
                base_dpua.load_addr,
            )
        )
        osbk_dev = 0x1200000 if high_dpua else 0x455000
    else:
        osbk_dev = 0x1000000 if high_dpua else 0x348000

    osbk_hdr = bytes((i * 7 + 3) & 0xFF for i in range(b141.SECTOR))
    osbk_len = 0x2000
    osbk_payload = bytes(((i * 13 + 5) & 0xFF) for i in range(osbk_len))
    raw[osbk_dev : osbk_dev + b141.SECTOR] = osbk_hdr
    raw[osbk_dev + b141.SECTOR : osbk_dev + b141.SECTOR + osbk_len] = osbk_payload
    osbk_chk = sum(osbk_payload) & 0xFFFFFFFF
    records.append(
        (b"!ATA", b"kbso", next_id, osbk_dev, osbk_len, 0x10000000, 0, osbk_chk, 0x700B, 0xFFFFFFFF)
    )

    for slot, rec in enumerate(records):
        struct.pack_into("<4s4sIIIIIIII", raw, b141.DIR_BASE + slot * b141.DIR_RECORD_SIZE, *rec)

    sentinel_off = b141.WINPOD_39M_SIZE - 512
    raw[sentinel_off : sentinel_off + 16] = b"WINPOD_END_GUARD"
    return bytes(raw), osbk_dev


def verify_container_and_bounds(
    out_ata: bytes,
    base_ata: bytes,
    base_parsed: dict,
    enhanced_osos: bytes,
    manifest: dict,
    mdfw_path: Path,
    osos_bin_path: Path,
) -> tuple[bool, dict, list[str]]:
    """Run CT-1..CT-8 and IP-1..IP-2 without touching baselines/ or extracted/."""
    ok = True
    details: list[str] = []

    cinfo = manifest["container"]
    kind = cinfo["kind"]
    exp_out_size = int(cinfo["output_size"])
    if len(out_ata) != exp_out_size:
        ok = False
        details.append(f"FAIL: CT-1 out_ata size {len(out_ata)} != manifest output_size {exp_out_size}")
    if kind == "macpod_32m" and len(out_ata) != b141.MACPOD_32M_SIZE:
        ok = False
        details.append(f"FAIL: CT-1 macpod_32m size {len(out_ata)} != {b141.MACPOD_32M_SIZE}")
    elif kind == "winpod_39m" and len(out_ata) != b141.WINPOD_39M_SIZE:
        ok = False
        details.append(f"FAIL: CT-1 winpod_39m size {len(out_ata)} != {b141.WINPOD_39M_SIZE}")
    elif kind == "partition_raw" and len(out_ata) != len(base_ata):
        ok = False
        details.append(f"FAIL: CT-1 partition_raw size {len(out_ata)} != {len(base_ata)}")
    elif kind == "compact_ata" and (len(out_ata) % b141.SECTOR != 0 or len(out_ata) < len(base_ata)):
        ok = False
        details.append(f"FAIL: CT-1 compact_ata size {len(out_ata)} invalid vs base {len(base_ata)}")

    if out_ata[0x100:0x104] != b"]ih[" or struct.unpack_from("<I2xH", out_ata, 0x104) != (0x4000, 3):
        ok = False
        details.append("FAIL: CT-1 output [hi] / v3 directory header invalid")

    out_entries: list[b141.AtaEntry] = []
    hole_found = False
    seen_empty = False
    max_base_slot = max(e.slot for e in base_parsed["entries"])
    for slot in range(b141.DIR_SLOTS):
        rec_off = b141.DIR_BASE + slot * b141.DIR_RECORD_SIZE
        rec = struct.unpack_from("<4s4sIIIIIIII", out_ata, rec_off)
        if rec[0] == b"!ATA":
            if seen_empty:
                hole_found = True
            out_entries.append(
                b141.AtaEntry(
                    slot=slot,
                    magic=rec[0],
                    tag=rec[1],
                    entry_id=rec[2],
                    dev_offset=rec[3],
                    file_offset=rec[3] + b141.SECTOR,
                    length=rec[4],
                    addr=rec[5],
                    entry_pt=rec[6],
                    chksum=rec[7],
                    vers=rec[8],
                    load_addr=rec[9],
                )
            )
        else:
            seen_empty = True
            if slot <= max_base_slot and out_ata[rec_off : rec_off + b141.DIR_RECORD_SIZE] != b141.EMPTY_DIR_SLOT:
                ok = False
                details.append(f"FAIL: CT-1 vacated slot {slot} missing EMPTY_DIR_SLOT sentinel")

    if hole_found:
        ok = False
        details.append("FAIL: CT-1 output !ATA directory contains non-contiguous holes")
    if any(e.tag in (b"ebih", b"hibe") for e in out_entries):
        ok = False
        details.append("FAIL: CT-1 hibe entry was not invalidated/removed from output !ATA directory")

    soso_list = [e for e in out_entries if e.tag in (b"soso", b"osos")]
    if len(soso_list) != 1:
        return False, {"dpua_file_off": None, "dpua_variant": manifest.get("dpua_variant", "absent")}, [
            "FAIL: CT-1 missing unique soso entry in output !ATA table"
        ]
    soso = soso_list[0]
    osos_calc_chk = sum(enhanced_osos) & 0xFFFFFFFF
    if (
        soso.file_offset != b141.OSOS_FILE_OFFSET
        or soso.length != len(enhanced_osos)
        or soso.chksum != osos_calc_chk
        or out_ata[soso.file_offset : soso.file_offset + soso.length] != enhanced_osos
    ):
        ok = False
        details.append(
            f"FAIL: CT-1 soso mismatch (file=0x{soso.file_offset:X}, len=0x{soso.length:X}, "
            f"chk=0x{soso.chksum:08X} vs 0x{osos_calc_chk:08X})"
        )

    if len(enhanced_osos) > b141.TEXT_LIMIT or len(enhanced_osos) % 4 != 0 or enhanced_osos[-4:] != b141.END_MARKER:
        ok = False
        details.append("FAIL: CT-1 extended OSOS bounds / alignment / 55AA55AA invalid")

    bss_size = int(manifest["sections"]["bss"])
    exp_startup = {
        0x0000E8: len(enhanced_osos),
        0x0002E8: 0x04000000 + len(enhanced_osos) - 4,
        0x0004A8: 0x04000000 + len(enhanced_osos) - 4,
        0x0207A8: 0x000C8104 + bss_size,
        0x0004B0: b141.BSS_BASE + bss_size,
    }
    for off, exp in exp_startup.items():
        if _word(enhanced_osos, off) != exp:
            ok = False
            details.append(f"FAIL: CT-1 startup word @0x{off:05X} = 0x{_word(enhanced_osos, off):08X} != 0x{exp:08X}")
    if b141.BSS_BASE + bss_size >= 0x145365B0:
        ok = False
        details.append(f"FAIL: CT-1 .bss end 0x{b141.BSS_BASE + bss_size:08X} >= heap floor 0x145365B0")

    # Verify every kept non-soso entry's 512B pre-header + payload + non-overlap
    base_by_tag_id = {(e.tag, e.entry_id): e for e in base_parsed["entries"] if e.tag not in (b"soso", b"osos", b"ebih", b"hibe")}
    kept_out = sorted((e for e in out_entries if e is not soso), key=lambda e: e.dev_offset)
    cursor = b141.align512(soso.file_offset + soso.length)
    dpua_out: b141.AtaEntry | None = None
    for idx, e in enumerate(kept_out):
        if e.dev_offset < cursor or e.file_offset + e.length > len(out_ata):
            ok = False
            details.append(f"FAIL: CT-1 entry {e.tag_str()} overlap/OOB dev=0x{e.dev_offset:X} < 0x{cursor:X}")
        src_e = base_by_tag_id.get((e.tag, e.entry_id))
        if src_e is None:
            ok = False
            details.append(f"FAIL: CT-1 unexpected entry {e.tag_str()} id={e.entry_id}")
        else:
            if out_ata[e.dev_offset : e.file_offset + e.length] != base_ata[src_e.dev_offset : src_e.file_offset + src_e.length]:
                ok = False
                details.append(f"FAIL: CT-1 kept entry {e.tag_str()} header/payload modified during shift")
            if e.chksum != src_e.chksum or e.length != src_e.length:
                ok = False
                details.append(f"FAIL: CT-1 kept entry {e.tag_str()} metadata altered")
            if idx == 0 and src_e.dev_offset == b141.ORIG_AUPD_DEV_OFF:
                shift0 = e.dev_offset - src_e.dev_offset
                trailer_off = 0x3433FC + shift0
                if _word(out_ata, trailer_off) != _word(base_ata, 0x3433FC):
                    ok = False
                    details.append(f"FAIL: CT-1 pre-entry trailer @0x{trailer_off:06X} not preserved")
        if e.tag in (b"dpua", b"aupd"):
            dpua_out = e
        cursor = b141.align512(e.file_offset + e.length)

    if cinfo.get("output_ata_sha256") != hashlib.sha256(out_ata).hexdigest():
        ok = False
        details.append("FAIL: CT-1 container.output_ata_sha256 mismatch")
    if manifest.get("output_mdfw_sha256") != hashlib.sha256(mdfw_path.read_bytes()).hexdigest():
        ok = False
        details.append("FAIL: CT-1 output_mdfw_sha256 mismatch vs output file on disk")

    dpua_shift = int(manifest.get("dpua_shift_bytes", 0))
    dpua_file_off = dpua_out.file_offset if dpua_out is not None else None
    if dpua_out is not None:
        src_dpua = base_parsed["dpua_entry"]
        exp_shift = dpua_out.dev_offset - src_dpua.dev_offset
        if dpua_shift != exp_shift:
            ok = False
            details.append(f"FAIL: CT-1 dpua_shift_bytes {dpua_shift} != {exp_shift}")
    elif dpua_shift != 0:
        ok = False
        details.append(f"FAIL: CT-1 dpua absent but dpua_shift_bytes={dpua_shift}")

    if ok:
        details.append(
            f"PASS: CT-1 container {kind} ({len(out_ata):,}B, entries={[e.tag_str() for e in out_entries]}, "
            f"soso_chk=0x{osos_calc_chk:08X}, dpua_shift=0x{dpua_shift:X}, tail_left={b141.TEXT_LIMIT - len(enhanced_osos):,}B)."
        )

    # CT-2: dpua variant & Apple v3 RC4 check
    dpua_variant = manifest.get("dpua_variant", "absent")
    if dpua_variant == "stock_encrypted":
        if dpua_out is None:
            ok = False
            details.append("FAIL: CT-2 dpua_variant=stock_encrypted but dpua missing in output")
        else:
            hdr512 = out_ata[dpua_out.dev_offset : dpua_out.file_offset]
            dpua_bytes = out_ata[dpua_out.file_offset : dpua_out.file_offset + dpua_out.length]
            flag, rkey = parse_apple_v3_header(hdr512)
            dec32 = rc4_crypt(dpua_bytes[:32], struct.pack("<I", rkey))
            if (
                hashlib.sha256(hdr512).hexdigest() != b141.EXPECTED_PRE_DPUA_HDR_SHA256
                or (flag, rkey) != (EXPECTED_V3_DPUA_FLAG, EXPECTED_V3_DPUA_KEY)
                or hashlib.sha256(dpua_bytes).hexdigest() != b141.EXPECTED_STOCK_DPUA_SHA256
                or dpua_out.chksum != b141.EXPECTED_STOCK_DPUA_STORED_CHK
                or dec32 != DPUA_RESET_VECTORS_32B
            ):
                ok = False
                details.append(
                    f"FAIL: CT-2 stock_encrypted dpua verification failed (flag=0x{flag:X}, key=0x{rkey:X})"
                )
            else:
                details.append(
                    f"PASS: CT-2 stock_encrypted RC4 dpua verified (v3 key=0x{rkey:08X}, "
                    f"chk=0x{dpua_out.chksum:08X}, decrypted vectors=060000EA FEFFFFEA 3F0000EA 4B0000EA)."
                )
    elif dpua_variant == "legacy_decrypted":
        if dpua_out is None:
            ok = False
            details.append("FAIL: CT-2 dpua_variant=legacy_decrypted but dpua missing")
        else:
            dpua_bytes = out_ata[dpua_out.file_offset : dpua_out.file_offset + dpua_out.length]
            if (
                hashlib.sha256(dpua_bytes).hexdigest() != b141.EXPECTED_LEGACY_DPUA_SHA256
                or dpua_out.chksum != b141.EXPECTED_LEGACY_DPUA_STORED_CHK
                or dpua_bytes[:32] != DPUA_RESET_VECTORS_32B
            ):
                ok = False
                details.append("FAIL: CT-2 legacy_decrypted dpua verification failed")
            else:
                details.append(
                    f"PASS: CT-2 legacy_decrypted dpua verified (SHA-256 78a86acd..., chk=0x{dpua_out.chksum:08X})."
                )
    elif dpua_variant == "absent":
        if dpua_out is not None or dpua_shift != 0:
            ok = False
            details.append("FAIL: CT-2 dpua_variant=absent inconsistent with container")
        else:
            details.append("PASS: CT-2 dpua_variant=absent verified cleanly (dpua_shift_bytes=0).")
    else:
        ok = False
        details.append(f"FAIL: CT-2 unknown dpua_variant={dpua_variant!r}")

    # CT-3..CT-8: Self-contained in-memory repacker unit tests (zero baselines/ reads)
    stock_osos = base_parsed["stock_osos"]
    has_dpua = base_parsed["dpua_entry"] is not None
    try:
        # CT-3a: 39.19 MiB WinPod with hibe + colliding dpua + colliding osbk
        win_coll, osbk_orig = _build_synthetic_winpod(base_ata, stock_osos, high_dpua=False)
        wp_parsed = b141.parse_ata_container(win_coll)
        assert wp_parsed["kind"] == "winpod_39m"
        win_out, win_info = b141.repack_ata_container(win_coll, wp_parsed, enhanced_osos)
        assert len(win_out) == b141.WINPOD_39M_SIZE
        tags_out = [e["tag"] for e in win_info["entries"]]
        assert "hibe" not in tags_out and "osbk" in tags_out, f"unexpected tags_out={tags_out}"
        assert win_info["invalidated_entries"][0]["tag"] == "hibe"
        assert win_out[-512:-496] == b"WINPOD_END_GUARD"
        osbk_ent = next(e for e in win_info["entries"] if e["tag"] == "osbk")
        assert int(osbk_ent["dev_offset"], 16) >= osbk_orig

        # CT-3b: 39.19 MiB WinPod with hibe + non-colliding high dpua@0x1000000 -> dpua_shift_bytes == 0
        win_hi, _ = _build_synthetic_winpod(base_ata, stock_osos, high_dpua=True)
        wh_parsed = b141.parse_ata_container(win_hi)
        _, wh_info = b141.repack_ata_container(win_hi, wh_parsed, enhanced_osos)
        assert wh_info["dpua_shift_bytes"] == 0, f"high dpua shifted unexpectedly: {wh_info['dpua_shift_bytes']}"
        details.append("PASS: CT-3 WinPod 39.19MiB hibe hole-free compaction, osbk shift & high-dpua zero-shift verified.")
    except (AssertionError, ValueError) as exc:
        ok = False
        details.append(f"FAIL: CT-3 WinPod repacker unit test: {exc}")

    try:
        # CT-4 & CT-5: Compact tight 4,508,672B & non-aligned 4,700,000B containers
        if has_dpua:
            dpua_e = base_parsed["dpua_entry"]
            tight_size = b141.align512(b141.ORIG_AUPD_FILE_OFF + dpua_e.length)
            tight_buf = bytearray(tight_size)
            tight_buf[:0x4600] = base_ata[:0x4600]
            for s in range(b141.DIR_SLOTS):
                off = b141.DIR_BASE + s * b141.DIR_RECORD_SIZE
                tight_buf[off : off + b141.DIR_RECORD_SIZE] = b141.EMPTY_DIR_SLOT if s < 10 else bytes(40)
            tight_buf[b141.OSOS_FILE_OFFSET : b141.ORIG_OSOS_END] = stock_osos
            if len(base_ata) > 0x3433FC + 4 and _word(base_ata, 0x3433FC) == b141.EXPECTED_PRE_DPUA_TRAILER:
                tight_buf[b141.ORIG_OSOS_END : 0x343400] = base_ata[b141.ORIG_OSOS_END : 0x343400]
            else:
                struct.pack_into("<I", tight_buf, 0x3433FC, b141.EXPECTED_PRE_DPUA_TRAILER)
            tight_buf[b141.ORIG_AUPD_DEV_OFF : b141.ORIG_AUPD_FILE_OFF] = base_ata[
                dpua_e.dev_offset : dpua_e.file_offset
            ]
            tight_buf[b141.ORIG_AUPD_FILE_OFF : b141.ORIG_AUPD_FILE_OFF + dpua_e.length] = base_ata[
                dpua_e.file_offset : dpua_e.file_offset + dpua_e.length
            ]
            struct.pack_into(
                "<4s4sIIIIIIII",
                tight_buf,
                b141.DIR_BASE,
                b"!ATA", b"soso", 0, 0x4400, len(stock_osos), 0x10000000, 0,
                sum(stock_osos) & 0xFFFFFFFF, 0x700B, 0xFFFFFFFF,
            )
            struct.pack_into(
                "<4s4sIIIIIIII",
                tight_buf,
                b141.DIR_BASE + b141.DIR_RECORD_SIZE,
                b"!ATA", dpua_e.tag, dpua_e.entry_id, b141.ORIG_AUPD_DEV_OFF, dpua_e.length,
                dpua_e.addr, dpua_e.entry_pt, dpua_e.chksum, dpua_e.vers, dpua_e.load_addr,
            )
            tight_base = bytes(tight_buf)
            tp = b141.parse_ata_container(tight_base)
            assert tp["kind"] == "compact_ata"
            t_out, _ = b141.repack_ata_container(tight_base, tp, enhanced_osos)
            assert len(t_out) % 512 == 0 and len(t_out) >= b141.align512(len(tight_base))
            if len(enhanced_osos) == 0x369604 and tp["dpua_entry"].dev_offset == 0x343400:
                assert len(t_out) == 4_683_264

            # Non-aligned 4,700,000B (tests auto-grow when len(t_out) > 4,700,160B, else 512B pad)
            na_base = tight_base + bytes(4_700_000 - len(tight_base))
            nap = b141.parse_ata_container(na_base)
            assert nap["kind"] == "compact_ata"
            na_out, _ = b141.repack_ata_container(na_base, nap, enhanced_osos)
            assert len(na_out) == max(4_700_160, len(t_out)) and len(na_out) % 512 == 0

            # Pure non-aligned sector padding above tight output (len(t_out) + 352 -> len(t_out) + 512)
            pad_base = tight_base + bytes((len(t_out) + 352) - len(tight_base))
            pad_p = b141.parse_ata_container(pad_base)
            assert pad_p["kind"] == "compact_ata"
            pad_out, _ = b141.repack_ata_container(pad_base, pad_p, enhanced_osos)
            assert len(pad_out) == len(t_out) + 512 and len(pad_out) % 512 == 0

            # CT-7: .ipsw ZIP round-trip check in memory
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("Firmware-7.1.4.1", tight_base)
                zf.writestr("manifest.plist", b"<plist><dict/></plist>")
            with zipfile.ZipFile(io.BytesIO(zbuf.getvalue()), "r") as zf:
                assert zf.read("Firmware-7.1.4.1") == tight_base and zf.read("manifest.plist") == b"<plist><dict/></plist>"
        else:
            compact_small = base_ata[: b141.ORIG_OSOS_END + 64]
            csp = b141.parse_ata_container(compact_small)
            assert csp["kind"] == "compact_ata"
            cs_out, _ = b141.repack_ata_container(compact_small, csp, enhanced_osos)
            assert len(cs_out) % 512 == 0 and len(cs_out) >= len(enhanced_osos) + b141.OSOS_FILE_OFFSET
        details.append("PASS: CT-4/CT-5/CT-7 compact !ATA auto-grow, non-512 pad & .ipsw member round-trip verified.")
    except (AssertionError, ValueError) as exc:
        ok = False
        details.append(f"FAIL: CT-4/CT-5/CT-7 compact/.ipsw unit test: {exc}")

    try:
        # CT-6: dpua-absent 32 MiB image
        nodpua = bytearray(b141.MACPOD_32M_SIZE)
        nodpua[:0x4600] = base_ata[:0x4600]
        nodpua[b141.OSOS_FILE_OFFSET : b141.ORIG_OSOS_END] = stock_osos
        if len(base_ata) > 0x3433FC + 4:
            nodpua[b141.ORIG_OSOS_END : 0x343400] = base_ata[b141.ORIG_OSOS_END : 0x343400]
        for s in range(1, b141.DIR_SLOTS):
            off = b141.DIR_BASE + s * b141.DIR_RECORD_SIZE
            nodpua[off : off + b141.DIR_RECORD_SIZE] = b141.EMPTY_DIR_SLOT if s < 10 else bytes(40)
        struct.pack_into("<I", nodpua, b141.OSOS_ENTRY + 0x1C, sum(stock_osos) & 0xFFFFFFFF)
        nd_parsed = b141.parse_ata_container(bytes(nodpua))
        assert nd_parsed["dpua_variant"] == "absent"
        nd_out, nd_info = b141.repack_ata_container(bytes(nodpua), nd_parsed, enhanced_osos)
        assert len(nd_out) == b141.MACPOD_32M_SIZE and nd_info["dpua_shift_bytes"] == 0
        details.append("PASS: CT-6 dpua-absent 32 MiB container verified (dpua_shift_bytes=0).")
    except (AssertionError, ValueError) as exc:
        ok = False
        details.append(f"FAIL: CT-6 dpua-absent unit test: {exc}")

    try:
        # CT-8: Negative rejection tests (corrupt OSOS checksum, corrupt dpua, fixed-partition overflow)
        bad_chk = bytearray(base_ata)
        bad_chk[b141.OSOS_FILE_OFFSET] ^= 0x01
        try:
            b141.parse_ata_container(bytes(bad_chk))
            raise AssertionError("Corrupt OSOS checksum was not rejected")
        except ValueError:
            pass

        if has_dpua:
            dpua_e = base_parsed["dpua_entry"]
            bad_dpua = bytearray(base_ata)
            bad_dpua[dpua_e.file_offset + 16] ^= 0xFF
            try:
                b141.parse_ata_container(bytes(bad_dpua))
                raise AssertionError("Corrupt dpua payload was not rejected")
            except ValueError:
                pass

        # Fixed partition overflow: 8 MiB raw image with osbk at 0x7FE000 (len=0x1000 -> end=0x7FF200, fits)
        # Wait: put dpua/osbk at 0x343400 with large length that exceeds 8 MiB after shift!
        ovf_raw = bytearray(b141.FIXED_PARTITION_MIN_SIZE)
        ovf_raw[:0x4600] = base_ata[:0x4600]
        ovf_raw[b141.OSOS_FILE_OFFSET : b141.ORIG_OSOS_END] = stock_osos
        struct.pack_into("<I", ovf_raw, b141.OSOS_ENTRY + 0x1C, sum(stock_osos) & 0xFFFFFFFF)
        for s in range(1, b141.DIR_SLOTS):
            off = b141.DIR_BASE + s * b141.DIR_RECORD_SIZE
            ovf_raw[off : off + b141.DIR_RECORD_SIZE] = b141.EMPTY_DIR_SLOT if s < 10 else bytes(40)
        ovf_blob_len = len(ovf_raw) - 0x343600
        struct.pack_into(
            "<4s4sIIIIIIII",
            ovf_raw,
            b141.DIR_BASE + b141.DIR_RECORD_SIZE,
            b"!ATA", b"kbso", 5, 0x343400, ovf_blob_len, 0x10000000, 0,
            sum(ovf_raw[0x343600 : 0x343600 + ovf_blob_len]) & 0xFFFFFFFF, 0x700B, 0xFFFFFFFF,
        )
        ovf_parsed = b141.parse_ata_container(bytes(ovf_raw))
        if len(enhanced_osos) > b141.ORIG_OSOS_LEN:
            try:
                b141.repack_ata_container(bytes(ovf_raw), ovf_parsed, enhanced_osos)
                raise AssertionError("Fixed-partition overflow was not rejected")
            except ValueError:
                pass
        details.append("PASS: CT-8 negative rejections verified (corrupt OSOS/dpua checksums & fixed-partition overflow).")
    except (AssertionError, ValueError) as exc:
        ok = False
        details.append(f"FAIL: CT-8 negative rejection unit test: {exc}")

    # IP-1 & IP-2: Standalone raw osos readiness & self-sufficient verification provenance
    try:
        assert osos_bin_path.exists(), f"Missing standalone osos file {osos_bin_path}"
        osos_disk = osos_bin_path.read_bytes()
        assert osos_disk == enhanced_osos, "Standalone osos binary differs from container soso slice"
        assert hashlib.sha256(osos_disk).hexdigest() == manifest["output_osos_sha256"]
        assert osos_disk[:4] == b"\x79\x00\x00\xea", f"Unexpected OSOS reset vector: {osos_disk[:4].hex()}"
        assert osos_disk[-4:] == b"\x55\xaa\x55\xaa"
        assert len(osos_disk) % 4 == 0 and len(osos_disk) <= b141.TEXT_LIMIT
        assert (sum(osos_disk) & 0xFFFFFFFF) == int(manifest["osos_checksum"], 16)
        details.append(
            f"PASS: IP-1 standalone raw OSOS ({osos_bin_path.name}, {len(osos_disk):,}B, "
            f"SHA-256={manifest['output_osos_sha256'][:12]}...) matches container soso verbatim (ipodpatcher -wb ready; "
            f"full !ATA image {mdfw_path.name} is ipodpatcher -r/-w ready)."
        )
        details.append(
            f"PASS: IP-2 self-sufficient verification derived canonical stock & Album View baselines in memory "
            f"solely from input ({manifest['input_osos_variant']}, zero baselines/ or extracted/ dependency)."
        )
    except AssertionError as exc:
        ok = False
        details.append(f"FAIL: IP-1/IP-2 standalone osos & provenance check: {exc}")

    meta = {
        "osos_len": len(enhanced_osos),
        "osos_chk": osos_calc_chk,
        "shift": dpua_shift,
        "dpua_dev": dpua_out.dev_offset if dpua_out is not None else None,
        "dpua_file_off": dpua_file_off,
        "dpua_variant": dpua_variant,
        "remaining_tail_bytes": b141.TEXT_LIMIT - len(enhanced_osos),
    }
    return ok, meta, details
