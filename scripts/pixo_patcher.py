#!/usr/bin/env python3
"""Pixo OS 1.4.1 Plus — one-click patcher for YOUR OWN iPod mini 2G firmware.

Double-click the packaged executable (file dialogs), drag a firmware file onto it,
or run:  pixo_patcher [INPUT [OUTPUT]] [--patch FILE.ipepatch]

INPUT may be a stock 1.4.1 MacPod/WinPod dump, compact !ATA image, Apple .ipsw or a raw
osos. The result is hash-verified and written to a NEW file (nothing is overwritten).
No Apple bytes are shipped; the .ipepatch only contains our own code and edit records.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_patch as ap  # noqa: E402

PATCH_NAME = "pixo141plus-v1.1.0.ipepatch"


def find_patch(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit)
    for base in (HERE, HERE.parent / "dist", Path(__file__).resolve().parent.parent / "dist", Path.cwd()):
        cand = base / PATCH_NAME
        if cand.exists():
            return cand
    raise SystemExit(f"Cannot find {PATCH_NAME}; pass --patch FILE")


def default_output(src: Path) -> Path:
    stem = src.stem + "_pixo141plus"
    out = src.with_name(stem + src.suffix)
    n = 2
    while out.exists():
        out = src.with_name(f"{stem}_{n}{src.suffix}")
        n += 1
    return out


def run(patch: Path, src: Path, dst: Path) -> str:
    if dst.exists():
        raise ValueError(f"Refusing to overwrite {dst}")
    meta, blob = ap.read_patch(patch)
    kind = ap.patch_file(meta, blob, src, dst)
    return f"Patched OK ({kind}).\nOutput: {dst}\nSHA-256: {ap.sha(dst.read_bytes())}"


def gui() -> int:
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox
    except Exception:  # no Tk available: fall back to prompts
        src = Path(input("Path to your stock firmware file: ").strip().strip('"'))
        return cli(src, None, None)
    root = tk.Tk()
    root.withdraw()
    messagebox.showinfo("Pixo OS 1.4.1 Plus",
                        "Select YOUR OWN stock iPod mini 2G 1.4.1 firmware (dump, .ipsw or osos).\n"
                        "The original file is never modified.")
    name = filedialog.askopenfilename(title="Stock firmware (dump / .ipsw / osos)")
    if not name:
        return 1
    src = Path(name)
    dst_name = filedialog.asksaveasfilename(title="Save patched file as", initialfile=default_output(src).name,
                                            initialdir=str(src.parent))
    if not dst_name:
        return 1
    try:
        msg = run(find_patch(None), src, Path(dst_name))
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        messagebox.showerror("Patch refused", str(exc))
        return 1
    messagebox.showinfo("Done", msg + "\n\nNext: flash it with ipodpatcher (see README).")
    return 0


def cli(src: Path, dst: Path | None, patch: str | None) -> int:
    try:
        out = dst or default_output(src)
        print(run(find_patch(patch), src, out))
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        print(f"Patch refused: {exc}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str]) -> int:
    patch = None
    if "--patch" in argv:
        i = argv.index("--patch")
        patch = argv[i + 1]
        del argv[i : i + 2]
    if not argv:
        return gui()
    return cli(Path(argv[0]), Path(argv[1]) if len(argv) > 1 else None, patch)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
