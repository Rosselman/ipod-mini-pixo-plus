#!/usr/bin/env python3
"""Generate v1.2.0 dual-target .ipepatch files in dist/ (read-only on baselines/, build/, extracted/).

Patch = op stream rebuilding the final osos:
  ["c", src_off, len]   copy from the USER'S input osos (no Apple bytes stored)
  ["d", blob_off, len]  literal bytes from our payload (hook edits, code, resources)
The 32 Album View byte positions are always literal, so stock and
Album-View pre-patched inputs normalize to a bit-identical output.

Usage: python3 scripts/make_ipepatch.py [--target {mini2g,mini1g,all}] [--audit-only]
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
from apply_patch import MAGIC, PATCH_VERSION, read_patch  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# Mini 2G (PP5022, hw_ver == 7)
STOCK = ROOT / "extracted" / "stock_osos.bin"
ALBUM = ROOT / "extracted" / "clean_album_osos.bin"
FINAL = ROOT / "build" / "mini2g_141_enhanced_osos.bin"
MANIFEST = ROOT / "build" / "build_manifest.json"
OUT = ROOT / "dist" / f"pixo141plus-v{PATCH_VERSION}-mini2g.ipepatch"

H_STOCK = "346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d"
H_ALBUM = "2370c1305b6bef59882edf228508d7e5a6effd79dd09bbe4657732d13f36b726"
H_FINAL = "f176b1003a7c99b7f8499c54609ed53361a0e3f3a58c97abc8b1c6f61e698c2d"
H_MDFW = "f84736ab59219c1aa2ac6edc9972a059b2c9dd4f575fefe54f136c00d27ec0ae"
TAIL_START, TAIL_END = 0x33EC3C, 0x3729BC

# Mini 1G (PP5020, hw_ver == 4) [Experimental]
STOCK_1G = ROOT / "baselines" / "mini1g" / "stock_mini1g_osos.bin"
FINAL_1G = ROOT / "build" / "mini1g" / "mini1g_141_enhanced_osos.bin"
MANIFEST_1G = ROOT / "build" / "mini1g" / "build_manifest.json"
OUT_1G = ROOT / "dist" / f"pixo141plus-v{PATCH_VERSION}-mini1g.ipepatch"

H_STOCK_1G = "2f844307acf62702fc247b19a148f35d497ce59d6ef7790b242200b5d64b09df"
H_ALBUM_1G = "937005e3af309c3cd38640bdb1e4a95ca1066507d74e0839065db48f985b31cd"
H_FINAL_1G = "2b2f443fa3fc9f8e54980a8edd17f38486ded7ef951c35a9dbd4f37fe3fb055d"
H_FW_1G = "8becfcf33b31e84f2123067c146ce4ca6cee5ce61d6b876884b6c6199c93e995"
TAIL_START_1G, TAIL_END_1G = 0x33ECE4, 0x372A40
ALBUM_VIEW_SPANS_1G = (
    (0x1AEEBC, 0x1AF1D8),
    (0x1B0AFC, 0x1B0D34),
    (0x1B10F8, 0x1B11BC),
)

TARGETS = {
    "mini2g": {
        "target": "mini2g",
        "model": "iPod mini 2nd Gen (A1051, PP5022, 1.4.1)",
        "experimental": False,
        "hw_ver": 7,
        "stock": STOCK,
        "album": ALBUM,
        "final": FINAL,
        "manifest": MANIFEST,
        "out": OUT,
        "h_stock": H_STOCK,
        "h_album": H_ALBUM,
        "h_final": H_FINAL,
        "tail": (TAIL_START, TAIL_END),
        "container_hash_key": "macpod_32m_output_sha256",
        "container_hash": H_MDFW,
    },
    "mini1g": {
        "target": "mini1g",
        "model": "iPod mini 1st Gen (A1051, PP5020, 1.4.1) [Experimental]",
        "experimental": True,
        "hw_ver": 4,
        "stock": STOCK_1G,
        "album": None,
        "final": FINAL_1G,
        "manifest": MANIFEST_1G,
        "out": OUT_1G,
        "h_stock": H_STOCK_1G,
        "h_album": H_ALBUM_1G,
        "h_final": H_FINAL_1G,
        "tail": (TAIL_START_1G, TAIL_END_1G),
        "container_hash_key": "compact_ata_output_sha256",
        "container_hash": H_FW_1G,
    },
}

GAP, MIN_COPY, WIN = 16, 32, 16


def sha(b) -> str:
    return hashlib.sha256(b).hexdigest()


def derive_1g_album_osos(stock_1g: bytes, final_1g: bytes) -> bytes:
    """Derive canonical 1G Album-View osos over the 32-byte 1G ALBUM_VIEW_SPANS (+0x348 vs 2G)."""
    album_1g = bytearray(stock_1g)
    diff_1g = []
    for lo, hi in ALBUM_VIEW_SPANS_1G:
        for i in range(lo, hi):
            if stock_1g[i] != final_1g[i]:
                album_1g[i] = final_1g[i]
                diff_1g.append(i)
    assert len(diff_1g) == 32, f"Expected 32 1G Album View bytes, got {len(diff_1g)}"
    if STOCK.exists() and ALBUM.exists():
        stock_2g, album_2g = STOCK.read_bytes(), ALBUM.read_bytes()
        diff_2g = [i for i in range(len(stock_2g)) if stock_2g[i] != album_2g[i]]
        assert diff_1g == [i + 0x348 for i in diff_2g], "1G Album View offsets != 2G + 0x348"
        for i1, i2 in zip(diff_1g, diff_2g):
            assert stock_1g[i1] == stock_2g[i2] and album_1g[i1] == album_2g[i2], (
                f"1G/2G Album View byte mismatch at 0x{i1:X} vs 0x{i2:X}"
            )
    out = bytes(album_1g)
    assert sha(out) == H_ALBUM_1G, f"1G album SHA-256 mismatch: {sha(out)}"
    return out


def build_index(stock: bytes) -> dict:
    return {stock[i : i + WIN]: i for i in range(len(stock) - WIN, -1, -1)}  # first occurrence wins


def build(stock: bytes, album: bytes, final: bytes, tail_start: int = TAIL_START):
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
    assert hunks[-1][1] >= tail_start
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


def audit(blob: bytes, stock: bytes, limit: int | None = None) -> int:
    """Count >=64-byte spans of the payload equal to stock[0:limit] at ANY offset."""
    if limit is None:
        limit = len(stock) - 4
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


def generate_target(cfg: dict, *, audit_only: bool, stocks_to_audit: list[tuple[str, bytes, int]]) -> int:
    stock = cfg["stock"].read_bytes()
    final = cfg["final"].read_bytes()
    if cfg["album"] is not None:
        album = cfg["album"].read_bytes()
    else:
        album = derive_1g_album_osos(stock, final)
    assert (sha(stock), sha(album), sha(final)) == (cfg["h_stock"], cfg["h_album"], cfg["h_final"]), (
        f"input hash mismatch for {cfg['target']}"
    )
    tail_start, tail_end = cfg["tail"]
    assert len(final) == tail_end, f"{cfg['target']} len {len(final)} != 0x{tail_end:X}"
    ops, blob, hunks, album_pos = build(stock, album, final, tail_start=tail_start)
    man = json.loads(cfg["manifest"].read_text())
    meta = {
        "name": "Pixo OS 1.4.1 Plus",
        "version": PATCH_VERSION,
        "target": cfg["target"],
        "model": cfg["model"],
        "experimental": cfg["experimental"],
        "hw_ver": cfg["hw_ver"],
        "src_len": len(stock),
        "dst_len": len(final),
        "stock_osos_sha256": cfg["h_stock"],
        "album_osos_sha256": cfg["h_album"],
        "dst_osos_sha256": cfg["h_final"],
        "dst_osos_checksum": man["osos_checksum"],
        cfg["container_hash_key"]: cfg["container_hash"],
        "dpua_shift_bytes": man["dpua_shift_bytes"],
        "dpua_dev_offset": man["new_dpua_dev_offset"],
        "macpod_dpua_shift_bytes": man["dpua_shift_bytes"],
        "macpod_dpua_dev_offset": man["new_dpua_dev_offset"],
        "album_view_positions": len(album_pos),
        "tail": [tail_start, tail_end],
        "blob_sha256": sha(blob),
        "blob_len": len(blob),
        "hunks": len(hunks),
        "ops": ops,
        "notice": "Contains no Apple ROM bytes: only our code/resources and edit records.",
    }
    mj = json.dumps(meta, separators=(",", ":")).encode()
    comp = lzma.compress(blob, preset=9 | lzma.PRESET_EXTREME)
    out_path = cfg["out"]
    out_path.parent.mkdir(exist_ok=True)
    if not audit_only:
        out_path.write_bytes(MAGIC + struct.pack("<I", len(mj)) + mj + struct.pack("<I", len(comp)) + comp)
    m2, b2 = read_patch(out_path)
    assert b2 == blob and m2["target"] == cfg["target"]
    patch_sha = sha(out_path.read_bytes())
    print(
        f"[{cfg['target']}] ops={len(ops)} hunks={len(hunks)} payload={len(blob)} B "
        f"patch={out_path.stat().st_size} B ({out_path.name}) sha256={patch_sha}"
    )
    total_bad = 0
    for rom_name, s_bytes, lim in stocks_to_audit:
        bad = audit(blob, s_bytes, limit=lim)
        print(f"  audit vs {rom_name} stock[0:0x{lim:X}]: {bad} spans >=64B")
        total_bad += bad
    return total_bad


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=("mini2g", "mini1g", "all"), default="all")
    ap.add_argument("--audit-only", action="store_true")
    a = ap.parse_args()

    stocks_to_audit = [
        ("mini2g", STOCK.read_bytes(), TAIL_START),
        ("mini1g", STOCK_1G.read_bytes(), TAIL_START_1G),
    ]
    selected = ["mini2g", "mini1g"] if a.target == "all" else [a.target]
    total_bad = 0
    for tid in selected:
        total_bad += generate_target(TARGETS[tid], audit_only=a.audit_only, stocks_to_audit=stocks_to_audit)
    return 0 if total_bad == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
