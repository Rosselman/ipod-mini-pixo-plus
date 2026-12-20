# Contributing to Pixo Plus

Thank you for contributing to **Pixo Plus**, an open-source, clean-room enhancement suite for Apple's `1.4.1` firmware on the iPod mini (1st & 2nd Gen, model `A1051`).

## Naming Conventions

- Use **Pixo Plus** as the official project name in documentation, comments, commit messages, and UI text.
- Reserve **"stock Pixo OS"** and **"stock 1.4.1"** for Apple's unpatched base firmware image.
- Leave existing internal script paths, CLI flags, and legacy artifact identifiers (such as `build_enhanced_141.py` and `pixo141plus-*`) unchanged unless a dedicated rename task requires updating them.

## MIT Clean-Room & Redistributable Patch Rules

- **Strict MIT clean-room code:** All firmware patches, host scripts, and tooling must be original clean-room implementations compatible with the repository's MIT license. Never copy GPL-3.0 code or code from incompatible external firmware projects.
- **Zero proprietary Apple files:** Never commit, stage, or attach Apple firmware dumps, `.ipsw` archives, `SysInfo` files, or any content from `baselines/`, `extracted/`, or `build/`.
- **Zero stock ROM leaks in `.ipepatch` archives:** Redistributable `.ipepatch` payloads must contain **`0`** contiguous stock Apple ROM spans `>= 64 B`, verified by `python3 scripts/verify_ipepatch.py`.
- **Dynamic repository paths:** Host scripts, builders, and verifiers must resolve workspace paths dynamically relative to the script location (for example, `os.path.dirname(os.path.abspath(__file__))` or `Path(__file__).resolve().parent`). Never hardcode absolute user home directories in committed code.

## Hardware & Filesystem Parity

Every change must build and pass verification across both hardware generations and both disk formats:

- **iPod mini 2nd Gen (`mini2g`):** PortalPlayer `PP5022`, `128 KiB` IRAM ceiling (`0x40020000`), firmware `7.1.4.1`.
- **iPod mini 1st Gen (`mini1g`):** PortalPlayer `PP5020`, `96 KiB` IRAM ceiling (`0x40018000`), Apple `3.1.4.1` and HP `6.1.4.1`.
- Route all firmware symbol and hook addresses through `patches/enhanced_141/common/fw_addrs.h` (`TARGET_MINI1G`) and `extracted/mini1g_symbol_map.json`; never hardcode `mini2g`-only addresses inside shared C or assembly code.
- **Filesystem parity (`HFS+` and `FAT32`):** All VFS path parsing, normalization, and formatting code must handle both MacPod **`HFS+`** (`:` path separator) and WinPod **`FAT32`** (`\` path separator), as well as `/` in emulator test harnesses.
- **Container parity:** Keep 32 MiB MacPod and 39 MiB WinPod (`hibe`-stripped) `!ATA` container handling intact, and always update the directory checksum when repacking firmware partitions.

## Paired Phase Workflow (`Phase <N>A` / `Phase <N>B`)

Non-trivial changes follow a paired two-step engineering discipline:

1. **`Phase <N>A` — Read-Only Adversarial Audit & Design Spec:**
   - Do not modify firmware patches or release payloads.
   - Disassemble and profile stock Pixo OS paths and existing hooks, trace register preservation, lock ordering, memory/tail headroom, and cross-target `mini2g`/`mini1g` parity.
   - Document concrete failure modes and deterministic verification gate criteria before writing patch code.
2. **`Phase <N>B` — Implementation & Verification:**
   - Apply minimal, surgical edits implementing the approved `Phase <N>A` contract.
   - Add automated emulator and static-audit gates covering both happy paths and failure modes on `mini2g` and `mini1g`.

Keep working scratch notes, private roadmaps, and local audit artifacts out of `docs/` and out of version control.

## ARMv4T, Lock Safety & Hot-Path Dormancy

- **ARMv4T toolchain only:** Build and assemble all firmware code with `arm-none-eabi-gcc` / `arm-none-eabi-as` (`-march=armv4t -marm -fno-builtin`). Never hand-encode ARM machine instructions, and verify branch targets with `arm-none-eabi-objdump`.
- **No ARMv5+ or unaligned hazards:** Avoid hardware divide, unaligned 32-bit word loads/stores, and unintended Thumb interworking jumps.
- **ADS 1.2 `VFS::seek64` ABI:** Pass 3 arguments (`r0 = fd`, `r1 = off_lo`, `r2 = 0`) and enforce a 31-bit offset ceiling (`< 0x80000000`).
- **Lock ordering:** Never hold `db_lock` across blocking VFS I/O or lazy `Track*` (`lpdt`) metadata hydration.
- **Zero-overhead dormancy:** Hooks on high-frequency paths (Click Wheel input, UI timer `0x2500` `ui_event` dispatch, `ScriptVM` command dispatch, track start, and COP PCM buffers) must short-circuit in a few instructions with **`0` VFS I/O**, **`0` `svc_get`**, and **`0` `ViewMgr` / `dynamic_cast` tree walks** whenever the owning modal or feature is inactive.
- **Register discipline:** Assembly trampolines placed on stock entry points must preserve every caller- and callee-saved register expected by the displaced instruction and continuation site.

## Pixo Resources (`0x62xx`) & 6-Locale UI Parity

- Allocate new custom `Menu`, `View`, `TCmd`, `TAct`, `Prop`, `BMap`, and `Str ` resources exclusively through `PixoResourceComposer` using non-colliding IDs in the reserved `0x61xx` / `0x62xx` namespaces (keeping new allocations in `0x62xx` where applicable to avoid colliding with existing modules or stock atoms).
- Provide complete translations across all **`6`** supported UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`), preserving automatic English fallback across the remaining `13` stock locale bundles.
- Verify **`0`** missing glyphs across all 6 Pixo bitmap fonts (`Espy 10B`, `Espy 9B`, `Espy 9`, `Chicago 12`, `Pixo 7B`, `Pixo 6`) and keep every string within its layout's strict pixel-width budget on the `138x110` monochrome LCD.

## Required Verification Suite

Run all 6 commands from the repository root before submitting a firmware change:

```bash
python3 scripts/build_enhanced_141.py --report build/report_mini2g.md
python3 scripts/build_enhanced_141.py --target mini1g --report build/report_mini1g.md
python3 scripts/verify_build_141.py --report build/verify_mini2g.md
python3 scripts/verify_mini1g_m3.py --report build/verify_mini1g.md
python3 scripts/verify_battery_precision.py
python3 scripts/verify_ipepatch.py
```

Note: `baselines/` stock inputs and `extracted/` metadata are required locally to build and verify images and are never committed to the repository.
