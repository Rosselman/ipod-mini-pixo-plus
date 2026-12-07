# Release v1.1.0 — Pixo OS 1.4.1 Plus (iPod mini 2G)

## English

40 enhancements (`39` hardware-QA-passed + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `5` full UI languages for Apple's `1.4.1` firmware on the iPod mini 2nd Generation (`PP5022`, `A1051`).

### Assets
| Asset | SHA-256 |
|---|---|
| `pixo141plus-v1.1.0.ipepatch` | `4b26150b24367b0b8a9a87eac241f73719e7213eaaea54bdec6abdc715f1b267` |
| `apply_patch.py` | attach `scripts/apply_patch.py` (stdlib-only Python 3.9+) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | one-click apps built by the *Build patcher executables* workflow (no Python needed) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | guided "Flash my iPod" app (needs Rockbox `ipodpatcher` beside it) |

No install at all: use the in-browser patcher at https://rosselman.github.io/ipod-mini-pixo-plus/web/ (runs locally).

Contains no Apple ROM bytes. Bring your own stock firmware.

### Expected results
| Output | SHA-256 |
|---|---|
| Patched MacPod `mdfw` (32 MiB, from stock) | `8ff3f64e7fd80fdbafe708b3776c57b8b97defad08fa35b01eaaa2a88f75ebeb` |
| Patched `osos` (`3,615,164` B), any input | `20bbd69280226c235d6b3c268d1475483aa0229dc5ff233bb73ce971bb5eea6f` |
| Compiled ELF (`enhanced_141.elf`) | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |

### What's New in v1.1.0
- **5 Full UI Languages (`i18n`):** Added full **Deutsch**, **Français**, and **Italiano** localizations alongside **English** and **Español** (`94` localized UI keys / `376` translated strings, `0` missing glyphs), with automatic English fallback across the remaining `14` stock language bundles.
- **Configurable Display & Marquee Options (`album_view` / `menu_scroll`):** Added a live **`Settings → Now Playing`** toggle between **`3 Lines`** (`Title`, `Artist`, `Album` / Podcast Date — default) and classic stock **`2 Lines`** (`Title`, `Artist`), preserving header `Ch. X of Y` badges in both layouts; and **`Settings → Menu Scroll`** 5-mode speed cycle (`Normal` [default], `Slow` [`4 px` smooth step matching stock Now Playing], `Fast`, `Faster`, and `Off` [stock static `...` truncation]).
- **Playlist Hold-Select Action Menu (`playlist_actions`):** Holding Select on a playlist row in `Music → Playlists` opens `Options` (`Play Next`, `Play Last`, `Add to On-The-Go`), or a 2-row sheet (`Play Next`, `Play Last`) on a populated active `On-The-Go` playlist, safely ignoring empty playlists and evaluating Smart Playlists live.
- **Main Menu `Hold MENU` Backlight Toggle (`hold_menu`):** Holding `MENU` on any deeper screen still jumps straight to the Main Menu (and clears any active `Browse` detour); holding `MENU` **while already on the Main Menu** toggles the LCD backlight `On` or `Off`.
- **Headphone Jack Reliability (`jack_resume`):** Responsive `60 ms` unplug pause, `280 ms` plug-in settle, active scrub commit on unplug, and self-healing GPIO state reconciliation.
- **30-Pin Bluetooth Adapter Support — `[Experimental]` (`bt_accessory`):** New `Settings → BT Adapter` menu (`Pin 18 (3.3V)` and `Wheel Vol`, both default `Off`; summary `Off` / `3.3V` / `Vol` / `On`). Targets unauthenticated Pin-18-powered 30-pin Bluetooth transmitters (such as WyMod AeroStream V1/V2 and generic battery-less A2DP dongles, **not** Apple MFi handshake-locked adapters like Kokkia), shuts Pin 18 down to `0 µA` in deep sleep (both manual/timed sleep and 2-minute idle auto-sleep), applies `Wheel Vol` digital Line-Out control strictly when 3.5 mm headphones are unplugged (`0 dB` bit-exact when `Off`, never boosting above `0 dBFS`, respecting `Volume Limit` and `IEM Curve`), and supports Lingo `0x02` Simple Remote (`Play/Pause/Next/Prev`) over dock serial. **This feature has not yet been tested on physical Bluetooth dongle hardware — community feedback and bug reports via GitHub Issues are welcome.**

### Highlights (from v1.0.0)
- Sample-accurate gapless AAC / MP3 / ALAC with CF / SD / Microdrive pre-wake.
- Hardware tone (Bass/Treble biquad on the COP), IEM curve, balance, mono, volume limit.
- Play Next / Play Last, live `Playing Queue`, View Album / View Artist detours with exact restore.
- Podcast / Audiobook separation, chapters, skip guard, Start Over, smart scrobble.
- Calibrated battery % in the header, `End of Track` sleep, Pomodoro.

### Easiest install (no dump, no `ipodpatcher`)
1. Download Apple's original `iPod_7.1.4.1.ipsw` from Apple ([link](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw), SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`).
2. Patch it with the [browser patcher](https://rosselman.github.io/ipod-mini-pixo-plus/web/) or a patcher app from the assets.
3. In iTunes/Finder, Option-click (Mac) / Shift-click (Windows) **Update** (keeps music) or **Restore** (erases) and pick the patched `.ipsw`.

No iTunes? Use the `pixo141plus-flasher-*` app (needs Rockbox `ipodpatcher` beside it; run as admin/`sudo`). The apps are not code-signed, so macOS/Windows may warn on first launch.

### Quick flash (classic)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; keep this backup
python3 apply_patch.py pixo141plus-v1.1.0.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Supports MacPod, WinPod (`41,094,144` B), compact `!ATA`, `.ipsw` and raw `osos` (`-rb` / `-wb`). Charge ≥ 50% and keep the iPod connected. See [README.md](README.md).

---

## Español

40 mejoras (`39` aprobadas en pruebas de hardware + `1` módulo `[Experimental]` para adaptador Bluetooth de 30 patillas) en `5` idiomas completos de interfaz para el firmware `1.4.1` de Apple en el iPod mini 2.ª generación (`PP5022`, `A1051`).

### Archivos
| Archivo | SHA-256 |
|---|---|
| `pixo141plus-v1.1.0.ipepatch` | `4b26150b24367b0b8a9a87eac241f73719e7213eaaea54bdec6abdc715f1b267` |
| `apply_patch.py` | adjuntar `scripts/apply_patch.py` (Python 3.9+, solo biblioteca estándar) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | aplicaciones de un clic generadas por el workflow *Build patcher executables* (sin Python) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | app guiada «Flash my iPod» (requiere `ipodpatcher` de Rockbox al lado) |

Sin instalar nada: usá el parcheador en el navegador https://rosselman.github.io/ipod-mini-pixo-plus/web/ (se ejecuta localmente).

No contiene bytes de ROM de Apple. Usá tu propio firmware original.

### Resultados esperados
| Salida | SHA-256 |
|---|---|
| `mdfw` MacPod parcheado (32 MiB, desde original) | `8ff3f64e7fd80fdbafe708b3776c57b8b97defad08fa35b01eaaa2a88f75ebeb` |
| `osos` parcheado (`3.615.164` B), cualquier entrada | `20bbd69280226c235d6b3c268d1475483aa0229dc5ff233bb73ce971bb5eea6f` |
| ELF compilado (`enhanced_141.elf`) | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |

### Novedades en v1.1.0
- **5 idiomas completos de interfaz (`i18n`):** se agregan **Deutsch**, **Français** e **Italiano** completos junto a **English** y **Español** (`94` claves localizadas / `376` cadenas traducidas, `0` glifos faltantes), con respaldo automático en inglés para los `14` paquetes de idioma restantes de fábrica.
- **Opciones configurables de pantalla y desplazamiento (`album_view` / `menu_scroll`):** nuevo selector en vivo **`Ajustes → Ahora suena`** entre **`3 lín.`** (`Título`, `Artista`, `Álbum` / fecha de podcast — por defecto) y **`2 lín.`** clásico de fábrica (`Título`, `Artista`), conservando los contadores `Cap. X de Y` en el encabezado en ambos diseños; y ciclo de 5 modos en **`Ajustes → Desplaz.`** (`Normal` [por defecto], `Lento` [paso suave de `4 px` al ritmo de Ahora suena de fábrica], `Rápido`, `Rápido+` y `No` [recorte estático con `...` de fábrica]).
- **Menú de acciones al mantener Select en Listas (`playlist_actions`):** mantener pulsado el botón central sobre una lista en `Música → Listas reprod.` abre `Opciones` (`A continuación`, `Al final`, `Añadir a On-The-Go`), o una hoja de 2 filas (`A continuación`, `Al final`) sobre una lista `On-The-Go` activa con pistas; ignora listas vacías de forma segura y evalúa listas inteligentes en vivo.
- **Alternar luz de fondo con `Hold MENU` en el menú principal (`hold_menu`):** mantener `MENU` desde cualquier pantalla más profunda sigue saltando al menú principal (y borra cualquier desvío de `Ver álbum`/`Ver artista`); mantener `MENU` **estando ya en el menú principal** enciende o apaga la luz de fondo del LCD.
- **Fiabilidad del conector de auriculares (`jack_resume`):** pausa rápida de `60 ms` al desconectar, estabilización de `280 ms` al conectar, confirmación del desplazamiento activo al desconectar y reconciliación autorreparable del estado GPIO.
- **Compatibilidad con adaptadores Bluetooth de 30 patillas — `[Experimental]` (`bt_accessory`):** nuevo menú `Ajustes → Adaptador BT` (`Pin 18 (3.3V)` y `Vol. rueda`, ambos en `No` por defecto; resumen `No` / `3.3V` / `Vol` / `Sí`). Está pensado para transmisores Bluetooth de 30 patillas sin batería ni autenticación alimentados por el Pin 18 (como WyMod AeroStream V1/V2 y dongles A2DP genéricos, **no** adaptadores con chip MFi de Apple como Kokkia); apaga el Pin 18 a `0 µA` en reposo profundo (tanto en reposo manual/temporizado como en el reposo automático tras 2 minutos de inactividad), aplica el volumen digital `Vol. rueda` en Line-Out únicamente cuando los auriculares de 3,5 mm están desconectados (`0 dB` bit a bit en `No`, nunca refuerza por encima de `0 dBFS` y respeta `Límite de volumen` y `Curva IEM`), y admite Simple Remote Lingo `0x02` (`Play/Pause/Next/Prev`) por el puerto serie del dock. **Esta función todavía no se ha probado en hardware físico de dongle Bluetooth: agradecemos los comentarios y reportes de errores mediante GitHub Issues.**

### Destacados (desde v1.0.0)
- Gapless exacto AAC / MP3 / ALAC con pre-activación de CF / SD / Microdrive.
- Tono por hardware (biquad de graves/agudos en el COP), curva IEM, balance, mono, límite de volumen.
- Play Next / Play Last, `Cola actual` en vivo, desvíos Ver álbum / Ver artista con restauración exacta.
- Separación de Podcasts / Audiolibros, capítulos, skip guard, Desde el inicio, scrobble inteligente.
- % de batería calibrado en el encabezado, sueño `Fin de canción`, Pomodoro.

### Instalación más fácil (sin volcado ni `ipodpatcher`)
1. Descargá el `iPod_7.1.4.1.ipsw` original de Apple ([enlace](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw), SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`).
2. Parchealo con el [parcheador en el navegador](https://rosselman.github.io/ipod-mini-pixo-plus/web/) o una app parcheadora de los archivos.
3. En iTunes/Finder, Option+clic (Mac) / Shift+clic (Windows) en **Actualizar** (conserva la música) o **Restaurar** (borra) y elegí el `.ipsw` parcheado.

¿Sin iTunes? Usá la app `pixo141plus-flasher-*` (necesita `ipodpatcher` de Rockbox al lado; ejecutala como administrador/`sudo`). Las apps no están firmadas, así que macOS/Windows pueden mostrar una advertencia la primera vez.

### Flasheo rápido (clásico)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; guardá este respaldo
python3 apply_patch.py pixo141plus-v1.1.0.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Soporta MacPod, WinPod (`41.094.144` B), `!ATA` compacto, `.ipsw` y `osos` crudo (`-rb` / `-wb`). Batería ≥ 50% y iPod conectado durante la escritura. Ver [README.es.md](README.es.md).
