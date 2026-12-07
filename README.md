# Pixo OS 1.4.1 Plus — Enhanced Firmware for the iPod mini 2nd Generation

[Español](README.es.md) · [User Manual](docs/USER_MANUAL.md) · [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) · [Architecture](docs/ARCHITECTURE.md) · [Release notes](RELEASE_NOTES.md)

40 enhancements (`39` hardware-verified + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `5` full UI languages for Apple's final `1.4.1` firmware on the **iPod mini 2G** (PortalPlayer `PP5022`, model `A1051`). Works on Mac-formatted (`HFS+`), Windows-formatted (`FAT32`) and CompactFlash / SD / iFlash / Microdrive iPod minis.

Nothing from Apple is distributed. You apply a data-only `.ipepatch` to **your own** stock firmware; no compiler and no Windows are required.

## Features (40)

### Audio, gapless & hardware DSP
- `gapless` — sample-accurate AAC / MP3 / ALAC gapless playback, with an asynchronous `-3.5 s` CF-to-SD / iFlash / Microdrive pre-wake and a COP-safe handoff.
- `hw_tone` — Bass / Treble as a `PP5022` COP `Q2.30` Direct Form I shelving biquad plus a `130 Hz` adaptive loudness contour; bypasses Apple's clipping software EQ.
- `iem_audio` — `WM8711LG` `-79..+6 dB` hybrid `0.5 dB` IEM curve, 13-step L/R hardware balance, BIBO non-clipping Mono mix, Dock Line-Out unity auto-bypass.
- `volume_limit` — hardware volume ceiling applied after trim in the `WM8711LG`.
- `bt_accessory` **`[Experimental]`** — `Settings → BT Adapter`: `Pin 18 (3.3V)` power for unauthenticated battery-less 30-pin A2DP transmitters (such as WyMod AeroStream V1/V2, **not** Apple MFi handshake-locked adapters like Kokkia) with `0 µA` deep-sleep shutdown across manual/timed sleep and 2-minute idle auto-sleep; `Wheel Vol` digital Line-Out volume control strictly when 3.5 mm headphones are unplugged (`0 dB` bit-exact when `Off`, never boosting above `0 dBFS`, respecting `Volume Limit` and `IEM Curve`); Lingo `0x02` Simple Remote (`Play/Pause/Next/Prev`) over dock serial. **Not yet tested on physical Bluetooth dongle hardware — community feedback and bug reports via GitHub Issues are welcome.**

### Queue, navigation & library
- `play_next`, `queue_actions` — track / album *Play Next* and *Play Last* across Music and On-The-Go.
- `playlist_actions` — Hold-Select `Options` sheet on playlists in `Music → Playlists` (`Play Next`, `Play Last`, `Add to On-The-Go`; 2-row `Play Next` / `Play Last` on a populated active `On-The-Go` playlist), safely ignoring empty playlists and evaluating Smart Playlists live.
- `up_next` — live `Playing Queue` viewer: in-place jump, `Move to Play Next`, `Remove`, `Clear Upcoming`.
- `browse_actions`, `browse_backstack` — `MAX_DEPTH = 1` Hold-Select `View Album` / `View Artist` detours from Playlists, Songs, Albums, OTG and Now Playing, with exact scroll/query restoration and same-view focus preservation (`0x0D59B0`).
- `artist_chrono` — album sorting by `Title` / `Year+` / `Year-`.
- `media_filter` (with `media_actions`) — Music, Podcasts and `.m4b`/`.aa` Audiobooks kept separate.
- `quick_scroll` (`letters_scroll`, `scroll_hotpaths`, `artists_comp`) — `#` + `A–Z` overlay with European diacritics; `disc_headings` — `Disc N` dividers.
- `np_actions`, `otg_actions`, `sleep_shortcut` — Hold-Select action sheets.

### Playback UX & spoken word
- `album_view` — live `Settings → Now Playing` toggle between **`3 Lines`** (`Title`, `Artist`, `Album` / Podcast Date — default) and classic stock **`2 Lines`** (`Title`, `Artist`), preserving header `Ch. X of Y` badges in both layouts.
- `np_spoken_meta` — Podcast show / release date; live `.m4b`/`.aa` chapter titles and counters.
- `skip_guard` — configurable Podcast / Audiobook skip intervals.
- `media_restart` — `Start Over` on spoken-word sheets.
- `sleep_eot` — `End of Track` sleep timer.
- `jack_resume` — headphone-jack `Pause` / `Resume` / `Off` with `60 ms` unplug pause, `280 ms` plug-in settle, active scrub commit on unplug, and self-healing GPIO state reconciliation.
- `smart_scrobble` — play count and timestamp commit at `50%` or `4 min` (scrub-proof) + `|<<` Run-It-Back.

### System, power & localization
- `header_battery`, `about_battery` — calibrated `Q4` voltage curve, Microdrive spin-up blanker, top-right `XX%` with upright Battery / Bolt / Plug icons, automatic `About` row de-duplication.
- `pomodoro`, `timer_recovery`, `alarm_light`, `alarm_pattern`, `clock_shortcuts`.
- `hold_menu` (`Hold MENU` → Home; when already on the Main Menu, toggles the LCD backlight `On`/`Off`), `menu_scroll` (`Settings → Menu Scroll` 5-speed marquee: `Normal` [default] / `Slow` [`4 px` smooth step matching stock Now Playing] / `Fast` / `Faster` / `Off` [stock static `...` truncation]), `perf_fixes`, `lcd_serialization`.
- `i18n` — `5` full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano` — `94` localized UI keys / `376` translated strings, `0` missing glyphs) with automatic English fallback across the remaining `14` stock bundles.

## How to install

### Easiest: patch Apple's own IPSW (no dump, no `ipodpatcher`)

> [!NOTE]
> Verified: Apple's official file below patches to the expected `osos` (`20bbd692…5eea6f`), matching our frozen `v1.1.0` build oracle. If it does not work for you, use the flasher app or the classic method below, and please open an issue.

1. Download Apple's original file for the iPod mini 2G, `iPod_7.1.4.1.ipsw`, straight from Apple: [https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`).
2. Patch it with the [browser patcher](https://rosselman.github.io/ipod-mini-pixo-plus/web/) or the one-click app from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest). Inside, the firmware is a compact `!ATA` image that the tool handles automatically.
3. Connect the iPod, open iTunes (or Finder on macOS), hold **Option** (Mac) or **Shift** (Windows) and click **Update** (keeps your music) or **Restore** (erases the iPod), then choose the patched `.ipsw`. Back up your music first either way.
4. Check `Settings → About` shows `1.4.1 Plus`.

If anything goes wrong, restore the iPod with Apple's original `.ipsw` the same way. That is your recovery path.

### No iTunes? Use the "Flash my iPod" app

Download `pixo141plus-flasher-<windows-x64.exe / macos / linux-x64>` from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) and put [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) next to it. Put the iPod in Disk Mode and run it as administrator (`sudo` on macOS/Linux):

```sh
sudo ./pixo141plus-flasher-linux-x64          # add --device /dev/sdX if auto-detect fails
```

It backs up your firmware (`~/pixo141plus-backups/`), checks it is stock 1.4.1, patches it, asks you to type `YES`, writes it, and reads it back to verify. To undo: `--restore <backup>.bin`. Its flow is tested against a simulated `ipodpatcher`; if it misbehaves on real hardware, use the classic method and please report it.

### Classic method: dump and flash with `ipodpatcher`

> [!WARNING]
> Flashing firmware can brick a device, forcing you to restore it to fix it. Keep your original dump, charge to ≥ 50%, and keep the iPod connected during the write.

You need three things: **your own firmware dump**, **a way to apply the patch** (pick one below), and [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) to read/write the iPod. No compiler is needed. Nothing from Apple is distributed here: the patch only holds our code and edit records, and your firmware never leaves your computer.

**Ways to apply the patch (step 3):**

| Option | Best for | How |
|---|---|---|
| **A. Browser patcher** | Anyone; nothing to install | Open **https://rosselman.github.io/ipod-mini-pixo-plus/web/**, drop your firmware file, download the result. Runs locally in the page. |
| **B. Prebuilt app** | No Python | Download `pixo141plus-patcher-<windows-x64.exe / macos / linux-x64>` from the [latest release](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest), double-click it (or drag your file onto it) and pick your firmware. |
| **C. Python script** | Developers | `python3 scripts/apply_patch.py dist/pixo141plus-v1.1.0.ipepatch IN OUT` (Python 3.9+, standard library only). |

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
   python3 scripts/apply_patch.py dist/pixo141plus-v1.1.0.ipepatch stock_mdfw.bin pixo141plus_mdfw.bin
   ```
   Accepted inputs: 32 MiB MacPod dump · 39.19 MiB (`41,094,144` B) WinPod dump · compact `!ATA` image · Apple `.ipsw` · raw `osos` (`ipodpatcher -rb`). Stock `1.4.1` and `miniwithAlbumV2-2G` inputs give a bit-identical `osos`. The output is hash-checked before it is written and existing files are never overwritten.
4. Flash the same kind of file you dumped:
   ```sh
   ipodpatcher -w pixo141plus_mdfw.bin                    # full partition
   ipodpatcher -wb pixo141plus_osos.bin                   # raw osos only
   sudo dd if=pixo141plus_mdfw.bin of=/dev/sdX2 bs=1M conv=fsync   # raw alternative
   ```

Check your result: a MacPod stock dump must produce `8ff3f64e…75ebeb` (below).

## Build from source

Needs `arm-none-eabi-gcc` + binutils and Python with `pyelftools`.

```sh
sudo apt install gcc-arm-none-eabi binutils-arm-none-eabi   # or: brew install arm-none-eabi-gcc
cp /path/to/your/stock_mdfw.bin baselines/stock_mdfw.bin    # see baselines/README.md
python3 scripts/build_enhanced_141.py
python3 scripts/verify_build_141.py
python3 scripts/verify_battery_precision.py
python3 scripts/make_ipepatch.py && python3 scripts/verify_ipepatch.py
```

Frozen canonical output (stock MacPod input):

| File | SHA-256 |
|---|---|
| `mini2g_141_enhanced_mdfw.bin` | `8ff3f64e7fd80fdbafe708b3776c57b8b97defad08fa35b01eaaa2a88f75ebeb` |
| `mini2g_141_enhanced_osos.bin` | `20bbd69280226c235d6b3c268d1475483aa0229dc5ff233bb73ce971bb5eea6f` |
| `enhanced_141.elf` | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |
| `pixo141plus-v1.1.0.ipepatch` | `4b26150b24367b0b8a9a87eac241f73719e7213eaaea54bdec6abdc715f1b267` |

`osos` grows `3,402,816` → `3,615,164` B (`.text` `88,040` B, `120,388` B headroom left).

## Repository layout

| Path | Contents |
|---|---|
| `patches/enhanced_141/` | C / ASM sources and linker script per module |
| `scripts/` | builder, verifiers, `make_ipepatch.py`, `apply_patch.py`, `pixo_patcher.py` (one-click app source), `pixo_flasher.py` (guided flasher), `verify_ipepatch.py` |
| `web/` | in-browser patcher (static page + Pyodide; runs locally) |
| `.github/workflows/` | builds the one-click executables on release |
| `dist/` | redistributable `.ipepatch` (no Apple bytes) |
| `docs/` | manuals (EN/ES) and architecture reference |
| `baselines/`, `build/`, `extracted/` | local, git-ignored |

## Credits

- **sd-zhang** — [ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced) (MIT): gapless playback and the Pixo patch architecture.
- **rea.tools** — the `.ipepatch` ecosystem this release format follows.
- **`miniwithAlbumV2-2G`** — the 32-byte Album View layout behind `album_view`.
- Rockbox `ipodpatcher` — firmware read/write tool.

## License & legal

Code is under the [MIT License](LICENSE). Apple, iPod and iPod mini are trademarks of Apple Inc.; this project is unaffiliated. The `.ipepatch` contains only our code, resources and edit records; you must supply your own firmware.
