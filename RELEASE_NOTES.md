# Release v1.2.0 — Pixo OS 1.4.1 Plus (iPod mini 1st & 2nd Gen)

## English

40 enhancements (`39` core features + `1` `[Experimental]` 30-pin Bluetooth adapter module) across `5` full UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`) for Apple's `1.4.1` firmware on both **iPod mini 2nd Gen** (`PP5022`, Hardware-Tested) and **iPod mini 1st Gen** (`PP5020`, `[Experimental / Community Hardware Testing]`).

> [!NOTE]
> **Mini 2G `v1.1.0` users:** On Mini 2G, `v1.2.0` (`f176b100…` / `f84736ab…`) is functionally identical to `v1.1.0` aside from renaming `Settings → Menu Scroll` to `Settings → Text Speed`, so existing `v1.1.0` users only need to re-flash if they want the updated label.

### Assets
| Asset | SHA-256 / Notes |
|---|---|
| `pixo141plus-v1.2.0-mini2g.ipepatch` (`65,522` B) | `2bdaf359426e83a40348ef2ea25857d2c2eaae0ab1dae6cfa502624aa127d0a9` |
| `pixo141plus-v1.2.0-mini1g.ipepatch` (`65,589` B) | `868374f8e2ab428a3f0b11e55a138be76e22106c7969d727e743fc131f04c84d` |
| `apply_patch.py` | standalone stdlib-only Python 3.9+ patcher (supports `auto`, directory, or explicit `.ipepatch`) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | one-click apps auto-detecting 1G vs 2G (no Python needed) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | guided "Flash my iPod" app auto-detecting 1G vs 2G (needs Rockbox `ipodpatcher` beside it) |

No install at all: use the auto-detecting browser patcher at https://rosselman.github.io/ipod-mini-pixo-plus/web/ (runs locally).

Contains no Apple ROM bytes. Bring your own stock firmware.

### Expected results

**iPod mini 2nd Gen (`PP5022`, `2005` — Hardware-Tested):**
| Output | SHA-256 |
|---|---|
| Patched MacPod `mdfw` (32 MiB, from stock) | `f84736ab59219c1aa2ac6edc9972a059b2c9dd4f575fefe54f136c00d27ec0ae` |
| Patched `osos` (`3,615,164` B), any 2G input | `f176b1003a7c99b7f8499c54609ed53361a0e3f3a58c97abc8b1c6f61e698c2d` |
| Compiled ELF (`build/enhanced_141.elf`) | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |

**iPod mini 1st Gen (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Output | SHA-256 |
|---|---|
| Patched `Firmware-3.2.6.1` / `6.2.6.1` (`4,721,152` B) | `8becfcf33b31e84f2123067c146ce4ca6cee5ce61d6b876884b6c6199c93e995` |
| Patched `osos` (`3,615,296` B), any 1G input | `2b2f443fa3fc9f8e54980a8edd17f38486ded7ef951c35a9dbd4f37fe3fb055d` |
| Compiled ELF (`build/mini1g/enhanced_141.elf`) | `2940e62ef07d26feedb2a0f07b2aa958edd21aab3332beaec8a0a0ca626d5c62` |

### What's New in v1.2.0
- **iPod mini 1st Gen (`PP5020`, `board_id == 4`) Support — `[Experimental / Community Hardware Testing]`:** Complete port of all **40** features and **5** UI languages (`English`, `Español`, `Deutsch`, `Français`, `Italiano`) to Apple `3.1.4.1` and HP `6.1.4.1` (`Firmware-3.2.6.1` and `Firmware-6.2.6.1` carry the exact same `PP5020` `osos` payload; both `.ipsw` manifests are preserved verbatim).
- **`Jack Mode` Unlocked on Mini 1G:** Apple's stock `1.4.1` explicitly bypassed headphone auto-pause when `board_id == 4` despite active-high `GPIO A7` barrel-sense hardware being present. Pixo OS `1.4.1 Plus` unlocks `Settings → Jack Mode` (`Pause` / `Resume` / `Off`) on 1st Gen hardware as well.
- **`PP5020` `96 KiB` IRAM Gapless, 1G Battery Curve & Experimental BT Adapter:** Sample-accurate ALAC/AAC/MP3 gapless fits inside Mini 1G's `96 KiB` IRAM (`iram_top = 0x40016CA4 < 0x40018000`) with the `21,120` B lookahead ring in SDRAM `.bss`; `1%` battery calibration uses the 1G Li-Ion curve (`0x103902A4`) across FireWire and USB; and `BT Adapter` (`PCF50606` `D2REGC1` Pin 18 `3.3V` + digital `Wheel Vol` + Lingo `0x02`) is included (`[Experimental]`).
- **Auto-Detecting Patchers, Flasher, Browser UI & `A1051` Mismatch Guard:** Both 1G and 2G say `A1051` on the backplate. The web patcher, `pixo141plus-patcher`, `pixo141plus-flasher`, and `apply_patch.py auto` now bundle both `.ipepatch` files, automatically detect 1G vs 2G (`4 GB unengraved + gray wheel icons` vs `4GB/6GB engraved + colored wheel icons`), and fail closed with an explicit error naming the right `.ipepatch` if the wrong one is passed manually.
- **`Settings → Text Speed` (Renamed from `Menu Scroll`):** Renamed across all **5** UI languages (`Text Speed` / `Vel. texto` / `Textlauf` / `Vit. texte` / `Testo`) to clarify that the 5-speed option controls horizontal marquee scrolling speed in menus (`Normal`, `Slow`, `Fast`, `Faster`, `Off`) without altering Now Playing's title scroll.

### Previous highlights (`v1.1.0` / `v1.0.0`)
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
# python3 apply_patch.py pixo141plus-v1.2.0-mini2g.ipepatch stock_mdfw.bin pixo_mdfw.bin
# python3 apply_patch.py pixo141plus-v1.2.0-mini1g.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Supports MacPod, WinPod (`41,094,144` B), compact `!ATA`, Apple/HP `.ipsw` and raw `osos` (`-rb` / `-wb`). Charge ≥ 50% and keep the iPod connected. See [README.md](README.md).

---

## Español

40 mejoras (`39` módulos centrales + `1` módulo `[Experimental]` para adaptador Bluetooth de 30 patillas) en `5` idiomas completos de interfaz (`English`, `Español`, `Deutsch`, `Français`, `Italiano`) para el firmware `1.4.1` de Apple en el **iPod mini 2.ª gen.** (`PP5022`, probado en hardware) y el **iPod mini 1.ª gen.** (`PP5020`, `[Experimental / Pruebas comunitarias en hardware]`).

> [!NOTE]
> **Usuarios de Mini 2G en `v1.1.0`:** en Mini 2G, `v1.2.0` (`f176b100…` / `f84736ab…`) es funcionalmente idéntica a `v1.1.0` salvo por renombrar `Ajustes → Desplaz.` a `Ajustes → Vel. texto`, así que quienes ya usan `v1.1.0` solo necesitan volver a flashear si quieren el nombre actualizado en Ajustes.

### Archivos
| Archivo | SHA-256 / Notas |
|---|---|
| `pixo141plus-v1.2.0-mini2g.ipepatch` (`65.522` B) | `2bdaf359426e83a40348ef2ea25857d2c2eaae0ab1dae6cfa502624aa127d0a9` |
| `pixo141plus-v1.2.0-mini1g.ipepatch` (`65.589` B) | `868374f8e2ab428a3f0b11e55a138be76e22106c7969d727e743fc131f04c84d` |
| `apply_patch.py` | parcheador autónomo en Python 3.9+ solo stdlib (admite `auto`, carpeta o `.ipepatch` explícito) |
| `pixo141plus-patcher-windows-x64.exe`, `-macos`, `-linux-x64` | apps de un clic con autodetección 1G/2G (sin Python) |
| `pixo141plus-flasher-windows-x64.exe`, `-macos`, `-linux-x64` | app guiada «Flash my iPod» con autodetección 1G/2G (requiere `ipodpatcher` de Rockbox al lado) |

Sin instalar nada: usá el parcheador en el navegador https://rosselman.github.io/ipod-mini-pixo-plus/web/ (autodetección local).

No contiene bytes de ROM de Apple. Usá tu propio firmware original.

### Resultados esperados

**iPod mini 2.ª gen. (`PP5022`, `2005` — Probado en hardware):**
| Salida | SHA-256 |
|---|---|
| `mdfw` MacPod parcheado (32 MiB, desde original) | `f84736ab59219c1aa2ac6edc9972a059b2c9dd4f575fefe54f136c00d27ec0ae` |
| `osos` parcheado (`3.615.164` B), cualquier entrada 2G | `f176b1003a7c99b7f8499c54609ed53361a0e3f3a58c97abc8b1c6f61e698c2d` |
| ELF compilado (`build/enhanced_141.elf`) | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |

**iPod mini 1.ª gen. (`PP5020`, `2004`, Apple `3.1.4.1` / HP `6.1.4.1` — `[Experimental]`):**
| Salida | SHA-256 |
|---|---|
| `Firmware-3.2.6.1` / `6.2.6.1` parcheado (`4.721.152` B) | `8becfcf33b31e84f2123067c146ce4ca6cee5ce61d6b876884b6c6199c93e995` |
| `osos` parcheado (`3.615.296` B), cualquier entrada 1G | `2b2f443fa3fc9f8e54980a8edd17f38486ded7ef951c35a9dbd4f37fe3fb055d` |
| ELF compilado (`build/mini1g/enhanced_141.elf`) | `2940e62ef07d26feedb2a0f07b2aa958edd21aab3332beaec8a0a0ca626d5c62` |

### Novedades en v1.2.0
- **Compatibilidad con iPod mini 1.ª gen. (`PP5020`, `board_id == 4`) — `[Experimental / Pruebas comunitarias en hardware]`:** Portado completo de las **40** funciones y los **5** idiomas (`English`, `Español`, `Deutsch`, `Français`, `Italiano`) para Apple `3.1.4.1` y HP `6.1.4.1` (`Firmware-3.2.6.1` y `Firmware-6.2.6.1` comparten exactamente el mismo `osos`; ambos `manifest.plist` se conservan intactos).
- **Desbloqueo de `Conector` en Mini 1G:** El `1.4.1` de fábrica de Apple desactivaba la pausa automática al desconectar en `board_id == 4` aunque el hardware tiene detección activa en alto en `GPIO A7`. Pixo OS `1.4.1 Plus` desbloquea `Ajustes → Conector` (`Pausar` / `Reanudar` / `No`) también en 1.ª generación.
- **Gapless en `96 KiB` de IRAM (`PP5020`), curva de batería 1G y Adaptador BT experimental:** El motor gapless ALAC/AAC/MP3 cabe en los `96 KiB` de IRAM del Mini 1G (`iram_top = 0x40016CA4 < 0x40018000`) con el búfer anticipado de `21.120` B en `.bss` de SDRAM; el porcentaje al `1%` usa la curva Li-Ion de 1G (`0x103902A4`) por FireWire y USB; y se incluye `Adaptador BT` (`PCF50606` `D2REGC1` Pin 18 `3.3V` + `Vol. rueda` digital + Lingo `0x02`) como `[Experimental]`.
- **Autodetección en parcheadores, flasheador, web y bloqueo contra errores en `A1051`:** Ambas generaciones llevan `A1051` atrás. El parcheador web, `pixo141plus-patcher`, `pixo141plus-flasher` y `apply_patch.py auto` incluyen ambos `.ipepatch`, detectan automáticamente 1G vs 2G y rechazan de forma explícita cualquier `.ipepatch` incorrecto indicando el archivo exacto a usar.
- **`Ajustes → Vel. texto` (antes `Desplaz.`):** Renombrado en los **5** idiomas de interfaz (`Text Speed` / `Vel. texto` / `Textlauf` / `Vit. texte` / `Testo`) para dejar claro que este ajuste de 5 velocidades controla el desplazamiento horizontal del texto en los menús (`Normal`, `Lento`, `Rápido`, `Rápido+`, `No`) sin alterar el desplazamiento del título en Ahora suena.

### Destacados anteriores (`v1.1.0` / `v1.0.0`)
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
# python3 apply_patch.py pixo141plus-v1.2.0-mini2g.ipepatch stock_mdfw.bin pixo_mdfw.bin
# python3 apply_patch.py pixo141plus-v1.2.0-mini1g.ipepatch stock_mdfw.bin pixo_mdfw.bin
ipodpatcher -w pixo_mdfw.bin
```
Soporta MacPod, WinPod (`41.094.144` B), `!ATA` compacto, `.ipsw` de Apple/HP y `osos` crudo (`-rb` / `-wb`). Batería ≥ 50% y iPod conectado durante la escritura. Ver [README.es.md](README.es.md).
