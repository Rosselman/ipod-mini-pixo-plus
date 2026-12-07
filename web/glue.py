"""Glue between the browser page and scripts/apply_patch.py (runs inside Pyodide)."""
import json
from pathlib import Path

import apply_patch as ap


def patch(patch_paths, in_path: str, out_path: str) -> str:
    if isinstance(patch_paths, (list, tuple)):
        if len(patch_paths) == 1 and not Path(patch_paths[0]).is_dir():
            meta, blob = ap.read_patch(Path(patch_paths[0]))
            kind = ap.patch_file(meta, blob, Path(in_path), Path(out_path))
        else:
            patches = ap.load_patches(patch_paths)
            kind, meta = ap.patch_file_auto(patches, Path(in_path), Path(out_path))
    else:
        p_str = str(patch_paths)
        p = Path(p_str)
        if p.is_dir() or ("," in p_str and not p.exists()):
            patches = ap.load_patches(p_str)
            kind, meta = ap.patch_file_auto(patches, Path(in_path), Path(out_path))
        else:
            meta, blob = ap.read_patch(p)
            kind = ap.patch_file(meta, blob, Path(in_path), Path(out_path))

    target = ap.patch_target_id(meta)
    spec = ap.TARGET_SPECS[target]
    return json.dumps({
        "kind": kind,
        "target": target,
        "model": meta.get("model", spec["label"]),
        "experimental": bool(meta.get("experimental", spec["experimental"])),
        "sha256": ap.sha(Path(out_path).read_bytes()),
        "version": meta.get("version", ""),
        "dst_osos_sha256": meta.get("dst_osos_sha256", ""),
        "macpod_32m_output_sha256": meta.get("macpod_32m_output_sha256", ""),
        "compact_ata_output_sha256": meta.get("compact_ata_output_sha256", ""),
    })
