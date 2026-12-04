#!/usr/bin/env python3
"""Pixo OS 1.4.1 Plus — guided "Flash my iPod" tool for the iPod mini 2G.

Wraps Rockbox's `ipodpatcher` (not bundled: download it from rockbox.org and put it next to this
tool or on PATH) with the safety checks it lacks:

  1. read your firmware partition and keep a timestamped backup   (ipodpatcher -r)
  2. verify it is stock Apple 1.4.1 (or already patched) before touching anything
  3. patch it with the bundled .ipepatch (hash-checked; no Apple bytes are shipped)
  4. ask for explicit confirmation, then write it                  (ipodpatcher -w)
  5. read it back and compare; on mismatch print the exact restore command

Put the iPod in Disk Mode first (Menu+Select to reset, then Select+Play/Pause), charge >= 50%,
and run from an administrator / `sudo` shell (raw disk access).

Usage:  pixo_flasher [--device DEV] [--ipodpatcher PATH] [--backup-dir DIR] [--yes]
        pixo_flasher --restore BACKUP.bin [--device DEV]
        pixo_flasher --self-test
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import apply_patch as ap  # noqa: E402

PATCH_NAME = "pixo141plus-v1.0.0.ipepatch"
TOOL_NAMES = ("ipodpatcher", "ipodpatcher.exe", "ipodpatcher-linux", "ipodpatcher-macos", "ipodpatcher-win32.exe")


class Abort(Exception):
    pass


def find_patch() -> Path:
    for base in (HERE, HERE.parent / "dist", Path(__file__).resolve().parent.parent / "dist", Path.cwd()):
        if (base / PATCH_NAME).exists():
            return base / PATCH_NAME
    raise Abort(f"Cannot find {PATCH_NAME} next to the tool.")


def find_ipodpatcher(explicit: str | None) -> str:
    if explicit:
        if not Path(explicit).exists():
            raise Abort(f"--ipodpatcher not found: {explicit}")
        return explicit
    exe_dir = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
    for base in (exe_dir, Path.cwd()):
        for n in TOOL_NAMES:
            if (base / n).is_file():
                return str(base / n)
    for n in TOOL_NAMES:
        found = shutil.which(n)
        if found:
            return found
    raise Abort("`ipodpatcher` not found. Download it from https://www.rockbox.org/wiki/IpodPatcher and put it "
                "next to this tool (or on PATH), or pass --ipodpatcher PATH.")


def ipod(tool: str, device: str | None, *args: str) -> None:
    cmd = [tool] + ([device] if device else []) + list(args)
    print("  $ " + " ".join(cmd))
    r = subprocess.run(cmd)
    if r.returncode != 0:
        raise Abort(f"ipodpatcher failed (exit {r.returncode}). Is the iPod in Disk Mode and are you admin/root?")


def new_path(d: Path, stem: str) -> Path:
    d.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    p = d / f"{stem}_{ts}.bin"
    n = 2
    while p.exists():
        p = d / f"{stem}_{ts}_{n}.bin"
        n += 1
    return p


def confirm(msg: str, yes: bool) -> None:
    if yes:
        return
    if input(msg + " Type YES to continue: ").strip() != "YES":
        raise Abort("Cancelled. Nothing was written to the iPod.")


def already_patched(raw: bytes, meta: dict) -> bool:
    off, ln = ap.OSOS_FILE_OFFSET, meta["dst_len"]
    return len(raw) >= off + ln and ap.sha(raw[off : off + ln]) == meta["dst_osos_sha256"]


def self_test() -> int:
    meta, blob = ap.read_patch(find_patch())
    print(f"OK: patch {meta['name']} {meta['version']} loads; dst osos {meta['dst_osos_sha256'][:12]}…")
    return 0


def flash(a: argparse.Namespace) -> int:
    tool = find_ipodpatcher(a.ipodpatcher)
    meta, blob = ap.read_patch(find_patch())
    if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0 and not a.allow_non_root:
        raise Abort("Run with sudo / as root (raw disk access is required), or pass --allow-non-root.")
    bdir = Path(a.backup_dir).expanduser()
    print("1/5  Backing up your iPod firmware partition…")
    backup = new_path(bdir, "stock_mdfw_backup")
    ipod(tool, a.device, "-r", str(backup))
    raw = backup.read_bytes()
    print(f"     Backup: {backup} ({len(raw):,} B, sha256 {ap.sha(raw)[:16]}…)")

    print("2/5  Checking it is a Mini 2G 1.4.1 firmware…")
    try:
        patched, kind = ap.patch_bytes(meta, blob, raw)
    except ValueError as exc:
        if already_patched(raw, meta):
            raise Abort("This iPod already has Pixo OS 1.4.1 Plus. Nothing to do.")
        raise Abort(f"Refusing to continue: {exc}\nNothing was written. Your backup is at {backup}.")
    print(f"     Detected: {kind}")

    print("3/5  Patching (hash-verified)…")
    out = new_path(bdir, "pixo141plus_mdfw")
    out.write_bytes(patched)
    print(f"     Patched image: {out} (sha256 {ap.sha(patched)[:16]}…)")

    print("4/5  Ready to write.")
    print("     Keep the iPod connected, battery >= 50%, and do not touch it until this finishes.")
    confirm("     This overwrites the firmware on your iPod.", a.yes)
    ipod(tool, a.device, "-w", str(out))

    print("5/5  Verifying by reading it back…")
    check = new_path(bdir, "readback")
    try:
        ipod(tool, a.device, "-r", str(check))
        ok = check.read_bytes() == patched
    finally:
        pass
    if ok:
        check.unlink(missing_ok=True)
        print("\nSUCCESS: the iPod holds Pixo OS 1.4.1 Plus. Eject it, then disconnect and let it reboot.")
        print(f"Your original firmware backup is kept at: {backup}")
        return 0
    print("\nWARNING: read-back does NOT match. Do not disconnect yet. Retry the write, or restore your backup:")
    print(f"  {Path(sys.argv[0]).name} --restore {backup}" + (f" --device {a.device}" if a.device else ""))
    return 1


def restore(a: argparse.Namespace) -> int:
    tool = find_ipodpatcher(a.ipodpatcher)
    src = Path(a.restore)
    raw = src.read_bytes()
    try:
        ap.parse_ata(raw, {})
    except ValueError as exc:
        raise Abort(f"{src} is not a valid Mini 2G 1.4.1 firmware dump: {exc}")
    confirm(f"     Restore {src.name} onto the iPod?", a.yes)
    ipod(tool, a.device, "-w", str(src))
    print("Restore written. Eject and reboot the iPod.")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--device", help="raw device for ipodpatcher (e.g. /dev/sdb or \\\\.\\PhysicalDrive1); auto-detect if omitted")
    p.add_argument("--ipodpatcher", help="path to the ipodpatcher binary")
    p.add_argument("--backup-dir", default="~/pixo141plus-backups")
    p.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    p.add_argument("--allow-non-root", action="store_true")
    p.add_argument("--restore", metavar="BACKUP.bin")
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    try:
        if a.self_test:
            return self_test()
        return restore(a) if a.restore else flash(a)
    except (Abort, ValueError, OSError) as exc:
        print(f"\nStopped: {exc}", file=sys.stderr)
        return 1
    finally:
        if getattr(sys, "frozen", False) and os.name == "nt" and len(sys.argv) == 1:
            input("\nPress Enter to close…")


if __name__ == "__main__":
    sys.exit(main())
