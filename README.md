# Pixo Plus — Enhanced Firmware for the iPod mini (1st & 2nd Gen)

[Español](README.es.md) · [User Manual](docs/USER_MANUAL.md) · [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) · [Architecture](docs/ARCHITECTURE.md) · [Release notes](RELEASE_NOTES.md)

46 enhancements (`45` core features + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `6` full UI languages for Apple's final `1.4.1` firmware on both generations of the **iPod mini** (model `A1051`):

- **iPod mini 2nd Generation (`2005`, `PP5022`, `7.1.4.1`)** — **Hardware-Tested** (`v1.3.2`).
- **iPod mini 1st Generation (`2004`, `PP5020`, Apple `3.1.4.1` & HP `6.1.4.1`)** — **`[Experimental / Community Hardware Testing]`** (all `46` features and `6` UI languages built and verified across static/CPU/container/ScriptVM suites; community hardware feedback welcome!).

Works on Mac-formatted (`HFS+`), Windows-formatted (`FAT32`) and CompactFlash / SD / iFlash / Microdrive iPod minis. Nothing from Apple is distributed: you apply a data-only `.ipepatch` to **your own** stock firmware; no compiler and no Windows are required.

## Tell 1st Gen and 2nd Gen `A1051` Apart

Both generations are stamped **`A1051`** on the rear shell, and **both `iPod_3.1.4.1.ipsw` (Apple) and `iPod_6.1.4.1.ipsw` (HP) use the same 1st Gen `PP5020` firmware**:

| Generation | Status | Rear casing & Click Wheel | Official `1.4.1` IPSW (SHA-256) |
|---|---|---|---|
| **iPod mini 2G (`2005`, `PP5022`)** | Hardware-Tested | `4GB` or `6GB` engraved on back; color-matched Click Wheel icons | [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (`8811a6c7…49ae9`) |
| **iPod mini 1G (`2004`, `PP5020`)** | `[Experimental]` | 4 GB only (no capacity engraved on back); gray Click Wheel icons | Apple: [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (`2fe8d980…5abc2`)<br>HP: [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (`1db1cd67…ca25b`) |

You do **not** have to guess when patching: the **browser patcher**, **`pixo-plus-patcher`**, **`pixo-plus-flasher`**, and `apply_patch.py auto` **auto-detect** 1st Gen vs 2nd Gen from your input and refuse mismatched `.ipepatch` pairings (legacy `pixo141plus-*.ipepatch` files remain supported for backward compatibility).

## Features (46 on both 1G & 2G)

### Audio, gapless & hardware DSP
- `gapless` — sample-accurate AAC / MP3 / ALAC gapless playback, with an asynchronous `-3.5 s` CF-to-SD / iFlash / Microdrive pre-wake and a COP-safe handoff (fits inside Mini 1G `PP5020` `96 KiB` IRAM as well as Mini 2G `128 KiB` IRAM).
- `hw_tone` — Bass / Treble as a `PP5022` / `PP5020` COP `Q2.30` Direct Form I shelving biquad plus a `130 Hz` adaptive loudness contour; bypasses Apple's clipping software EQ.
- `iem_audio` — `WM8711LG` / `WM8731L` `-79..+6 dB` hybrid `0.5 dB` IEM curve, 13-step L/R hardware balance, BIBO non-clipping Mono mix, Dock Line-Out unity auto-bypass.
- `volume_limit` — hardware volume ceiling applied after trim in the Wolfson DAC.
- `bt_accessory` **`[Experimental]`** — `Settings → BT Adapter`: `PCF50606` `D2REGC1` `Pin 18 (3.3V)` power for unauthenticated battery-less 30-pin A2DP transmitters (such as WyMod AeroStream V1/V2, **not** Apple MFi handshake-locked adapters like Kokkia) with `0 µA` deep-sleep shutdown across manual/timed sleep and 2-minute idle auto-sleep; `Wheel Vol` digital Line-Out volume control strictly when 3.5 mm headphones are unplugged (`0 dB` bit-exact when `Off`, never boosting above `0 dBFS`, respecting `Volume Limit` and `IEM Curve`); Lingo `0x02` Simple Remote (`Play/Pause/Next/Prev`) over dock serial. **Not yet tested on physical Bluetooth dongle hardware — community feedback and bug reports via GitHub Issues are welcome.**

### Queue, navigation & library
- `play_next`, `queue_actions` — track / album *Play Next* and *Play Last* across Music and On-The-Go.
- `playlist_actions` — Hold-Select `Options` sheet on playlists in `Music → Playlists` (`Play Next`, `Play Last`, `Add to On-The-Go`; 2-row `Play Next` / `Play Last` on a populated active `On-The-Go` playlist), safely ignoring empty playlists and evaluating Smart Playlists live.
- `up_next` — live `Playing Queue` viewer: in-place jump, `Move to Play Next`, `Remove`, `Clear Upcoming`.
- `browse_actions`, `browse_backstack` — `MAX_DEPTH = 1` Hold-Select `View Album` / `View Artist` detours from Playlists, Songs, Albums, OTG and Now Playing, with exact scroll/query restoration and same-view focus preservation (`0x0D59B0` on 2G).
- `artist_chrono` — independent `Title` / `Year+` / `Year-` chronological sorting for both `Artist Albums` and global `Music → Albums` (`Settings → Display → Album Sort`).
- `media_filter` (with `media_actions`) — Music, Podcasts and `.m4b`/`.aa` Audiobooks kept separate.
- `quick_scroll` (`letters_scroll`, `scroll_hotpaths`, `artists_comp`) — `#` + `A–Z` overlay with European diacritics; `disc_headings` — `Disc N` dividers.
- `search` — `Music → Search` (pinnable to `Main Menu`): zero-I/O UTF-16LE `'strc'` incremental Artist / Album / Song search with NFD/digram folding, word-prefix ranking, `138x91` 2bpp iPod 5.5G / nano 2G-style character bar with dock `"Clear"` button, uniform 1-px `A`/`L`/`S` result badges, stock `10 px` scrollbar, `Text Speed`-aware results marquee, direct play or Hold-Select *Play Next*.
- `np_actions`, `otg_actions`, `sleep_shortcut` — Hold-Select action sheets.

### Playback UX & spoken word
- `album_view` — live `Settings → Display → Now Playing` toggle between **`3 Lines`** (`Title`, `Artist`, `Album` / Podcast Date — default) and classic stock **`2 Lines`** (`Title`, `Artist`), preserving header `Ch. X of Y` badges in both layouts.
- `lyrics` — `Settings → Display → Lyrics`: Hold-Select preview (`2.5 s`) in Now Playing for MP4 (`©lyr`), ID3v2 (`ULT`/`USLT`/`SYLT`), and LRC lyrics with zero-spin-up Flash prefetch.
- `skip_shuffle` — honors each track's *Skip when shuffling* tag in shuffled playback.
- `np_spoken_meta` — Podcast show / release date; live `.m4b`/`.aa` chapter titles and counters.
- `skip_guard` — configurable Podcast / Audiobook skip intervals.
- `media_restart` — `Start Over` on spoken-word sheets.
- `sleep_eot` — `End of Track` sleep timer.
- `jack_resume` — headphone-jack `Pause` / `Resume` / `Off` with `60 ms` unplug pause, `280 ms` plug-in settle, active scrub commit on unplug, and self-healing `GPIO A7` state reconciliation. **On Mini 1G, this also unlocks headphone auto-pause/auto-resume**—Apple's stock `1.4.1` disabled auto-pause on `board_id == 4` despite having active-high `GPIO A7` barrel-sense hardware!
- `smart_scrobble` — play count and timestamp commit at `50%` or `4 min` (scrub-proof) + `|<<` Run-It-Back.

### System, power & localization
- `header_battery`, `about_battery` — calibrated `Q4` voltage curve (using Apple's per-generation 15-point Li-Ion table: `0x103902C2` on 2G, `0x103902A4` on 1G across FireWire and USB), Microdrive spin-up blanker, top-right `XX%` with upright Battery / Bolt / Plug icons, automatic `About` row de-duplication, and overnight-unplug / deep-sleep charge continuity.
- `stopwatch` (`Extras → Stopwatch`, `10 ms` 64-lap stopwatch, pinnable to `Main Menu`), `screen_lock` (`Extras → Screen Lock`, 4-digit padlock PIN with automatic USB Disk Mode unlock, pinnable to `Main Menu`), `pomodoro`, `timer_recovery`, `alarm_light`, `alarm_pattern`, `clock_shortcuts`.
- `hold_menu` (`Settings → Main Menu → Hold Menu`: `Home` or `Light`; in `Home`, `Hold MENU` jumps to the Main Menu or toggles LCD backlight when already there), `menu_scroll` (`Settings → Display → Text Speed`: `Normal` / `Slow` [`4 px`] / `Fast` / `Faster` / `Off`), `settings_submenus` (`Settings → Sound`, `Display`, `Playback` submenus), `perf_fixes`, `lcd_serialization`.
- `i18n` — `6` full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português` — `0` missing glyphs across all Pixo bitmap fonts) with automatic English fallback across the remaining `13` stock bundles.

## How to install

### Easiest: patch Apple's (or HP's) own IPSW (no dump, no `ipodpatcher`)

> [!NOTE]
> Verified against our build oracles: `iPod_7.1.4.1.ipsw` patches to Mini 2G `osos` (`e67b2671…a86bf3d9`), and `iPod_3.1.4.1.ipsw` / `iPod_6.1.4.1.ipsw` patch to Mini 1G `Firmware-3.2.6.1` / `Firmware-6.2.6.1` (`cd97f05c…c7499f`, `osos` `25739f09…d8def18a`). Keep your original `.ipsw` as your recovery path.

1. Download the official `1.4.1` IPSW for your generation from Apple:
   - **Mini 2G:** [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`)
   - **Mini 1G (Apple) `[Experimental]`:** [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (SHA-256 `2fe8d980cb7d7d54adcc53ef715b2753020f24120a6eb7552a9fc1d8ae95abc2`)
   - **Mini 1G (HP) `[Experimental]`:** [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (SHA-256 `1db1cd67c939d22c4a43f6dc5674de2922af81ede0159290143a18e527eca25b`)
2. Patch it with the [browser patcher](https://rosselman.github.io/ipod-mini-pixo-plus/web/) or the one-click `pixo-plus-patcher` app from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) — both auto-detect 1G vs 2G and preserve `manifest.plist` and the `Firmware-*` name.
3. Connect the iPod, open iTunes (or Finder on macOS), hold **Option** (Mac) or **Shift** (Windows) and click **Update** (keeps your music) or **Restore** (erases the iPod), then choose the patched `.ipsw`. Back up your music first either way.
4. Check `Settings → About` shows `1.4.1 Plus`.

If anything goes wrong, restore the iPod with Apple's original `.ipsw` the same way.

### No iTunes? Use the "Flash my iPod" app

Download `pixo-plus-flasher-<windows-x64.exe / macos / linux-x64>` from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) and put [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) next to it. Put the iPod in Disk Mode and run it as administrator (`sudo` on macOS/Linux):

```sh
sudo ./pixo-plus-flasher-linux-x64          # add --device /dev/sdX if auto-detect fails
```

It backs up your firmware (`~/pixo-plus-backups/`), auto-detects Mini 1G vs 2G and checks it is stock 1.4.1, patches it, asks you to type `YES`, writes it, and reads it back to verify. To undo: `--restore <backup>.bin`. Its flow is tested against a simulated `ipodpatcher`; if it misbehaves on real hardware, use the classic method and please report it.

### Classic method: dump and flash with `ipodpatcher`

> [!WARNING]
> Flashing firmware can brick a device, forcing you to restore it to fix it. Keep your original dump, charge to ≥ 50%, and keep the iPod connected during the write.

You need three things: **your own firmware dump**, **a way to apply the patch** (pick one below), and [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) to read/write the iPod. No compiler is needed. Nothing from Apple is distributed here: the patch only holds our code and edit records, and your firmware never leaves your computer.

**Ways to apply the patch (step 3):**

| Option | Best for | How |
|---|---|---|
| **A. Browser patcher** | Anyone; nothing to install | Open **https://rosselman.github.io/ipod-mini-pixo-plus/web/**, drop your 1G or 2G file, download the result. Auto-detects generation locally in the page. |
| **B. Prebuilt app** | No Python | Download `pixo-plus-patcher-<windows-x64.exe / macos / linux-x64>` from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest), double-click it (or drag your file onto it) and pick your firmware. Auto-detects 1G vs 2G. |
| **C. Python script** | Developers | `python3 scripts/apply_patch.py auto IN OUT` (auto-detects using `dist/` patches; or pass `dist/pixo-plus-v1.3.2-mini2g.ipepatch` / `-mini1g.ipepatch`). Python 3.9+, stdlib only. |

The prebuilt apps are not code-signed: macOS may ask you to allow them in System Settings → Privacy & Security, and Windows SmartScreen may show "More info → Run anyway". You can always run `scripts/apply_patch.py` instead.

1. Put the iPod in **Disk Mode** (hold `Menu + Select` to reset, then `Select + Play/Pause`).
2. Dump your own stock firmware (keep a backup copy):
   ```sh
   ipodpatcher -r stock_mdfw.bin                          # full firmware partition
   # or raw: MacPod = partition 2 (Apple_MDFW), WinPod = partition 1
   sudo dd if=/dev/sdX2 of=stock_mdfw.bin bs=1M           # Linux (macOS: /dev/rdiskXs2, bs=1m)
   ```
3. Patch it with option A, B or C. For option C:
   ```sh
   python3 scripts/apply_patch.py auto stock_mdfw.bin pixo-plus_mdfw.bin
   # or specify the generation patch explicitly:
   python3 scripts/apply_patch.py dist/pixo-plus-v1.3.2-mini2g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
   python3 scripts/apply_patch.py dist/pixo-plus-v1.3.2-mini1g.ipepatch iPod_3.1.4.1.ipsw iPod_3.1.4.1_pixo-plus.ipsw
   ```
   Accepted inputs: 32 MiB MacPod dump · 39.19 MiB (`41,094,144` B) WinPod dump · compact `!ATA` image · Apple/HP `.ipsw` · raw `osos` (`ipodpatcher -rb`). Stock `1.4.1` and Album-View pre-patched inputs give a bit-identical `osos`. The output is hash-checked before it is written and existing files are never overwritten.
4. Flash the same kind of file you dumped:
   ```sh
   ipodpatcher -w pixo-plus_mdfw.bin                      # full partition
   ipodpatcher -wb pixo-plus_osos.bin                     # raw osos only
   sudo dd if=pixo-plus_mdfw.bin of=/dev/sdX2 bs=1M conv=fsync   # raw alternative
   ```

Check your result: a 2G MacPod stock dump must produce `1792d985…a8df87`, and a 1G `Firmware-3.2.6.1`/`6.2.6.1` image must produce `cd97f05c…c7499f` (tables below).

## Build from source

Needs `arm-none-eabi-gcc` + binutils and Python with `pyelftools`.

```sh
sudo apt install gcc-arm-none-eabi binutils-arm-none-eabi   # or: brew install arm-none-eabi-gcc
# Mini 2G (default):
cp /path/to/your/stock_mdfw.bin baselines/stock_mdfw.bin    # see baselines/README.md
python3 scripts/build_enhanced_141.py
python3 scripts/verify_build_141.py && python3 scripts/verify_battery_precision.py

# Mini 1G [Experimental] (outputs to build/mini1g/):
python3 scripts/build_enhanced_141.py --target mini1g --input baselines/mini1g/3.1.4.1/Firmware-3.2.6.1
python3 scripts/verify_mini1g_m1b.py && python3 scripts/verify_mini1g_m2.py && python3 scripts/verify_mini1g_m3.py

# Dual-target .ipepatch generation & cross-ROM verification:
python3 scripts/make_ipepatch.py && python3 scripts/verify_ipepatch.py
```

Frozen canonical `v1.3.2` SHA-256 checksums:

| Target | Artifact | SHA-256 |
|---|---|---|
| `mini2g` | `dist/pixo-plus-v1.3.2-mini2g.ipepatch` (`98,230` B) | `59a506590f75fd2f54aa24161bd97fb3ce2c535520c7c6315c4697a44f1167c0` |
| `mini2g` | `mini2g_141_enhanced_mdfw.bin` (MacPod 32 MiB) | `1792d985c95d37d099f015f6bee001bdf30e0536e9144cdb7134dce7f9a8df87` |
| `mini2g` | `mini2g_141_enhanced_osos.bin` (`3,697,464` B) | `e67b26714fdb16d6856424342032c3ce078077f42da6a7a09d9e8615a86bf3d9` |
| `mini2g` | `build/enhanced_141.elf` (`203,472` B) | `dc1bf301b2e20cfb97239dc82536c64f78f0a01f7d544ecca17dacebd511668f` |
| `mini1g` `[Exp.]` | `dist/pixo-plus-v1.3.2-mini1g.ipepatch` (`98,333` B) | `c78ec14cc9292b36630e64f513af28a2ca3f74f780d12977ee2f98017fa6dc7c` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_fw.bin` (`4,803,584` B compact `!ATA`) | `cd97f05cf6d7bd06341722d242afb5efe85e069fdacab752409f993d5cc7499f` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_osos.bin` (`3,697,584` B) | `25739f0923e7cc515acc9456f9d8edf342e4fd3593901fd8720d6306d8def18a` |
| `mini1g` `[Exp.]` | `build/mini1g/enhanced_141.elf` (`203,592` B) | `e83c2236555722a0404747c692fe875130ae48f0b76b57335128361a5f7445c3` |

`mini2g` `osos` grows `3,402,816` → `3,697,464` B; `mini1g` `osos` grows `3,402,984` → `3,697,584` B.

## Repository layout

| Path | Contents |
|---|---|
| `patches/enhanced_141/` | C / ASM sources, `common/fw_addrs.h` (`mini2g`/`mini1g` macros), and linker script |
| `scripts/` | multi-target builder, verifiers, `make_ipepatch.py`, `apply_patch.py`, `pixo_patcher.py`, `pixo_flasher.py`, `verify_ipepatch.py` |
| `web/` | in-browser auto-detecting patcher (static page + Pyodide; runs locally) |
| `.github/workflows/` | builds & attaches the executables + `.ipepatch` assets on release/tag |
| `dist/` | redistributable `v1.3.2` `.ipepatch` files (no Apple bytes) |
| `docs/` | manuals (EN/ES) and multi-target architecture reference |
| `baselines/`, `build/`, `extracted/` | local, git-ignored |

## Credits

- **sd-zhang** — [ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced) (MIT): gapless playback and the Pixo patch architecture.
- **rea.tools** — the `.ipepatch` ecosystem this release format follows.
- **`miniwithAlbumV2-2G`** — the 32-byte Album View layout behind `album_view`.
- Rockbox `ipodpatcher` — firmware read/write tool.

## License & legal

Code is under the [MIT License](LICENSE). Apple, iPod and iPod mini are trademarks of Apple Inc.; this project is unaffiliated. The `.ipepatch` files contain only our code, resources and edit records; you must supply your own firmware.
