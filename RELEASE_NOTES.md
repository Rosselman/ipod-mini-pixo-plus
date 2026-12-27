# Release v1.4.0 — Pixo Plus (iPod mini 1st & 2nd Gen)

## English

Adds the idle **`Screensaver`** (`Classic` & `Plus` styles), toggleable **`EU Volume Cap`** (`+9 dB` live Wolfson headphone unlock), unified **2-stage headroom-compensated `EQ` + `Presets`** submenu, and hardware-verified manual-skip, rapid-skip, USB Disk Mode, and open-`Lyrics` track-transition stability fixes.

`47` enhancements (`46` core features + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `6` full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`) for Apple's `1.4.1` firmware on both **iPod mini 2nd Gen** (`PP5022`, Hardware-Tested) and **iPod mini 1st Gen** (`PP5020`, `[Experimental / Community Hardware Testing]`).

### Assets
| Asset | SHA-256 / Notes |
|---|---|
| `pixo-plus-v1.4.0-mini2g.ipepatch` (`108,726` B) | `5b56ed95642cfe5a394f42bfed0f32acb805e177b25cfdd25e85b2d88a81e93b` |
| `pixo-plus-v1.4.0-mini1g.ipepatch` (`108,813` B) | `f1216dd640efa1abdfcb2eafff7011c5a2c6db40f28f472226ad851788cc199d` |
| `apply_patch.py` | standalone stdlib-only Python 3.9+ patcher (supports `auto`, directory, or explicit `.ipepatch`; accepts legacy `pixo141plus-*`) |
| `pixo-plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | one-click apps auto-detecting 1G vs 2G (no Python needed) |
| `pixo-plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | guided "Flash my iPod" app auto-detecting 1G vs 2G (needs Rockbox `ipodpatcher` beside it) |

No install at all: use the auto-detecting browser patcher at https://rosselman.github.io/ipod-mini-pixo-plus/web/ (runs locally).

Contains no Apple ROM bytes. Bring your own stock firmware.

### Expected results

**iPod mini 2nd Gen (`PP5022`, `2005` — Hardware-Tested):**
| Output | SHA-256 |
|---|---|
| Patched MacPod `mdfw` (32 MiB, from stock) | `53f52ccef6745f3bdaca6fc225558d32f99345ea1e5fc05993980b37b88a635c` |
| Patched `osos` (`3,722,920` B), any 2G input | `fdb8772bb6706cb115c051f701ab89415cb9e893075f18ec65af02e866340079` |
| Compiled ELF (`build/enhanced_141.elf`, `233,384` B) | `b3bb3d898f0f8dd8094c45ae4a077e395686ad7c25b0b50534bc11425533e42f` |

**iPod mini 1st Gen (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Output | SHA-256 |
|---|---|
| Patched `Firmware-3.2.6.1` / `6.2.6.1` (`4,829,184` B) | `b025a787e1a242e911ee888e0c6e2cb29af15b81cfcc25eac7e4e9e4d9f6bbb7` |
| Patched `osos` (`3,723,044` B), any 1G input | `522837fdea07d9463472a735bbdaa84cada5c99e24bc9026cd50f22a9577b402` |
| Compiled ELF (`build/mini1g/enhanced_141.elf`, `233,524` B) | `fc8e511097aec5a74e225aa576e366834f5f7dc6910f67befbf4911cfee47407` |

### What's New in v1.4.0
- **Idle `Screensaver` (`Settings → Display → Screensaver`):** Configurable idle `Timer` (`Off`, `15s`, `30s`, `1m`) and `Style`:
  - **`Classic`:** Anti-aliased `2bpp` `HH:MM` clock with `12h` `AM`/`PM`, mutually exclusive `[ Play | Pause | 14x18 Hold ]` left status slot, and `Battery %: Off` `42x20` battery gauge (with stock-style left-wall lightning bolt & `1 Hz` 4-step charging animation) or `Battery %: On` `XX%` + `10x18` vertical battery / charging bolt / charged plug icon.
  - **`Plus`:** Borderless system-header Play/Pause, Hold, and Battery/`Battery %` status icons rendered at exact system-header coordinates without the divider bar, `HH:MM` clock with `12h` `AM`/`PM`, and live Track Title / Artist (or `YYYY-MM-DD` date when stopped).
  - Includes `1 Hz` dirty-rect suppression for battery savings (`60 s` minute-boundary wakeups on battery power), `Hold` switch pocket lockout & clean `Hold OFF` wake, wake-without-volume-change wheel guard, stationary `Screen Lock` PIN overlay integration, and full USB Disk Mode header restoration.
- **Toggleable `EU Volume Cap` (`Settings → Sound → EU Volume Cap`):** Seeded automatically from `SysCfg`, allowing European iPods to unlock the full `+9 dB` Wolfson analog headphone gain live without restarting while composing orthogonally with `Volume Limit`, `IEM Curve`, and `Balance` and keeping the 30-pin Dock Line Out isolated at fixed `0 dBFS`.
- **Unified 2-Stage Headroom-Compensated `EQ` (`Settings → Sound → EQ`):** 6-row `EQ` menu (`Preset`, `Bass`, `Treble`, `Mode`: `Adaptive` / `130 Hz` / `200 Hz`, `Treble Freq`: `8` / `4` / `10 kHz`, `Reset Flat (0 dB)`) paired with a 9-row `Presets` radio submenu (`Off`, `Rock`, `Acoustic`, `Jazz`, `Classical`, `Electronic`, `Bass Booster`, `Vocal Booster`, `Treble Booster`) + automatic `Custom` state on manual shelf edits, `-0.35 dB` anti-clipping headroom pre-gain, and `64`-frame glitch-free crossfading.
- **Audio, Skip, USB Disk Mode & `Lyrics` Stability Fixes:** Adds a `6`-slot manual-skip unmute cushion, `150 ms` rapid-skip coalescer, `32-bit` VFS + `RETIRED_HEAD` + `1,500 ms` USB Disk Mode deadlock fixes, and live open-`Lyrics` auto-advance / rapid-skip reload (with automatic fallback to `Now Playing` when switching to an untagged track).

### Quick flash (classic)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; keep this backup
python3 apply_patch.py auto stock_mdfw.bin pixo-plus_mdfw.bin
# or pass the matching patch file explicitly:
# python3 apply_patch.py pixo-plus-v1.4.0-mini2g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
# python3 apply_patch.py pixo-plus-v1.4.0-mini1g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
ipodpatcher -w pixo-plus_mdfw.bin
```

---

## Español

Incorpora el **`Salvapantallas`** de inactividad (estilos `Clásico` y `Plus`), el **`Límite vol. UE`** conmutable (desbloqueo en vivo de `+9 dB` en la salida de auriculares Wolfson), el nuevo **`EQ` unificado de 2 etapas con compensación de margen y submenú `Preajustes`**, y mejoras de estabilidad verificadas en hardware para saltos manuales, saltos rápidos, montaje en Disk Mode USB y recarga en vivo de `Letras`.

`47` mejoras (`46` módulos centrales + `1` módulo `[Experimental]` para adaptador Bluetooth de 30 patillas) en `6` idiomas completos de interfaz (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`) para el firmware `1.4.1` de Apple en el **iPod mini 2.ª gen.** (`PP5022`, probado en hardware) y el **iPod mini 1.ª gen.** (`PP5020`, `[Experimental / Pruebas comunitarias en hardware]`).

### Archivos
| Archivo | SHA-256 / Notas |
|---|---|
| `pixo-plus-v1.4.0-mini2g.ipepatch` (`108.726` B) | `5b56ed95642cfe5a394f42bfed0f32acb805e177b25cfdd25e85b2d88a81e93b` |
| `pixo-plus-v1.4.0-mini1g.ipepatch` (`108.813` B) | `f1216dd640efa1abdfcb2eafff7011c5a2c6db40f28f472226ad851788cc199d` |
| `apply_patch.py` | parcheador autónomo en Python 3.9+ solo stdlib (admite `auto`, carpeta, `.ipepatch` explícito y parches heredados `pixo141plus-*`) |
| `pixo-plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | apps de un clic con autodetección 1G/2G (sin Python) |
| `pixo-plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | app guiada «Flash my iPod» con autodetección 1G/2G (requiere `ipodpatcher` de Rockbox al lado) |

### Resultados esperados

**iPod mini 2.ª gen. (`PP5022`, `2005` — Probado en hardware):**
| Salida | SHA-256 |
|---|---|
| `mdfw` MacPod parcheado (32 MiB, desde original) | `53f52ccef6745f3bdaca6fc225558d32f99345ea1e5fc05993980b37b88a635c` |
| `osos` parcheado (`3.722.920` B), cualquier entrada 2G | `fdb8772bb6706cb115c051f701ab89415cb9e893075f18ec65af02e866340079` |
| ELF compilado (`build/enhanced_141.elf`, `233.384` B) | `b3bb3d898f0f8dd8094c45ae4a077e395686ad7c25b0b50534bc11425533e42f` |

**iPod mini 1.ª gen. (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Salida | SHA-256 |
|---|---|
| `Firmware-3.2.6.1` / `6.2.6.1` parcheado (`4.829.184` B) | `b025a787e1a242e911ee888e0c6e2cb29af15b81cfcc25eac7e4e9e4d9f6bbb7` |
| `osos` parcheado (`3.723.044` B), cualquier entrada 1G | `522837fdea07d9463472a735bbdaa84cada5c99e24bc9026cd50f22a9577b402` |
| ELF compilado (`build/mini1g/enhanced_141.elf`, `233.524` B) | `fc8e511097aec5a74e225aa576e366834f5f7dc6910f67befbf4911cfee47407` |

### Novedades en v1.4.0
- **`Salvapantallas` de inactividad (`Ajustes → Pantalla → Salvapantallas`):** `Tiempo` configurable (`Desactivado`, `15s`, `30s`, `1m`) y `Estilo`:
  - **`Clásico`:** Reloj `HH:MM` suavizado de `2 bpp` con indicador `AM`/`PM` en modo 12 h, ranura izquierda mutuamente excluyente `[ Play | Pausa | Candado 14x18 ]`, y medidor horizontal `42x20` con `% batería: No` (con rayo en el borde izquierdo y animación de carga en 4 pasos a `1 Hz`) o `XX%` + icono `10x18` de batería vertical / rayo de carga / enchufe con `% batería: Sí`.
  - **`Plus`:** Iconos de estado Play/Pausa, Hold y Batería/`% batería` en las coordenadas exactas del encabezado del sistema sin barra divisoria, reloj `HH:MM` con `AM`/`PM` en modo 12 h y Título / Artista en vivo (o fecha `AAAA-MM-DD` cuando está detenido).
  - Incluye supresión de repintado a `1 Hz` para ahorrar batería (actualización cada minuto con batería), bloqueo seguro de bolsillo con `Hold` y despertar limpio al desactivar `Hold`, despertar con la rueda sin cambiar el volumen, integración estable sobre `Bloqueo pantalla` y restauración completa del encabezado en Disk Mode USB.
- **`Límite vol. UE` conmutable (`Ajustes → Sonido → Límite vol. UE`):** Inicializado automáticamente desde `SysCfg`; permite desbloquear en vivo los `+9 dB` completos de ganancia analógica Wolfson en unidades europeas sin reiniciar, combinándose de forma ortogonal con `Límite de volumen`, `Curva IEM` y `Balance`, y manteniendo la salida Line-Out del Dock fija a `0 dBFS`.
- **`EQ` unificado de 2 etapas con compensación de margen (`Ajustes → Sonido → EQ`):** Menú `EQ` de 6 filas (`Perfil`, `Graves`, `Agudos`, `Modo`: `Adaptativo` / `130 Hz` / `200 Hz`, `Frec. agudos`: `8` / `4` / `10 kHz`, `Restablecer (0 dB)`) junto con un submenú `Preajustes` de 9 perfiles (`Desactivado`, `Rock`, `Acústica`, `Jazz`, `Clásica`, `Electrónica`, `Refuerzo graves`, `Refuerzo voz`, `Refuerzo agudos`) + estado `Personaliz.` automático al ajustar bandas manualmente, preatenuación antirecorte de `-0,35 dB` y fundido cruzado de `64` muestras sin chasquidos.
- **Correcciones de estabilidad en audio, saltos, Disk Mode USB y `Letras`:** Colchón de desmuteo de `6` ranuras en saltos manuales, agrupador de saltos rápidos de `150 ms`, correcciones VFS de `32 bits` + `RETIRED_HEAD` + `1.500 ms` frente a bloqueos al conectar en Disk Mode USB, y recarga automática con `Letras` abierta durante avance automático o saltos rápidos (con retorno automático a `Ahora suena` en pistas sin letra).

---

# Release v1.3.2 — Pixo Plus (iPod mini 1st & 2nd Gen)

## English

Official **Pixo Plus** rebrand, hot-path CompactFlash/Microdrive speedups, manual song-change audio continuity fixes, global `Albums` chronological sort (`Title` / `Year+` / `Year-`), timed lyrics scrolling and post-sleep persistence, `Now Playing` context menu `6 s` native `MENU`-pop fix, `Music → Search` `"Clear"` button and uniform `A`/`L`/`S` badges, and audited DSP/gapless micro-optimizations.

`46` enhancements (`45` core features + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `6` full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`) for Apple's `1.4.1` firmware on both **iPod mini 2nd Gen** (`PP5022`, Hardware-Tested) and **iPod mini 1st Gen** (`PP5020`, `[Experimental / Community Hardware Testing]`).

### Assets
| Asset | SHA-256 / Notes |
|---|---|
| `pixo-plus-v1.3.2-mini2g.ipepatch` (`98,230` B) | `59a506590f75fd2f54aa24161bd97fb3ce2c535520c7c6315c4697a44f1167c0` |
| `pixo-plus-v1.3.2-mini1g.ipepatch` (`98,333` B) | `c78ec14cc9292b36630e64f513af28a2ca3f74f780d12977ee2f98017fa6dc7c` |
| `apply_patch.py` | standalone stdlib-only Python 3.9+ patcher (supports `auto`, directory, or explicit `.ipepatch`; accepts legacy `pixo141plus-*`) |
| `pixo-plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | one-click apps auto-detecting 1G vs 2G (no Python needed) |
| `pixo-plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | guided "Flash my iPod" app auto-detecting 1G vs 2G (needs Rockbox `ipodpatcher` beside it) |

No install at all: use the auto-detecting browser patcher at https://rosselman.github.io/ipod-mini-pixo-plus/web/ (runs locally).

Contains no Apple ROM bytes. Bring your own stock firmware.

### Expected results

**iPod mini 2nd Gen (`PP5022`, `2005` — Hardware-Tested):**
| Output | SHA-256 |
|---|---|
| Patched MacPod `mdfw` (32 MiB, from stock) | `1792d985c95d37d099f015f6bee001bdf30e0536e9144cdb7134dce7f9a8df87` |
| Patched `osos` (`3,697,464` B), any 2G input | `e67b26714fdb16d6856424342032c3ce078077f42da6a7a09d9e8615a86bf3d9` |
| Compiled ELF (`build/enhanced_141.elf`, `203,472` B) | `dc1bf301b2e20cfb97239dc82536c64f78f0a01f7d544ecca17dacebd511668f` |

**iPod mini 1st Gen (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Output | SHA-256 |
|---|---|
| Patched `Firmware-3.2.6.1` / `6.2.6.1` (`4,803,584` B) | `cd97f05cf6d7bd06341722d242afb5efe85e069fdacab752409f993d5cc7499f` |
| Patched `osos` (`3,697,584` B), any 1G input | `25739f0923e7cc515acc9456f9d8edf342e4fd3593901fd8720d6306d8def18a` |
| Compiled ELF (`build/mini1g/enhanced_141.elf`, `203,592` B) | `e83c2236555722a0404747c692fe875130ae48f0b76b57335128361a5f7445c3` |

### What's New in v1.3.2
- **Official Rebrand to Pixo Plus:** Unified naming across documentation, web flasher, CLI/GUI patchers, CI release executables, and `.ipepatch` bundles (`pixo-plus-v1.3.2-{mini2g,mini1g}.ipepatch`) while maintaining backward compatibility for legacy `pixo141plus-*` patch files.
- **CompactFlash / Microdrive Track-Load & UI Dormancy Speedups:** Added modal dormancy bitmask (`g_active_modal_mask`), switched `Lyrics` VFS tag loading to strictly on-demand (eliminating background VFS seek thrash on track start when Lyrics view is closed), and added `ScriptVM` fast-exit gating.
- **Manual Song-Change Audio Continuity Fix:** Preserves SDRAM `'MFIL'` `TrackCache` buffering on manual track switches (`>>|`, `|<<`, list selection) for large ALAC files on CF-to-SD adapters, syncs `'FILE'` power-management state on natural lookahead fallback, and aborts `FW_EOF_DRAIN` immediately when skipping manually near track end.
- **Global `Albums` Chronological Sort (`Title` / `Year+` / `Year-`):** Added an independent `Settings → Display → Album Sort` 3-way toggle for `Music → Albums` alongside `Artist Albums` (row `0` `"All"` anchored, undated albums last, `A–Z` quick-scroll bypassed in chronological modes).
- **Timed Lyrics Scrolling, Post-Sleep Persistence & `.bss` Packing:** Fixed live `.lrc` / `SYLT` cue auto-scrolling during gapless playback, preserved `Lyrics` view, scroll position, and cache across sleep/wake and `Screen Lock` without cold-disk VFS reads, and saved `252 B` net `.bss` via SoA cue packing.
- **`Now Playing` Context Menu `6 s` Native `MENU`-Pop Fix:** Fixed focused `MenuView` detection across Music, On-The-Go, Podcast, and Audiobook context menus so idle timeout performs the native left-to-right `MENU` slide-back pop and preserves single-`MENU` parent navigation.
- **`Music → Search` `"Clear"` Pill & Uniform `A`/`L`/`S` Badges:** Added dock `"Clear"` action, unified 1-px `'L'` badge stroke weight and dock/results row typography, and fixed Disk Mode visibility state reset.
- **DSP & Gapless Micro-Optimizations + Attribution:** Added an early zero-frame guard in `copy_frames.S` and fast-path / clamp refinements in `hw_tone` and `iem_audio`. Thanks to **`Dimimalinov999`** for the `"Clear"` label PR and audited DSP/memory optimization ideas.

### Quick flash (classic)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; keep this backup
python3 apply_patch.py auto stock_mdfw.bin pixo-plus_mdfw.bin
# or pass the matching patch file explicitly:
# python3 apply_patch.py pixo-plus-v1.3.2-mini2g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
# python3 apply_patch.py pixo-plus-v1.3.2-mini1g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
ipodpatcher -w pixo-plus_mdfw.bin
```

---

## Español

Rebranding oficial a **Pixo Plus**, optimizaciones de carga en CompactFlash / Microdrive y latencia de interfaz, corrección de continuidad de audio en cambios manuales de pista, orden cronológico global para `Música → Álbumes` (`Título` / `Año+` / `Año-`), desplazamiento sincronizado de letras y persistencia tras reposo, corrección del cierre nativo `MENU` tras `6 s` en el menú contextual de `Ahora suena`, botón `"Clear"` (`bor`) e insignias uniformes `A`/`L`/`S` en `Música → Buscar` y microoptimizaciones auditadas en DSP y gapless.

### Archivos
| Archivo | SHA-256 / Notas |
|---|---|
| `pixo-plus-v1.3.2-mini2g.ipepatch` (`98.230` B) | `59a506590f75fd2f54aa24161bd97fb3ce2c535520c7c6315c4697a44f1167c0` |
| `pixo-plus-v1.3.2-mini1g.ipepatch` (`98.333` B) | `c78ec14cc9292b36630e64f513af28a2ca3f74f780d12977ee2f98017fa6dc7c` |
| `apply_patch.py` | parcheador autónomo en Python 3.9+ solo stdlib (admite `auto`, carpeta, `.ipepatch` explícito y parches heredados `pixo141plus-*`) |
| `pixo-plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | apps de un clic con autodetección 1G/2G (sin Python) |
| `pixo-plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | app guiada «Flash my iPod» con autodetección 1G/2G (requiere `ipodpatcher` de Rockbox al lado) |

### Novedades en v1.3.2
- **Rebranding oficial a Pixo Plus:** Nomenclatura unificada en documentación, parcheador web, utilidades CLI/GUI, ejecutables de CI y paquetes `.ipepatch` (`pixo-plus-v1.3.2-{mini2g,mini1g}.ipepatch`), manteniendo compatibilidad con parches heredados `pixo141plus-*`.
- **Aceleración de carga de pista en CF/Microdrive y latencia de UI:** Máscara de inactividad modal (`g_active_modal_mask`), lectura VFS de letras estrictamente bajo demanda (sin accesos innecesarios en segundo plano al iniciar pista) y salida rápida en `ScriptVM`.
- **Continuidad de audio en cambios manuales de pista:** Conserva el caché SDRAM `'MFIL'` en cambios manuales (`>>|`, `|<<`, selección en lista) para ALAC grandes en adaptadores CF-a-SD, sincroniza el estado `'FILE'` al volver de lookahead natural y aborta `FW_EOF_DRAIN` inmediatamente al saltar cerca del final de pista.
- **Orden cronológico global en `Música → Álbumes` (`Título` / `Año+` / `Año-`):** Nueva opción independiente `Ajustes → Pantalla → Orden álb.` junto a `Álbumes art.` (fila `0` «Todo» fija, álbumes sin año al final y omisión automática de saltos `A–Z` en modos cronológicos).
- **Desplazamiento sincronizado de letras, persistencia tras reposo y ahorro de `.bss`:** Corrige el auto-scroll en vivo de `.lrc` / `SYLT` en reproducción gapless, conserva la vista, posición y caché de `Letras` tras reposo y `Bloqueo pantalla` sin releer disco frío, y ahorra `252 B` netos de `.bss` mediante empaquetado SoA.
- **Cierre nativo `MENU` tras `6 s` en menú contextual de `Ahora suena`:** Corrige la detección del `MenuView` enfocado en los menús contextuales de Música, On-The-Go, Podcast y Audiolibro para ejecutar la animación nativa izquierda-a-derecha y conservar el retorno con un solo `MENU`.
- **Botón `"Clear"` (`bor`) e insignias `A`/`L`/`S` uniformes en `Música → Buscar`:** Añade el botón `"Clear"` en la barra, unifica el grosor de trazo de 1 px en la insignia `'L'` y la tipografía de barra/resultados, y corrige el reinicio de visibilidad en Disk Mode.
- **Microoptimizaciones DSP y gapless + Atribución:** Guarda temprana de longitud cero en `copy_frames.S` y refinamientos de ruta rápida en `hw_tone` e `iem_audio`. Gracias a **`Dimimalinov999`** por el PR de la etiqueta `"Clear"` y las ideas auditadas de optimización DSP/memoria.

---

# Release v1.3.0 — Pixo OS 1.4.1 Plus (iPod mini 1st & 2nd Gen)

## English

46 enhancements (`45` core features + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `6` full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`) for Apple's `1.4.1` firmware on both **iPod mini 2nd Gen** (`PP5022`, Hardware-Tested) and **iPod mini 1st Gen** (`PP5020`, `[Experimental / Community Hardware Testing]`).

### Assets
| Asset | SHA-256 / Notes |
|---|---|
| `pixo141plus-v1.3.0-mini2g.ipepatch` (`96,263` B) | `b0cd0286ab4caec64e26ac01a8bc682af4b327d363ebd694c949ac8d24390b79` |
| `pixo141plus-v1.3.0-mini1g.ipepatch` (`96,098` B) | `a6b5dbbdc2d8b719e006aef829665ff748ecfe752395bc005cbc93a619809ce8` |
| `apply_patch.py` | standalone stdlib-only Python 3.9+ patcher (supports `auto`, directory, or explicit `.ipepatch`) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | one-click apps auto-detecting 1G vs 2G (no Python needed) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | guided "Flash my iPod" app auto-detecting 1G vs 2G (needs Rockbox `ipodpatcher` beside it) |

No install at all: use the auto-detecting browser patcher at https://rosselman.github.io/ipod-mini-pixo-plus/web/ (runs locally).

Contains no Apple ROM bytes. Bring your own stock firmware.

### Expected results

**iPod mini 2nd Gen (`PP5022`, `2005` — Hardware-Tested):**
| Output | SHA-256 |
|---|---|
| Patched MacPod `mdfw` (32 MiB, from stock) | `3e38bd26dfab031ae8b2104aa2bbb8bdc2cafb0c4de849b95f6aea0999112b68` |
| Patched `osos` (`3,692,044` B), any 2G input | `28cc0f81bc0a082d27bd2e518d0bd44f4fc382b9d8c639f595110b0205f8ee0c` |
| Compiled ELF (`build/enhanced_141.elf`) | `a166e667aba06e13625128cae34758f5d7c7a2ceafb93958394d58fd8a4a269f` |

**iPod mini 1st Gen (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Output | SHA-256 |
|---|---|
| Patched `Firmware-3.2.6.1` / `6.2.6.1` (`4,797,952` B) | `c87e720b175783ceffd2a0cdc1683efee984408d099aea32985ab7fc94836912` |
| Patched `osos` (`3,692,168` B), any 1G input | `cd967602100355c0a23ba5d270c9bfe307d39b130c75b4b842b6b53dba5db291` |
| Compiled ELF (`build/mini1g/enhanced_141.elf`) | `1f73873a8546bb6e3f86cf817adf447cffd712e1f4b82c09991cceb4c40dfc27` |

### What's New in v1.3.0
- **Embedded `Lyrics` (`lyrics`, `Settings → Display → Lyrics`):** Zero-spin-up Flash `trch` prefetch + bounded (`<= 8 KiB`) on-demand reader for MP4 (`©lyr`), ID3v2.2/2.3/2.4 (`ULT`/`USLT`/`SYLT`), and LRC (`[offset]`, chorus lines, NFD→NFC normalization) with `2.5 s` Now Playing Stars hold preview and scrollable viewer across Mini 2G & 1G.
- **Clean-Room `Music → Search` (`search`):** Zero-I/O UTF-16LE `'strc'` incremental search across Artists, Albums, and Songs with NFD/digram folding, word-prefix priority ranking, `138x91` 2bpp iPod 5.5G / nano 2G-style character bar (`View 0x6123`), stock `10 px` scrollbar and `Text Speed`-aware selected-row marquee in results, direct queue playback or Hold-Select *Play Next*, and optional `Settings → Main Menu` pinning.
- **`Extras → Stopwatch` (`stopwatch`) & `Extras → Screen Lock` (`screen_lock`):** `10 ms` precision stopwatch with 64-lap buffer and background timing, plus a 4-digit PIN tumbler padlock with automatic USB Disk Mode unlock (both pinnable to `Main Menu`).
- **`Settings` Submenus (`settings_submenus`), `Hold Menu` Mode & `Skip When Shuffling`:** Reorganizes `Settings` cleanly into **`Sound`**, **`Display`**, and **`Playback`** submenus; adds `Settings → Main Menu → Hold Menu` (`Home` / `Light`); and honors each track's *Skip when shuffling* flag during shuffled playback (`skip_shuffle`).
- **`Português` 6th Full UI Language:** Full Portuguese localization (all stock UI & date/time resources plus all `46` custom features, verified `0` missing glyphs across all Pixo bitmap fonts) added as a selectable language alongside `English`, `Español`, `Deutsch`, `Français`, and `Italiano`.
- **Gapless MP3/AAC & Overnight-Charge Battery Unplug Fixes:** Fixes MP3/AAC seamless track continuity regressions and resolves the overnight-charge -> unplug empty battery icon bug across both icon mode (`Battery %: Off`) and `Battery %: On`, Disk Mode `ui[0x18A1]` transitions, and deep-sleep charging wake-ups.

### Previous highlights (`v1.2.0` / `v1.1.0` / `v1.0.0`)
- Sample-accurate gapless AAC / MP3 / ALAC with CF / SD / Microdrive pre-wake.
- COP shelving EQ (`Q2.30`), IEM curve (`-79..+6 dB`), 13-step balance, mono, hardware volume limit, `BT Adapter` (`[Experimental]`).
- Play Next / Play Last on songs, albums & playlists (`playlist_actions`), live `Playing Queue`, `View Album`/`View Artist` detours with back-stack restore, chronological artist albums.
- Podcast / Audiobook separation, chapters, skip guard, `Start Over`, `Smart Scrobble`, `Now Playing` (`3 Lines` / `2 Lines`) & 5-speed `Text Speed` toggles, `Hold MENU` Home/backlight toggle, calibrated header/About `1%` battery, `End of Track` sleep, Pomodoro, and 5 UI languages.

### Easiest install (no dump, no `ipodpatcher`)
1. Download Apple's official `1.4.1` IPSW for your iPod mini:
   - **Mini 2G:** [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c7…49ae9`)
   - **Mini 1G Apple `[Experimental]`:** [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (SHA-256 `2fe8d980…5abc2`)
   - **Mini 1G HP `[Experimental]`:** [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (SHA-256 `1db1cd67…ca25b`)
2. Patch it with the [browser patcher](https://rosselman.github.io/ipod-mini-pixo-plus/web/) or `pixo141plus-patcher-*` from the assets (auto-detects 1G vs 2G).
3. In iTunes/Finder, Option-click (Mac) / Shift-click (Windows) **Update** (keeps music) or **Restore** (erases) and pick the patched `.ipsw`.

No iTunes? Use `pixo141plus-flasher-*` (needs Rockbox `ipodpatcher` beside it; run as admin/`sudo`). The apps are not code-signed, so macOS/Windows may warn on first launch.

### Quick flash (classic)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; keep this backup
python3 apply_patch.py auto stock_mdfw.bin pixo_mdfw.bin
# or pass the matching patch file explicitly:
# python3 apply_patch.py pixo141plus-v1.3.0-mini2g.ipepatch stock_mdfw.bin pixo_mdfw.bin
# python3 apply_patch.py pixo141plus-v1.3.0-mini1g.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Supports MacPod, WinPod (`41,094,144` B), compact `!ATA`, Apple/HP `.ipsw` and raw `osos` (`-rb` / `-wb`). Charge ≥ 50% and keep the iPod connected. See [README.md](README.md).

---

## Español

46 mejoras (`45` módulos centrales + `1` módulo `[Experimental]` para adaptador Bluetooth de 30 patillas) en `6` idiomas completos de interfaz (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`) para el firmware `1.4.1` de Apple en el **iPod mini 2.ª gen.** (`PP5022`, probado en hardware) y el **iPod mini 1.ª gen.** (`PP5020`, `[Experimental / Pruebas comunitarias en hardware]`).

### Archivos
| Archivo | SHA-256 / Notas |
|---|---|
| `pixo141plus-v1.3.0-mini2g.ipepatch` (`96.263` B) | `b0cd0286ab4caec64e26ac01a8bc682af4b327d363ebd694c949ac8d24390b79` |
| `pixo141plus-v1.3.0-mini1g.ipepatch` (`96.098` B) | `a6b5dbbdc2d8b719e006aef829665ff748ecfe752395bc005cbc93a619809ce8` |
| `apply_patch.py` | parcheador autónomo en Python 3.9+ solo stdlib (admite `auto`, carpeta o `.ipepatch` explícito) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | apps de un clic con autodetección 1G/2G (sin Python) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | app guiada «Flash my iPod» con autodetección 1G/2G (requiere `ipodpatcher` de Rockbox al lado) |

Sin instalar nada: usá el parcheador en el navegador https://rosselman.github.io/ipod-mini-pixo-plus/web/ (autodetección local).

No contiene bytes de ROM de Apple. Usá tu propio firmware original.

### Resultados esperados

**iPod mini 2.ª gen. (`PP5022`, `2005` — Probado en hardware):**
| Salida | SHA-256 |
|---|---|
| `mdfw` MacPod parcheado (32 MiB, desde original) | `3e38bd26dfab031ae8b2104aa2bbb8bdc2cafb0c4de849b95f6aea0999112b68` |
| `osos` parcheado (`3.692.044` B), cualquier entrada 2G | `28cc0f81bc0a082d27bd2e518d0bd44f4fc382b9d8c639f595110b0205f8ee0c` |
| ELF compilado (`build/enhanced_141.elf`) | `a166e667aba06e13625128cae34758f5d7c7a2ceafb93958394d58fd8a4a269f` |

**iPod mini 1.ª gen. (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Salida | SHA-256 |
|---|---|
| `Firmware-3.2.6.1` / `6.2.6.1` parcheado (`4.797.952` B) | `c87e720b175783ceffd2a0cdc1683efee984408d099aea32985ab7fc94836912` |
| `osos` parcheado (`3.692.168` B), cualquier entrada 1G | `cd967602100355c0a23ba5d270c9bfe307d39b130c75b4b842b6b53dba5db291` |
| ELF compilado (`build/mini1g/enhanced_141.elf`) | `1f73873a8546bb6e3f86cf817adf447cffd712e1f4b82c09991cceb4c40dfc27` |

### Novedades en v1.3.0
- **Letras incrustadas (`lyrics`, `Ajustes → Pantalla → Letras`):** Precarga en Flash sin encender el disco y lector acotado (`<= 8 KiB`) para MP4 (`©lyr`), ID3v2.2/2.3/2.4 (`ULT`/`USLT`/`SYLT`) y LRC (`[offset]`, estribillos, normalización NFD→NFC), accesible manteniendo el botón central en la vista de estrellas de Ahora suena en Mini 2G y 1G.
- **Búsqueda limpia `Música → Buscar` (`search`):** Motor incremental UTF-16LE sobre `'strc'` sin E/S de disco para Artistas, Álbumes y Canciones con plegado NFD/dígrafos, prioridad por prefijo de palabra, barra de caracteres de 2 bpp estilo iPod 5.5G / nano 2G (`Vista 0x6123`), barra de desplazamiento nativa de `10 px` y marquesina según `Vel. texto` en resultados, reproducción inmediata o *Reproducir a continuación* con Hold-Select y opción de anclado en `Ajustes → Menú principal`.
- **`Extras → Cronómetro` (`stopwatch`) y `Extras → Bloqueo pantalla` (`screen_lock`):** Cronómetro de `10 ms` con 64 vueltas y marcha en segundo plano, más candado PIN de 4 dígitos con desbloqueo automático al montar en Disk Mode USB (ambos anclables en `Menú principal`).
- **Submenús en `Ajustes` (`settings_submenus`), modo de `Mantener Menú` y `Omitir al mezclar` (`skip_shuffle`):** Organiza `Ajustes` en **`Sonido`**, **`Pantalla`** y **`Reproducción`**; agrega `Ajustes → Menú principal → Mantener Menú` (`Inicio` / `Luz`); y respeta la marca de omitir al mezclar durante la reproducción aleatoria.
- **6.º idioma completo `Português`:** Traducción portuguesa completa (cadenas y fechas/hora nativas de Apple junto con las `46` mejoras, `0` glifos faltantes en todas las fuentes bitmap) seleccionable junto a `English`, `Español`, `Deutsch`, `Français` e `Italiano`.
- **Correcciones en Gapless MP3/AAC y batería vacía tras carga nocturna:** Corrige la continuidad sin pausas en MP3/AAC y soluciona la lectura vacía tras desenchufar después de cargar toda la noche tanto con porcentaje desactivado (modo icono) como activado, en transiciones Disk Mode y en despertadores tras carga en reposo profundo.

### Destacados anteriores (`v1.2.0` / `v1.1.0` / `v1.0.0`)
- Gapless exacto AAC / MP3 / ALAC con pre-activación de CF / SD / Microdrive.
- EQ shelving en el COP (`Q2.30`), curva IEM (`-79..+6 dB`), balance en 13 pasos, mezcla mono, límite de volumen por hardware, `Adaptador BT` (`[Experimental]`).
- A continuación / Al final en canciones, álbumes y listas (`playlist_actions`), `Cola actual` en vivo, desvíos `Ver álbum`/`Ver artista` con pila de retorno, discografías cronológicas.
- Separación de Podcasts / Audiolibros, capítulos, skip guard, `Desde el inicio`, `Smart Scrobble`, selectores `Ahora suena` (`3 lín.` / `2 lín.`) y `Vel. texto` de 5 velocidades, `Hold MENU` para inicio/luz, batería al `1%` en barra y Acerca de, sueño `Fin de canción`, Pomodoro y 5 idiomas.

### Instalación más fácil (sin volcado ni `ipodpatcher`)
1. Descargá el `.ipsw` oficial `1.4.1` para tu iPod mini:
   - **Mini 2G:** [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c7…49ae9`)
   - **Mini 1G Apple `[Experimental]`:** [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (SHA-256 `2fe8d980…5abc2`)
   - **Mini 1G HP `[Experimental]`:** [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (SHA-256 `1db1cd67…ca25b`)
2. Parchealo con el [parcheador en el navegador](https://rosselman.github.io/ipod-mini-pixo-plus/web/) o `pixo141plus-patcher-*` (detecta 1G vs 2G automáticamente).
3. En iTunes/Finder, Option+clic (Mac) / Shift+clic (Windows) en **Actualizar** (conserva la música) o **Restaurar** (borra) y elegí el `.ipsw` parcheado.

¿Sin iTunes? Usá `pixo141plus-flasher-*` (necesita `ipodpatcher` de Rockbox al lado; ejecutala como administrador/`sudo`). Las apps no están firmadas, así que macOS/Windows pueden mostrar una advertencia la primera vez.

### Flasheo rápido (clásico)
```sh
ipodpatcher -r stock_mdfw.bin                 # Disk Mode; guardá este respaldo
python3 apply_patch.py auto stock_mdfw.bin pixo_mdfw.bin
# o pasá explícitamente el archivo correspondiente:
# python3 apply_patch.py pixo141plus-v1.3.0-mini2g.ipepatch stock_mdfw.bin pixo_mdfw.bin
# python3 apply_patch.py pixo141plus-v1.3.0-mini1g.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Soporta MacPod, WinPod (`41.094.144` B), `!ATA` compacto, `.ipsw` de Apple/HP y `osos` crudo (`-rb` / `-wb`). Batería ≥ 50% y iPod conectado durante la escritura. Ver [README.es.md](README.es.md).
