#!/usr/bin/env python3
"""Generate dist/pixo141plus-v1.1.0.ipepatch from the frozen build (read-only on build/ and extracted/).

Patch = op stream rebuilding the final osos:
  ["c", src_off, len]   copy from the USER'S input osos (no Apple bytes stored)
  ["d", blob_off, len]  literal bytes from our payload (hook edits, code, resources)
The 32 Album View byte positions are always literal, so stock and
miniwithAlbumV2-2G inputs normalize to a bit-identical output.

Usage: python3 scripts/make_ipepatch.py [--audit-only]
"""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import lzma
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from apply_patch import MAGIC, read_patch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
STOCK = ROOT / "extracted" / "stock_osos.bin"
ALBUM = ROOT / "extracted" / "clean_album_osos.bin"
FINAL = ROOT / "build" / "mini2g_141_enhanced_osos.bin"
MANIFEST = ROOT / "build" / "build_manifest.json"
OUT = ROOT / "dist" / "pixo141plus-v1.1.0.ipepatch"

H_STOCK = "346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d"
H_ALBUM = "2370c1305b6bef59882edf228508d7e5a6effd79dd09bbe4657732d13f36b726"
H_FINAL = "20bbd69280226c235d6b3c268d1475483aa0229dc5ff233bb73ce971bb5eea6f"
H_MDFW = "8ff3f64e7fd80fdbafe708b3776c57b8b97defad08fa35b01eaaa2a88f75ebeb"
TAIL_START, TAIL_END = 0x33EC3C, 0x3729BC
GAP, MIN_COPY, WIN = 16, 32, 16


def sha(b) -> str:
    return hashlib.sha256(b).hexdigest()


def build_index(stock: bytes) -> dict:
    return {stock[i : i + WIN]: i for i in range(len(stock) - WIN, -1, -1)}  # first occurrence wins


def build(stock: bytes, album: bytes, final: bytes):
    n = len(stock)
    album_pos = {i for i in range(n) if stock[i] != album[i]}
    assert len(album_pos) == 32, len(album_pos)
    diff = [i for i in range(n) if stock[i] != final[i] or i in album_pos]
    # merge diffs (gap <= GAP) into hunks inside stock range, then the tail hunk
    hunks = []
    for i in diff:
        if hunks and i - hunks[-1][1] <= GAP:
            hunks[-1][1] = i + 1
        else:
            hunks.append([i, i + 1])
    # extend last hunk through the whole appended tail
    assert hunks[-1][1] >= TAIL_START
    hunks[-1][1] = len(final)
    index = build_index(stock)

    ap_sorted = sorted(album_pos)

    def overlaps_album(s, ln):
        k = bisect.bisect_left(ap_sorted, s)
        return k < len(ap_sorted) and ap_sorted[k] < s + ln

    ops, blob = [], bytearray()

    def lit(data):
        if not data:
            return
        if ops and ops[-1][0] == "d" and ops[-1][1] + ops[-1][2] == len(blob):
            ops[-1][2] += len(data)
        else:
            ops.append(["d", len(blob), len(data)])
        blob.extend(data)

    def cp(s, ln):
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
            s = index.get(final[i : i + WIN])
            if s is not None:
                m = WIN
                while i + m < he and s + m < n and final[i + m] == stock[s + m]:
                    m += 1
                if m >= MIN_COPY and not overlaps_album(s, m):
                    cp(s, m)
                    i += m
                    continue
            lit(final[i : i + 1])
            i += 1
        pos = he
    return ops, bytes(blob), hunks, sorted(album_pos)


def audit(blob: bytes, stock: bytes, limit=0x33EC3C) -> int:
    """Count >=64-byte spans of the payload equal to stock[0:limit] at ANY offset."""
    win = 32
    idx = {}
    for i in range(limit - win + 1):
        idx.setdefault(stock[i : i + win], []).append(i)
    bad = 0
    i = 0
    while i + 64 <= len(blob):
        for s in idx.get(blob[i : i + win], ()):
            if stock[s : s + 64] == blob[i : i + 64] and s + 64 <= limit:
                bad += 1
                break
        i += 1
    return bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audit-only", action="store_true")
    a = ap.parse_args()
    stock, album, final = STOCK.read_bytes(), ALBUM.read_bytes(), FINAL.read_bytes()
    assert (sha(stock), sha(album), sha(final)) == (H_STOCK, H_ALBUM, H_FINAL), "input hash mismatch"
    ops, blob, hunks, album_pos = build(stock, album, final)
    man = json.loads(MANIFEST.read_text())
    meta = {
        "name": "Pixo OS 1.4.1 Plus", "version": "1.1.0",
        "target": "iPod mini 2G (PP5022, A1051) Apple firmware 1.4.1",
        "src_len": len(stock), "dst_len": len(final),
        "stock_osos_sha256": H_STOCK, "album_osos_sha256": H_ALBUM,
        "dst_osos_sha256": H_FINAL, "dst_osos_checksum": man["osos_checksum"],
        "macpod_32m_output_sha256": H_MDFW,
        "macpod_dpua_shift_bytes": man["dpua_shift_bytes"],
        "macpod_dpua_dev_offset": man["new_dpua_dev_offset"],
        "album_view_positions": len(album_pos),
        "tail": [TAIL_START, TAIL_END],
        "blob_sha256": sha(blob), "blob_len": len(blob), "hunks": len(hunks),
        "ops": ops,
        "notice": "Contains no Apple ROM bytes: only our code/resources and edit records.",
    }
    mj = json.dumps(meta, separators=(",", ":")).encode()
    comp = lzma.compress(blob, preset=9 | lzma.PRESET_EXTREME)
    OUT.parent.mkdir(exist_ok=True)
    if not a.audit_only:
        OUT.write_bytes(MAGIC + struct.pack("<I", len(mj)) + mj + struct.pack("<I", len(comp)) + comp)
    m2, b2 = read_patch(OUT)
    assert b2 == blob
    bad = audit(blob, stock)
    print(f"ops={len(ops)} hunks={len(hunks)} payload={len(blob)} B patch={OUT.stat().st_size} B")
    print(f"stock>=64B spans in payload (outside intentional hunks): {bad}")
    return 0 if bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
