#!/usr/bin/env python3
"""Apply the Pixo OS 1.4.1 Plus `.ipepatch` to YOUR OWN stock iPod mini 2G firmware.

Pure Python 3.9+ standard library: no compiler, no third-party modules, no network.

The `.ipepatch` file contains ONLY our compiled code/resources plus hook records
(`COPY` records point into your own firmware; no Apple bytes are shipped).

Accepted inputs (auto-detected):
  * 32 MiB MacPod !ATA partition dump       (ipodpatcher -r / dd of Apple_MDFW)
  * 39.19 MiB (41,094,144 B) WinPod dump    (hibe is dropped, dpua/osbk shifted)
  * compact !ATA image / raw partition dump
  * Apple .ipsw (Firmware-* member is patched; archive metadata preserved)
  * raw osos image (3,402,816 B)            (ipodpatcher -rb / -wb)
Stock 1.4.1 and `miniwithAlbumV2-2G` (Album View) pre-patched osos both yield a
bit-identical patched osos.

Usage:  python3 scripts/apply_patch.py dist/pixo141plus-v1.1.0.ipepatch INPUT OUTPUT
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import lzma
import struct
import sys
import zipfile
from pathlib import Path

MAGIC = b"IPEPATCH1\n"
SECTOR = 0x200
HEADER_MAGIC_OFFSET = 0x100
HEADER_DIR_INFO_OFFSET = 0x104
DIR_SLOTS = 12
DIR_RECORD_SIZE = 40
EMPTY_DIR_SLOT = bytes(36) + b"\xff\xff\xff\xff"
OSOS_FILE_OFFSET = 0x4600
ORIG_OSOS_LEN = 0x33EC40
ORIG_AUPD_LEN = 0x109448
TEXT_LIMIT = 0x00390000
END_MARKER = b"\x55\xaa\x55\xaa"
MACPOD_32M_SIZE = 32 * 1024 * 1024
WINPOD_39M_SIZE = 41_094_144
FIXED_PARTITION_MIN_SIZE = 8 * 1024 * 1024

DPUA_OK = {  # (sha256, byte-sum, stored checksum): stock-encrypted / legacy-decrypted
    ("62fab4bdca7c6645212f11d13152f8350c338c230bf2367ec807da98496437e9", 0x0843617B, 0x0C13D674),
    ("78a86acdfa62a5121a6dcc4aa3a59e467d4b54940c5b4d604009465e0e91c469", 0x0C13D674, 0x0843617B),
}


def sha(b) -> str:
    return hashlib.sha256(b).hexdigest()


def align512(n: int) -> int:
    return (n + SECTOR - 1) // SECTOR * SECTOR


# --------------------------------------------------------------------------- patch file
def read_patch(path: Path) -> tuple[dict, bytes]:
    raw = Path(path).read_bytes()
    if raw[: len(MAGIC)] != MAGIC:
        raise ValueError("Not an .ipepatch file (bad magic)")
    p = len(MAGIC)
    (jl,) = struct.unpack_from("<I", raw, p)
    meta = json.loads(raw[p + 4 : p + 4 + jl])
    p += 4 + jl
    (bl,) = struct.unpack_from("<I", raw, p)
    blob = lzma.decompress(raw[p + 4 : p + 4 + bl])
    if sha(blob) != meta["blob_sha256"]:
        raise ValueError("Patch payload corrupted (blob SHA-256 mismatch)")
    return meta, blob


def apply_to_osos(meta: dict, blob: bytes, osos: bytes) -> bytes:
    """Return patched osos from stock or Album-View-prepatched osos."""
    if len(osos) != meta["src_len"] or osos[-4:] != END_MARKER:
        raise ValueError(f"Unexpected osos length/end marker (len={len(osos)})")
    h = sha(osos)
    if h not in (meta["stock_osos_sha256"], meta["album_osos_sha256"]):
        raise ValueError(
            f"Unsupported osos SHA-256 {h}; need stock Apple 1.4.1 ({meta['stock_osos_sha256']}) "
            f"or miniwithAlbumV2-2G ({meta['album_osos_sha256']})"
        )
    out = bytearray()
    for op in meta["ops"]:
        kind, a, b = op
        if kind == "c":  # copy from input: (src_off, len)
            out += osos[a : a + b]
        else:  # "d": literal from payload: (blob_off, len)
            out += blob[a : a + b]
    out = bytes(out)
    if len(out) != meta["dst_len"] or sha(out) != meta["dst_osos_sha256"]:
        raise ValueError("Patched osos SHA-256 mismatch: refusing to write output")
    return out


# --------------------------------------------------------------------------- !ATA container
def parse_ata(raw: bytes, meta: dict) -> dict:
    if len(raw) < OSOS_FILE_OFFSET + ORIG_OSOS_LEN:
        raise ValueError("Image too small for Mini 2G 1.4.1 osos")
    if raw[HEADER_MAGIC_OFFSET : HEADER_MAGIC_OFFSET + 4] != b"]ih[":
        raise ValueError("Missing Apple [hi] header magic at 0x100")
    dir_off, _hdr, fmt = struct.unpack_from("<IHH", raw, HEADER_DIR_INFO_OFFSET)
    if dir_off != 0x4000 or fmt != 3:
        raise ValueError("Unsupported Apple firmware directory header")
    dir_base = dir_off + SECTOR
    entries = []
    for slot in range(DIR_SLOTS):
        ro = dir_base + slot * DIR_RECORD_SIZE
        f = struct.unpack_from("<4s4sIIIIIIII", raw, ro)
        magic, tag, eid, dev, ln, addr, ep, chk, vers, load = f
        if magic == b"!ATA":
            if dev % SECTOR or ln == 0 or dev + SECTOR + ln > len(raw):
                raise ValueError(f"Out-of-bounds !ATA slot {slot} ({tag!r})")
            entries.append(dict(slot=slot, magic=magic, tag=tag, id=eid, dev=dev, len=ln,
                                addr=addr, ep=ep, chk=chk, vers=vers, load=load))
        elif magic != b"\0\0\0\0":
            raise ValueError(f"Unexpected non-!ATA magic at slot {slot}")
    oo = [e for e in entries if e["tag"] in (b"soso", b"osos")]
    if len(oo) != 1:
        raise ValueError("Expected exactly one osos entry")
    osos = oo[0]
    if osos["dev"] != 0x4400 or osos["len"] != ORIG_OSOS_LEN:
        raise ValueError("Unexpected osos geometry (not Mini 2G 1.4.1)")
    body = raw[OSOS_FILE_OFFSET : OSOS_FILE_OFFSET + ORIG_OSOS_LEN]
    if sum(body) & 0xFFFFFFFF != osos["chk"]:
        raise ValueError("Input osos directory checksum mismatch")
    dp = [e for e in entries if e["tag"] in (b"dpua", b"aupd")]
    if len(dp) > 1:
        raise ValueError("More than one dpua entry")
    if dp:
        d = dp[0]
        blob = raw[d["dev"] + SECTOR : d["dev"] + SECTOR + d["len"]]
        if d["len"] != ORIG_AUPD_LEN or (sha(blob), sum(blob) & 0xFFFFFFFF, d["chk"]) not in DPUA_OK:
            raise ValueError("Unrecognized dpua payload")
    if len(raw) == MACPOD_32M_SIZE:
        kind = "macpod_32m"
    elif len(raw) == WINPOD_39M_SIZE:
        kind = "winpod_39m"
    elif len(raw) >= FIXED_PARTITION_MIN_SIZE and len(raw) % SECTOR == 0:
        kind = "partition_raw"
    else:
        kind = "compact_ata"
    return dict(kind=kind, dir_base=dir_base, entries=entries, osos=osos, osos_bytes=body)


def repack_ata(raw: bytes, parsed: dict, new_osos: bytes) -> bytes:
    kind, dir_base = parsed["kind"], parsed["dir_base"]
    entries, osos = parsed["entries"], parsed["osos"]
    ofo = OSOS_FILE_OFFSET
    orig_end = ofo + ORIG_OSOS_LEN
    orig_end_al = align512(orig_end)
    extra = len(new_osos) - ORIG_OSOS_LEN
    new_end = ofo + len(new_osos)
    new_end_al = align512(new_end)
    kept = sorted((e for e in entries if e is not osos and e["tag"] not in (b"ebih", b"hibe")),
                  key=lambda e: e["dev"])
    prev = orig_end_al
    for e in kept:
        if e["dev"] < orig_end_al or e["dev"] < prev:
            raise ValueError(f"Overlapping/low !ATA entry {e['tag']!r}")
        prev = align512(e["dev"] + SECTOR + e["len"])
    cursor = new_end_al
    plan = []
    for i, e in enumerate(kept):
        if i == 0 and extra > 0 and e["dev"] == orig_end_al:
            nd = orig_end_al + align512(extra)
        elif e["dev"] < cursor:
            nd = cursor
        else:
            nd = e["dev"]
        plan.append((e, nd))
        cursor = align512(nd + SECTOR + e["len"])
    if kind == "compact_ata":
        out = bytearray(raw) + bytes(max(0, align512(max(len(raw), cursor)) - len(raw)))
    else:
        if cursor > len(raw):
            raise ValueError(f"Fixed {kind} partition overflow (need 0x{cursor:X}, have 0x{len(raw):X})")
        out = bytearray(raw)
    for i in range(len(plan) - 1, -1, -1):
        e, nd = plan[i]
        if nd == e["dev"]:
            continue
        fo = e["dev"] + SECTOR
        src_end = min(len(raw), align512(fo + e["len"])) if kind == "compact_ata" else fo + e["len"]
        delta = nd - e["dev"]
        if i == 0 and extra > 0 and e["dev"] == orig_end_al:
            out[orig_end + delta : src_end + delta] = raw[orig_end:src_end]
        else:
            out[nd : nd + (src_end - e["dev"])] = raw[e["dev"] : src_end]
    out[ofo:new_end] = new_osos
    if extra > 0:
        if plan and plan[0][0]["dev"] == orig_end_al:
            bs = plan[0][1] - plan[0][0]["dev"]
            out[new_end : orig_end + bs] = bytes(bs - extra)
        else:
            out[new_end:new_end_al] = bytes(new_end_al - new_end)
    recs = [(osos, osos["dev"], len(new_osos), sum(new_osos) & 0xFFFFFFFF)]
    recs += [(e, nd, e["len"], e["chk"]) for e, nd in plan]
    maxslot = max(e["slot"] for e in entries)
    for si, (e, dev, ln, chk) in enumerate(recs):
        struct.pack_into("<4s4sIIIIIIII", out, dir_base + si * DIR_RECORD_SIZE, e["magic"], e["tag"],
                         e["id"], dev, ln, e["addr"], e["ep"], chk, e["vers"], e["load"])
    for si in range(len(recs), maxslot + 1):
        out[dir_base + si * DIR_RECORD_SIZE : dir_base + (si + 1) * DIR_RECORD_SIZE] = EMPTY_DIR_SLOT
    return bytes(out)


# --------------------------------------------------------------------------- top level
def patch_bytes(meta: dict, blob: bytes, data: bytes) -> tuple[bytes, str]:
    """Patch raw osos or !ATA bytes."""
    if len(data) == meta["src_len"] and data[-4:] == END_MARKER and data[HEADER_MAGIC_OFFSET:HEADER_MAGIC_OFFSET + 4] != b"]ih[":
        return apply_to_osos(meta, blob, data), "raw_osos"
    parsed = parse_ata(data, meta)
    new = apply_to_osos(meta, blob, parsed["osos_bytes"])
    return repack_ata(data, parsed, new), parsed["kind"]


def patch_file(meta: dict, blob: bytes, src: Path, dst: Path) -> str:
    raw = Path(src).read_bytes()
    if raw[:4] == b"PK\x03\x04":
        with zipfile.ZipFile(io.BytesIO(raw)) as zf:
            infos = zf.infolist()
            fw = [i for i in infos if not i.is_dir() and Path(i.filename).name.startswith("Firmware-")]
            if len(fw) != 1:
                raise ValueError("Expected exactly one Firmware-* member in .ipsw")
            payload = {i.filename: zf.read(i.filename) for i in infos if not i.is_dir()}
        new, kind = patch_bytes(meta, blob, payload[fw[0].filename])
        payload[fw[0].filename] = new
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            for i in infos:
                zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
                zi.compress_type = i.compress_type
                zi.external_attr = i.external_attr
                zi.create_system = i.create_system
                zf.writestr(zi, b"" if i.is_dir() else payload[i.filename], compress_type=i.compress_type)
        Path(dst).write_bytes(buf.getvalue())
        return "ipsw/" + kind
    new, kind = patch_bytes(meta, blob, raw)
    Path(dst).write_bytes(new)
    return kind


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("patch", type=Path)
    ap.add_argument("input", type=Path, help="your own stock/Album-View osos, !ATA dump or .ipsw")
    ap.add_argument("output", type=Path, help="new file (never overwritten)")
    a = ap.parse_args()
    if a.output.exists():
        print(f"Refusing to overwrite {a.output}", file=sys.stderr)
        return 2
    try:
        meta, blob = read_patch(a.patch)
        kind = patch_file(meta, blob, a.input, a.output)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"Patch refused: {exc}", file=sys.stderr)
        return 1
    print(f"OK [{kind}] -> {a.output}  sha256={sha(a.output.read_bytes())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
