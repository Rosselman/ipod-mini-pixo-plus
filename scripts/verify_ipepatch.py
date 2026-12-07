#!/usr/bin/env python3
"""Verify dist/*.ipepatch against the builder oracle. Works only in a temp dir that is always removed.

Checks: MacPod / album MacPod / WinPod (+high dpua) / compact / .ipsw / raw osos (stock + Album View),
negative cases, and the 'zero stock spans' payload audit. Read-only on baselines/, build/, extracted/.
"""

from __future__ import annotations

import hashlib
import io
import json
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import apply_patch as ap  # noqa: E402
import build_enhanced_141 as b141  # noqa: E402
import make_ipepatch as mk  # noqa: E402
import verify_containers_and_album_view as vc  # noqa: E402

PATCH = ROOT / "dist" / "pixo141plus-v1.1.0.ipepatch"
H_MDFW, H_OSOS = mk.H_MDFW, mk.H_FINAL
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731
fails = []


def check(name, cond, extra=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  {extra}" if extra else ""))
    if not cond:
        fails.append(name)


def osos_of(ata: bytes) -> bytes:
    ln = ap.struct.unpack_from("<I", ata, 0x4200 + 16)[0]
    return ata[0x4600 : 0x4600 + ln]


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="ipepatch_verify_", dir="/tmp"))
    try:
        meta, blob = ap.read_patch(PATCH)
        check("patch metadata v1.1.0",
              meta.get("version") == "1.1.0"
              and meta.get("tail") == [0x33EC3C, 0x3729BC]
              and meta.get("macpod_dpua_shift_bytes") == 212480
              and meta.get("macpod_dpua_dev_offset") == "0x377200")
        stock_mdfw = (ROOT / "baselines" / "stock_mdfw.bin").read_bytes()
        stock_osos = mk.STOCK.read_bytes()
        album_osos = mk.ALBUM.read_bytes()
        final_osos = mk.FINAL.read_bytes()

        # 1. MacPod stock
        out, kind = ap.patch_bytes(meta, blob, stock_mdfw)
        check("stock_mdfw.bin -> mdfw SHA-256", sha(out) == H_MDFW and kind == "macpod_32m", sha(out))
        check("stock_mdfw.bin -> osos SHA-256", sha(osos_of(out)) == H_OSOS)
        p = b141.parse_ata_container(stock_mdfw)
        ref, _ = b141.repack_ata_container(stock_mdfw, p, final_osos)
        check("MacPod bit-identical to builder oracle", bytes(ref) == out)

        # 2. MacPod Album View pre-patched
        alb = ROOT / "baselines" / "clean_album_mdfw.bin"
        if alb.exists():
            a_raw = alb.read_bytes()
            out_a, _ = ap.patch_bytes(meta, blob, a_raw)
            check("clean_album_mdfw.bin -> osos SHA-256", sha(osos_of(out_a)) == H_OSOS)
            ap_p = b141.parse_ata_container(a_raw)
            a_ref, _ = b141.repack_ata_container(a_raw, ap_p, final_osos)
            # dpua of the Album baseline is the legacy-decrypted variant (carried byte-for-byte), so the
            # container differs from the stock path ONLY in dpua; osos is bit-identical.
            check(f"clean_album_mdfw.bin container bit-identical to oracle ({ap_p['dpua_variant']} dpua)", bytes(a_ref) == out_a)
            check("clean_album_mdfw.bin osos == stock-path osos", osos_of(out_a) == osos_of(out))
        else:
            print("SKIP clean_album_mdfw.bin not present")

        # 3. raw osos
        for label, src in (("stock", stock_osos), ("album", album_osos)):
            o, k = ap.patch_bytes(meta, blob, src)
            check(f"raw osos ({label}) -> SHA-256", sha(o) == H_OSOS and k == "raw_osos")

        # 4. synthetic WinPod (colliding + high dpua) vs oracle
        base_p = b141.parse_ata_container(stock_mdfw)
        for high in (False, True):
            win, _ = vc._build_synthetic_winpod(stock_mdfw, base_p["stock_osos"], high_dpua=high)
            wo, wk = ap.patch_bytes(meta, blob, win)
            wp = b141.parse_ata_container(win)
            wref, winfo = b141.repack_ata_container(win, wp, final_osos)
            tag = "high-dpua" if high else "colliding"
            check(f"WinPod 41,094,144 B ({tag}) size/kind", len(wo) == 41_094_144 and wk == "winpod_39m")
            check(f"WinPod ({tag}) osos SHA-256", sha(osos_of(wo)) == H_OSOS)
            check(f"WinPod ({tag}) bit-identical to oracle", bytes(wref) == wo)
            check(f"WinPod ({tag}) guard sentinel + hibe dropped",
                  wo[-512:-496] == b"WINPOD_END_GUARD" and winfo["invalidated_entries"][0]["tag"] == "hibe")
            if not high:
                wa = bytearray(win)  # Album View osos inside WinPod
                wa[0x4600 : 0x4600 + len(album_osos)] = album_osos
                ap_chk = sum(album_osos) & 0xFFFFFFFF
                ap.struct.pack_into("<I", wa, 0x4200 + 28, ap_chk)
                wao, _ = ap.patch_bytes(meta, blob, bytes(wa))
                check("WinPod Album View input bit-identical to stock-input output", wao == wo)

        # 5. compact !ATA (tight) and 4,700,000 B non-aligned
        tight_size = b141.align512(b141.ORIG_AUPD_FILE_OFF + base_p["dpua_entry"].length)
        tight = bytearray(stock_mdfw[:tight_size])
        for nm, raw in (("compact tight", bytes(tight)), ("compact 4,700,000 B", bytes(tight) + bytes(4_700_000 - tight_size))):
            try:
                co, ck = ap.patch_bytes(meta, blob, raw)
                cp = b141.parse_ata_container(raw)
                cref, _ = b141.repack_ata_container(raw, cp, final_osos)
                check(f"{nm} bit-identical to oracle ({ck})", bytes(cref) == co and sha(osos_of(co)) == H_OSOS)
            except ValueError as exc:
                check(nm, False, str(exc))

        # 6. .ipsw round trip
        zb = io.BytesIO()
        with zipfile.ZipFile(zb, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("Firmware-7.1.4.1", stock_mdfw)
            z.writestr("manifest.plist", b"<plist/>")
        (tmp / "in.ipsw").write_bytes(zb.getvalue())
        k = ap.patch_file(meta, blob, tmp / "in.ipsw", tmp / "out.ipsw")
        with zipfile.ZipFile(tmp / "out.ipsw") as z:
            check(".ipsw -> Firmware member SHA-256", sha(z.read("Firmware-7.1.4.1")) == H_MDFW and
                  z.read("manifest.plist") == b"<plist/>" and k.startswith("ipsw/"))

        # 7. negatives
        bad = bytearray(stock_osos); bad[1000] ^= 1
        for nm, fn in (("corrupt osos rejected", lambda: ap.patch_bytes(meta, blob, bytes(bad))),
                       ("patched output re-patch rejected", lambda: ap.patch_bytes(meta, blob, final_osos)),
                       ("non-firmware rejected", lambda: ap.patch_bytes(meta, blob, bytes(5_000_000)))):
            try:
                fn(); check(nm, False)
            except ValueError:
                check(nm, True)
        # 8. CLI end-to-end + overwrite refusal
        import subprocess
        outp = tmp / "cli_mdfw.bin"
        r = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), str(PATCH),
                            str(ROOT / "baselines" / "stock_mdfw.bin"), str(outp)], capture_output=True, text=True)
        check("CLI apply_patch.py", r.returncode == 0 and sha(outp.read_bytes()) == H_MDFW, r.stdout.strip()[-80:])
        r2 = subprocess.run([sys.executable, str(HERE / "apply_patch.py"), str(PATCH),
                             str(ROOT / "baselines" / "stock_mdfw.bin"), str(outp)], capture_output=True, text=True)
        check("CLI refuses to overwrite", r2.returncode != 0)

        # 9. zero Apple bytes
        check("payload == no >=64 B span of stock[0:0x33EC3C] at any offset", mk.audit(blob, stock_osos) == 0)
        check("patch declares no copied stock literals beyond copy ops", all(o[0] in "cd" for o in meta["ops"]))
        check("patch file contains no stock 0x4600 header / dpua bytes",
              stock_mdfw[0x4200:0x4400] not in PATCH.read_bytes() and stock_mdfw[0x343600:0x343600 + 64] not in PATCH.read_bytes())
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"\n{'ALL PASS' if not fails else 'FAILURES: ' + ', '.join(fails)}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
