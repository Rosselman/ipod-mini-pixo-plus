#!/usr/bin/env python3
"""Pixo Plus — one-click patcher for YOUR OWN iPod mini 1G or 2G firmware.

Double-click the packaged executable (file dialogs), drag a firmware file onto it,
or run:  pixo_patcher [INPUT [OUTPUT]] [--patch FILE.ipepatch]

INPUT may be a stock 1.4.1 MacPod/WinPod dump, compact !ATA image, Apple/HP .ipsw
(iPod_7.1.4.1, 3.1.4.1, or 6.1.4.1) or raw osos. Generation (1G vs 2G) is
auto-detected unless --patch is explicitly passed. The result is hash-verified and
written to a NEW file (nothing is overwritten). No Apple bytes are shipped.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_patch as ap  # noqa: E402

PATCH_NAMES = (
    ap.PATCH_FILENAMES["mini2g"],
    ap.PATCH_FILENAMES["mini1g"],
)


def find_patches(explicit: str | None) -> list[Path]:
    if explicit:
        return [Path(explicit)]
    dirs = (HERE, HERE.parent / "dist", Path(__file__).resolve().parent.parent / "dist", Path.cwd(), Path.cwd() / "dist")
    found: list[Path] = []
    for tid, name in ap.PATCH_FILENAMES.items():
        cand = next((base / name for base in dirs if (base / name).is_file()), None)
        if cand is None:
            for base in dirs:
                legacy = sorted(base.glob(f"pixo141plus-*-{tid}.ipepatch"))
                if legacy:
                    cand = legacy[-1]
                    break
        if cand is None:
            raise ValueError(f"Cannot find {name}; pass --patch FILE")
        found.append(cand)
    return found


def default_output(src: Path) -> Path:
    stem = src.stem + "_pixo-plus"
    out = src.with_name(stem + src.suffix)
    n = 2
    while out.exists():
        out = src.with_name(f"{stem}_{n}{src.suffix}")
        n += 1
    return out


def run(patch_paths: list[Path], src: Path, dst: Path) -> str:
    if dst.exists():
        raise ValueError(f"Refusing to overwrite {dst}")
    if len(patch_paths) == 1:
        meta, blob = ap.read_patch(patch_paths[0])
        kind = ap.patch_file(meta, blob, src, dst)
    else:
        patches = ap.load_patches(patch_paths)
        kind, meta = ap.patch_file_auto(patches, src, dst)
    tid = ap.patch_target_id(meta)
    spec = ap.TARGET_SPECS[tid]
    model = meta.get("model", spec["label"])
    lines = [
        f"Patched OK ({model} | {kind}).",
        f"Output: {dst}",
        f"SHA-256: {ap.sha(dst.read_bytes())}",
        f"Verified osos SHA-256: {meta.get('dst_osos_sha256', '')}",
    ]
    if meta.get("experimental", spec["experimental"]):
        lines.append(
            "Notice: [Experimental — 1st Gen Hardware Testing] Keep your stock backup or .ipsw for recovery."
        )
    return "\n".join(lines)


def gui() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
    except Exception:  # no Tk available: fall back to prompts
        src = Path(input("Path to your stock firmware file: ").strip().strip('"'))
        return cli(src, None, None)
    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo(
        f"Pixo Plus v{ap.PATCH_VERSION}",
        "Select YOUR OWN stock iPod mini 1G or 2G 1.4.1 firmware (dump, .ipsw, or osos).\n"
        "Generation (1st Gen Experimental vs 2nd Gen) is auto-detected.\n"
        "The original file is never modified.",
    )
    name = filedialog.askopenfilename(title="Stock firmware (dump / .ipsw / osos)")
    if not name:
        return 1
    src = Path(name)
    dst_name = filedialog.asksaveasfilename(
        title="Save patched file as",
        initialfile=default_output(src).name,
        initialdir=str(src.parent),
    )
    if not dst_name:
        return 1
    try:
        msg = run(find_patches(None), src, Path(dst_name))
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        messagebox.showerror("Patch refused", str(exc))
        return 1
    messagebox.showinfo("Done", msg + "\n\nNext: restore via iTunes/Finder (.ipsw) or flash with ipodpatcher (see README).")
    return 0


def cli(src: Path, dst: Path | None, patch: str | None) -> int:
    try:
        out = dst or default_output(src)
        print(run(find_patches(patch), src, out))
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"Patch refused: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str]) -> int:
    patch = None
    if "--patch" in argv:
        i = argv.index("--patch")
        if i + 1 >= len(argv):
            print("Patch refused: --patch requires a file path", file=sys.stderr)
            return 1
        patch = argv[i + 1]
        del argv[i : i + 2]
    if not argv:
        return gui()
    return cli(Path(argv[0]), Path(argv[1]) if len(argv) > 1 else None, patch)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
