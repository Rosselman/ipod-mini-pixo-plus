# Pixo Plus — Enhanced Firmware for the iPod mini (1st & 2nd Gen)

[Español](README.es.md) · [User Manual](docs/USER_MANUAL.md) · [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) · [Architecture](docs/ARCHITECTURE.md) · [Release Notes](RELEASE_NOTES.md)

**Pixo Plus** upgrades Apple's `1.4.1` firmware for both generations of the **iPod mini** (model `A1051`). It keeps the original interface and controls intact while adding gapless playback, a non-clipping equalizer with presets, a live Up Next queue, library search, embedded lyrics, a standby screensaver, finer low-volume control for sensitive earphones, accurate play counts, and six full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`).

- **iPod mini 2nd Generation (`2005`, `PP5022`, `7.1.4.1`)** — **Hardware-tested** (`v1.4.0`).
- **iPod mini 1st Generation (`2004`, `PP5020`, Apple `3.1.4.1` & HP `6.1.4.1`)** — **`[Experimental]`** (all features built and verified in emulation; community hardware reports welcome).

Works on Mac-formatted (`HFS+`) and Windows-formatted (`FAT32`) iPods, whether they use the original Microdrive or CompactFlash / SD / iFlash storage. No Apple firmware is distributed here: you apply a small `.ipepatch` file to your own stock firmware locally in your browser or with a standalone tool.

## Which iPod mini Do I Have?

Both generations carry model number **`A1051`** on the back case (and both Apple `3.1.4.1` and HP `6.1.4.1` 1st Gen units run the same `PP5020` firmware):

| Generation | Status | How to spot it | Official `1.4.1` IPSW (SHA-256) |
|---|---|---|---|
| **iPod mini 2G (`2005`)** | Hardware-tested | `4GB` or `6GB` engraved on the back; Click Wheel labels match the body color | [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (`8811a6c7…49ae9`) |
| **iPod mini 1G (`2004`)** | `[Experimental]` | 4 GB only (no capacity engraved on the back); gray Click Wheel labels | Apple: [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (`2fe8d980…5abc2`)<br>HP: [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (`1db1cd67…ca25b`) |

You don't need to guess when patching: the browser patcher, `pixo-plus-patcher`, `pixo-plus-flasher`, and `apply_patch.py auto` detect 1st Gen vs. 2nd Gen automatically and reject mismatched patch files.

## Features

See the [User Manual](docs/USER_MANUAL.md) for controls and settings, or [Architecture](docs/ARCHITECTURE.md) for module flags and internals.

### Audio & Headphones
- **Gapless Playback:** Sample-accurate gapless playback for ALAC, AAC (`.m4a`), and LAME-tagged MP3s, with early drive wake-up for Microdrive and CF/SD/iFlash storage.
- **Non-Clipping Equalizer (`Settings → Sound → EQ`):** Replaces Apple's distorting software EQ with a clean coprocessor equalizer with built-in headroom, 9 presets (`Off`, `Rock`, `Acoustic`, `Jazz`, `Classical`, `Electronic`, `Bass Booster`, `Vocal Booster`, `Treble Booster`), manual Bass and Treble controls (`-6` to `+9 dB`), `Adaptive` / `130 Hz` / `200 Hz` bass modes, and selectable treble corner frequency (`4`, `8`, or `10 kHz`).
- **IEM Volume Curve, Balance & Mono (`Settings → Sound → Audio Output`):** Extends quiet headphone steps down to `-79 dB` in `0.5 dB` increments for sensitive in-ear monitors, adds 13-step L/R balance and mono mix, and bypasses them automatically on 30-pin Dock Line Out.
- **Volume Limit & EU Volume Cap (`Settings → Sound`):** Hardware headphone volume ceiling applied after Sound Check, plus a live `EU Volume Cap` toggle that unlocks the full `+9 dB` of headphone output on European-market iPods without restarting.
- **Headphone Jack Mode (`Settings → Sound → Jack Mode`):** Choose `Pause`, `Resume` (resumes on plug-in when unplugging is what paused playback), or `Off`. Also enables headphone unplug auto-pause on 1st Gen minis, where Apple left it disabled in stock `1.4.1`.
- **30-Pin Bluetooth Adapters `[Experimental]` (`Settings → Sound → BT Adapter`):** Manual `3.3 V` Pin 18 dock power (turns off automatically during sleep) and optional Click Wheel Line-Out volume control for simple battery-less 30-pin Bluetooth transmitters such as WyMod AeroStream (**not** Apple MFi handshake-locked dongles like Kokkia). Untested on physical Bluetooth dongles—feedback via GitHub Issues is welcome.

### Queue, Browsing & Search
- **Up Next Queue:** Hold **Select** on any song, album, or playlist (including Smart Playlists) to `Play Next` or `Play Last` without interrupting the current song. Open `Playing Queue` from Now Playing to jump to upcoming tracks, move them up, remove them, or clear upcoming songs without modifying saved playlists.
- **Library Search (`Music → Search`):** Instant case- and accent-insensitive search across Artists, Albums, and Songs from the in-memory database without spinning up the drive (can also be pinned to the Main Menu).
- **Browse Album & Browse Artist:** Jump straight from Now Playing or any song/album row to that album or artist, then press `MENU` once to return to your previous list and exact row.
- **Cleaner Library Navigation:** Fast-spin `#` / `A–Z` letter jump overlay, independent chronological or alphabetical album sorting (`Title`, `Year+`, `Year-`) for artist pages and `Music → Albums`, compilation-only artists hidden from `Music → Artists`, and inline `Disc 1` / `Disc 2` headings on multi-disc albums.

### Now Playing, Spoken Word & Playback
- **Three-Line Now Playing:** Displays Title, Artist, and Album together (`3 Lines` / `2 Lines` toggle in `Settings → Display → Now Playing`).
- **Embedded Lyrics:** Press **Select** on Now Playing to view plain-text or synced `.lrc` lyrics embedded in MP4/ALAC (`©lyr`) and MP3 (`USLT`, `ULT`, `SYLT`) files.
- **Smart Scrobble:** Counts a play once you have listened to 50% of a song or 4 minutes (whichever comes first), ignores scrubbing/fast-forwarding, and saves to the standard `Play Counts` file for iTunes, Smart Playlists, and tools like iOpenPod.
- **Skip When Shuffling:** Honors each track's *"Skip when shuffling"* flag during `Shuffle Songs`.
- **Podcasts & Audiobooks:** Keeps podcasts and `.m4b`/`.aa` audiobooks out of music menus and `Shuffle Songs`, shows release dates and live chapter titles on Now Playing, and adds `Start Over`, an audiobook speed shortcut, and configurable `10s`–`60s` timed skip buttons (`Podcast Skip`).

### System, Clock & Display
- **Screensaver (`Settings → Display → Screensaver`):** Low-power `Classic` and `Plus` standby clock styles (`15s`, `30s`, or `1m` idle timeout) that refresh once a minute on battery, block pocket inputs while `Hold` is on, wake on any button or wheel input without accidentally changing volume, and work seamlessly over `Screen Lock`.
- **Battery Percentage (`Settings → Display → Battery %`):** Live `0%–100%` readout in the top-right status bar (or under `Settings → About` when the top-bar readout is off).
- **Extras & Everyday Polish:** `10 ms` 64-lap **Stopwatch** (runs in the background), 4-digit **Screen Lock** (auto-unlocks in USB/FireWire Disk Mode), **Pomodoro** timer, **End of Track** sleep timer, pulsing **Alarm Backlight**, customizable **Main Menu** pins, **Hold Menu** (`Home` or `Light`), 5-speed **Text Speed** menu scrolling, organized `Sound` / `Display` / `Playback` settings submenus, and Click Wheel / LCD stability fixes.

## How to install

### Option 1: Patch an official IPSW and update in iTunes / Finder (Easiest)

1. Download the official `1.4.1` IPSW for your iPod mini (keep a copy of the unpatched file so you can restore back to stock anytime):
   - **Mini 2G:** [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`)
   - **Mini 1G (Apple) `[Experimental]`:** [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (SHA-256 `2fe8d980cb7d7d54adcc53ef715b2753020f24120a6eb7552a9fc1d8ae95abc2`)
   - **Mini 1G (HP) `[Experimental]`:** [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_3.1.4.1.ipsw) (SHA-256 `1db1cd67c939d22c4a43f6dc5674de2922af81ede0159290143a18e527eca25b`)
2. Patch it in the [browser patcher](https://rosselman.github.io/ipod-mini-pixo-plus/web/) (runs locally in your browser) or with the one-click `pixo-plus-patcher` app from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest).
3. Connect your iPod, open iTunes (or Finder on macOS), hold **Option** (Mac) or **Shift** (Windows), click **Update** (keeps your music) or **Restore** (erases the iPod), and select the patched `.ipsw`. Back up your music first either way.
4. Once the iPod reboots, check that `Settings → About` shows **`1.4.1 Plus`**.

### Option 2: Guided flasher app (No iTunes required)

Download `pixo-plus-flasher-<windows-x64.exe / macos / linux-x64>` from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) and place Rockbox [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) in the same folder. Put your iPod in Disk Mode and run the flasher as administrator (`sudo` on macOS/Linux):

```sh
sudo ./pixo-plus-flasher-linux-x64          # add --device /dev/sdX if auto-detect misses it
```

It saves a firmware backup to `~/pixo-plus-backups/`, detects 1st Gen vs. 2nd Gen, verifies your stock `1.4.1` image, patches it, asks you to confirm with `YES`, writes it, and reads it back to verify. Pass `--restore <backup>.bin` to revert. (If device auto-detection doesn't cooperate on your setup, use Option 3 below.)

### Option 3: Manual dump and flash with `ipodpatcher`

> [!WARNING]
> Always keep your original firmware backup, charge the iPod to at least 50%, and do not disconnect it while writing.

You need Rockbox [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) and one of these ways to apply the patch:

| Tool | Best for | Usage |
|---|---|---|
| **A. Browser patcher** | No install | Open **https://rosselman.github.io/ipod-mini-pixo-plus/web/**, drop your 1G or 2G dump, and download the patched file |
| **B. Desktop patcher** | No Python | Download `pixo-plus-patcher-<windows-x64.exe / macos / linux-x64>` from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) and open or drag your dump onto it |
| **C. Python script** | CLI / scripting | `python3 scripts/apply_patch.py auto IN OUT` (Python 3.9+, standard library only) |

*(Note: the prebuilt apps are not code-signed—macOS may ask you to allow them under System Settings → Privacy & Security, and Windows SmartScreen may show "More info → Run anyway".)*

1. Put the iPod in **Disk Mode** (hold `MENU + Select` until it resets, then hold `Select + Play/Pause` at the Apple logo).
2. Dump your firmware and save a backup copy:
   ```sh
   ipodpatcher -r stock_mdfw.bin                          # full firmware partition
   # or raw partition dump (MacPod = partition 2, WinPod = partition 1):
   sudo dd if=/dev/sdX2 of=stock_mdfw.bin bs=1M           # Linux (macOS: /dev/rdiskXs2, bs=1m)
   ```
3. Patch the dump using A, B, or C. With Python:
   ```sh
   python3 scripts/apply_patch.py auto stock_mdfw.bin pixo-plus_mdfw.bin
   # or pass a specific patch file:
   python3 scripts/apply_patch.py dist/pixo-plus-v1.4.0-mini2g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
   python3 scripts/apply_patch.py dist/pixo-plus-v1.4.0-mini1g.ipepatch iPod_3.1.4.1.ipsw iPod_3.1.4.1_pixo-plus.ipsw
   ```
   Accepts 32 MiB MacPod dumps, 39.19 MiB (`41,094,144` B) WinPod dumps, compact `!ATA` images, Apple/HP `.ipsw` bundles, and raw `osos` images (`ipodpatcher -rb`), including dumps previously patched with Album View. Outputs are verified by SHA-256 before writing and never overwrite existing files.
4. Write the patched image back:
   ```sh
   ipodpatcher -w pixo-plus_mdfw.bin                      # full partition
   ipodpatcher -wb pixo-plus_osos.bin                     # if you dumped raw osos (-rb)
   sudo dd if=pixo-plus_mdfw.bin of=/dev/sdX2 bs=1M conv=fsync   # raw alternative
   ```

## Build from source

Requires `arm-none-eabi-gcc`, `binutils-arm-none-eabi`, and Python 3 with `pyelftools`.

```sh
sudo apt install gcc-arm-none-eabi binutils-arm-none-eabi   # macOS: brew install arm-none-eabi-gcc

# Mini 2G (default):
cp /path/to/your/stock_mdfw.bin baselines/stock_mdfw.bin    # see baselines/README.md
python3 scripts/build_enhanced_141.py
python3 scripts/verify_build_141.py && python3 scripts/verify_battery_precision.py

# Mini 1G [Experimental] (outputs to build/mini1g/):
python3 scripts/build_enhanced_141.py --target mini1g --input baselines/mini1g/3.1.4.1/Firmware-3.2.6.1
python3 scripts/verify_mini1g_m1b.py && python3 scripts/verify_mini1g_m2.py && python3 scripts/verify_mini1g_m3.py

# Generate and verify both .ipepatch bundles:
python3 scripts/make_ipepatch.py && python3 scripts/verify_ipepatch.py
```

Canonical `v1.4.0` SHA-256 checksums:

| Target | Artifact | SHA-256 |
|---|---|---|
| `mini2g` | `dist/pixo-plus-v1.4.0-mini2g.ipepatch` (`108,726` B) | `5b56ed95642cfe5a394f42bfed0f32acb805e177b25cfdd25e85b2d88a81e93b` |
| `mini2g` | `mini2g_141_enhanced_mdfw.bin` (MacPod 32 MiB) | `53f52ccef6745f3bdaca6fc225558d32f99345ea1e5fc05993980b37b88a635c` |
| `mini2g` | `mini2g_141_enhanced_osos.bin` (`3,722,920` B) | `fdb8772bb6706cb115c051f701ab89415cb9e893075f18ec65af02e866340079` |
| `mini2g` | `build/enhanced_141.elf` (`233,384` B) | `b3bb3d898f0f8dd8094c45ae4a077e395686ad7c25b0b50534bc11425533e42f` |
| `mini1g` `[Exp.]` | `dist/pixo-plus-v1.4.0-mini1g.ipepatch` (`108,813` B) | `f1216dd640efa1abdfcb2eafff7011c5a2c6db40f28f472226ad851788cc199d` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_fw.bin` (`4,829,184` B compact `!ATA`) | `b025a787e1a242e911ee888e0c6e2cb29af15b81cfcc25eac7e4e9e4d9f6bbb7` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_osos.bin` (`3,723,044` B) | `522837fdea07d9463472a735bbdaa84cada5c99e24bc9026cd50f22a9577b402` |
| `mini1g` `[Exp.]` | `build/mini1g/enhanced_141.elf` (`233,524` B) | `fc8e511097aec5a74e225aa576e366834f5f7dc6910f67befbf4911cfee47407` |

## Repository layout

| Path | Contents |
|---|---|
| `patches/enhanced_141/` | ARM C/ASM modules, `common/fw_addrs.h` (`mini2g` / `mini1g`), and linker script |
| `scripts/` | Builder, verification suites, `make_ipepatch.py`, `apply_patch.py`, `pixo_patcher.py`, `pixo_flasher.py` |
| `web/` | Static in-browser patcher (Pyodide, runs locally) |
| `dist/` | Redistributable `v1.4.0` `.ipepatch` files (contains no Apple ROM bytes) |
| `docs/` | English & Spanish user manuals and developer architecture reference |
| `.github/workflows/` | CI builds for release binaries and `.ipepatch` assets |
| `baselines/`, `build/`, `extracted/` | Local firmware inputs and build outputs (git-ignored) |

## Credits

- **sd-zhang** — [ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced) (MIT): gapless playback and 4th-gen Pixo patch foundation.
- **rea.tools** — the `.ipepatch` patch format used for distribution.
- **`miniwithAlbumV2-2G`** — three-line Now Playing layout inspiration.
- **Rockbox `ipodpatcher`** — firmware partition read/write utility.

## License

Released under the [MIT License](LICENSE). Apple, iPod, and iPod mini are trademarks of Apple Inc.; this project is independent and unaffiliated.
