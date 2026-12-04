# Release v1.0.0 — Pixo OS 1.4.1 Plus (iPod mini 2G)

## English

First public release: 38 hardware-QA-passed enhancements for Apple's `1.4.1` firmware on the iPod mini 2nd Generation (`PP5022`, `A1051`).

### Assets
| Asset | SHA-256 |
|---|---|
| `pixo141plus-v1.0.0.ipepatch` | `dd78d8d029616464fc8bc6da748979526329ad09b247079bc33f6f74e862d71e` |
| `apply_patch.py` | attach `scripts/apply_patch.py` (stdlib-only Python 3.9+) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | one-click apps built by the *Build patcher executables* workflow (no Python needed) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | guided "Flash my iPod" app (needs Rockbox `ipodpatcher` beside it) |

No install at all: use the in-browser patcher at https://rosselman.github.io/ipod-mini-pixo-plus/web/ (runs locally).

Contains no Apple ROM bytes. Bring your own stock firmware.

### Expected results
| Output | SHA-256 |
|---|---|
| Patched MacPod `mdfw` (32 MiB, from stock) | `112a618c1ea1a1d891dbdb976b9ec5c486168d71f2b04285514b1009de02a021` |
| Patched `osos` (`3,584,832` B), any input | `3dda370209092ebcccc3ebe12d867005600939a44187c22e872d7121df695459` |

### Highlights
- Sample-accurate gapless AAC / MP3 / ALAC with CF / SD / Microdrive pre-wake.
- Hardware tone (Bass/Treble biquad on the COP), IEM curve, balance, mono, volume limit.
- Play Next / Play Last, live `Playing Queue`, View Album / View Artist detours with exact restore.
- Podcast / Audiobook separation, chapters, skip guard, Start Over, smart scrobble.
- Calibrated battery % in the header, `End of Track` sleep, Pomodoro, `esES` localization.

### Easiest install (no dump, no `ipodpatcher`)
1. Download Apple's original `iPod_7.1.4.1.ipsw` from Apple ([link](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw), SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`).
2. Patch it with the [browser patcher](https://rosselman.github.io/ipod-mini-pixo-plus/web/) or a patcher app from the assets.
3. In iTunes/Finder, Option-click (Mac) / Shift-click (Windows) **Update** (keeps music) or **Restore** (erases) and pick the patched `.ipsw`.

No iTunes? Use the `pixo141plus-flasher-*` app (needs Rockbox `ipodpatcher` beside it; run as admin/`sudo`). The apps are not code-signed, so macOS/Windows may warn on first launch.

### Quick flash (classic)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; keep this backup
python3 apply_patch.py pixo141plus-v1.0.0.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Supports MacPod, WinPod (`41,094,144` B), compact `!ATA`, `.ipsw` and raw `osos` (`-rb` / `-wb`). Charge ≥ 50% and keep the iPod connected. See [README.md](README.md).

## Español

Primera versión pública: 38 mejoras aprobadas en pruebas de hardware para el firmware `1.4.1` de Apple en el iPod mini 2.ª generación (`PP5022`, `A1051`).

### Archivos
| Archivo | SHA-256 |
|---|---|
| `pixo141plus-v1.0.0.ipepatch` | `dd78d8d029616464fc8bc6da748979526329ad09b247079bc33f6f74e862d71e` |
| `apply_patch.py` | adjuntar `scripts/apply_patch.py` (Python 3.9+, solo biblioteca estándar) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | aplicaciones de un clic generadas por el workflow *Build patcher executables* (sin Python) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | app guiada «Flash my iPod» (requiere `ipodpatcher` de Rockbox al lado) |

Sin instalar nada: usá el parcheador en el navegador https://rosselman.github.io/ipod-mini-pixo-plus/web/ (se ejecuta localmente).

No contiene bytes de ROM de Apple. Usá tu propio firmware original.

### Resultados esperados
| Salida | SHA-256 |
|---|---|
| `mdfw` MacPod parcheado (32 MiB, desde original) | `112a618c1ea1a1d891dbdb976b9ec5c486168d71f2b04285514b1009de02a021` |
| `osos` parcheado (`3.584.832` B), cualquier entrada | `3dda370209092ebcccc3ebe12d867005600939a44187c22e872d7121df695459` |

### Destacados
- Gapless exacto AAC / MP3 / ALAC con pre-activación de CF / SD / Microdrive.
- Tono por hardware (biquad de graves/agudos en el COP), curva IEM, balance, mono, límite de volumen.
- Play Next / Play Last, `Playing Queue` en vivo, desvíos View Album / View Artist con restauración exacta.
- Separación de Podcasts / Audiolibros, capítulos, skip guard, Start Over, scrobble inteligente.
- % de batería calibrado en el encabezado, sueño `End of Track`, Pomodoro, localización `esES`.

### Instalación más fácil (sin volcado ni `ipodpatcher`)
1. Descargá el `iPod_7.1.4.1.ipsw` original de Apple ([enlace](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw), SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`).
2. Parchealo con el [parcheador en el navegador](https://rosselman.github.io/ipod-mini-pixo-plus/web/) o una app parcheadora de los archivos.
3. En iTunes/Finder, Option+clic (Mac) / Shift+clic (Windows) en **Actualizar** (conserva la música) o **Restaurar** (borra) y elegí el `.ipsw` parcheado.

¿Sin iTunes? Usá la app `pixo141plus-flasher-*` (necesita `ipodpatcher` de Rockbox al lado; ejecutala como administrador/`sudo`). Las apps no están firmadas, así que macOS/Windows pueden mostrar una advertencia la primera vez.

### Flasheo rápido (clásico)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; guardá este respaldo
python3 apply_patch.py pixo141plus-v1.0.0.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Soporta MacPod, WinPod (`41.094.144` B), `!ATA` compacto, `.ipsw` y `osos` crudo (`-rb` / `-wb`). Batería ≥ 50% y iPod conectado durante la escritura. Ver [README.es.md](README.es.md).
