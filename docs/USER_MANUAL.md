# iPod mini (1st & 2nd Generation) — Pixo Plus v1.4.0 User Manual

> **Español:** [Leer el Manual de Usuario en español →](MANUAL_DE_USUARIO.md)

**Pixo Plus v1.4.0** is an enhanced build of Apple's `1.4.1` firmware for the **iPod mini 2nd Generation** (hardware-tested) and **iPod mini 1st Generation** (`[Experimental]`). It keeps the original interface and controls intact while adding gapless playback, a non-clipping equalizer with presets, a live Up Next queue, library search, embedded lyrics, a standby screensaver, finer low-volume control for sensitive earphones, and accurate play counts.

---

## Table of Contents

- [Chapter 1: Getting Started and Controls](#chapter-1-getting-started-and-controls)
  - [1.1 Overview and Supported Models](#11-overview-and-supported-models)
  - [1.2 Click Wheel, Long-Press Menus and Hold Menu](#12-click-wheel-long-press-menus-and-hold-menu)
  - [1.3 Menu Text Scrolling](#13-menu-text-scrolling)
  - [1.4 Languages](#14-languages)
- [Chapter 2: Now Playing and Music Playback](#chapter-2-now-playing-and-music-playback)
  - [2.1 Three-Line Now Playing Layout](#21-three-line-now-playing-layout)
  - [2.2 Gapless Playback](#22-gapless-playback)
  - [2.3 Now Playing Action Menu](#23-now-playing-action-menu)
  - [2.4 Smart Scrobble (Play Counts)](#24-smart-scrobble-play-counts)
  - [2.5 Embedded Lyrics](#25-embedded-lyrics)
  - [2.6 Skip When Shuffling](#26-skip-when-shuffling)
- [Chapter 3: Queueing and Playlists](#chapter-3-queueing-and-playlists)
  - [3.1 Queueing Songs: Play Next and Play Last](#31-queueing-songs-play-next-and-play-last)
  - [3.2 Queueing Albums: Play Album Next and Play Album Last](#32-queueing-albums-play-album-next-and-play-album-last)
  - [3.3 The Playing Queue Screen](#33-the-playing-queue-screen)
  - [3.4 On-The-Go Playlist Behavior](#34-on-the-go-playlist-behavior)
  - [3.5 Queueing Playlists](#35-queueing-playlists)
- [Chapter 4: Browsing and Searching Your Library](#chapter-4-browsing-and-searching-your-library)
  - [4.1 Fast A–Z Quick-Scroll](#41-fast-az-quick-scroll)
  - [4.2 Sorting Albums by Year or Title](#42-sorting-albums-by-year-or-title)
  - [4.3 Filtering Compilation Artists](#43-filtering-compilation-artists)
  - [4.4 Multi-Disc Headings](#44-multi-disc-headings)
  - [4.5 Jumping to an Album or Artist](#45-jumping-to-an-album-or-artist)
  - [4.6 Library Search (Music → Search)](#46-library-search-music--search)
- [Chapter 5: Sound, Equalizer and Headphones](#chapter-5-sound-equalizer-and-headphones)
  - [5.1 Equalizer and Presets](#51-equalizer-and-presets)
  - [5.2 IEM Volume Curve, Mono Mix and Balance](#52-iem-volume-curve-mono-mix-and-balance)
  - [5.3 Volume Limit and EU Volume Cap](#53-volume-limit-and-eu-volume-cap)
  - [5.4 Headphone Jack Mode](#54-headphone-jack-mode)
  - [5.5 30-Pin Bluetooth Adapters \[Experimental\]](#55-30-pin-bluetooth-adapters-experimental)
- [Chapter 6: Podcasts and Audiobooks](#chapter-6-podcasts-and-audiobooks)
  - [6.1 Separate Spoken-Word Menus](#61-separate-spoken-word-menus)
  - [6.2 Chapters and Release Dates on Now Playing](#62-chapters-and-release-dates-on-now-playing)
  - [6.3 Podcast and Audiobook Action Menus](#63-podcast-and-audiobook-action-menus)
  - [6.4 Start Over](#64-start-over)
  - [6.5 Timed Skip Intervals (Podcast Skip)](#65-timed-skip-intervals-podcast-skip)
- [Chapter 7: Clock, Extras, Stopwatch, Screen Lock and Screensaver](#chapter-7-clock-extras-stopwatch-screen-lock-and-screensaver)
  - [7.1 Main Menu Customization](#71-main-menu-customization)
  - [7.2 End of Track Sleep Timer](#72-end-of-track-sleep-timer)
  - [7.3 Pomodoro Timer](#73-pomodoro-timer)
  - [7.4 Alarms](#74-alarms)
  - [7.5 Stopwatch](#75-stopwatch)
  - [7.6 Screen Lock](#76-screen-lock)
  - [7.7 Screensaver](#77-screensaver)
- [Chapter 8: Battery and Resetting Settings](#chapter-8-battery-and-resetting-settings)
  - [8.1 Battery Percentage](#81-battery-percentage)
  - [8.2 Reset All Settings](#82-reset-all-settings)
  - [8.3 Display and Wheel Fixes](#83-display-and-wheel-fixes)
- [Chapter 9: Quick Reference](#chapter-9-quick-reference)
  - [9.1 Controls Cheat Sheet](#91-controls-cheat-sheet)
  - [9.2 Settings Menu Map](#92-settings-menu-map)
  - [9.3 Module Index (For Custom Builds)](#93-module-index-for-custom-builds)

---

## Chapter 1: Getting Started and Controls

### 1.1 Overview and Supported Models

Both generations of the iPod mini carry model number **`A1051`** on the back case:

- **iPod mini 2nd Generation (`2005`, `PP5022`, `7.1.4.1`) — Hardware-Tested:** `4GB` or `6GB` engraved on the back; Click Wheel labels match the body color.
- **iPod mini 1st Generation (`2004`, `PP5020`, Apple `3.1.4.1` & HP `6.1.4.1`) — `[Experimental]`:** 4 GB only, no capacity engraved on the back, gray Click Wheel labels. All features are built and verified in emulation, with community testing ongoing on physical 1st Gen units.

Pixo Plus works on both Mac-formatted (`HFS+`) and Windows-formatted (`FAT32`) iPods, whether they still run the original Microdrive or use CompactFlash / SD / iFlash storage. The browser patcher and desktop tools detect 1st Gen vs. 2nd Gen firmware automatically.

- **Installation:** Follow the [install guide in the README](../README.md#how-to-install).
- **Checking your version:** Open `Settings → About`. The version line reads **`1.4.1 Plus`**.

#### Credits

- **iPod Enhanced** ([github.com/sd-zhang/ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced)) by **sd-zhang** (MIT License) — original author of 18 foundational patches for the 4th-generation monochrome iPod, ported here to the iPod mini.
- **miniwithAlbumV2-2G** — community layout mod that inspired the three-line Now Playing screen.
- **Pixo Plus** — 28 additional modules written for the iPod mini (see [9.3](#93-module-index-for-custom-builds) for the full module list).

> [!NOTE]
> Menu names and setting values in this guide match the English on-screen labels verbatim.

### 1.2 Click Wheel, Long-Press Menus and Hold Menu

| Control | Click / Turn | Press and hold |
| --- | --- | --- |
| **Click Wheel** | Scroll lists, adjust volume on Now Playing, scrub playback | Spin quickly in a long alphabetical list to jump by letter ([4.1](#41-fast-az-quick-scroll)) |
| **Select (center)** | Open item or toggle setting | Open a context menu for the current screen or highlighted item |
| **MENU** | Go back one screen | Jump to the Main Menu or toggle the backlight (depending on `Hold Menu`) |
| **Play/Pause** | Play or pause | Sleep |
| **\|<<  /  >>\|** | Previous / next track (restarts current track after 3 seconds) | Rewind / fast-forward |

**Holding Select** opens a context menu instead of immediately dumping tracks into On-The-Go:

| Where you hold Select | Menu title | Options |
| --- | --- | --- |
| Music Now Playing (or Lyrics) | `Now Playing` | Playing Queue, Browse Album/Artist, Shuffle, Repeat, Sleep Timer, On-The-Go ([2.3](#23-now-playing-action-menu)) |
| Podcast or Audiobook Now Playing | `Now Playing` | Playing Queue, Start Over, browse show/books, playback speed, skip intervals, Sleep Timer ([6.3](#63-podcast-and-audiobook-action-menus)) |
| Song row (lists or Search) | `Options` | `Play Next`, `Play Last`, `Browse Album`, `Browse Artist`, On-The-Go ([3.1](#31-queueing-songs-play-next-and-play-last)) |
| Album row (lists or Search) | `Options` | `Play Album Next`, `Play Album Last`, `Browse Artist`, `Add to On-The-Go` ([3.2](#32-queueing-albums-play-album-next-and-play-album-last)) |
| Playlist row (`Music → Playlists`) | `Options` | `Play Next`, `Play Last`, `Add to On-The-Go` ([3.5](#35-queueing-playlists)) |
| Row inside `Playing Queue` | `Queue Options` | `Move to Play Next`, `Remove from Queue`, `Clear Upcoming` ([3.3](#33-the-playing-queue-screen)) |

**Hold Menu (`Settings → Main Menu → Hold Menu`):**

- **`Home` (default):** Holding `MENU` jumps straight to the Main Menu from any screen. If you are already on the Main Menu, holding `MENU` toggles the backlight `On` or `Off`.
- **`Light`:** Apple's stock behavior—holding `MENU` toggles the backlight on whichever screen you are on.

### 1.3 Menu Text Scrolling

Long titles in menus, Search results, action menus, and the `Playing Queue` scroll horizontally when highlighted so you can read the full text without opening the item.

**Setting:** `Settings → Display → Text Speed`

| Value | Behavior |
| --- | --- |
| `Normal` (default) | Standard menu scrolling speed |
| `Slow` | Slower pace matching the Now Playing screen |
| `Fast` | Faster scrolling |
| `Faster` | Fastest scrolling |
| `Off` | Static `...` truncation (no scrolling in menus) |

`Text Speed` only affects menus and lists; the Now Playing screen keeps its normal scrolling pace.

### 1.4 Languages

All menus and added features are translated into six languages under `Settings → Language`:

- **English**
- **Español**
- **Deutsch**
- **Français**
- **Italiano**
- **Português**

If you choose any of the iPod's other built-in languages, Apple's standard menus appear in that language and Pixo Plus menus appear in English.

---

## Chapter 2: Now Playing and Music Playback

### 2.1 Three-Line Now Playing Layout

By default, Now Playing displays **Title**, **Artist**, and **Album** together on three lines above the progress bar. Podcasts and audiobooks use the third line for release dates and chapter titles ([6.2](#62-chapters-and-release-dates-on-now-playing)).

**Setting:** `Settings → Display → Now Playing`

| Value | Layout |
| --- | --- |
| `3 Lines` (default) | Shows **Title**, **Artist**, and **Album** (or podcast date / chapter title) |
| `2 Lines` | Apple's original two-line **Title** and **Artist** view |

### 2.2 Gapless Playback

Consecutive tracks play back-to-back with no gap between them—ideal for live albums, DJ mixes, classical works, and concept albums.

| Format | Support |
| --- | --- |
| **ALAC** (Apple Lossless) | Sample-accurate gapless |
| **AAC** (`.m4a`) | Gapless (encoder padding trimmed) |
| **MP3** (with LAME tag) | Gapless (encoder delay/padding trimmed) |

- Gapless playback is always on, including with `Play Next`, the `Playing Queue`, `Shuffle`, and `Repeat: One`.
- MP3 files need standard LAME gapless tags (written automatically by most modern encoders).
- Tracks must share the same sample rate for a seamless transition. When shuffling between different sample rates (such as `44.1 kHz` and `48 kHz`), the DAC has to re-clock between songs.
- On CompactFlash, SD/iFlash, or Microdrive storage, the iPod wakes the drive roughly 3.5 seconds before a song ends so the next track is buffered in time.

### 2.3 Now Playing Action Menu

Hold **Select** on the Music Now Playing screen (or from the Lyrics view) to open the `Now Playing` menu:

| Row | Action |
| --- | --- |
| `Playing Queue` | View and edit upcoming tracks ([3.3](#33-the-playing-queue-screen)) |
| `Browse Album` | Open the current song's album ([4.5](#45-jumping-to-an-album-or-artist)) |
| `Browse Artist` | Open the current artist's albums |
| `Shuffle` | Cycle `Off`, `Songs`, `Albums` |
| `Repeat` | Cycle `Off`, `One`, `All` |
| `Sleep Timer` | Open the sleep timer ([7.2](#72-end-of-track-sleep-timer)) |
| `Add to On-The-Go` | Add the current song to On-The-Go (or `Remove from On-The-Go` when playing from the On-The-Go playlist itself) |

If you leave this menu untouched for a few seconds, it closes automatically and returns to Now Playing.

### 2.4 Smart Scrobble (Play Counts)

Stock iPod firmware only counts a play when a track hits its final second—meaning a song you skip at 95% doesn't count, while scrubbing straight to the end does. **Smart Scrobble** counts plays based on actual listening time.

| Track type | When a play is counted |
| --- | --- |
| Songs **over 30 seconds** | Once you have listened to **50% of the track or 4 minutes**, whichever comes first |
| Short tracks (**5–30 seconds**) | At the end of the track, provided you listened to at least half of it |
| Very short clips (**under 5 seconds**) | At the end of the track |
| **Podcasts and Audiobooks** | Unchanged stock behavior (bookmarks and unplayed dots work normally) |

- **Scrubbing doesn't cheat the counter.** Fast-forwarding or scrubbing ahead with the wheel does not count toward listening time.
- **No double-counting.** Once a song reaches its threshold, rewinding a bit or letting it finish won't log a second play.
- **Replaying from the start.** Pressing `|<<` to restart a song from `0:00` (or `Repeat: One` looping it) starts a fresh listen that can earn another play.
- **Persists across pauses and sleep.** Pausing, unplugging headphones, or letting the iPod sleep keeps your accumulated listening time for the current song.
- **Syncing.** Play counts are stored in the standard `Play Counts` file used by iTunes and third-party tools such as **iOpenPod** (for Last.fm / ListenBrainz scrobbling and Smart Playlists).

### 2.5 Embedded Lyrics

If a track has lyrics embedded in its file tags, you can read them directly from Now Playing.

**How to open:** While playing music, press **Select** to cycle through the Now Playing views: **Scrub bar → Star Rating → Lyrics → Now Playing**. If the current song has no lyrics (or `Settings → Display → Lyrics` is `Off`), pressing Select past Star Rating goes straight back to Now Playing.

- **Supported tags:** MP4 / `.m4a` / ALAC (`©lyr`) and MP3 ID3v2 (`USLT`, `ULT`, `SYLT`), including plain text and timestamped `.lrc` lyrics.
- **Synced lyrics:** Highlights the current line in bold as the song plays. Turning the Click Wheel lets you scroll ahead or back; live auto-scrolling resumes 2.5 seconds after you stop turning the wheel.
- **Plain-text lyrics:** Wraps lines to fit the screen with a scrollbar for manual reading.
- **Track changes:** When a new track starts (whether automatically or by skipping songs), the view loads the new track's lyrics, or returns to Now Playing if the new song doesn't have any.

**Setting:** `Settings → Display → Lyrics` — `On` (default) / `Off`.

| Control in Lyrics view | Action |
| --- | --- |
| **Click Wheel** | Scroll up or down |
| **Select** | Return to Now Playing |
| **Hold Select** | Open the `Now Playing` action menu |
| **MENU** | Go back to your previous list |
| **Play/Pause** | Play or pause (hold to sleep) |
| **\|<<  /  >>\|** | Previous / next track (hold to rewind / fast-forward) |

### 2.6 Skip When Shuffling

Tracks marked **"Skip when shuffling"** in iTunes or your music manager (such as intros, skits, or bonus clips) are skipped automatically during `Shuffle Songs`. You can still play them directly from any list, queue them with `Play Next` / `Play Last`, or hear them in order when `Shuffle` is set to `Off` or `Albums`.

---

## Chapter 3: Queueing and Playlists

### 3.1 Queueing Songs: Play Next and Play Last

Highlight any song in a list (or in `Music → Search`) and **hold Select** to open `Options`:

| Option | Result |
| --- | --- |
| `Play Next` | Plays the song immediately after the current track (if you queue several with `Play Next`, the most recently added plays first) |
| `Play Last` | Adds the song to the end of the current queue |
| `Browse Album` | Opens the song's album ([4.5](#45-jumping-to-an-album-or-artist)) |
| `Browse Artist` | Opens the song's artist |
| `Add to On-The-Go` | Appends the song to your On-The-Go playlist (shows `Remove from On-The-Go` when viewing the On-The-Go playlist itself) |

Queueing songs never interrupts the track currently playing. If nothing is playing yet, queueing a song starts a new queue from it.

### 3.2 Queueing Albums: Play Album Next and Play Album Last

Highlight any album row and **hold Select** to open `Options`:

| Option | Result |
| --- | --- |
| `Play Album Next` | Inserts the entire album in track order right after the current song |
| `Play Album Last` | Appends the entire album in track order to the end of the queue |
| `Browse Artist` | Opens all albums by that artist |
| `Add to On-The-Go` | Appends the album to On-The-Go |

Even if `Shuffle` is already on, queueing an album inserts its songs in sequential track order. (Toggling `Shuffle: Songs` on *afterward* will reshuffle the whole queue.)

### 3.3 The Playing Queue Screen

`Playing Queue` shows your upcoming playback order, including shuffled tracks and anything you queued manually.

**How to open:** `Now Playing → Hold Select → Playing Queue`.

- Opens centered on the currently playing track (marked with a speaker icon).
- **Click any track** to jump straight to it without wiping or reshuffling the rest of your queue. Clicking the track that's already playing takes you back to Now Playing.
- **Hold Select on a track** to open `Queue Options`:

| Option | Result |
| --- | --- |
| `Move to Play Next` | Moves the selected track right after the currently playing song |
| `Remove from Queue` | Removes the selected track from the queue |
| `Clear Upcoming` | Clears everything after the currently playing song (also available by holding Select on the playing song itself) |

### 3.4 On-The-Go Playlist Behavior

- **Saved playlists stay untouched.** If you start listening from a synced playlist or from On-The-Go and then edit the queue (`Play Next`, `Play Last`, `Remove from Queue`, etc.), only your active listening queue changes—the saved playlist itself is not modified.
- **Adding and removing.** From Now Playing or any regular list, `Add to On-The-Go` appends tracks (up to 1,000 songs). When you are playing from or browsing inside the On-The-Go playlist itself, that option becomes `Remove from On-The-Go`.

### 3.5 Queueing Playlists

Highlight a playlist in `Music → Playlists` and **hold Select** to open `Options`:

- **Any regular or Smart Playlist:** offers `Play Next`, `Play Last`, and `Add to On-The-Go`. Smart Playlists are evaluated using your current on-device play counts and ratings.
- **The `On-The-Go` row (when it has songs):** offers `Play Next` and `Play Last`.

---

## Chapter 4: Browsing and Searching Your Library

### 4.1 Fast A–Z Quick-Scroll

Spin the Click Wheel quickly in any long alphabetical list to bring up a large letter overlay and jump through the alphabet. Slow down to return to normal row-by-row scrolling.

- Accented letters fold into their base letter (`Á` under **A**, `Ñ` under **N**, `Ø` under **O**, `ß` under **S**).
- Numbers and symbols group under **#** at the top of the list.
- Sort tags from iTunes or your music manager (such as sorting *"The Beatles"* under **B**) are respected.

### 4.2 Sorting Albums by Year or Title

You can sort albums alphabetically or chronologically—independently for individual artists and for the main `Music → Albums` list:

- `Settings → Display → Artist Albums` — sort order inside `Music → Artists → [Artist]`
- `Settings → Display → Album Sort` — sort order inside `Music → Albums`

| Value | Order |
| --- | --- |
| `Title` (default) | Alphabetical |
| `Year+` | Oldest release first (albums without a year appear at the bottom; same-year albums sort A–Z) |
| `Year-` | Newest release first (albums without a year appear at the bottom; same-year albums sort A–Z) |

Selecting `All` inside an artist plays their albums in the order shown while keeping tracks in normal disc and track order. (The A–Z quick-scroll overlay is disabled on lists sorted by year.)

### 4.3 Filtering Compilation Artists

Artists who only appear on "Various Artists" compilations are hidden from `Music → Artists` so a single soundtrack doesn't clutter your artist list with dozens of one-track entries. Compilation albums and tracks still appear normally under `Albums`, `Songs`, `Genres`, `Search`, and playlists.

### 4.4 Multi-Disc Headings

Multi-disc albums display `Disc 1`, `Disc 2`, and so on inline in the track list. The cursor skips smoothly past the headings as you scroll, and single-disc albums look unchanged.

### 4.5 Jumping to an Album or Artist

From **Now Playing** or any **song row**, hold Select and choose `Browse Album` or `Browse Artist` (album rows offer `Browse Artist`) to jump straight to that album's tracks or artist's discography.

- Press **MENU** to return directly to the list and exact row you came from.
- While viewing a `Browse Album` / `Browse Artist` detour, nested browse options are hidden so `MENU` always takes you back in one step. Holding `MENU` to jump to the Main Menu clears the detour.

### 4.6 Library Search (Music → Search)

`Music → Search` lets you search across **Artists**, **Albums**, and **Songs** at once from the in-memory library database without spinning up the drive. You can also pin `Search` to the Main Menu under `Settings → Main Menu → Search`.

- Matches are case- and accent-insensitive (`é` matches `e`, `ñ` matches `n`), prioritizing matches at the start of words.
- Results are tagged **`[A]`** (Artist), **`[L]`** (Album), or **`[S]`** (Song).
- As you enter letters along the bottom ribbon, the top of the screen previews the first three matches live.

**Character Bar Controls**

| Control | Action |
| --- | --- |
| **Click Wheel** | Move across `a–z`, `0–9`, `Clear`, and `Done` |
| **Select** | Type the highlighted character; `Clear` resets the query; `Done` opens the full results list |
| **Hold Select** | Jump straight to the results list from anywhere on the ribbon (when there are matches) |
| **>>\|** | Insert a space |
| **\|<<** | Backspace |
| **MENU** | Exit Search |
| **Play/Pause** | Play or pause (hold to sleep) |

**Results List Controls**

| Control | Action |
| --- | --- |
| **Click Wheel** | Scroll through up to 64 matches |
| **Select** | Open an Artist (`[A]`) or Album (`[L]`), or play a Song (`[S]`) |
| **Hold Select** | Open `Options` (`Play Next`, `Play Last`, browse, On-The-Go) on a Song or Album; open albums on an Artist |
| **\|<<  /  >>\|** | Previous / next track |
| **MENU** | Return to the character bar to edit your query (press `MENU` again to exit Search) |

---

## Chapter 5: Sound, Equalizer and Headphones

### 5.1 Equalizer and Presets

Apple's stock 22-preset software EQ boosts bands without headroom, causing audible distortion on loud masters. Pixo Plus replaces it (and ignores per-track iTunes EQ tags) with a clean hardware-coprocessor equalizer with built-in headroom so boosts don't clip.

**Navigation:** `Settings → Sound → EQ`

| Row | Options | Default | What it does |
| --- | --- | --- | --- |
| `Preset` | `Off`, `Rock`, `Acoustic`, `Jazz`, `Classical`, `Electronic`, `Bass Booster`, `Vocal Booster`, `Treble Booster` (shows `Custom` if adjusted manually) | `Off` | Opens the `Presets` list; picking one loads its curve immediately |
| `Bass` | `-6.0 dB` to `+9.0 dB` (`1.5 dB` steps) | `0.0 dB` | Adjusts low-end shelf; changing it manually switches `Preset` to `Custom` |
| `Treble` | `-6.0 dB` to `+9.0 dB` (`1.5 dB` steps) | `0.0 dB` | Adjusts high-end shelf |
| `Mode` | `Adaptive`, `130 Hz`, `200 Hz` | `Adaptive` | `Adaptive` gently tames bass boost only on loud peaks near `0 dBFS`; `130 Hz` and `200 Hz` are fixed bass shelves |
| `Treble Freq` | `8 kHz`, `4 kHz`, `10 kHz` | `8 kHz` | Corner frequency for the treble shelf (`10 kHz` targets upper air, `4 kHz` upper presence) |
| `Reset Flat (0 dB)` | — | — | Resets `Preset` to `Off`, `Bass` and `Treble` to `0.0 dB`, `Mode` to `Adaptive`, and `Treble Freq` to `8 kHz` |

- Under `Settings → Sound`, the `EQ` row displays `Off`, the active preset name (such as `Rock`), or your custom band gains (such as `B+3 T0`).
- Preset and band changes crossfade smoothly with no clicks, and work on both the 3.5 mm headphone jack and 30-pin Dock Line Out.

### 5.2 IEM Volume Curve, Mono Mix and Balance

**Navigation:** `Settings → Sound → Audio Output`

| Row | Options | Default | What it does |
| --- | --- | --- | --- |
| `IEM Curve` | `On` / `Off` | `Off` | Unlocks much finer, quieter volume steps across the bottom half of the wheel for sensitive in-ear monitors |
| `Mono Mix` | `On` / `Off` | `Off` | Blends Left and Right into mono without clipping—handy for single-earbud listening or hard-panned stereo recordings |
| `Balance` | `Center`, `L 0.5 dB` … `L 3.0 dB`, `R 0.5 dB` … `R 3.0 dB` | `Center` | Shifts left/right balance in `0.5 dB` steps by attenuating the opposite channel (never boosting past `0 dBFS`) |
| `Reset Default` | — | — | Resets all three options to `Off` / `Off` / `Center` |

- **Why `IEM Curve` helps:** Stock firmware stops attenuating the Wolfson headphone amp at `-59 dB`, which can still be loud on sensitive `16–32 Ω` IEMs. `IEM Curve` extends analog attenuation down to `-73 dB` and continues smoothly down to `-79 dB` in `0.5 dB` steps, lowering the noise floor while keeping normal maximum volume at the top of the wheel.
- **30-pin Dock Line Out:** Whenever 3.5 mm headphones are unplugged, `IEM Curve`, `Mono Mix`, and `Balance` are bypassed automatically so the Dock Line Out always delivers standard stereo at unity level. (If headphones and a Line-Out cable are plugged in at the same time, `Mono Mix` and any `0.5 dB` sub-step remain active until the headphones are unplugged.)

### 5.3 Volume Limit and EU Volume Cap

**`Volume Limit` (`Settings → Sound → Volume Limit`):** Opens a volume ceiling slider. Turn the Click Wheel to set your maximum volume and press **Select** to save.

- Caps the actual Wolfson headphone amplifier output **after** `Sound Check` and per-track iTunes volume boosts, so a hot track cannot push past your limit.
- Intentionally **preserved across `Reset All Settings`** so a settings reset won't unexpectedly remove your volume cap.

**`EU Volume Cap` (`Settings → Sound → EU Volume Cap`):** `On` / `Off` (defaults to `On` on European-market iPods and `Off` on other models).

- Switching `EU Volume Cap` to `Off` on a European iPod mini unlocks the full `+9 dB` of Wolfson headphone headroom right away, with no reboot or computer utility required.
- Works alongside your personal `Volume Limit`, `IEM Curve`, and `Balance`, and does not affect 30-pin Dock Line Out.

### 5.4 Headphone Jack Mode

**Navigation:** `Settings → Sound → Jack Mode`

| Value | Behavior |
| --- | --- |
| `Pause` (default) | Unplugging headphones pauses playback |
| `Resume` | Unplugging pauses; plugging headphones back in resumes automatically **only if unplugging is what paused it** |
| `Off` | Ignores unplugging and keeps playing (useful for loose jacks or passive docks) |

- If you paused the iPod manually before unplugging headphones, `Resume` leaves it paused when you plug back in.
- **1st Gen note:** Apple disabled headphone unplug auto-pause in stock `1.4.1` on the iPod mini 1st Gen even though the jack sensor is wired up in hardware; Pixo Plus enables full `Pause` / `Resume` / `Off` support on 1st Gen units as well (`[Experimental]`).

### 5.5 30-Pin Bluetooth Adapters [Experimental]

> [!WARNING]
> **`[Experimental]`:** This module has not yet been tested on physical 30-pin Bluetooth dongles. Feedback via GitHub Issues is welcome.

Stock firmware only powers 30-pin dock Pin 18 after an Apple accessory handshake and locks Line-Out volume. `Settings → Sound → BT Adapter` provides manual power and optional Click Wheel volume for simple, battery-less 30-pin Bluetooth transmitters (such as WyMod AeroStream adapters—**not** Apple MFi handshake-locked dongles like Kokkia).

| Row | Options | Default | What it does |
| --- | --- | --- | --- |
| `Pin 18 (3.3V)` | `On` / `Off` | `Off` | Supplies `3.3 V` power on dock Pin 18 (shuts off automatically during sleep so a docked transmitter won't drain your battery overnight) |
| `Wheel Vol` | `On` / `Off` | `Off` | Lets the Click Wheel attenuate 30-pin Line-Out volume when 3.5 mm headphones are unplugged |

Simple Remote commands (`Play/Pause`, `Next`, `Previous`) from dock accessories continue to work normally.

---

## Chapter 6: Podcasts and Audiobooks

### 6.1 Separate Spoken-Word Menus

Podcasts and audiobooks (`.m4b`, `.aa`, and MP3s tagged as podcasts or audiobooks) are kept out of `Songs`, `Artists`, `Albums`, `Genres`, and `Shuffle Songs`, and appear exclusively under `Music → Podcasts` and `Music → Audiobooks`.

### 6.2 Chapters and Release Dates on Now Playing

In `3 Lines` mode, Now Playing adapts to spoken-word tracks:

| Type | Header counter | Line 1 | Line 2 | Line 3 |
| --- | --- | --- | --- | --- |
| **Podcast** | Episode `1 of N` (or `Ch. 3 of 12`) | Episode title | Show name | Release date (e.g., `Mar 14, 2024`), or host/year if no date is tagged |
| **Audiobook** | `Ch. 3 of 12`, `Part 2 of 9`, or `1 of N` | Book or part title | Author | Live chapter title as chapters advance (or chapter number / book title) |

In `2 Lines` mode, Line 3 is hidden while the chapter or part counter stays in the header.

### 6.3 Podcast and Audiobook Action Menus

Hold **Select** on a Podcast or Audiobook Now Playing screen for spoken-word controls:

| Row | Podcast | Audiobook | What it does |
| --- | :---: | :---: | --- |
| `Playing Queue` | Yes | Yes | View upcoming items |
| `Start Over` | Yes | Yes | Reset bookmark to `0:00` and restart from the beginning |
| `Browse Podcast` / `Browse Audiobooks` | Podcast | Audiobook | Jump to the show's episodes or your audiobooks list |
| `Audiobooks` | — | Yes | Cycle playback speed: `Slower`, `Normal`, `Faster` |
| `Repeat One` | Yes | Yes | Toggle repeating the current episode or part |
| `Skip Back` | Yes | Yes | Set backward jump (`Off`, `10s`, `15s`, `30s`, `60s`) |
| `Skip Forward` | Yes | Yes | Set forward jump (`Off`, `10s`, `15s`, `30s`, `60s`) |
| `Sleep Timer` | Yes | Yes | Open the sleep timer |

### 6.4 Start Over

Choosing `Start Over` from the Podcast or Audiobook action menu clears the saved bookmark back to `0:00` and restarts playback from the top—whether the episode is playing, paused, or previously finished.

### 6.5 Timed Skip Intervals (Podcast Skip)

Accidental taps of `|<<` or `>>|` during a long podcast or audiobook normally skip to a different episode. Configuring **Podcast Skip** turns short presses of `|<<` and `>>|` into timed jumps for **both podcasts and audiobooks** (music track skipping is unaffected).

**Navigation:** `Settings → Playback → Podcast Skip` (or adjust `Skip Back` / `Skip Forward` directly from the Now Playing action menu).

- **`Skip Back`** (`Off`, `10s`, `15s`, `30s`, `60s` — default `Off`): Short-pressing `|<<` jumps back by the chosen time (clamping at `0:00` instead of changing episodes).
- **`Skip Forward`** (`Off`, `10s`, `15s`, `30s`, `60s` — default `Off`): Short-pressing `>>|` jumps ahead by the chosen time (advancing to the next item only if less time remains).
- Holding `|<<` or `>>|` still rewinds or fast-forwards normally, and each direction can be set independently.

---

## Chapter 7: Clock, Extras, Stopwatch, Screen Lock and Screensaver

### 7.1 Main Menu Customization

**Navigation:** `Settings → Main Menu`

Besides Apple's standard menu items, you can pin **`Search`**, **`Stopwatch`**, **`Screen Lock`**, **`Alarm Clock`**, **`Sleep Timer`**, **`Date & Time`**, and **`Pomodoro`** directly to the Main Menu. `Settings → Main Menu` lists `Hold Menu` (`Home` / `Light`) at the top, followed by `On` / `Off` toggles for all 25 pin-able items and `Reset Main Menu` at the bottom:

1. `Hold Menu` (`Home` / `Light`)
2. `Music` (`Playlists`, `Artists`, `Albums`, `Songs`, `Podcasts`, `Genres`, `Composers`, `Audiobooks`, `Search`)
3. `Extras` (`Clock`, `Alarm Clock`, `Sleep Timer`, `Date & Time`, `Pomodoro`, `Contacts`, `Calendar`, `Notes`, `Games`, `Stopwatch`, `Screen Lock`)
4. `Shuffle Songs`, `Backlight`, `Sleep`
5. `Reset Main Menu` (restores default Main Menu visibility without changing your other settings)

### 7.2 End of Track Sleep Timer

**Navigation:** `Extras → Clock → Sleep Timer` (or `Sleep Timer` in any Now Playing action menu)

Alongside Apple's `15`–`120 Minutes` timers, **`End of Track`** lets the current song or chapter finish naturally and then puts the iPod to sleep—even if `Repeat` is set to `One` or `All`. If you manually skip to another song while `End of Track` is active, it stays armed for the end of the new song.

### 7.3 Pomodoro Timer

**Navigation:** `Extras → Clock → Pomodoro` (or pin `Pomodoro` to the Main Menu)

Runs a classic 25-minute `Focus` / 5-minute `Break` cycle (with a 15-minute long break after every fourth focus session) while you listen to music.

- **`Start` / `Pause`:** Starts or pauses the countdown.
- **`Reset`:** Stops the timer and returns to `Focus` at `25:00`.
- Press `MENU` to browse or listen as usual while the timer runs in the background. When a phase ends, the iPod wakes (even from deep sleep) and sounds an alert tone before starting the next phase.

### 7.4 Alarms

- **`Alarm Backlight` (`Settings → Display → Alarm Backlight` — `On` / `Off`, default `On`):** Flashes the screen backlight in sync with the paired alarm beeps so alarms are easy to spot in a dark room, even if the iPod was already awake with its backlight off.
- Scheduled alarms and Pomodoro alerts reliably wake the iPod from deep sleep.

### 7.5 Stopwatch

**Navigation:** `Extras → Stopwatch` (pinnable to the Main Menu)

A `00:00.00` (`10 ms`) stopwatch that stores up to **64 laps** and keeps running in the background if you press `MENU` to browse or change music. Once you record a lap, the lower list displays **`Shortest`**, **`Longest`**, **`Average`**, and **`Total`**, followed by each lap from newest to oldest.

| Control | Action |
| --- | --- |
| **Select** | Start / resume when stopped; record a **Lap** while running |
| **Play/Pause** | Start or pause without recording a lap (hold to sleep) |
| **\|<<**, **>>\|**, or **Hold Select** | Reset time and clear laps (while paused) |
| **Click Wheel** | Scroll lap stats and lap history |
| **MENU** | Leave Stopwatch (keeps timing in the background) |

### 7.6 Screen Lock

**Navigation:** `Extras → Screen Lock` (pinnable to the Main Menu)

Adds a 4-digit combination lock so nobody can browse or change settings just by sliding the Hold switch off.

- **`Turn Lock On`:** Locks the screen right away (or asks you to set and confirm a new 4-digit code first if you haven't created one yet).
- **`Set Combination`:** Creates or changes your 4-digit code.

| Control on Lock Screen | Action |
| --- | --- |
| **Click Wheel** | Dial the current digit (`0–9`) |
| **Select** | Confirm digit and move to the next box (unlocks on the 4th digit) |
| **\|<<** or **MENU** | Move back a digit (pressing `MENU` on the first digit cancels setup when unlocked) |
| **Hold Play/Pause** | Put the iPod to sleep while staying locked |

**Forgot your code?** Connecting the iPod to a computer in USB or FireWire Disk Mode unlocks it automatically. (`Reset All Settings` also clears a saved combination when unlocked.)

### 7.7 Screensaver

**Navigation:** `Settings → Display → Screensaver`

After a period of inactivity, the screen can switch to a low-power standby clock that updates once a minute instead of redrawing the Now Playing screen every second.

| Row | Options | Default | What it does |
| --- | --- | --- | --- |
| `Timer` | `Off`, `15s`, `30s`, `1m` | `Off` | Idle time before the screensaver appears |
| `Style` | `Classic`, `Plus` | `Classic` | Standby layout (see below) |

- **`Classic`:** Large centered `HH:MM` clock (with `AM` / `PM` in 12-hour time mode) over two status icons: Play, Pause, or a Hold padlock on the left, and your battery gauge (or `XX%` readout when `Battery %` is `On`) on the right.
- **`Plus`:** Shows the Play/Pause, Hold, and Battery icons in their usual top-bar spots without a title or divider line, the clock in the middle, and the current **Track Title** and **Artist** underneath (or today's `YYYY-MM-DD` date when stopped).
- **Waking & Hold switch:** Press any button or turn the wheel to wake back to your previous screen—the wake input won't accidentally change your volume, skip a song, or click a row. While **Hold** is engaged, the lock icon is shown and pocket button presses or wheel turns are ignored; sliding **Hold** off wakes the screen and backlight. If **Screen Lock** is enabled, waking returns directly to the combination screen.

---

## Chapter 8: Battery and Resetting Settings

### 8.1 Battery Percentage

**Navigation:** `Settings → Display → Battery %` — `On` / `Off` (default `Off`)

When `On`, the top-right corner shows a `0%–100%` readout alongside a compact status icon:

- **On battery:** `XX%` with a vertical battery gauge.
- **Charging (`1%–99%`):** `XX%` with a lightning bolt.
- **Fully charged (`100%`):** `100%` with a power plug icon.

When `Battery %` is `Off`, you can still check your exact percentage under `Settings → About` right below `Available` (when `Battery %` is `On` in the header, that extra row in `About` is hidden so it isn't shown twice).

> [!NOTE]
> **Seeing `99%` with a lightning bolt on a USB wall brick?** Many modern USB chargers don't negotiate USB data lines with the iPod mini, leaving its charger in slow `100 mA` trickle mode with a longer top-off timer. Computer USB ports, FireWire chargers, and Apple USB-A bricks use full-current charging and step cleanly to `100%` with the plug icon.

### 8.2 Reset All Settings

**Navigation:** `Settings → Reset All Settings → Reset`

- Resets Apple's settings and all Pixo Plus options to their defaults (`Hold Menu` to `Home`, `Screensaver` to `Off` / `Classic`, `Artist Albums` and `Album Sort` to `Title`, `Alarm Backlight` to `On`, `Now Playing` to `3 Lines`, `Lyrics` to `On`, `Text Speed` to `Normal`, `Podcast Skip` to `Off`, `EQ` to `Off`, `Audio Output` to `Off` / `Off` / `Center`, `EU Volume Cap` to your iPod's regional default, `Jack Mode` to `Pause`, `BT Adapter` to `Off`, `Battery %` to `Off`, and clears `Screen Lock`).
- **`Volume Limit` is kept** so a reset never removes your personal volume ceiling.
- Music, playlists, play counts, and bookmarks are untouched.

### 8.3 Display and Wheel Fixes

Pixo Plus also includes a few background fixes from `ipod-enhanced`: serialized LCD updates to prevent screen corruption during alarm/sleep transitions, Click Wheel event-queue recovery so fast wheel spins never stall, and faster playlist/index loading on large libraries.

---

## Chapter 9: Quick Reference

### 9.1 Controls Cheat Sheet

| Screen | Select | Hold Select | MENU | Hold MENU | Wheel | `\|<<` / `>>\|` | Play/Pause |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Menus & lists** | Open / toggle | — | Back | Main Menu or Light (`Hold Menu`) | Scroll (fast spin = A–Z jump) | — | Play/pause (hold: sleep) |
| **Song row** | Play song | `Options` (queue, browse, OTG) | Back | Follows `Hold Menu` | Scroll | — | Play/pause (hold: sleep) |
| **Album row** | Open album | `Options` (queue album, artist, OTG) | Back | Follows `Hold Menu` | Scroll | — | Play/pause (hold: sleep) |
| **Playlist row** | Open playlist | `Options` (queue playlist, OTG) | Back | Follows `Hold Menu` | Scroll | — | Play/pause (hold: sleep) |
| **Music Now Playing** | Scrub / rating / Lyrics | `Now Playing` menu | Back | Follows `Hold Menu` | Volume | Prev / next (hold: seek) | Play/pause (hold: sleep) |
| **Lyrics** | Back to Now Playing | `Now Playing` menu | Back to list | Follows `Hold Menu` | Scroll lyrics | Prev / next (hold: seek) | Play/pause (hold: sleep) |
| **Podcast / Audiobook** | Scrub | Spoken-word `Now Playing` menu | Back | Follows `Hold Menu` | Volume | Timed skip if `Podcast Skip` on (hold: seek) | Play/pause (hold: sleep) |
| **Playing Queue** | Jump to track | `Queue Options` | Back to Now Playing | Follows `Hold Menu` | Scroll | — | Play/pause (hold: sleep) |
| **Search (Ribbon)** | Type char / `Clear` / `Done` | Jump to Results | Exit Search | Follows `Hold Menu` | Pick character | `\|<<`: backspace; `>>\|`: space | Play/pause (hold: sleep) |
| **Search (Results)** | Open / play match | `Options` on match | Back to Ribbon | Follows `Hold Menu` | Scroll matches | Prev / next track | Play/pause (hold: sleep) |
| **Stopwatch** | Start / Lap | Reset (when paused) | Exit (runs in background) | Follows `Hold Menu` | Scroll laps | Reset (when paused) | Start/Pause (hold: sleep) |
| **Screen Lock** | Confirm digit | — | Previous digit | — | Dial `0–9` | `\|<<`: previous digit | Hold: sleep |
| **Screensaver** | Wake screen (`Hold` off; sliding `Hold` off also wakes) | Wake screen | Wake screen | Wake screen | Wake screen | Wake screen | Wake screen |

### 9.2 Settings Menu Map

**Top-Level `Settings` (12 Rows)**

| # | Row | Options / Submenu | Default | Section |
| ---: | --- | --- | --- | --- |
| 1 | `About` | Version `1.4.1 Plus`, storage, and `Battery` % (when header `Battery %` is `Off`) | — | [1.1](#11-overview-and-supported-models), [8.1](#81-battery-percentage) |
| 2 | `Main Menu` | `Hold Menu` (`Home`, `Light`), 25 item switches, `Reset Main Menu` | `Home` / Stock items | [1.2](#12-click-wheel-long-press-menus-and-hold-menu), [7.1](#71-main-menu-customization) |
| 3 | `Shuffle` | `Off`, `Songs`, `Albums` | `Off` | [2.3](#23-now-playing-action-menu), [2.6](#26-skip-when-shuffling) |
| 4 | `Repeat` | `Off`, `One`, `All` | `Off` | [2.3](#23-now-playing-action-menu) |
| 5 | `Sound` | Opens `Sound` submenu (8 rows) | — | [Ch. 5](#chapter-5-sound-equalizer-and-headphones) |
| 6 | `Display` | Opens `Display` submenu (10 rows) | — | [1.3](#13-menu-text-scrolling), [2.1](#21-three-line-now-playing-layout), [7.7](#77-screensaver) |
| 7 | `Playback` | Opens `Playback` submenu (2 rows) | — | [6.3](#63-podcast-and-audiobook-action-menus), [6.5](#65-timed-skip-intervals-podcast-skip) |
| 8 | `Date & Time` | Time zone, date/time, `12`/`24-hour` format, `Time in Title` | Stock | — |
| 9 | `Contacts` | `Sort`, `Display` | Stock | — |
| 10 | `Language` | `English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`, + stock languages | — | [1.4](#14-languages) |
| 11 | `Legal` | Legal notices | — | — |
| 12 | `Reset All Settings` | `Cancel`, `Reset` | — | [8.2](#82-reset-all-settings) |

**`Settings → Sound` (8 Rows)**

| # | Row | Options | Default | Section |
| ---: | --- | --- | --- | --- |
| 1 | `Volume Limit` | Volume ceiling slider | No limit | [5.3](#53-volume-limit-and-eu-volume-cap) |
| 2 | `EU Volume Cap` | `On`, `Off` | Regional factory flag | [5.3](#53-volume-limit-and-eu-volume-cap) |
| 3 | `EQ` | `Preset` (`Presets`: `Off`, `Rock`, `Acoustic`, `Jazz`, `Classical`, `Electronic`, `Bass Booster`, `Vocal Booster`, `Treble Booster` + `Custom`), `Bass`, `Treble`, `Mode` (`Adaptive`, `130 Hz`, `200 Hz`), `Treble Freq` (`8`/`4`/`10 kHz`), `Reset Flat (0 dB)` | `Off` | [5.1](#51-equalizer-and-presets) |
| 4 | `Audio Output` | `IEM Curve`, `Mono Mix`, `Balance`, `Reset Default` | `Off` / `Off` / `Center` | [5.2](#52-iem-volume-curve-mono-mix-and-balance) |
| 5 | `Sound Check` | `On`, `Off` | Stock | [5.3](#53-volume-limit-and-eu-volume-cap) |
| 6 | `Jack Mode` | `Pause`, `Resume`, `Off` | `Pause` | [5.4](#54-headphone-jack-mode) |
| 7 | `BT Adapter` **`[Experimental]`** | `Pin 18 (3.3V)` (`On`/`Off`), `Wheel Vol` (`On`/`Off`) | `Off` / `Off` | [5.5](#55-30-pin-bluetooth-adapters-experimental) |
| 8 | `Clicker` | `Off`, `Speaker`, `Headphones`, `Both` | Stock | — |

**`Settings → Display` (10 Rows)**

| # | Row | Options | Default | Section |
| ---: | --- | --- | --- | --- |
| 1 | `Backlight Timer` | `Off`, `2`/`5`/`10`/`20 Seconds`, `Always On` | Stock | — |
| 2 | `Screensaver` | `Timer` (`Off`, `15s`, `30s`, `1m`), `Style` (`Classic`, `Plus`) | `Off` / `Classic` | [7.7](#77-screensaver) |
| 3 | `Alarm Backlight` | `On`, `Off` | `On` | [7.4](#74-alarms) |
| 4 | `Contrast` | Contrast slider | Stock | — |
| 5 | `Battery %` | `On`, `Off` | `Off` | [8.1](#81-battery-percentage) |
| 6 | `Now Playing` | `3 Lines`, `2 Lines` | `3 Lines` | [2.1](#21-three-line-now-playing-layout) |
| 7 | `Lyrics` | `On`, `Off` | `On` | [2.5](#25-embedded-lyrics) |
| 8 | `Artist Albums` | `Title`, `Year+`, `Year-` | `Title` | [4.2](#42-sorting-albums-by-year-or-title) |
| 9 | `Album Sort` | `Title`, `Year+`, `Year-` | `Title` | [4.2](#42-sorting-albums-by-year-or-title) |
| 10 | `Text Speed` | `Normal`, `Slow`, `Fast`, `Faster`, `Off` | `Normal` | [1.3](#13-menu-text-scrolling) |

**`Settings → Playback` (2 Rows)**

| # | Row | Options | Default | Section |
| ---: | --- | --- | --- | --- |
| 1 | `Audiobooks` | `Slower`, `Normal`, `Faster` | `Normal` | [6.3](#63-podcast-and-audiobook-action-menus) |
| 2 | `Podcast Skip` | `Skip Back` & `Skip Forward`: `Off`, `10s`, `15s`, `30s`, `60s` | `Off` / `Off` | [6.5](#65-timed-skip-intervals-podcast-skip) |

### 9.3 Module Index (For Custom Builds)

Default `--features` build flags in `scripts/build_enhanced_141.py`:

| # | Flag | Origin | Section | Summary |
| ---: | --- | --- | --- | --- |
| 1 | `album_view` | miniwithAlbumV2-2G + Pixo Plus | [2.1](#21-three-line-now-playing-layout) | Three-line Now Playing layout (`3 Lines` / `2 Lines` toggle) |
| 2 | `gapless` | ipod-enhanced (4G) | [2.2](#22-gapless-playback) | Gapless ALAC, AAC, and LAME-tagged MP3 playback |
| 3 | `menu_scroll` | ipod-enhanced (4G) | [1.3](#13-menu-text-scrolling) | Horizontal text scrolling on highlighted menu rows (`Text Speed`) |
| 4 | `artists_comp` | ipod-enhanced (4G) | [4.3](#43-filtering-compilation-artists) | Hides compilation-only artists from `Music → Artists` |
| 5 | `hold_menu` | ipod-enhanced (4G) + Pixo Plus | [1.2](#12-click-wheel-long-press-menus-and-hold-menu) | `Hold Menu` (`Home` / `Light`) shortcut |
| 6 | `volume_limit` | ipod-enhanced (4G) + Pixo Plus | [5.3](#53-volume-limit-and-eu-volume-cap) | Hardware `Volume Limit` ceiling and `EU Volume Cap` toggle |
| 7 | `perf_fixes` | ipod-enhanced (4G) | [8.3](#83-display-and-wheel-fixes) | Wheel queue recovery, faster playlist cache, and `1.4.1 Plus` label |
| 8 | `np_actions` | ipod-enhanced (4G) | [2.3](#23-now-playing-action-menu) | Hold-Select action menu on Music Now Playing |
| 9 | `sleep_shortcut` | ipod-enhanced (4G) | [2.3](#23-now-playing-action-menu) | `Sleep Timer` shortcut in Now Playing action menus |
| 10 | `otg_actions` | ipod-enhanced (4G) | [3.4](#34-on-the-go-playlist-behavior) | Context-aware Add / Remove On-The-Go options |
| 11 | `letters_scroll` | ipod-enhanced (4G) | [4.1](#41-fast-az-quick-scroll) | Fast-spin A–Z letter jump overlay |
| 12 | `disc_headings` | ipod-enhanced (4G) | [4.4](#44-multi-disc-headings) | Inline `Disc 1` / `Disc 2` headings in multi-disc albums |
| 13 | `scroll_hotpaths` | ipod-enhanced (4G) | [8.3](#83-display-and-wheel-fixes) | Faster list indexing on large libraries |
| 14 | `lcd_serialization` | ipod-enhanced (4G) | [8.3](#83-display-and-wheel-fixes) | Prevents LCD drawing glitches across sleep, wake, and alarms |
| 15 | `timer_recovery` | ipod-enhanced (4G) | [7.4](#74-alarms) | Keeps Clock and Pomodoro timers responsive across wake transitions |
| 16 | `alarm_light` | ipod-enhanced (4G) | [7.4](#74-alarms) | `Alarm Backlight` setting |
| 17 | `alarm_pattern` | ipod-enhanced (4G) | [7.4](#74-alarms) | Paired alarm beep pattern with synced backlight pulses |
| 18 | `pomodoro` | ipod-enhanced (4G) | [7.3](#73-pomodoro-timer) | 25/5/15-minute background Pomodoro timer |
| 19 | `clock_shortcuts` | ipod-enhanced (4G) | [7.1](#71-main-menu-customization) | Main Menu pins for Alarm, Sleep Timer, Date & Time, and Pomodoro |
| 20 | `media_filter` | Pixo Plus | [6.1](#61-separate-spoken-word-menus) | Separates Podcasts and Audiobooks from music menus |
| 21 | `media_actions` | Pixo Plus | [6.3](#63-podcast-and-audiobook-action-menus) | Hold-Select action menus for Podcasts and Audiobooks |
| 22 | `skip_guard` | Pixo Plus | [6.5](#65-timed-skip-intervals-podcast-skip) | Timed `Skip Back` / `Skip Forward` for Podcasts and Audiobooks |
| 23 | `about_battery` | Pixo Plus | [8.1](#81-battery-percentage) | Battery percentage row in `Settings → About` |
| 24 | `play_next` | Pixo Plus | [3.1](#31-queueing-songs-play-next-and-play-last) | `Play Next` and `Play Last` on song rows |
| 25 | `queue_actions` | Pixo Plus | [3.2](#32-queueing-albums-play-album-next-and-play-album-last) | `Play Album Next` and `Play Album Last` on album rows |
| 26 | `browse_actions` | Pixo Plus | [4.5](#45-jumping-to-an-album-or-artist) | `Browse Album` and `Browse Artist` shortcuts |
| 27 | `header_battery` | Pixo Plus | [8.1](#81-battery-percentage) | Live `Battery %` readout in the top-right status bar |
| 28 | `sleep_eot` | Pixo Plus | [7.2](#72-end-of-track-sleep-timer) | `End of Track` sleep timer option |
| 29 | `media_restart` | Pixo Plus | [6.4](#64-start-over) | `Start Over` option for Podcasts and Audiobooks |
| 30 | `jack_resume` | Pixo Plus | [5.4](#54-headphone-jack-mode) | `Jack Mode` (`Pause` / `Resume` / `Off`) on 1G and 2G |
| 31 | `np_spoken_meta` | Pixo Plus | [6.2](#62-chapters-and-release-dates-on-now-playing) | Podcast release dates and live Audiobook chapter titles |
| 32 | `hw_tone` | Pixo Plus | [5.1](#51-equalizer-and-presets) | Non-clipping coprocessor `EQ` with presets and Bass/Treble shelves |
| 33 | `artist_chrono` | Pixo Plus | [4.2](#42-sorting-albums-by-year-or-title) | `Title` / `Year+` / `Year-` sorting for `Artist Albums` and `Album Sort` |
| 34 | `browse_backstack` | Pixo Plus | [4.5](#45-jumping-to-an-album-or-artist) | Returns to your previous list and row on `MENU` after a browse jump |
| 35 | `up_next` | Pixo Plus | [3.3](#33-the-playing-queue-screen) | `Playing Queue` viewer and `Queue Options` |
| 36 | `smart_scrobble` | Pixo Plus | [2.4](#24-smart-scrobble-play-counts) | Listening-time-based play counts |
| 37 | `iem_audio` | Pixo Plus | [5.2](#52-iem-volume-curve-mono-mix-and-balance) | `IEM Curve`, `Mono Mix`, and `Balance` |
| 38 | `playlist_actions` | Pixo Plus | [3.5](#35-queueing-playlists) | Hold-Select `Options` menu on playlists |
| 39 | `bt_accessory` | Pixo Plus `[Experimental]` | [5.5](#55-30-pin-bluetooth-adapters-experimental) | 30-pin dock Pin 18 `3.3V` power and `Wheel Vol` Line-Out control |
| 40 | `i18n` | Pixo Plus | [1.4](#14-languages) | `English`, `Español`, `Deutsch`, `Français`, `Italiano`, and `Português` UI |
| 41 | `skip_shuffle` | Pixo Plus | [2.6](#26-skip-when-shuffling) | Honors *Skip when shuffling* tags during `Shuffle Songs` |
| 42 | `stopwatch` | Pixo Plus | [7.5](#75-stopwatch) | `Extras → Stopwatch` with 64 laps and background timing |
| 43 | `screen_lock` | Pixo Plus | [7.6](#76-screen-lock) | `Extras → Screen Lock` 4-digit combination lock |
| 44 | `lyrics` | Pixo Plus | [2.5](#25-embedded-lyrics) | Synced `.lrc` and plain-text embedded lyrics on Now Playing |
| 45 | `search` | Pixo Plus | [4.6](#46-library-search-music--search) | `Music → Search` across Artists, Albums, and Songs |
| 46 | `screensaver` | Pixo Plus | [7.7](#77-screensaver) | Idle `Screensaver` (`Classic` and `Plus` styles) |
| 47 | `settings_submenus` | Pixo Plus | [9.2](#92-settings-menu-map) | Groups `Settings` into `Sound`, `Display`, and `Playback` submenus |
