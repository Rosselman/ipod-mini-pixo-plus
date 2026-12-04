"""Glue between the browser page and scripts/apply_patch.py (runs inside Pyodide)."""
import json
from pathlib import Path

import apply_patch as ap


def patch(patch_path: str, in_path: str, out_path: str) -> str:
    meta, blob = ap.read_patch(Path(patch_path))
    kind = ap.patch_file(meta, blob, Path(in_path), Path(out_path))
    return json.dumps({"kind": kind, "sha256": ap.sha(Path(out_path).read_bytes())})
