# Architecture & Reverse-Engineering Reference — Pixo OS 1.4.1 Plus (iPod mini 2G)

Technical reference for firmware developers and porters. End-user behavior is in the [User Manual](USER_MANUAL.md) / [Manual de Usuario](MANUAL_DE_USUARIO.md); build/flash steps are in the [README](../README.md).

> [!NOTE]
> Addresses are ROM/`osos` addresses of Apple Pixo OS `1.4.1` (iPod mini 2G, `hw_ver == 7`) unless stated. Per-module hook, resource-ID and `prefs` columns in §7 come from a static scan of `scripts/build_enhanced_141.py` and the module sources; the authoritative applied list is `build/build_manifest.json` (`applied`) and the verifier output.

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
| `.ipsw` | ZIP with `Firmware-7.1.4.1` + `manifest.plist` | in/out supported; member round-trip verified |
| raw `osos` | `--osos-output` | for `ipodpatcher -wb` |

- **Directory:** Apple `version 3` firmware directory at partition offset `0x4000`, volume-space prefix `+0x200` (`dir_base 0x4200`, `vol_base 0x200`). `osos` is slot 0 (`devOffset 0x4400`, file offset `0x4600`); `aupd` (`dpua`) slot 1. Never treat the 32 MiB image as flat code at `0x0`.
- **Repack pipeline:** `normalize_to_stock_osos` (derive the canonical stock `osos`, including undoing an Album View–patched input) → compose resources/payload → extend `osos` → remove `hibe` hole-free (WinPod) → shift `dpua`/`osbk` by collision-driven `0x200`-aligned amounts (`dpua` shift `+212,480` B / `+0x33E00` in the canonical build, new `devOffset 0x377200`, `fileOffset 0x377400`) → recompute `osos` 32-bit additive checksum (`0x12BACC0E`) in the directory.
- **`dpua`:** stored RC4-encrypted behind a 512-byte Apple `v3` pre-header; it is moved byte-for-byte (checksum `0x0C13D674` preserved) and the verifier decrypts it to check the ARM vector table. `0x3433FC` is preserved.
- Negative cases rejected: corrupt `osos`/`dpua` checksum, fixed-partition overflow.

### 2.1 Redistributable `.ipepatch` & stand-alone repacker

`dist/pixo141plus-v1.1.0.ipepatch` (built by `scripts/make_ipepatch.py`, applied by the stdlib-only `scripts/apply_patch.py`, verified by `scripts/verify_ipepatch.py`) rebuilds the final `osos` from the user's own firmware as an op stream: `["c", src, len]` copies from the user's input and `["d", off, len]` takes literal bytes from our `lzma` payload (hook/edit records and the `0x33EC3C..0x3729BC` code/resource tail, including all 4 relocated locale `Str ` tables). The 32 Album View byte positions are always literal, so stock `1.4.1` and `miniwithAlbumV2-2G` inputs normalize to a bit-identical `osos`. Stock Apple bytes are never stored (audit: `0` spans `>= 64` B of stock `0x000000..0x33EC3C` in the payload). `apply_patch.py` embeds the same `!ATA` repack logic as the builder (`soso` length + additive checksum, `dpua` shift `+0x33E00` on MacPod, `hibe` removal + `dpua`/`osbk` shift on WinPod) and accepts MacPod, WinPod, compact `!ATA`, `.ipsw` and raw `osos` inputs; every output is hash-checked before it is written.

### 2.2 Distribution channels (all share `scripts/apply_patch.py`)

| Channel | Source | Notes |
|---|---|---|
| Browser patcher | `web/index.html` + `web/glue.py` | Pyodide (CPython in WASM, `lzma` package) runs `apply_patch.py` unchanged; the file never leaves the browser. Served by GitHub Pages from `main` at `/web/`. |
| One-click app | `scripts/pixo_patcher.py` | File dialogs, drag-and-drop or `INPUT [OUTPUT]`; writes a new file, never overwrites. |
| Flasher app | `scripts/pixo_flasher.py` | Wraps Rockbox `ipodpatcher` (`-r`/`-w`, not bundled): backup → verify stock → patch → type `YES` → write → read-back compare; `--restore BACKUP.bin`; `--self-test` is the CI smoke test. Tested against a simulated `ipodpatcher`; not yet exercised on real hardware. |
| CI executables | `.github/workflows/release-binaries.yml` | PyInstaller `--onefile` for linux-x64, windows-x64, macos; the `.ipepatch` is bundled with `--add-data`. Runs on release publish, or `workflow_dispatch` with a `tag` input to attach to an existing release. Binaries are not code-signed. |

**Apple IPSW input.** Apple's official `iPod_7.1.4.1.ipsw` (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`, from `secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/`) contains `manifest.plist` and a `Firmware-7.2.6.1` member: a `compact_ata` image of `4,508,672` B. For `v1.1.0`, `apply_patch.py` patches it to a `4,721,152` B (`+0x33E00`) member with the exact final `osos` (`20bbd692…5eea6f`) (the `v1.0.0` `.ipsw` flow was hardware-confirmed on a mini 2G via iTunes/Finder Option/Shift-click Update/Restore).

## 3. OSOS Memory Map, Linker Contract & Payload Layout

Canonical 40-feature build (`build/build_manifest.json`):

| Item | Value |
|---|---|
| Stock `osos` length | `3,402,816` B (`0x33EC40`) |
| New `osos` length | `3,615,164` B (`0x3729BC`), limit `0x390000` |
| `.text` (`TEXT_BASE = 0x0033EC3C`) | `88,040` B |
| `.rodata` (merged into the `.text` output) | `7,472` B |
| `.data` | **`0` B** |
| `.bss` (`BSS_BASE = 0x1452E670`) | `24,824` B → ends `0x14534768` |
| Relocated `weiV` resource tail | `116,836` B |
| Added `osos` bytes | `212,348` B |
| Remaining tail headroom | `120,388` B (budget `332,736` B) |

Frozen canonical SHA-256 (`v1.1.0` build):

| Artifact | SHA-256 |
|---|---|
| `build/mini2g_141_enhanced_mdfw.bin` (MacPod, 32 MiB) | `8ff3f64e7fd80fdbafe708b3776c57b8b97defad08fa35b01eaaa2a88f75ebeb` |
| `build/mini2g_141_enhanced_osos.bin` | `20bbd69280226c235d6b3c268d1475483aa0229dc5ff233bb73ce971bb5eea6f` |
| `build/enhanced_141.elf` | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |
| `dist/pixo141plus-v1.1.0.ipepatch` | `4b26150b24367b0b8a9a87eac241f73719e7213eaaea54bdec6abdc715f1b267` |
| Stock `1.4.1` `osos` (input) | `346504450c5201a632cafa38312093fc04b402b4ca37c79d7ca4a4167bb8f34d` |

- `osos` is loaded at SDRAM `0x10000000`; file offset ≈ address − `0x1007A754` in the scatter-loaded data region.
- **`.data == 0` invariant:** Apple's scatterload copies only its own region list; a patch `.data` section would never be initialised. All state is `.bss`, zeroed by patching the scatter BSS length (`STARTUP_PATCHES`: total length, boot end marker, memmap end marker, `0xC8104` bss-zero length, startup bss end `0x1452E670`).
- `.bss` must end below the heap at `0x145365B0`; the canonical build leaves `7,752` B.
- Linker script: `patches/enhanced_141/linker.ld`.

## 4. Deterministic Hook Chaining & Shared Subsystems

Several modules need the same ROM site. Each site gets **one** branch to a C/ASM dispatcher compiled with feature preprocessor defines (`FeatureSpec.defines`, e.g. `FEATURE_BROWSE_BACKSTACK`), which calls enabled handlers in a fixed order and finally the original code. Original instruction words are checked (`expected`) before a hook is written, so a drifted ROM fails the build instead of silently corrupting.

| Shared site | Address(es) | Typical sharers |
|---|---|---|
| `Settings` load | `0x0AF228` | `display_opts` (chain head), `bt_accessory`, `iem_audio`, `hw_tone` |
| Factory reset | `0x088CCC` | `display_opts` (chain head), `bt_accessory`, `iem_audio`, `hw_tone` |
| `Settings` menu | `0x070A30`, `0x0C5230`/`0x0C5EA8`, `0x070FA8` | many UI modules (incl. `display_opts` chain head, `bt_accessory`, `jack_resume`) |
| Battery poll / props | `0x099D4C`, `0x099DB8` | `about_battery`, `header_battery` (scroll-safe live `About` `0x2630`/`0x61B2` swap) |
| Headphone jack | `0x14FD78`, `0x14FDC0`, `0x14FD94`, `0x14FDE0`, `0x07D0D4` | `iem_audio`, `jack_resume` |
| Sleep / Wake | `0x0CA444`, `0x0CA2B4`, `0x0CC330` | `bt_accessory`, `sleep_eot` |
| Track lifecycle | `0x047ED0`, `0x047F0C`, `0x10A024` | `smart_scrobble`, `gapless`, `up_next` |
| COP PCM hook | `0x151424` | `hw_tone`, `iem_audio`, `bt_accessory` |
| Wolfson PGA write | `0x146440` | `bt_accessory`, `iem_audio`, `volume_limit` |

Before any hook is added, check it against the Album View bytes (`ALBUM_VIEW_SPANS` in the builder) — they are never overwritten.

## 5. Pixo UI Resource Composer, `ScriptVM`, i18n & Preferences

- **`PixoResourceComposer`** parses the `weiV` resource database (`BMap`/`View`/`Menu`/`Str `/`TCmd`), applies per-feature mutators and re-emits it as a consolidated tail (`116,836` B). Directory tables and payloads stay 4-byte aligned. Canonical counts: `BMap` `97` (`+3`: `0x61B6..0x61B8`), `View` `356`, `Menu` `37` (`Settings 0x278D`: `25` rows), `MAIN Str` `576`, `TCmd` `1` (atoms up to `2341`). `album_view` keeps its **in-place overrides** on `View 0x3313` plus a `TCmd Atom 1867 -> 0x3312` rewrite (`-28` B net tail) while `display_opts` switches `3-Line` / `2-Line` live in SDRAM.
- **Language roots:** `19` (`MAIN` English + `4` localized bundles `deDE`, `esES`, `frFR`, `itIT`, each `399 → 493` with `94` localized UI keys / `376` translated strings, plus `14` English-fallback stock bundles). `i18n` reads from `patches/enhanced_141/i18n/translations.json`.
- **`View` geometry:** new rows are anchored relative to a sibling (`prev.bottom`) so they follow Apple's layout.
- **`TCmd` / `ScriptVM`:** Apple's menu scripting bytecode; the builder has serializers (`tcmd_call`, `tcmd_method`, …) and `validate_tcmd_profile`. Menu actions are new `TCmd` atoms calling native handlers.
- **Custom resource IDs:** reserved range `0x6100..0x61FF`; per-module ranges are in §7. Spare IDs stay unused (e.g. `0x61C3..0x61C7`, `0x61D7..0x61DF`, `0x61FD..0x61FF`).
- **Preferences:** stored in `\iPod_Control\Device\Preferences`; custom settings occupy `prefs[0xB22]` (`display_opts`: `bit 0` = `Now Playing`, `bits 1..3` = `Menu Scroll`, an unused C alignment pad; `prefs[0xB38]` is live in stock `1.4.1` and never modified) and `0xB39..0xB43` (`bt_accessory` `0xB39`, `iem_audio` `0xB3A`/`0xB3B`, `artist_chrono` `0xB3C`, `hw_tone` `0xB3D`/`0xB3E`, `jack_resume` `0xB3F`, `skip_guard` `0xB41`/`0xB42`, `header_battery` `0xB43`, plus `0xB32..0xB36` for `iem_audio`/`alarm_*`/`hw_tone`). `volume_limit` keeps `VolumeLimit0`/`VolumeLimit1` outside the factory-reset path (a reset never lifts the limit).

## 6. Core Subsystem Designs

### 6.1 Audio engine (`hw_tone`, `iem_audio`, `volume_limit`, `bt_accessory`)
- **`hw_tone` / `iem_audio`:** shelving Bass/Treble biquads run on the COP in `Q2.30`. The 30-bit fractional product is saved with `bic lr, r2, #0xC0000000`. Coefficients are double-buffered (`g_tone_bank[2]`) so the main CPU can publish without tearing. A linear $H_\infty$ headroom pre-gain prevents clipping; `Adaptive` mode uses a 16-frame bass peak limiter. Corner frequency is clamped below `0.42 fs` (< 24 kHz). Both `Reset Flat (0 dB)` (`0x61E5`) and `Reset Default` (`0x6186`) call `View::invalidate` (`0x0008C2DC`) on the active `MenuView` so reset values repaint immediately.
- **`iem_audio`:** hybrid `0.5 dB` `IEM Curve` down to `-79 dB`; `Mono Mix` is `(L + R) >> 1` (bypassed when `g_iem_hp_plugged` shows Line Out use); `Balance` is **cut-only** in `0.5 dB` steps on `R2`/`R3`.
- **`volume_limit`:** `g_vol_limit_cap` is applied after Sound Check, at the `0x146440` PGA write.
- **`bt_accessory` `[Experimental]`:** hooks `hal_set_dock_3v3_mode` (`0x1054D8`) to drive `PCF50606` `D2REGC1` (`3.3 V`) on Pin 18 (`prefs[0xB39] & 1`) for unauthenticated battery-less 30-pin A2DP dongles, with `0 µA` deep-sleep shutdown across both manual/timed sleep (`0x0CA444`) and 2-minute idle auto-sleep (`0x0CA2B4`) plus wake restore (`0x0CC330`). When `Wheel Vol` (`prefs[0xB39] & 2`) is `On`, `g_bt_lo_cfg` applies COP Q15 Line-Out attenuation strictly when 3.5 mm headphones are unplugged (`0 dB` bit-exact when `Off`, never boosting above `0 dBFS`, respecting `Volume Limit` and `IEM Curve`); instant zero-mute (`scale_q15 == 0`) clears `hw_tone` biquad filter state on frame 0 so no tail leaks.

### 6.2 Live session queue, back-stack, jack reliability & gapless (`play_next`, `playlist_actions`, `queue_actions`, `up_next`, `browse_backstack`, `hold_menu`, `jack_resume`, `gapless`)
- The live `Playlist` array (`WORD(query, 0x44)`) is spliced in place; shared playlists are **cloned on write** (detached) before editing.
- `playlist_actions` rewrites `TCmd` atom `1909` to dispatch atom `2339` on `Music -> Playlists`, presenting `Menu 0x6192` (`Play Next`, `Play Last`, `Add to On-The-Go`) or `Menu 0x619B` (`Play Next`, `Play Last`) for a populated active `On-The-Go` playlist via `play_next_dispatch`, safely ignoring empty playlists and evaluating Smart Playlists live.
- `hold_menu` (`TCmd` atom `1972`) jumps straight to the Main Menu from deeper screens (clearing any active `Browse` detour) and toggles the LCD backlight `On`/`Off` when invoked from the Main Menu.
- `jack_resume` runs an asymmetric debounce (`60 ms` unplug / `280 ms` plug-in) at `0x14FD94`, post-sensor handling at `0x14FDE0`, active diamond scrub commit via `0x0002DDB8` on unplug at `0x07AA6C`, and self-healing GPIO state reconciliation (`jr_sync_gpio_obj`) at `0x07D0D4`.
- `up_next` centres the `ListView` across multi-hop jumps and supports in-place row jump.
- `browse_backstack` stores a detour state restored across the full browse hierarchy (including tagged `((atom << 2) | 2)` ScriptVM `HistNode+0x08` normalization via `bb_atom_id`, raw parent-atom unwind, in-place same-view activation at `0x0D59B0` skipping `ViewTransition::start` (`0x0CBAE0`) while rejoining `0x0D59E8..0x0D5AA8` to preserve `vm[0x24]` and `EventDispatcher[0x28]`, staged `Stage 0..3` `Playlist` `query[0x40]`/`query[0x44]` & ancestor index rebuilding, and post-pop `VMax`/viewport sync on `MENU`); Hold-MENU clears it.
- `quick_scroll` maps `"All"` at row `0` of `Artists`/`Albums`/`Composers` deterministically to `#` and classifies leading punctuation as `#` matching Pixo's `0x040CDC` sort order (while honoring host `mhod` sort initials).
- `gapless` uses the `128 KiB` ALAC lookahead ring, `900 ms` `EOF_TICK` polling ceiling (`GAPLESS_EOF_TIMEOUT_US = 900000`), asynchronous CF/Microdrive `PowerManager` client `5` pre-wake (`0x04BC5C(5, 0)` + `0x04BB8C(5, 6000)` at `<= 3500 ms` remaining, re-armed above `8000 ms`), a COP-safe handoff (no cross-core timer poking; the former `gapless_poke_monitor` approach is removed), and Queue-`5` EOF polling that drops from `500 ms` to a `40 ms` fast tail poll (`GAPLESS_FAST_POLL_MS`) during the last `2200 ms` (`GAPLESS_FAST_POLL_WINDOW_MS`).

### 6.3 Smart Scrobble & 1% battery engine
- `smart_scrobble`: scrub-proof delta timer; credit persists across pause/jack/sleep/Repeat One; play counts in the `mhdp` record (`20`-byte record).
- `common/battery_pct.c`: `Q4` EMA of the ADC, 7-step piecewise-linear `batt_div_pct` over Apple's curve, 6-poll Microdrive blanker, Mini 2G (`hw_ver == 7`) power/charging truth table (`ext_or_chg = (ext_raw != 0) || (charge_st == 1)` plus seeded `< 88%` USB attach transient downgrade `charge_st 3 -> 1`), `99%` CV-taper cap while charging, and ratchet against load dips. UI reads return cached state with **zero I²C**; only the `0x099D4C` poll samples the ADC. `header_battery` hooks `0x03BEB4` + `0x0DA800` for per-widget selection (`View 0x334A` widened to `33x10` with right-aligned `[21..23]` `BMap`/`View 0x61B6..0x61B8` `XX% [Icon]`, leaving `View 0x334B` `[0..2]` intact) and cleanly de-duplicates `Settings -> About` (matching tagged `0x1B6E` atom `1755`: `Battery %: On` -> `0x61B2`/`0x61B5` hidden across all power states, `Battery %: Off` -> `0x2630`/`0x2633` shown).

### 6.4 Display & marquee options (`display_opts`)
- `patches/enhanced_141/display_opts/` (`4` B `.bss` `g_display_opts` at `0x14534764`, persisted in `prefs[0xB22]`): backs both inline `Menu 0x278D` cycle rows (`Settings -> Now Playing` `0x61BE` and `Settings -> Menu Scroll` `0x61BF`), sitting at the chain head of `0x0AF228`, `0x088CCC`, `0x070A30`, and `0x0C5EA8`.
- **Live `Now Playing` layout (`album_view`):** hooks `ViewMgr::init_views` (`0x0492D8`, `np_layout_init_hook`) and `ViewMgr::reload_views` (`0x0DC3D4`, `np_layout_reload_hook`), keeping `ALBUM_VIEW_SPANS` (`0x2634..0x3312`), `View 0x3313` (`B=13`), and `BMap 0x2624`'s `(0x80000002, +4)` parent anchor untouched on disk. `np_layout_apply` switches between `3 Lines` (`bit 0 == 0`) and stock `2 Lines` (`bit 0 == 1`) live in SDRAM; on `2-Line -> 3-Line` transitions it sets `v3322[0xD4] = 1` and relayouts via `0x0C4650` so `TextView` re-fetches Album / Podcast Date mid-track while preserving header `Ch. X of Y` badges in both layouts.
- **5-speed `Menu Scroll` (`menu_scroll`):** hooks `ScrollingTextView::draw` (`0x05948C`, `menu_scroll_draw_hook`) and `ScrollingTextView::schedule_timer` (`0x0CB914`, `menu_scroll_sched_hook`, replacing superseded `0x0CB938`), filtering strictly on `dwell == 1250` so Now Playing (`dwell == 5000`) stays untouched. Five modes in `bits 1..3`: `Normal` (`140/1250/840 ms`, `8 px`), `Slow` (`140/1250/600 ms`, `4 px`, matching stock Now Playing), `Fast` (`100/750/400 ms`, `8 px`), `Faster` (`70/450/210 ms`, `8 px`), and `Off` (`0x0CC7F4` timer stop + `0x059798` static `...` bypass).

## 7. Complete 40-Module Reference Table

Order is the default `--features` order. "Hook sites" lists up to 5 offsets; the manifest has the complete set.

| # | Flag | Provenance | Source path (`patches/enhanced_141/`) | ROM hook sites | Resource IDs (builder-referenced) | `prefs` offsets |
|---:|---|---|---|---|---|---|
| 1 | `album_view` | Community mod (miniwithAlbumV2-2G) | `display_opts + builder in-place View overrides + Atom 1867 -> 0x3312` | `0x0492D8`, `0x0DC3D4`, `0x070A30`, `0x0C5EA8`, `0x0AF228` (+`0x088CCC`, `View 0x2634..0x3313`) | `0x61BE`, `0x618C..0x618D`, `TCmd 1867` | `0xB22` (`bit 0`) |
| 2 | `gapless` | Ported from ipod-enhanced (4G) | `gapless` | `0x04DB04`, `0x085330`, `0x0872C0`, `0x0A2074`, `0x0A20F8` (+48 more) | — | — |
| 3 | `menu_scroll` | Ported from ipod-enhanced (4G) | `display_opts` | `0x05948C`, `0x0CB914`, `0x070A30`, `0x0C5EA8`, `0x0AF228` (+`0x088CCC`) | `0x61BF`, `0x61C1..0x61C2`, `0x618E..0x618F` | `0xB22` (`bits 1..3`) |
| 4 | `artists_comp` | Ported from ipod-enhanced (4G) | `artists_comp` | `0x048E38`, `0x0BEB30` | — | — |
| 5 | `hold_menu` | Ported from ipod-enhanced (4G) | `builder resource mutator only` | TCmd/View edits | — | — |
| 6 | `volume_limit` | Ported from ipod-enhanced (4G) | `volume_limit` | `0x088D68`, `0x146440`, `0x1C7DC8` | `0x6120..0x6122` | `VolumeLimit0/1` (separate) |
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
| 32 | `hw_tone` | Original (1.4.1 Plus) | `hw_tone` | `0x049C14`, `0x070A30`, `0x088CCC`, `0x0A3C4C`, `0x0A3C58` (+6 more) | `0x61E0..0x61F0` | `0xB35`, `0xB36`, `0xB3C`, `0xB3D`, `0xB3E` |
| 33 | `artist_chrono` | Original (1.4.1 Plus) | `artist_chrono` | `0x0463F8`, `0x047980`, `0x048F58`, `0x04A7DC`, `0x070A30` (+1 more) | `0x61F0..0x61F2`, `0x61FC` | `0xB3C` |
| 34 | `browse_backstack` | Original (1.4.1 Plus) | `browse_backstack` | `0x0A4F10`, `0x0A4F7C`, `0x0CC988`, `0x0D59B0` | `0x6190..0x61B0` | — |
| 35 | `up_next` | Original (1.4.1 Plus) | `up_next` | `0x06C350`, `0x070FA8`, `0x0D96CC` | `0x6100..0x61FF` | — |
| 36 | `smart_scrobble` | Original (1.4.1 Plus) | `smart_scrobble` | `0x085154`, `0x0A2220`, `0x0A22EC`, `0x0A2FF0`, `0x0A3FC8` | — | — |
| 37 | `iem_audio` | Original (1.4.1 Plus) | `iem_audio` | `0x070A30`, `0x088CCC`, `0x0AF228`, `0x0C5EA8`, `0x146440` (+3 more) | `0x6182..0x618B` | `0xB32`, `0xB33`, `0xB3A`, `0xB3B` |
| 38 | `playlist_actions` | Original (1.4.1 Plus) | `builder mutator + `play_next/play_next.c`` | via `play_next` hooks (`TCmd 1909, 2339`) | `0x619B..0x619C` | — |
| 39 | `bt_accessory` | Original (1.4.1 Plus) `[Experimental]` | `bt_accessory` | `0x070A30`, `0x088CCC`, `0x0AF228`, `0x0C5EA8`, `0x0CA2B4` (+6 more) | `0x61B9..0x61BD` | `0xB39` |
| 40 | `i18n` | Original (1.4.1 Plus) | ``i18n/translations.json` (builder `mutate_i18n_resources`)` | resource only (`deDE`/`esES`/`frFR`/`itIT`: `94` keys / `376` strings, `493` `Str ` each) | — | — |

Dependencies (`FEATURE_DEPENDENCIES`): `sleep_shortcut`, `otg_actions`, `browse_backstack`→`np_actions`; `disc_headings`, `scroll_hotpaths`→`letters_scroll`; `timer_recovery`, `clock_shortcuts`→`pomodoro`; `alarm_pattern`→`alarm_light`; `media_actions`→`np_actions`+`media_filter`; `skip_guard`, `np_spoken_meta`→`media_filter`; `queue_actions`→`play_next`; `browse_actions`, `playlist_actions`→`queue_actions`; `media_restart`→`media_actions`; `up_next`→`np_actions`+`play_next`.

### Adding feature #41
1. Create `patches/enhanced_141/<name>/` with C (`-Werror`, freestanding, **no division**) and ASM hook files.
2. Add `build_<name>_feature()` returning a `FeatureSpec` (hooks with `expected` words, ptr/vtable edits, defines) and register it in `FEATURE_REGISTRY`; add to `DEFAULT_FEATURES` and `FEATURE_DEPENDENCIES` if needed.
3. If shared hook sites are touched, extend the existing dispatcher via a define rather than adding a second branch.
4. Add a resource mutator if UI is needed; allocate IDs from unused `0x61xx` values and prefs offsets after `0xB4B`.
5. Keep `.data == 0`, `.bss` below `0x145365B0`, and Album View bytes untouched.
6. Add checks to `scripts/verify_build_141.py` (or a companion verifier) and run it for the default set and for your feature alone.

## 8. Offline Verification Suite

`python3 scripts/verify_build_141.py` audits existing `build/` artifacts without rebuilding:
- **Static:** ELF symbols/sections (no `libgcc`/`*div*`/`BLX`/Thumb/`SHN_UNDEF`), bounds (`.text`/`.bss`/tail), hook words and branch targets, Album View byte integrity, Pixo directory alignment/counts, container and checksum validity.
- **Behavioral:** `ARMv4TEmu` (CPU + COP) runs the C/ASM routines against reference models; a `ScriptVM` interpreter checks the new `TCmd` menu scripts.
- **Companions** (imported by the main verifier):
  - `verify_mini2g_audio.py` — Wolfson/COP audio math and register behaviour.
  - `verify_containers_and_album_view.py` — MacPod/WinPod/compact/`.ipsw` round-trips, `dpua` handling, Album View parity.
  - `verify_battery_precision.py` — checks `BP-1..BP-7` for the 1% battery engine.

Dependencies: Python 3.10+ and `pyelftools` (`elftools`) for ELF inspection, plus the ARM toolchain for building.
