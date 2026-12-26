#!/usr/bin/env python3
"""Apply the Pixo Plus `.ipepatch` to YOUR OWN stock iPod mini 1G or 2G firmware.

Pure Python 3.9+ standard library: no compiler, no third-party modules, no network.

The `.ipepatch` file contains ONLY our compiled code/resources plus hook records
(`COPY` records point into your own firmware; no Apple bytes are shipped).

Accepted inputs (auto-detected):
  * 32 MiB MacPod !ATA partition dump       (ipodpatcher -r / dd of Apple_MDFW)
  * 39.19 MiB (41,094,144 B) WinPod dump    (hibe is dropped, dpua/osbk shifted)
  * compact !ATA image / raw partition dump
  * Apple/HP .ipsw                          (iPod_7.1.4.1 / 3.1.4.1 / 6.1.4.1; metadata preserved)
  * raw osos image                          (ipodpatcher -rb / -wb)
Stock 1.4.1 and Album-View pre-patched osos both yield a bit-identical patched osos.

Usage:  python3 scripts/apply_patch.py auto INPUT OUTPUT
        python3 scripts/apply_patch.py dist/ INPUT OUTPUT
        python3 scripts/apply_patch.py dist/pixo-plus-v1.3.2-mini2g.ipepatch INPUT OUTPUT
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
PATCH_VERSION = "1.3.2"
SECTOR = 0x200
HEADER_MAGIC_OFFSET = 0x100
HEADER_DIR_INFO_OFFSET = 0x104
DIR_SLOTS = 12
DIR_RECORD_SIZE = 40
EMPTY_DIR_SLOT = bytes(36) + b"\xff\xff\xff\xff"
OSOS_FILE_OFFSET = 0x4600
ORIG_OSOS_LEN = 0x33EC40  # Mini 2G default kept for backward-compatible callers
ORIG_AUPD_LEN = 0x109448
TEXT_LIMIT = 0x00390000
END_MARKER = b"\x55\xaa\x55\xaa"
MACPOD_32M_SIZE = 32 * 1024 * 1024
WINPOD_39M_SIZE = 41_094_144
FIXED_PARTITION_MIN_SIZE = 8 * 1024 * 1024

TARGET_SPECS: dict[str, dict] = {
    "mini2g": {
        "target": "mini2g",
        "label": "iPod mini 2nd Gen (A1051, PP5022, 1.4.1)",
        "short_label": "iPod mini 2nd Gen (2G, PP5022)",
        "experimental": False,
        "orig_osos_len": 0x33EC40,
        "stock_osos_sha256": "346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d",
        "album_osos_sha256": "2370c1305b6bef59882edf228508d7e5a6effd79dd09bbe4657732d13f36b726",
        "dst_osos_len": 0x38962C,
        "dst_osos_sha256": "841212609de1b2f828b6dabf38caece15da079a7b166c66ee6d5861dbcf67f38",
        "patch_filename": f"pixo-plus-v{PATCH_VERSION}-mini2g.ipepatch",
        "dpua_ok": {
            ("62fab4bdca7c6645212f11d13152f8350c338c230bf2367ec807da98496437e9", 0x0843617B, 0x0C13D674),
            ("78a86acdfa62a5121a6dcc4aa3a59e467d4b54940c5b4d604009465e0e91c469", 0x0C13D674, 0x0843617B),
        },
    },
    "mini1g": {
        "target": "mini1g",
        "label": "iPod mini 1st Gen (A1051, PP5020, 1.4.1) [Experimental]",
        "short_label": "iPod mini 1st Gen (1G, PP5020) [Experimental]",
        "experimental": True,
        "orig_osos_len": 0x33ECE8,
        "stock_osos_sha256": "2f844307acf62702fc247b19a148f35d497ce59d6ef7790b242200b5d64b09df",
        "album_osos_sha256": "937005e3af309c3cd38640bdb1e4a95ca1066507d74e0839065db48f985b31cd",
        "dst_osos_len": 0x3896B0,
        "dst_osos_sha256": "a61bab449f4ee7fdb26891c582565910760dd1e7719b667aaa1a523b121898a3",
        "patch_filename": f"pixo-plus-v{PATCH_VERSION}-mini1g.ipepatch",
        "dpua_ok": {
            ("71a1c7a18453fe72783808bab092a2c2688e6244170fd2e5381a3a943d15d667", 0x0842B04A, 0x0C322350),
            ("d8d25355be27f562e99ab0c1a8455e7d959409b6268273b288db5d846820e70d", 0x0C322350, 0x0C322350),
            ("d8d25355be27f562e99ab0c1a8455e7d959409b6268273b288db5d846820e70d", 0x0C322350, 0x0842B04A),
        },
    },
}

PATCH_FILENAMES: dict[str, str] = {k: v["patch_filename"] for k, v in TARGET_SPECS.items()}
DPUA_OK = TARGET_SPECS["mini2g"]["dpua_ok"]
_RAW_OSOS_LENGTHS = {s["orig_osos_len"] for s in TARGET_SPECS.values()} | {
    s["dst_osos_len"] for s in TARGET_SPECS.values()
}


def sha(b) -> str:
    return hashlib.sha256(b).hexdigest()


def align512(n: int) -> int:
    return (n + SECTOR - 1) // SECTOR * SECTOR


def patch_target_id(meta: dict) -> str:
    t = meta.get("target")
    if t in TARGET_SPECS:
        return t
    src_len = meta.get("src_len")
    for tid, spec in TARGET_SPECS.items():
        if spec["orig_osos_len"] == src_len:
            return tid
    raise ValueError(f"Unrecognized patch target metadata (target={t!r}, src_len={src_len!r})")


def _mismatch_error(detected_target: str, expected_target: str) -> ValueError:
    det = TARGET_SPECS[detected_target]
    exp = TARGET_SPECS[expected_target]
    return ValueError(
        f"Generation mismatch: input firmware is {det['label']}, "
        f"but the selected patch is for {exp['label']} "
        f"(both generations share model A1051 on the backplate). "
        f"Use {det['patch_filename']} (or pass 'auto' / both patches) instead."
    )


def _is_raw_osos_bytes(data: bytes) -> bool:
    return (
        len(data) in _RAW_OSOS_LENGTHS
        and data[-4:] == END_MARKER
        and data[HEADER_MAGIC_OFFSET : HEADER_MAGIC_OFFSET + 4] != b"]ih["
    )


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
    expected_target = patch_target_id(meta)
    h = sha(osos)
    for spec in TARGET_SPECS.values():
        if h == spec["dst_osos_sha256"]:
            raise ValueError(f"Input osos is already patched with Pixo Plus ({spec['label']})")
    for tid, spec in TARGET_SPECS.items():
        if tid == expected_target:
            continue
        if h in (spec["stock_osos_sha256"], spec["album_osos_sha256"]) or (
            len(osos) == spec["orig_osos_len"] and osos[-4:] == END_MARKER
        ):
            raise _mismatch_error(tid, expected_target)

    if len(osos) != meta["src_len"] or osos[-4:] != END_MARKER:
        raise ValueError(f"Unexpected osos length/end marker (len={len(osos)})")
    valid_hashes = {meta["stock_osos_sha256"]}
    if meta.get("album_osos_sha256"):
        valid_hashes.add(meta["album_osos_sha256"])
    if h not in valid_hashes:
        raise ValueError(
            f"Unsupported osos SHA-256 {h}; need stock Apple 1.4.1 ({meta['stock_osos_sha256']}) "
            f"or Album-View pre-patched ({meta.get('album_osos_sha256', 'n/a')})"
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
def parse_ata(raw: bytes, meta: dict | None = None) -> dict:
    min_osos_len = min(s["orig_osos_len"] for s in TARGET_SPECS.values())
    if len(raw) < OSOS_FILE_OFFSET + min_osos_len:
        raise ValueError("Image too small for iPod mini 1.4.1 osos")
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
    if osos["dev"] != 0x4400:
        raise ValueError("Unexpected osos device offset (not iPod mini 1.4.1)")
    body = raw[OSOS_FILE_OFFSET : OSOS_FILE_OFFSET + osos["len"]]
    body_sha = sha(body)
    for spec in TARGET_SPECS.values():
        if osos["len"] == spec["dst_osos_len"] and body_sha == spec["dst_osos_sha256"]:
            raise ValueError(f"Input already contains Pixo Plus ({spec['label']})")
    detected_target = None
    for tid, spec in TARGET_SPECS.items():
        if osos["len"] == spec["orig_osos_len"]:
            detected_target = tid
            break
    if detected_target is None:
        raise ValueError(f"Unexpected osos geometry (len=0x{osos['len']:X}; not iPod mini 1G/2G 1.4.1)")
    if sum(body) & 0xFFFFFFFF != osos["chk"]:
        raise ValueError("Input osos directory checksum mismatch")
    dp = [e for e in entries if e["tag"] in (b"dpua", b"aupd")]
    if len(dp) > 1:
        raise ValueError("More than one dpua entry")
    if dp:
        d = dp[0]
        dpua_blob = raw[d["dev"] + SECTOR : d["dev"] + SECTOR + d["len"]]
        if d["len"] != ORIG_AUPD_LEN or (sha(dpua_blob), sum(dpua_blob) & 0xFFFFFFFF, d["chk"]) not in TARGET_SPECS[detected_target]["dpua_ok"]:
            raise ValueError("Unrecognized dpua payload")
    if meta:
        expected_target = patch_target_id(meta)
        if expected_target != detected_target:
            raise _mismatch_error(detected_target, expected_target)
    if len(raw) == MACPOD_32M_SIZE:
        kind = "macpod_32m"
    elif len(raw) == WINPOD_39M_SIZE:
        kind = "winpod_39m"
    elif len(raw) >= FIXED_PARTITION_MIN_SIZE and len(raw) % SECTOR == 0:
        kind = "partition_raw"
    else:
        kind = "compact_ata"
    return dict(
        kind=kind,
        target=detected_target,
        orig_osos_len=osos["len"],
        dir_base=dir_base,
        entries=entries,
        osos=osos,
        osos_bytes=body,
    )


def repack_ata(raw: bytes, parsed: dict, new_osos: bytes) -> bytes:
    kind, dir_base = parsed["kind"], parsed["dir_base"]
    entries, osos = parsed["entries"], parsed["osos"]
    orig_osos_len = parsed["orig_osos_len"]
    ofo = OSOS_FILE_OFFSET
    orig_end = ofo + orig_osos_len
    orig_end_al = align512(orig_end)
    extra = len(new_osos) - orig_osos_len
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


# --------------------------------------------------------------------------- top level & multi-target helpers
def _extract_ipsw(raw: bytes) -> tuple[list[zipfile.ZipInfo], str, dict[str, bytes]]:
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        infos = zf.infolist()
        fw = [i for i in infos if not i.is_dir() and Path(i.filename).name.startswith("Firmware-")]
        if len(fw) != 1:
            raise ValueError("Expected exactly one Firmware-* member in .ipsw")
        payload = {i.filename: zf.read(i.filename) for i in infos if not i.is_dir()}
    return infos, fw[0].filename, payload


def _repack_ipsw(infos: list[zipfile.ZipInfo], payload: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for i in infos:
            zi = zipfile.ZipInfo(i.filename, date_time=i.date_time)
            zi.compress_type = i.compress_type
            zi.external_attr = i.external_attr
            zi.create_system = i.create_system
            zf.writestr(zi, b"" if i.is_dir() else payload[i.filename], compress_type=i.compress_type)
    return buf.getvalue()


def patch_bytes(meta: dict, blob: bytes, data: bytes) -> tuple[bytes, str]:
    """Patch raw osos or !ATA bytes."""
    if _is_raw_osos_bytes(data):
        return apply_to_osos(meta, blob, data), "raw_osos"
    parsed = parse_ata(data, meta)
    new = apply_to_osos(meta, blob, parsed["osos_bytes"])
    return repack_ata(data, parsed, new), parsed["kind"]


def patch_file(meta: dict, blob: bytes, src: Path, dst: Path) -> str:
    raw = Path(src).read_bytes()
    if raw[:4] == b"PK\x03\x04":
        infos, fw_name, payload = _extract_ipsw(raw)
        new, kind = patch_bytes(meta, blob, payload[fw_name])
        payload[fw_name] = new
        Path(dst).write_bytes(_repack_ipsw(infos, payload))
        return "ipsw/" + kind
    new, kind = patch_bytes(meta, blob, raw)
    Path(dst).write_bytes(new)
    return kind


def detect_target_from_bytes(data: bytes) -> str:
    """Detect whether raw osos, !ATA dump, or .ipsw targets 'mini1g' or 'mini2g'."""
    if data[:4] == b"PK\x03\x04":
        _, fw_name, payload = _extract_ipsw(data)
        return detect_target_from_bytes(payload[fw_name])
    if _is_raw_osos_bytes(data):
        h = sha(data)
        for spec in TARGET_SPECS.values():
            if h == spec["dst_osos_sha256"]:
                raise ValueError(f"Input osos is already patched with Pixo Plus ({spec['label']})")
        for tid, spec in TARGET_SPECS.items():
            if h in (spec["stock_osos_sha256"], spec["album_osos_sha256"]) or len(data) == spec["orig_osos_len"]:
                return tid
        raise ValueError(f"Unrecognized raw osos length {len(data)}")
    return parse_ata(data)["target"]


def load_patches(sources: Path | str | list[Path | str] | tuple[Path | str, ...]) -> dict[str, tuple[dict, bytes]]:
    """Load one or more .ipepatch files (path, directory, comma-separated, or list) keyed by target id."""
    items: list[Path] = []
    if isinstance(sources, (list, tuple)):
        candidates = [Path(s) for s in sources]
    else:
        s_str = str(sources)
        p = Path(s_str)
        if "," in s_str and not p.exists():
            candidates = [Path(part.strip()) for part in s_str.split(",") if part.strip()]
        else:
            candidates = [p]
    for c in candidates:
        if c.is_dir():
            named = [c / fn for fn in PATCH_FILENAMES.values() if (c / fn).is_file()]
            items.extend(named if named else sorted(c.glob("*.ipepatch")))
        else:
            items.append(c)
    if not items:
        raise ValueError("No .ipepatch files found")
    patches: dict[str, tuple[dict, bytes]] = {}
    for item in items:
        meta, blob = read_patch(item)
        tid = patch_target_id(meta)
        patches[tid] = (meta, blob)
    return patches


def find_default_patches(search_dirs: list[Path] | tuple[Path, ...] | None = None) -> dict[str, tuple[dict, bytes]]:
    """Locate bundled v1.3.2 .ipepatch files (with legacy pixo141plus-* fallback) for auto-detection."""
    dirs = list(search_dirs) if search_dirs is not None else [
        Path(__file__).resolve().parent,
        Path(__file__).resolve().parent.parent / "dist",
        Path.cwd(),
        Path.cwd() / "dist",
    ]
    found: list[Path] = []
    for tid, fn in PATCH_FILENAMES.items():
        cand = next((d / fn for d in dirs if (d / fn).is_file()), None)
        if cand is None:
            for d in dirs:
                legacy = sorted(d.glob(f"pixo141plus-*-{tid}.ipepatch"))
                if legacy:
                    cand = legacy[-1]
                    break
        if cand is not None:
            found.append(cand)
    if not found:
        raise ValueError(
            f"Cannot find {' or '.join(PATCH_FILENAMES.values())} in {[str(d) for d in dirs]}"
        )
    return load_patches(found)


def patch_bytes_auto(patches: dict[str, tuple[dict, bytes]], data: bytes) -> tuple[bytes, str, dict]:
    """Auto-detect input generation, pick matching patch, and return (patched_bytes, kind, meta)."""
    tid = detect_target_from_bytes(data)
    if tid not in patches:
        loaded_tid = next(iter(patches))
        raise _mismatch_error(tid, loaded_tid)
    meta, blob = patches[tid]
    out, kind = patch_bytes(meta, blob, data)
    return out, kind, meta


def patch_file_auto(patches: dict[str, tuple[dict, bytes]], src: Path, dst: Path) -> tuple[str, dict]:
    """Auto-detect input generation from file (.ipsw / !ATA / raw osos), patch, and return (kind, meta)."""
    raw = Path(src).read_bytes()
    if raw[:4] == b"PK\x03\x04":
        infos, fw_name, payload = _extract_ipsw(raw)
        new, kind, meta = patch_bytes_auto(patches, payload[fw_name])
        payload[fw_name] = new
        Path(dst).write_bytes(_repack_ipsw(infos, payload))
        return "ipsw/" + kind, meta
    new, kind, meta = patch_bytes_auto(patches, raw)
    Path(dst).write_bytes(new)
    return kind, meta


def _format_summary(kind: str, meta: dict, dst: Path) -> str:
    tid = patch_target_id(meta)
    spec = TARGET_SPECS[tid]
    exp_note = " [Experimental — 1st Gen Community Hardware Testing]" if spec["experimental"] else ""
    return f"OK [{tid} | {kind}]{exp_note} -> {dst}  sha256={sha(dst.read_bytes())}"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("patch", help=".ipepatch file, directory, comma-separated pair, or 'auto'")
    ap.add_argument("input", type=Path, help="your own stock/Album-View osos, !ATA dump or .ipsw")
    ap.add_argument("output", type=Path, help="new file (never overwritten)")
    a = ap.parse_args()
    if a.output.exists():
        print(f"Refusing to overwrite {a.output}", file=sys.stderr)
        return 2
    try:
        patch_arg = a.patch.strip()
        if patch_arg.lower() == "auto":
            patches = find_default_patches()
            kind, meta = patch_file_auto(patches, a.input, a.output)
        elif Path(patch_arg).is_dir() or ("," in patch_arg and not Path(patch_arg).exists()):
            patches = load_patches(patch_arg)
            kind, meta = patch_file_auto(patches, a.input, a.output)
        else:
            meta, blob = read_patch(Path(patch_arg))
            kind = patch_file(meta, blob, a.input, a.output)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"Patch refused: {exc}", file=sys.stderr)
        return 1
    print(_format_summary(kind, meta, a.output))
    return 0


if __name__ == "__main__":
    sys.exit(main())
