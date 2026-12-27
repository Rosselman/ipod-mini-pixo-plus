# Architecture & Reverse-Engineering Reference — Pixo Plus (iPod mini 1G & 2G)

Technical reference for firmware developers and porters. End-user behavior is in the [User Manual](USER_MANUAL.md) / [Manual de Usuario](MANUAL_DE_USUARIO.md); build/flash steps are in the [README](../README.md).

> [!NOTE]
> Unless noted otherwise, standalone ROM/`osos` addresses in §1–§7 refer to Apple Pixo OS `1.4.1` on the **iPod mini 2G** (`hw_ver == 7`, `PP5022`); see **§3.1 Multi-Target Architecture (`mini2g` vs `mini1g`)** and `patches/enhanced_141/common/fw_addrs.h` (`#ifdef TARGET_MINI1G`) for **iPod mini 1G** (`hw_ver == 4`, `PP5020`) mappings. Per-module hook, resource-ID and `prefs` columns in §7 come from a static scan of `scripts/build_enhanced_141.py` and the module sources; the authoritative applied lists are `build/build_manifest.json` (`mini2g`) and `build/mini1g/build_manifest.json` (`mini1g`).

## 1. System & Hardware Overview

### 1.1 SoC — PortalPlayer PP5022
- Dual-core 80 MHz `ARM7TDMI` (`ARMv4T`): main CPU + COP. Patches are **ARM mode only**: no `BLX reg`, no Thumb interworking (the Pixo ROM has none). Toolchain flags: `-march=armv4t -mcpu=arm7tdmi -marm -Os -ffreestanding -nostdlib -fno-builtin -Werror`.
- **`MUL Rd == Rm` hazard:** on ARMv4T `MUL` with destination equal to the first source operand is unpredictable; patches avoid that register allocation.
- **ADS `__rt_udiv` (`0x00014DCC`) reversed arguments:** Apple's divider takes its operands in the opposite order from `libgcc`. Every patch avoids division entirely: builds are `-nostdlib` with **zero `*div*` symbols**, using shift-subtract loops or reciprocal multiplies. The verifier rejects `libgcc`, `__aeabi_*`, `SHN_UNDEF`, `BLX` and Thumb.

### 1.2 Audio codec — Wolfson WM8731L / WM8711LG
- The iPod 4G's `WM8975G` hardware EQ registers **do not exist** here, which is why `hw_tone` implements Bass/Treble as a software shelving filter on the COP (§6.1).
- Headphone gain is two independent 7-bit PGAs: `R2` (`LHPOUT`) and `R3` (`RHPOUT`), `-73..+6 dB` in 1 dB steps. Bit `0x080` is zero-cross (`LZCEN`/`RZCEN`); bit `0x100` is `LRHPBOTH`, which copies one write to both channels and would **clobber independent balance** — patches write `R2|0x080` / `R3|0x080` (`|0x180` only when both are equal).
- The sleep/wake I²C register cache is `shadow[0..9]` at `0x13C528`; patches that write the PGA update that shadow so wake does not restore stale values.
- The 30-pin Dock **Line Out** (`LOUT`/`ROUT`) is physically upstream of `R2`/`R3`, so PGA changes never affect it. `iem_audio` detects the headphone jack and bypasses digital stages for Line Out use.

### 1.3 PMU & display
- **PMU `Philips PCF50606`:** 10-bit `BATVOLT` ADC read by `batt_read_adc` (`0x10600C`) via `pmu_adc_read` (`0x14BA10`, channel 3; synchronous I²C + 25 µs wait). Apple's 15-point Li-Ion tables: `0x103902C2` (Mini 2G, `hw_ver == 7`) and `0x103902A4` (Mini 1G). GPIO-only (zero I²C) checks: external power `0x06F26C`, charge state `0x06F214`, Microdrive spinning `0x06B470`.
- **LCD:** `138 × 110`, 2-bit grayscale. Menu text uses `Espy Sans 10 Bold` (budget `<= 114 px`); small text `Pixo 6 Regular`; colour map `cmap 0x25E374`.

## 2. Firmware Containers & Universal `!ATA` / `.ipsw` Repacker

`scripts/build_enhanced_141.py` accepts and emits:

| Container | Size / form | Notes |
|---|---|---|
| `macpod_32m` | `33,554,432` B | Mac (HFS+) firmware partition (default input/output) |
| `winpod_39m` | `41,094,144` B (39.19 MiB) | Windows (FAT32) firmware partition |
| `partition_raw` | raw `!ATA` partition | |
| `compact_ata` | `!ATA` image auto-grown when needed | |
| `.ipsw` | ZIP with `Firmware-7.2.6.1` / `3.2.6.1` / `6.2.6.1` + `manifest.plist` | in/out supported; member name & plist preserved |
| raw `osos` | `--osos-output` | for `ipodpatcher -wb` |

- **Directory:** Apple `version 3` firmware directory at partition offset `0x4000`, volume-space prefix `+0x200` (`dir_base 0x4200`, `vol_base 0x200`). `osos` is slot 0 (`devOffset 0x4400`, file offset `0x4600`); `aupd` (`dpua`) slot 1. Never treat the 32 MiB image as flat code at `0x0`.
- **Repack pipeline:** `normalize_to_stock_osos` (derive the canonical stock `osos`, including undoing an Album View–patched input) → compose resources/payload → extend `osos` → remove `hibe` hole-free (WinPod) → shift `dpua`/`osbk` by collision-driven `0x200`-aligned amounts (`dpua` shift `+320,512` B / `+0x4E400` in the canonical `v1.4.0` build, new `devOffset 0x391800`, `fileOffset 0x391A00`) → recompute `osos` 32-bit additive checksum (`0x13556498` on Mini 2G, `0x13557A79` on Mini 1G) in the directory.
- **`dpua`:** stored RC4-encrypted behind a 512-byte Apple `v3` pre-header; it is moved byte-for-byte (checksum `0x0C13D674` preserved) and the verifier decrypts it to check the ARM vector table. `0x3433FC` is preserved.
- Negative cases rejected: corrupt `osos`/`dpua` checksum, fixed-partition overflow.

### 2.1 Redistributable `.ipepatch` & stand-alone repacker

`dist/pixo-plus-v1.4.0-mini2g.ipepatch` and `dist/pixo-plus-v1.4.0-mini1g.ipepatch` (built by `scripts/make_ipepatch.py`, applied by the stdlib-only `scripts/apply_patch.py`, verified by `scripts/verify_ipepatch.py`) rebuild the final `osos` from the user's own firmware as an op stream: `["c", src, len]` copies from the user's input and `["d", off, len]` takes literal bytes from our `lzma` payload (hook/edit records and the `TEXT_BASE..TAIL_END` code/resource tail, including all 5 relocated locale `Str ` tables — with `fiFI` swapped in-place to `Português`). The 32 Album View byte positions are always literal, so stock `1.4.1` and Album-View pre-patched inputs normalize to a bit-identical `osos`. Stock Apple bytes are never stored (cross-ROM audit: `0` spans `>= 64` B of either 2G `stock[0:0x33EC3C]` or 1G `stock[0:0x33ECE4]` in either payload). `apply_patch.py` embeds the same `!ATA` repack logic as the builder for both `mini2g` (`0x33EC40`) and `mini1g` (`0x33ECE8`), auto-detects generation when given `auto`/both patches (with legacy `pixo141plus-*` filename fallback), and fails closed with an explicit generation-mismatch error naming the right `.ipepatch` when a single wrong `.ipepatch` is passed manually.

### 2.2 Distribution channels (all share `scripts/apply_patch.py`)

| Channel | Source | Notes |
|---|---|---|
| Browser patcher | `web/index.html` + `web/glue.py` | Pyodide (CPython in WASM, `lzma` package) bundles both `v1.4.0` `.ipepatch` files and runs `apply_patch.py` unchanged; auto-detects 1G vs 2G locally in the browser. Served by GitHub Pages from `main` at `/web/`. |
| One-click app | `scripts/pixo_patcher.py` | File dialogs, drag-and-drop or `INPUT [OUTPUT]`; auto-detects 1G vs 2G (unless `--patch` is given); writes a new file, never overwrites. |
| Flasher app | `scripts/pixo_flasher.py` | Wraps Rockbox `ipodpatcher` (`-r`/`-w`, not bundled): backup → auto-detect 1G/2G & verify stock → patch → type `YES` → write → read-back compare; `--restore BACKUP.bin`; `--self-test` verifies both `mini2g` (`fdb8772b…`) and `mini1g` (`522837fd…`) patches load. Tested against a simulated `ipodpatcher`; not yet exercised on real hardware. |
| CI executables | `.github/workflows/release-binaries.yml` | PyInstaller `--onefile` for linux-x64, windows-x64, macos-15; both `v1.4.0` `.ipepatch` files are bundled with `--add-data`. Runs on `v*` tag push, release publish, or `workflow_dispatch`, attaching both `.ipepatch` files, `apply_patch.py`, and all 6 binaries. Binaries are not code-signed. |

**Official `.ipsw` inputs.**
- **Mini 2G:** Apple's `iPod_7.1.4.1.ipsw` (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`) contains `manifest.plist` and `Firmware-7.2.6.1` (`compact_ata`, `4,508,672` B), patching to `4,829,184` B (`osos` `fdb8772b…66340079`; hardware-tested via iTunes/Finder Update/Restore).
- **Mini 1G (`[Experimental]`):** Apple's `iPod_3.1.4.1.ipsw` (`2fe8d980…5abc2`, `Firmware-3.2.6.1`) and HP's `iPod_6.1.4.1.ipsw` (`1db1cd67…ca25b`, `Firmware-6.2.6.1`) carry bit-identical `4,508,672` B `!ATA` firmware payloads (`6e092b42…`), differing only in `manifest.plist` (`UpdaterFamilyID` `3` vs `6`). Both patch to `4,829,184` B (`b025a787…4d9f6bbb7`, `osos` `522837fd…9577b402`) while preserving the original inner filename and `manifest.plist`.

## 3. OSOS Memory Map, Linker Contract & Payload Layout

Canonical 47-feature `v1.4.0` builds (`build/build_manifest.json` & `build/mini1g/build_manifest.json`):

| Item | Mini 2G (`mini2g`, `hw_ver == 7`) | Mini 1G (`mini1g`, `hw_ver == 4`) |
|---|---|---|
| SoC / IRAM | `PP5022`, `128 KiB` (`0x40000000..0x40020000`) | `PP5020`, `96 KiB` (`0x40000000..0x40018000`) |
| Stock `osos` length | `3,402,816` B (`0x33EC40`) | `3,402,984` B (`0x33ECE8`) |
| New `osos` length (`limit 0x390000`) | `3,722,920` B (`0x38CEA8`, `csum 0x13556498`) | `3,723,044` B (`0x38CF24`, `csum 0x13557A79`) |
| `.text` / `.rodata` / `.data` | `162,360` B at `0x0033EC3C` / `9,652` B / `0` B | `162,316` B at `0x0033ECE4` / `9,652` B / `0` B |
| `.bss` (`BSS_BASE`) | `34,216` B at `0x1452E670..0x14536C18` | `34,216` B at `0x1452E6A8..0x14536C50` |
| Relocated `weiV` resource tail | `148,092` B | `148,092` B |
| Added `osos` bytes / remaining tail | `320,104` B / `12,632` B (budget `332,736` B) | `320,060` B / `12,508` B (budget `332,568` B) |

Frozen canonical SHA-256 (`v1.4.0` builds):

| Target | Artifact | SHA-256 |
|---|---|---|
| `mini2g` | `dist/pixo-plus-v1.4.0-mini2g.ipepatch` (`108,726` B) | `5b56ed95642cfe5a394f42bfed0f32acb805e177b25cfdd25e85b2d88a81e93b` |
| `mini2g` | `build/mini2g_141_enhanced_mdfw.bin` (MacPod 32 MiB) | `53f52ccef6745f3bdaca6fc225558d32f99345ea1e5fc05993980b37b88a635c` |
| `mini2g` | `build/mini2g_141_enhanced_osos.bin` (`3,722,920` B) | `fdb8772bb6706cb115c051f701ab89415cb9e893075f18ec65af02e866340079` |
| `mini2g` | `build/enhanced_141.elf` (`233,384` B) | `b3bb3d898f0f8dd8094c45ae4a077e395686ad7c25b0b50534bc11425533e42f` |
| `mini2g` | Stock `1.4.1` `osos` (input) | `346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d` |
| `mini1g` | `dist/pixo-plus-v1.4.0-mini1g.ipepatch` (`108,813` B) | `f1216dd640efa1abdfcb2eafff7011c5a2c6db40f28f472226ad851788cc199d` |
| `mini1g` | `build/mini1g/mini1g_141_enhanced_fw.bin` (`4,829,184` B compact `!ATA`) | `b025a787e1a242e911ee888e0c6e2cb29af15b81cfcc25eac7e4e9e4d9f6bbb7` |
| `mini1g` | `build/mini1g/mini1g_141_enhanced_osos.bin` (`3,723,044` B) | `522837fdea07d9463472a735bbdaa84cada5c99e24bc9026cd50f22a9577b402` |
| `mini1g` | `build/mini1g/enhanced_141.elf` (`233,524` B) | `fc8e511097aec5a74e225aa576e366834f5f7dc6910f67befbf4911cfee47407` |
| `mini1g` | Stock `1.4.1` `osos` (input) | `2f844307acf62702fc247b19a148f35d497ce59d6ef7790b242200b5d64b09df` |

- `osos` is loaded at SDRAM `0x10000000`; file offset ≈ address − `0x1007A754` in the scatter-loaded data region.
- **`.data == 0` invariant:** Apple's scatterload copies only its own region list; a patch `.data` section would never be initialised. All state is `.bss`, zeroed by patching the scatter BSS length (`STARTUP_PATCHES`: total length, boot end marker, memmap end marker, `0xC8104` bss-zero length at `0x207A8` [2G] / `0x20328` [1G], startup bss end `BSS_BASE`).
- `.bss` must end below the heap floor (`0x1453A000` guard since Phase 34B); both canonical builds fit comfortably (`0x14536C18` on 2G, `0x14536C50` on 1G with dynamic boot `heap_start = 0x10538950`).
- Linker script: `patches/enhanced_141/linker.ld` (preprocessed with `FW_TEXT_BASE` / `FW_BSS_BASE`).

### 3.1 Multi-Target Architecture (`mini2g` PP5022 vs `mini1g` PP5020)

- **Single-source address table (`patches/enhanced_141/common/fw_addrs.h`):** Driven by `-DTARGET_MINI1G` (omitted on `mini2g`), defining the 6 architectural constants (`FW_TEXT_BASE`, `FW_TEXT_LIMIT`, `FW_BSS_BASE`, `FW_IRAM_BASE`, `FW_IRAM_END`, `FW_RESET_OUTPTRS_IRAM_ADDR`) and `413` `FW_A_*` ROM/SDRAM/IRAM macros (derived from `extracted/mini1g_symbol_map.json` + 4 low-ROM helpers) across all `.c`, `.S`, and linker files.
- **`PP5020` `96 KiB` IRAM ceiling (`0x40018000`):** Apple's Mini 1G scatter slots `[3]` (`0x40015350..0x40015B9C`, COP decode pump) and `[2]` (`0x40016CA8..0x40017E90`, high IRAM ring/DMA pointers including `FW_RESET_OUTPTRS_IRAM_ADDR = 0x40017E8C`) sit exactly `-0x6000` below Mini 2G (`0x4001B350`/`0x4001CCA8`), strictly under `0x40018000`. Emulated boot verifies `iram_top = 0x40016CA4 < 0x40018000`, and `gapless` allocates **0 B** of new static IRAM (`21,120` B lookahead ring in SDRAM `.bss`).
- **`jack_resume` `board_id == 4` unlock:** Apple's stock `MediaUI::on_headphone_jack_change` (`0x07A738` on 1G, `0x07AA6C` on 2G) skipped auto-pause when `hal_get_board_id() >> 16 == 4`, even though Mini 1G populates active-high `GPIO A7` sense hardware (`0x6000D030`, `0x6000D850`/`0x6000D860`) inside `PP5020` Bank `A..D`. Under `#ifdef TARGET_MINI1G`, `jack_resume.c` bypasses that `!= 4u` guard so `Pause` / `Resume` / `Off` work on both generations.
- **HAL parity (`PP5020` vs `PP5022`):** `common/battery_pct.c` automatically selects the 15-point Li-Ion table at `0x103902A4` when `hw_ver != 7` across FireWire and USB power; `wm87xx_set_volume` (`WM8711_DRV`), `PCF50606` `D2REGC1` Pin 18 `3.3V` (`0x7000008C` mux + `UART1`), and `ScriptVM` (`0x319A18` on 1G == `0x319664` on 2G) operate cleanly on both targets.

## 4. Deterministic Hook Chaining & Shared Subsystems

Several modules need the same ROM site. Each site gets **one** branch to a C/ASM dispatcher compiled with feature preprocessor defines (`FeatureSpec.defines`, e.g. `FEATURE_BROWSE_BACKSTACK`), which calls enabled handlers in a fixed order and finally the original code. Original instruction words are checked (`expected`) before a hook is written, so a drifted ROM fails the build instead of silently corrupting.

| Shared site | Address(es) | Typical sharers |
|---|---|---|
| `Settings` load | `0x0AF228` | `display_opts` (chain head), `bt_accessory`, `iem_audio`, `hw_tone` |
| Factory reset | `0x088CCC` | `display_opts` (chain head), `bt_accessory`, `iem_audio`, `hw_tone` |
| `Settings` menu | `0x070A30`, `0x0C5230`/`0x0C5EA8`, `0x070FA8` | many UI modules (incl. `display_opts` chain head, `bt_accessory`, `jack_resume`) |
| Battery poll / props | `0x099D4C`, `0x099DB8` | `about_battery`, `header_battery` (scroll-safe live `About` `0x2630`/`0x61B2` swap) |
| Headphone jack | `0x14FD78`, `0x14FDC0`, `0x14FD94`, `0x14FDE0`, `0x07D0D4` | `iem_audio`, `jack_resume` |
| Sleep / Wake | `0x0CA444`, `0x0CA2B4`, `0x0CC330` | `bt_accessory`, `sleep_eot`, `screensaver` |
| Input / UI modal filter | `0x0A9658`, `0x0257D0`, `0x0CC988` | `screen_lock`, `screensaver`, `lyrics`, `stopwatch`, `search`, `hold_menu` |
| Track lifecycle | `0x047ED0`, `0x047F0C`, `0x10A024` | `smart_scrobble`, `gapless`, `up_next` |
| COP PCM hook | `0x151424` | `hw_tone`, `iem_audio`, `bt_accessory` |
| Wolfson PGA write | `0x146440` | `bt_accessory`, `iem_audio`, `volume_limit` |

Before any hook is added, check it against the Album View bytes (`ALBUM_VIEW_SPANS` in the builder) — they are never overwritten.

## 5. Pixo UI Resource Composer, `ScriptVM`, i18n & Preferences

- **`PixoResourceComposer`** parses the `weiV` resource database (`BMap`/`View`/`Menu`/`Str `/`TCmd`), applies per-feature mutators and re-emits it as a consolidated tail (`148,092` B). Directory tables and payloads stay 4-byte aligned. Canonical `v1.4.0` counts: `BMap` `98` (`+4`: `0x61B6..0x61B8`, `0x6205`), `View` `377`, `Menu` `43` (`Settings 0x278D`: `12` root rows + submenus `Sound 0x6173`, `Display 0x6174`, `Playback 0x6175`), `MAIN Str` `626`, `TCmd` `1`. `album_view` keeps its **in-place overrides** on `View 0x3313` plus a `TCmd Atom 1867 -> 0x3312` rewrite (`-28` B net tail) while `display_opts` switches `3-Line` / `2-Line` live in SDRAM.
- **Language roots:** `19` (`MAIN` English + `5` localized bundles `deDE`, `esES`, `frFR`, `itIT`, and slot `[4]` `fiFI` swapped in-place to `Português` using Apple `[14] ptBR`'s `LDTm 0x80` and `59` matching Portuguese strings, plus `13` English-fallback stock bundles). `i18n` reads from `patches/enhanced_141/i18n/translations.json`.
- **`View` geometry:** new rows are anchored relative to a sibling (`prev.bottom`) so they follow Apple's layout.
- **`TCmd` / `ScriptVM`:** Apple's menu scripting bytecode; the builder has serializers (`tcmd_call`, `tcmd_method`, …) and `validate_tcmd_profile`. Menu actions are new `TCmd` atoms calling native handlers.
- **Custom resource IDs:** reserved range `0x6100..0x621F` (`0x6100..0x61FF` plus `0x6200` `Album Sort`, `0x6201` `EU Volume Cap`, `0x6202..0x620E` `EQ Presets`, and `0x620F..0x6217` `Screensaver`); per-module ranges are in §7.
- **Preferences:** stored in `\iPod_Control\Device\Preferences`; custom settings occupy `prefs[0xB16]` (`EU Volume Cap`: `0xA0` = `Off`, `0xA1` = `On`, seeded from `SysCfg`), `prefs[0xB17]` (`EQ` Preset ID `0..9`), `prefs[0xB22]` (`bit 0` = `Now Playing`, `bits 1..3` = `Text Speed`, `bits 4..5` = `Screensaver Timer`, `bit 6` = `Lyrics`, `bit 7` = `Screen Lock`), and `0xB39..0xB43` (`bt_accessory` `0xB39`, `iem_audio` `0xB3A`/`0xB3B`, `artist_chrono` `0xB3C`, `hw_tone` `0xB3D`/`0xB3E`, `jack_resume` `0xB3F`, `skip_guard` `0xB41`/`0xB42`, `0xB43` `[bit 0 = Battery %, bit 1 = Hold Menu, bit 2 = Screensaver Style]`, plus `0xB32..0xB36`; `prefs[0xB38]` is live in stock `1.4.1` and never modified). `volume_limit` keeps `VolumeLimit0`/`VolumeLimit1` outside the factory-reset path (a reset never lifts the limit).

## 6. Core Subsystem Designs

### 6.1 Audio engine (`hw_tone`, `iem_audio`, `volume_limit`, `bt_accessory`)
- **`hw_tone` / `iem_audio`:** unified 2-stage COP `Q2.30` equalizer (`Menu 0x61E0` + `Presets Menu 0x6202`, persisted in `prefs[0xB17]` & `prefs[0xB3D..0xB3E]`): combines a peaking mid-band stage for the 8 presets (`Rock`, `Acoustic`, `Jazz`, `Classical`, `Electronic`, `Bass Booster`, `Vocal Booster`, `Treble Booster`) with shelving Bass/Treble (`8` / `4` / `10 kHz`) biquads and automatic `Custom` (`9`) promotion on manual shelf edits. The 30-bit fractional product is saved with `bic lr, r2, #0xC0000000`. Coefficients are double-buffered (`g_tone_bank[2]`) with a `64`-frame crossfade on preset/band switches and `-0.35 dB` ($H_\infty$) headroom pre-gain to prevent clipping; `Adaptive` mode uses a 16-frame bass peak limiter. Both `Reset Flat (0 dB)` (`0x61E5`) and `Reset Default` (`0x6186`) call `View::invalidate` (`0x0008C2DC`) on the active `MenuView` so reset values repaint immediately.
- **`iem_audio`:** hybrid `0.5 dB` `IEM Curve` down to `-79 dB`; `Mono Mix` is `(L + R) >> 1` (bypassed when `g_iem_hp_plugged` shows Line Out use); `Balance` is **cut-only** in `0.5 dB` steps on `R2`/`R3`.
- **`volume_limit`:** `g_vol_limit_cap` is applied after Sound Check at the `0x146440` PGA write, while `EU Volume Cap` (`0x6201`, `prefs[0xB16]`, seeded from `SysCfg` `0x1039DB20` bit 0) unlocks the `+9 dB` Wolfson headphone headroom live on EU units while leaving 30-pin Dock Line Out fixed at `0 dBFS`.
- **`bt_accessory` `[Experimental]`:** hooks `hal_set_dock_3v3_mode` (`0x1054D8`) to drive `PCF50606` `D2REGC1` (`3.3 V`) on Pin 18 (`prefs[0xB39] & 1`) for unauthenticated battery-less 30-pin A2DP dongles, with `0 µA` deep-sleep shutdown across both manual/timed sleep (`0x0CA444`) and 2-minute idle auto-sleep (`0x0CA2B4`) plus wake restore (`0x0CC330`). When `Wheel Vol` (`prefs[0xB39] & 2`) is `On`, `g_bt_lo_cfg` applies COP Q15 Line-Out attenuation strictly when 3.5 mm headphones are unplugged (`0 dB` bit-exact when `Off`, never boosting above `0 dBFS`, respecting `Volume Limit` and `IEM Curve`); instant zero-mute (`scale_q15 == 0`) clears `hw_tone` biquad filter state on frame 0 so no tail leaks.

### 6.2 Live session queue, back-stack, jack reliability & gapless (`play_next`, `playlist_actions`, `queue_actions`, `up_next`, `browse_backstack`, `hold_menu`, `jack_resume`, `gapless`)
- The live `Playlist` array (`WORD(query, 0x44)`) is spliced in place; shared playlists are **cloned on write** (detached) before editing.
- `playlist_actions` rewrites `TCmd` atom `1909` to dispatch atom `2339` on `Music -> Playlists`, presenting `Menu 0x6192` (`Play Next`, `Play Last`, `Add to On-The-Go`) or `Menu 0x619B` (`Play Next`, `Play Last`) for a populated active `On-The-Go` playlist via `play_next_dispatch`, safely ignoring empty playlists and evaluating Smart Playlists live.
- `hold_menu` (`TCmd` atom `1972`) defaults to jumping straight to the Main Menu from deeper screens (clearing any active `Browse` detour) and toggling the LCD backlight `On`/`Off` when invoked from the Main Menu, or toggling the backlight anywhere when `Settings → Main Menu → Hold Menu` (`0x610B`) is set to `Light`.
- `jack_resume` runs an asymmetric debounce (`60 ms` unplug / `280 ms` plug-in) at `0x14FD94`, post-sensor handling at `0x14FDE0`, active diamond scrub commit via `0x0002DDB8` on unplug at `0x07AA6C`, and self-healing GPIO state reconciliation (`jr_sync_gpio_obj`) at `0x07D0D4`.
- `up_next` centres the `ListView` across multi-hop jumps and supports in-place row jump.
- `browse_backstack` stores a detour state restored across the full browse hierarchy (including tagged `((atom << 2) | 2)` ScriptVM `HistNode+0x08` normalization via `bb_atom_id`, raw parent-atom unwind, in-place same-view activation at `0x0D59B0` skipping `ViewTransition::start` (`0x0CBAE0`) while rejoining `0x0D59E8..0x0D5AA8` to preserve `vm[0x24]` and `EventDispatcher[0x28]`, staged `Stage 0..3` `Playlist` `query[0x40]`/`query[0x44]` & ancestor index rebuilding, and post-pop `VMax`/viewport sync on `MENU`); Hold-MENU clears it.
- `quick_scroll` maps `"All"` at row `0` of `Artists`/`Albums`/`Composers` deterministically to `#` and classifies leading punctuation as `#` matching Pixo's `0x040CDC` sort order (while honoring host `mhod` sort initials).
- `gapless` uses the `21,120` B SDRAM ALAC lookahead ring, `6`-slot manual-skip unmute cushion, `150 ms` rapid-skip coalescer, `32-bit` VFS + `RETIRED_HEAD` + `1,500 ms` USB Disk Mode drain safety, `900 ms` `EOF_TICK` polling ceiling (`GAPLESS_EOF_TIMEOUT_US = 900000`), asynchronous CF/Microdrive `PowerManager` client `5` pre-wake (`0x04BC5C(5, 0)` + `0x04BB8C(5, 6000)` at `<= 3500 ms` remaining, re-armed above `8000 ms`), a COP-safe handoff (no cross-core timer poking), and Queue-`5` EOF polling that drops from `500 ms` to a `40 ms` fast tail poll (`GAPLESS_FAST_POLL_MS`) during the last `2200 ms` (`GAPLESS_FAST_POLL_WINDOW_MS`).

### 6.3 Smart Scrobble & 1% battery engine
- `smart_scrobble`: scrub-proof delta timer; credit persists across pause/jack/sleep/Repeat One; play counts in the `mhdp` record (`20`-byte record).
- `common/battery_pct.c`: `Q4` EMA of the ADC, 7-step piecewise-linear `batt_div_pct` over Apple's curve, 6-poll Microdrive blanker, Mini 2G (`hw_ver == 7`) power/charging truth table (`ext_or_chg = (ext_raw != 0) || (charge_st == 1)` plus seeded `< 88%` USB attach transient downgrade `charge_st 3 -> 1`), `99%` CV-taper cap while charging, ratchet against load dips (with deep-sleep unpolled-charge release `unpolled_chg`), and active-high edge-triggered `ui[0x18A1]` transition handling (`BATT_FLAG_18A1_ZERO`). UI reads return cached state with **zero I²C**; only the `0x099D4C` poll samples the ADC (plus 1 plug-edge read in `header_battery_select` across both icon mode and `View 0x334B`). `header_battery` hooks `0x03BEB4` + `0x0DA800` for per-widget selection (`View 0x334A` widened to `33x10` with right-aligned `[21..23]` `BMap`/`View 0x61B6..0x61B8` `XX% [Icon]`, leaving `View 0x334B` `[0..2]` intact) and cleanly de-duplicates `Settings -> About` (matching tagged `0x1B6E` atom `1755`: `Battery %: On` -> `0x61B2`/`0x61B5` hidden across all power states, `Battery %: Off` -> `0x2630`/`0x2633` shown).

### 6.4 Display & marquee options (`display_opts`)
- `patches/enhanced_141/display_opts/` (`4` B `.bss` `g_display_opts` at `0x14534764`, persisted in `prefs[0xB22]`): backs both inline `Menu 0x278D` cycle rows (`Settings -> Now Playing` `0x61BE` and `Settings -> Text Speed` `0x61BF`), sitting at the chain head of `0x0AF228`, `0x088CCC`, `0x070A30`, and `0x0C5EA8`.
- **Live `Now Playing` layout (`album_view`):** hooks `ViewMgr::init_views` (`0x0492D8`, `np_layout_init_hook`) and `ViewMgr::reload_views` (`0x0DC3D4`, `np_layout_reload_hook`), keeping `ALBUM_VIEW_SPANS` (`0x2634..0x3312`), `View 0x3313` (`B=13`), and `BMap 0x2624`'s `(0x80000002, +4)` parent anchor untouched on disk. `np_layout_apply` switches between `3 Lines` (`bit 0 == 0`) and stock `2 Lines` (`bit 0 == 1`) live in SDRAM; on `2-Line -> 3-Line` transitions it sets `v3322[0xD4] = 1` and relayouts via `0x0C4650` so `TextView` re-fetches Album / Podcast Date mid-track while preserving header `Ch. X of Y` badges in both layouts.
- **5-speed `Text Speed` (`menu_scroll`):** hooks `ScrollingTextView::draw` (`0x05948C`, `menu_scroll_draw_hook`) and `ScrollingTextView::schedule_timer` (`0x0CB914`, `menu_scroll_sched_hook`, replacing superseded `0x0CB938`), filtering strictly on `dwell == 1250` so Now Playing (`dwell == 5000`) stays untouched. Five modes in `bits 1..3`: `Normal` (`140/1250/840 ms`, `8 px`), `Slow` (`140/1250/600 ms`, `4 px`, matching stock Now Playing), `Fast` (`100/750/400 ms`, `8 px`), `Faster` (`70/450/210 ms`, `8 px`), and `Off` (`0x0CC7F4` timer stop + `0x059798` static `...` bypass).

## 7. Complete 47-Module Reference Table

Order is the default `--features` order. "Hook sites" lists up to 5 offsets; the manifest has the complete set.

| # | Flag | Provenance | Source path (`patches/enhanced_141/`) | ROM hook sites | Resource IDs (builder-referenced) | `prefs` offsets |
|---:|---|---|---|---|---|---|
| 1 | `album_view` | Community mod (miniwithAlbumV2-2G) | `display_opts + builder in-place View overrides + Atom 1867 -> 0x3312` | `0x0492D8`, `0x0DC3D4`, `0x070A30`, `0x0C5EA8`, `0x0AF228` (+`0x088CCC`, `View 0x2634..0x3313`) | `0x61BE`, `0x618C..0x618D`, `TCmd 1867` | `0xB22` (`bit 0`) |
| 2 | `gapless` | Ported from ipod-enhanced (4G) | `gapless` | `0x04DB04`, `0x085330`, `0x0872C0`, `0x0A2074`, `0x0A20F8` (+48 more) | — | — |
| 3 | `menu_scroll` | Ported from ipod-enhanced (4G) | `display_opts` | `0x05948C`, `0x0CB914`, `0x070A30`, `0x0C5EA8`, `0x0AF228` (+`0x088CCC`) | `0x61BF`, `0x61C1..0x61C2`, `0x618E..0x618F` | `0xB22` (`bits 1..3`) |
| 4 | `artists_comp` | Ported from ipod-enhanced (4G) | `artists_comp` | `0x048E38`, `0x0BEB30` | — | — |
| 5 | `hold_menu` | Ported from ipod-enhanced (4G) | `hold_menu` + `builder resource mutator` | `0x0AF228`, `0x088CCC`, `0x070A30`, `0x0C5EA8` | `0x610B..0x610D`, TCmd `1972` | `0xB43` (`bit 1`) |
| 6 | `volume_limit` | Ported from ipod-enhanced (4G) + Pixo Plus | `volume_limit` | `0x088D68`, `0x146440`, `0x1C7DC8`, `0x0AF228`, `0x088CCC` | `0x6120..0x6122`, `0x6201` | `VolumeLimit0/1`, `0xB16` |
| 7 | `perf_fixes` | Ported from ipod-enhanced (4G) | `perf_fixes` | `0x0511B4`, `0x072C60`, `0x072C88`, `0x08A8C8`, `0x08FB28` (+1 more) | — | — |
| 8 | `np_actions` | Ported from ipod-enhanced (4G) | `np_actions` | `0x1C7EBC`, `0x1C7EC4` | `0x6100..0x6106` | — |
| 9 | `sleep_shortcut` | Ported from ipod-enhanced (4G) | `builder resource mutator (needs `np_actions`)` | TCmd/View edits | `0x6102` | — |
| 10 | `otg_actions` | Ported from ipod-enhanced (4G) | `otg_actions` | `0x1C7EC4` | `0x6100..0x6132` | — |
| 11 | `letters_scroll` | Ported from ipod-enhanced (4G) | `quick_scroll` | `0x028E48`, `0x028E84`, `0x028EB8`, `0x028F84`, `0x03CA9C` (+9 more) | — | — |
| 12 | `disc_headings` | Ported from ipod-enhanced (4G) | `disc_headings` | `0x023384`, `0x024160`, `0x028E84`, `0x028F54`, `0x028F90` (+7 more) | — | — |
| 13 | `scroll_hotpaths` | Ported from ipod-enhanced (4G) | `quick_scroll` | `0x048F38` | — | — |
| 14 | `lcd_serialization` | Ported from ipod-enhanced (4G) | `clock_pomodoro` | `0x0393D8`, `0x0AC56C`, `0x0BD46C`, `0x14B478`, `0x14B698` (+3 more) | — | — |
| 15 | `timer_recovery` | Ported from ipod-enhanced (4G) | `clock_pomodoro` | `0x0D204C`, `0x0D2050`, `0x0D2054` | — | — |
| 16 | `alarm_light` | Ported from ipod-enhanced (4G) | `clock_pomodoro` | `0x070A30`, `0x0B8078`, `0x0C5EA8`, `0x1504A4`, `0x15051C` | `0x6150` | `0xB34` |
| 17 | `alarm_pattern` | Ported from ipod-enhanced (4G) | `clock_pomodoro` | `0x0A9738`, `0x0A9750`, `0x0A9784`, `0x14F738`, `0x14F77C` (+9 more) | — | `0xB34` |
| 18 | `pomodoro` | Ported from ipod-enhanced (4G) | `clock_pomodoro` | `0x0257D0`, `0x0257FC`, `0x02E668`, `0x02E7A8`, `0x03C5BC` (+10 more) | `0x6140..0x6146` | — |
| 19 | `clock_shortcuts` | Ported from ipod-enhanced (4G) | `clock_pomodoro` | `0x068850`, `0x06889C`, `0x0688A0`, `0x0688A4`, `0x06FF58` (+5 more) | `0x6147..0x614A` | — |
| 20 | `media_filter` | Original (1.4.1 Plus) | `media_filter` | `0x046454`, `0x047A54`, `0x0482AC`, `0x048E38`, `0x04A7BC` (+3 more) | — | — |
| 21 | `media_actions` | Original (1.4.1 Plus) | `media_actions` | `0x070A30`, `0x0C5EA8`, `0x1C7EC4` | `0x6160..0x6168` | — |
| 22 | `skip_guard` | Original (1.4.1 Plus) | `skip_guard` | `0x070A30`, `0x0C5EA8`, `0x1C7F34`, `0x1C7F38` | `0x6178..0x6179` | `0xB41`, `0xB42` |
| 23 | `about_battery` | Original (1.4.1 Plus) | `about_battery, common` | `0x071710`, `0x099DB8` | `0x6180..0x6181` | — |
| 24 | `play_next` | Original (1.4.1 Plus) | `play_next` | `0x1C7EDC` | `0x6190..0x61A0` | — |
| 25 | `queue_actions` | Original (1.4.1 Plus) | `builder mutator + `play_next/play_next.c`` | via `play_next` hooks | `0x6190..0x61A6` | — |
| 26 | `browse_actions` | Original (1.4.1 Plus) | `builder mutator + `play_next`/`browse_backstack`` | via `play_next` hooks | `0x6190..0x61B0` | — |
| 27 | `header_battery` | Original (1.4.1 Plus) | `common, header_battery` | `0x03BEB4`, `0x070A30`, `0x071710`, `0x099D4C`, `0x099DB8`, `0x0C5EA8`, `0x0DA800` | `0x61B0..0x61B8` | `0xB43` |
| 28 | `sleep_eot` | Original (1.4.1 Plus) | `sleep_eot` | `0x0705AC`, `0x08549C`, `0x0854DC`, `0x0C5A40`, `0x0CA444` | `0x61C0..0x61C8` | — |
| 29 | `media_restart` | Original (1.4.1 Plus) | `media_restart` | `0x1C7EBC` | `0x6162..0x61D4` | — |
| 30 | `jack_resume` | Original (1.4.1 Plus) | `jack_resume` | `0x070A30`, `0x07AA6C`, `0x07D0D4`, `0x0A2E00`, `0x0A2EC0` (+4 more) | `0x61D4..0x61E0` | `0xB3F` |
| 31 | `np_spoken_meta` | Original (1.4.1 Plus) | `np_spoken_meta` | `0x0714C8`, `0x0714D8`, `0x07154C`, `0x08D57C`, `0x0CAAE0` (+1 more) | `0x61C8..0x61D0` | — |
| 32 | `hw_tone` | Original (Pixo Plus) | `hw_tone` | `0x049C14`, `0x070A30`, `0x088CCC`, `0x0A3C4C`, `0x0A3C58` (+6 more) | `0x61E0..0x61EE`, `0x6202..0x620E` | `0xB17`, `0xB35..0xB36`, `0xB3D..0xB3E` |
| 33 | `artist_chrono` | Original (Pixo Plus) | `artist_chrono` | `0x0463F8`, `0x047980`, `0x048F58`, `0x04A7DC`, `0x070A30` (+1 more) | `0x61F0..0x61F2`, `0x61FC`, `0x6200` | `0xB3C` |
| 34 | `browse_backstack` | Original (1.4.1 Plus) | `browse_backstack` | `0x0A4F10`, `0x0A4F7C`, `0x0CC988`, `0x0D59B0` | `0x6190..0x61B0` | — |
| 35 | `up_next` | Original (1.4.1 Plus) | `up_next` | `0x06C350`, `0x070FA8`, `0x0D96CC` | `0x6100..0x61FF` | — |
| 36 | `smart_scrobble` | Original (1.4.1 Plus) | `smart_scrobble` | `0x085154`, `0x0A2220`, `0x0A22EC`, `0x0A2FF0`, `0x0A3FC8` | — | — |
| 37 | `iem_audio` | Original (1.4.1 Plus) | `iem_audio` | `0x070A30`, `0x088CCC`, `0x0AF228`, `0x0C5EA8`, `0x146440` (+3 more) | `0x6182..0x618B` | `0xB32`, `0xB33`, `0xB3A`, `0xB3B` |
| 38 | `playlist_actions` | Original (1.4.1 Plus) | `builder mutator + `play_next/play_next.c`` | via `play_next` hooks (`TCmd 1909, 2339`) | `0x619B..0x619C` | — |
| 39 | `bt_accessory` | Original (1.4.1 Plus) `[Experimental]` | `bt_accessory` | `0x070A30`, `0x088CCC`, `0x0AF228`, `0x0C5EA8`, `0x0CA2B4` (+6 more) | `0x61B9..0x61BD` | `0xB39` |
| 40 | `i18n` | Original (1.4.1 Plus) | `i18n/translations.json` (builder `mutate_i18n_resources`) | resource only (`deDE`/`esES`/`frFR`/`itIT`/`fiFI`→`Português`, `527` `Str ` each) | `0x27C6`, `0x61xx` | — |
| 41 | `skip_shuffle` | Original (1.4.1 Plus) | `skip_shuffle` | `0x0A4D28`, `0x0A16F0`, `0x0B05E8` | — | — |
| 42 | `stopwatch` | Ported/clean-room (`USEC_TIMER`) | `stopwatch` | `0x068840`, `0x08C678`, `0x070A30`, `0x0C5EA8`, `0x0257D0` (+`0x0212C4`) | `0x6133..0x613F` | `0xB34` (`bit 25`) |
| 43 | `screen_lock` | Original (1.4.1 Plus) | `screen_lock` | `0x0AF228`, `0x088CCC`, `0x070A30`, `0x0C5EA8`, `0x0A9658` (+8 more) | `0x6151..0x615C` | `0xB22` (`bit 7`), `0xB23`/`0xB29` |
| 44 | `lyrics` | Clean-room MP4/ID3/LRC reader | `lyrics` | `0x070A30`, `0x0C5EA8`, `0x08C678`, `0x0CFBD8`, `0x0212C4` (+`0x0257D0`) | `0x6169..0x616C`, TCmd `2365..2377` | `0xB22` (`bit 6`) |
| 45 | `search` | Clean-room UTF-16LE `'strc'` engine | `search` | `0x070A30`, `0x0C5EA8`, `0x08C678`, `0x068840`, `0x0CC988` (+`0x0212C4`, `0x0257D0`) | `0x6123..0x612B`, TCmd `2378..2389` | `0xB34` (`bit 27`) |
| 46 | `screensaver` | Original (Pixo Plus) | `screensaver` | `0x0A9658`, `0x0257D0`, `0x0DB9E0`, `0x0AF228`, `0x088CCC` (+6 more) | `0x620F..0x6217` | `0xB22` (`bits 4..5`), `0xB43` (`bit 2`) |
| 47 | `settings_submenus` | Original (1.4.1 Plus) | `builder mutator only` | resource only (`Menu 0x278D` 26→12 rows + `Menu/View 0x6173..0x6175`) | `0x6110..0x6112`, `0x6173..0x6175` | — |

Dependencies (`FEATURE_DEPENDENCIES`): `sleep_shortcut`, `otg_actions`, `browse_backstack`→`np_actions`; `disc_headings`, `scroll_hotpaths`→`letters_scroll`; `timer_recovery`, `clock_shortcuts`→`pomodoro`; `alarm_pattern`→`alarm_light`; `media_actions`→`np_actions`+`media_filter`; `skip_guard`, `np_spoken_meta`→`media_filter`; `queue_actions`→`play_next`; `browse_actions`, `playlist_actions`→`queue_actions`; `media_restart`→`media_actions`; `up_next`→`np_actions`+`play_next`.

### Adding feature #48
1. Create `patches/enhanced_141/<name>/` with C (`-Werror`, freestanding, **no division**) and ASM hook files.
2. Add `build_<name>_feature()` returning a `FeatureSpec` (hooks with `expected` words, ptr/vtable edits, defines) and register it in `FEATURE_REGISTRY`; add to `DEFAULT_FEATURES` and `FEATURE_DEPENDENCIES` if needed.
3. If shared hook sites are touched, extend the existing dispatcher via a define rather than adding a second branch.
4. Add a resource mutator if UI is needed; allocate IDs from unused `0x6220+` values and free `prefs` bits/offsets.
5. Keep `.data == 0`, `.bss` below `0x1453A000`, and Album View bytes untouched.
6. Add checks to `scripts/verify_build_141.py` (or a companion verifier) and run it for the default set and for your feature alone.

## 8. Offline Verification Suite

- `python3 scripts/verify_build_141.py` audits Mini 2G `build/` artifacts without rebuilding (static ELF/bounds/Album View/Pixo, `ARMv4TEmu`, `StrictARMv4TEmu`, `ScriptVM`, `SW-ROM`/`SL-ROM`/`LY-ROM`/`SR-ROM`/`SS-HOLD`/`SS-ROM`/`SM-ROM`/`PT-1..4`, importing `verify_mini2g_audio.py` and `verify_containers_and_album_view.py`).
- `python3 scripts/verify_battery_precision.py` checks `BP-1..BP-8` for the `1%` battery engine (incl. overnight-unplug icon mode, deep-sleep `3%->97%` & `75%->98%`, and `ui[0x18A1]` Disk Mode transitions across `Mini2G` & `Mini1G`).
- `python3 scripts/verify_mini1g_m1b.py`, `verify_mini1g_m2.py`, and `verify_mini1g_m3.py` audit Mini 1G (`PP5020`, `board_id == 4`) IRAM/boot/gapless, HAL/`jack_resume`/`bt_accessory`, and the full 47-feature / 6-locale `ScriptVM` / `StrictARMv4TEmu` / `PT-1..4` / container / modular-slice stack (`M3-0..M3-6`).
- `python3 scripts/verify_ipepatch.py` verifies both `v1.4.0` `.ipepatch` packages across Mini 2G & Mini 1G containers (MacPod, WinPod, compact `!ATA`, Apple `7.1.4.1` & `3.1.4.1` + HP `6.1.4.1` `.ipsw`, raw `osos`), cross-generation mismatch rejections, `web/glue.py` & `pixo_patcher.py` auto-detect, legacy `pixo141plus-*` fallback compatibility, and the cross-ROM `0` stock-Apple-bytes audit.
