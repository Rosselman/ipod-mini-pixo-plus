# Pixo Plus — Firmware mejorado para el iPod mini (1.ª y 2.ª gen.)

[English](README.md) · [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) · [User Manual](docs/USER_MANUAL.md) · [Arquitectura](docs/ARCHITECTURE.md) · [Notas de versión](RELEASE_NOTES.md)

46 mejoras (`45` módulos centrales + `1` módulo `[Experimental]` para adaptador Bluetooth de 30 patillas) en `6` idiomas completos de interfaz para el firmware final `1.4.1` de Apple en ambas generaciones del **iPod mini** (modelo `A1051`):

- **iPod mini 2.ª generación (`2005`, `PP5022`, `7.1.4.1`)** — **Probado en hardware** (`v1.3.2`).
- **iPod mini 1.ª generación (`2004`, `PP5020`, Apple `3.1.4.1` y HP `6.1.4.1`)** — **`[Experimental / Pruebas comunitarias en hardware]`** (las `46` funciones y los `6` idiomas están compilados y verificados mediante pruebas estáticas, de emulación de CPU/ScriptVM y de contenedores; ¡agradecemos los reportes en hardware real!).

Funciona con iPod mini formateados en Mac (`HFS+`) o Windows (`FAT32`), y con modificaciones CompactFlash / SD / iFlash / Microdrive. No se distribuye nada de Apple: aplicás un `.ipepatch` (solo datos) sobre **tu propio** firmware original. No hace falta compilador ni Windows.

## Cómo distinguir el `A1051` de 1.ª y 2.ª generación

Ambas generaciones llevan **`A1051`** grabado en la carcasa trasera, y **tanto `iPod_3.1.4.1.ipsw` (Apple) como `iPod_6.1.4.1.ipsw` (HP) usan exactamente el mismo firmware de 1.ª gen. (`PP5020`)**:

| Generación | Estado | Carcasa trasera y Click Wheel | IPSW oficial `1.4.1` (SHA-256) |
|---|---|---|---|
| **iPod mini 2G (`2005`, `PP5022`)** | Probado en hardware | `4GB` o `6GB` grabados atrás; iconos de la rueda del mismo color que la carcasa | [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (`8811a6c7…49ae9`) |
| **iPod mini 1G (`2004`, `PP5020`)** | `[Experimental]` | Solo 4 GB (sin capacidad grabada atrás); iconos de la rueda en gris | Apple: [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (`2fe8d980…5abc2`)<br>HP: [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (`1db1cd67…ca25b`) |

No necesitás adivinar al parchear: el **parcheador en el navegador**, **`pixo-plus-patcher`**, **`pixo-plus-flasher`** y `apply_patch.py auto` **detectan automáticamente** si el archivo es de 1.ª o 2.ª gen. y rechazan de forma segura cualquier `.ipepatch` equivocado (los archivos heredados `pixo141plus-*.ipepatch` siguen siendo compatibles).

## Funciones (46 en 1G y 2G)

### Audio, gapless y DSP por hardware
- `gapless` — reproducción gapless exacta de AAC / MP3 / ALAC, con pre-activación asíncrona de `-3,5 s` para CF-a-SD / iFlash / Microdrive y traspaso seguro para el COP (cabe dentro de los `96 KiB` de IRAM del `PP5020` en el Mini 1G y de los `128 KiB` en el Mini 2G).
- `hw_tone` — graves / agudos con biquad shelving `Q2.30` Direct Form I en el COP del `PP5022` / `PP5020` + contorno de sonoridad adaptativo a `130 Hz`; evita el ecualizador por software de Apple, que satura.
- `iem_audio` — curva IEM híbrida del `WM8711LG` / `WM8731L` de `-79..+6 dB` en pasos de `0,5 dB`, balance L/R por hardware en 13 pasos, mezcla Mono BIBO sin recorte, bypass automático a nivel unitario en la salida Line-Out del Dock.
- `volume_limit` — tope de volumen por hardware aplicado tras el trim en el convertidor Wolfson.
- `bt_accessory` **`[Experimental]`** — `Ajustes → Adaptador BT`: alimentación de `Pin 18 (3.3V)` (`PCF50606` `D2REGC1`) para transmisores A2DP de 30 patillas sin batería ni autenticación (como WyMod AeroStream V1/V2, **no** adaptadores con chip MFi de Apple como Kokkia), con apagado total a `0 µA` en reposo profundo (manual, temporizado o tras 2 minutos de inactividad); control digital de volumen `Vol. rueda` en Line-Out únicamente con los auriculares de 3,5 mm desconectados (`0 dB` bit a bit en `No`, nunca refuerza por encima de `0 dBFS` y respeta `Límite de volumen` y `Curva IEM`); compatible con Simple Remote Lingo `0x02` (`Play/Pause/Next/Prev`) por el puerto serie del dock. **Todavía no se probó en hardware físico de dongle Bluetooth: agradecemos los comentarios y reportes de errores mediante GitHub Issues.**

### Cola, navegación y biblioteca
- `play_next`, `queue_actions` — *Reproducir a continuación* / *al final* de pistas y álbumes en Música y On-The-Go.
- `playlist_actions` — menú de acciones `Opciones` al mantener Select sobre una lista en `Música → Listas reprod.` (`A continuación`, `Al final`, `Añadir a On-The-Go`; hoja de 2 filas `A continuación` / `Al final` en una lista `On-The-Go` activa con pistas), ignorando listas vacías y evaluando listas inteligentes en vivo.
- `up_next` — visor en vivo de `Cola actual`: salto directo, `Mover a siguiente`, `Quitar de la cola`, `Vaciar siguientes`.
- `browse_actions`, `browse_backstack` — desvíos `MAX_DEPTH = 1` con Hold-Select (`Ver álbum` / `Ver artista`) desde Listas, Canciones, Álbumes, OTG y Reproduciendo, con restauración exacta de scroll/consulta y foco en la misma vista (`0x0D59B0` en 2G).
- `artist_chrono` — orden cronológico independiente (`Título` / `Año+` / `Año-`) tanto para `Álbumes art.` como para la lista global `Música → Álbumes` (`Ajustes → Pantalla → Orden álb.`).
- `media_filter` (con `media_actions`) — Música, Podcasts y Audiolibros `.m4b`/`.aa` separados.
- `quick_scroll` (`letters_scroll`, `scroll_hotpaths`, `artists_comp`) — overlay `#` + `A–Z` con diacríticos europeos; `disc_headings` — separadores `Disco N`.
- `search` — `Música → Buscar` (anclable en `Menú principal`): búsqueda incremental UTF-16LE sobre `'strc'` sin E/S de disco en Artistas, Álbumes y Canciones con plegado NFD/dígrafos, prioridad por prefijo de palabra, barra de caracteres de 2 bpp estilo iPod 5.5G / nano 2G (`138x91`) con botón `"Clear"` (`bor` en español), insignias `A`/`L`/`S` uniformes de 1 px, barra de desplazamiento nativa de `10 px`, marquesina en resultados según `Vel. texto`, reproducción directa o *Reproducir a continuación* con Hold-Select.
- `np_actions`, `otg_actions`, `sleep_shortcut` — menús de acción con Hold-Select.

### Experiencia de reproducción y voz hablada
- `album_view` — cambio en vivo desde `Ajustes → Pantalla → Ahora suena` entre **`3 lín.`** (`Título`, `Artista`, `Álbum` / fecha de podcast — por defecto) y el modo clásico de fábrica **`2 lín.`** (`Título`, `Artista`), conservando los contadores `Cap. X de Y` en el encabezado en ambos diseños.
- `lyrics` — `Ajustes → Pantalla → Letras`: vista previa de letras MP4 (`©lyr`), ID3v2 (`ULT`/`USLT`/`SYLT`) y LRC al mantener Select (`2,5 s`) en Ahora suena, con precarga Flash sin encender el disco.
- `skip_shuffle` — respeta la etiqueta *Omitir al mezclar* de cada pista durante la reproducción aleatoria.
- `np_spoken_meta` — programa y fecha de episodios; capítulos `.m4b`/`.aa` y contadores en vivo.
- `skip_guard` — intervalos de salto configurables para Podcasts / Audiolibros.
- `media_restart` — `Desde el inicio` en las hojas de voz hablada.
- `sleep_eot` — temporizador de sueño `Fin de canción`.
- `jack_resume` — conector de auriculares `Pausar` / `Reanudar` / `No`, con pausa rápida de `60 ms` al desconectar, estabilización de `280 ms` al conectar, confirmación de desplazamiento activo al desconectar y reconciliación autorreparable de `GPIO A7`. **En el Mini 1G también desbloquea la pausa y reanudación automática al desconectar/conectar**: Apple desactivó la autopausa en `1.4.1` de fábrica para `board_id == 4` aunque el hardware de detección activa en alto en `GPIO A7` está presente.
- `smart_scrobble` — registra reproducciones y fecha al `50%` o `4 min` (a prueba de saltos) + `|<<` Run-It-Back.

### Sistema, energía y localización
- `header_battery`, `about_battery` — curva de voltaje `Q4` calibrada (usando la tabla Li-Ion de 15 puntos propia de cada generación: `0x103902C2` en 2G, `0x103902A4` en 1G por FireWire y USB), bloqueo de arranque del Microdrive, `XX%` arriba a la derecha con iconos Batería / Rayo / Enchufe, eliminación automática de la fila duplicada en `Acerca de` y continuidad tras carga nocturna y reposo profundo.
- `stopwatch` (`Extras → Cronómetro`, cronómetro de `10 ms` con 64 vueltas, anclable en `Menú principal`), `screen_lock` (`Extras → Bloqueo pantalla`, PIN de 4 dígitos con desbloqueo automático en Disk Mode USB, anclable en `Menú principal`), `pomodoro`, `timer_recovery`, `alarm_light`, `alarm_pattern`, `clock_shortcuts`.
- `hold_menu` (`Ajustes → Menú principal → Mantener Menú`: `Inicio` / `Luz`; en `Inicio`, `Hold MENU` vuelve al menú principal o alterna la luz desde el inicio), `menu_scroll` (`Ajustes → Pantalla → Vel. texto`: `Normal` / `Lento` [`4 px`] / `Rápido` / `Rápido+` / `No`), `settings_submenus` (submenús `Sonido`, `Pantalla` y `Reproducción` en `Ajustes`), `perf_fixes`, `lcd_serialization`.
- `i18n` — `6` idiomas completos de interfaz (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português` — `0` glifos faltantes en todas las fuentes bitmap) con respaldo automático en inglés para los `13` paquetes restantes de fábrica.

## Cómo instalar

### Lo más fácil: parchear el IPSW original de Apple o HP (sin volcado ni `ipodpatcher`)

> [!NOTE]
> Verificado frente a nuestros oráculos de compilación: `iPod_7.1.4.1.ipsw` se parchea al `osos` de Mini 2G (`e67b2671…a86bf3d9`), e `iPod_3.1.4.1.ipsw` / `iPod_6.1.4.1.ipsw` se parchean a `Firmware-3.2.6.1` / `Firmware-6.2.6.1` (`cd97f05c…c7499f`, `osos` `25739f09…d8def18a`). Conservá tu `.ipsw` original como vía de recuperación.

1. Descargá desde Apple el `.ipsw` oficial `1.4.1` de tu generación:
   - **Mini 2G:** [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`)
   - **Mini 1G (Apple) `[Experimental]`:** [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (SHA-256 `2fe8d980cb7d7d54adcc53ef715b2753020f24120a6eb7552a9fc1d8ae95abc2`)
   - **Mini 1G (HP) `[Experimental]`:** [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (SHA-256 `1db1cd67c939d22c4a43f6dc5674de2922af81ede0159290143a18e527eca25b`)
2. Parchealo con el [parcheador en el navegador](https://rosselman.github.io/ipod-mini-pixo-plus/web/) o la aplicación `pixo-plus-patcher` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest): ambos detectan 1G vs 2G automáticamente y conservan `manifest.plist` y el nombre `Firmware-*`.
3. Conectá el iPod, abrí iTunes (o el Finder en macOS), mantené **Option** (Mac) o **Shift** (Windows) y hacé clic en **Actualizar** (conserva tu música) o **Restaurar** (borra el iPod); elegí el `.ipsw` parcheado. En ambos casos, hacé antes una copia de tu música.
4. Verificá que `Ajustes → Acerca de` muestre `1.4.1 Plus`.

Si algo sale mal, restaurá el iPod con el `.ipsw` original de Apple de la misma forma.

### ¿Sin iTunes? Usá la app «Flash my iPod»

Descargá `pixo-plus-flasher-<windows-x64.exe / macos / linux-x64>` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) y poné [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) al lado. Poné el iPod en Disk Mode y ejecutala como administrador (`sudo` en macOS/Linux):

```sh
sudo ./pixo-plus-flasher-linux-x64          # agregá --device /dev/sdX si no lo detecta
```

Hace una copia de tu firmware (`~/pixo-plus-backups/`), detecta automáticamente Mini 1G vs 2G, comprueba que sea 1.4.1 original, lo parchea, te pide escribir `YES`, lo escribe y lo vuelve a leer para verificarlo. Para deshacer: `--restore <copia>.bin`. Su flujo se probó con un `ipodpatcher` simulado; si falla en hardware real, usá el método clásico e informalo.

### Método clásico: volcar y flashear con `ipodpatcher`

> [!WARNING]
> Flashear firmware puede dejar el dispositivo inutilizable. Guardá tu volcado original, cargá la batería a ≥ 50% y no desconectes el iPod durante la escritura.

Necesitás tres cosas: **tu propio volcado de firmware**, **una forma de aplicar el parche** (elegí una abajo) e [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) para leer/escribir el iPod. No hace falta compilador. Aquí no se distribuye nada de Apple: el parche solo contiene nuestro código y registros de edición, y tu firmware nunca sale de tu computadora.

**Formas de aplicar el parche (paso 3):**

| Opción | Ideal para | Cómo |
|---|---|---|
| **A. Parcheador en el navegador** | Cualquiera; sin instalar nada | Abrí **https://rosselman.github.io/ipod-mini-pixo-plus/web/**, soltá tu archivo 1G o 2G y descargá el resultado. Detecta la generación automáticamente en la página. |
| **B. Aplicación precompilada** | Sin Python | Descargá `pixo-plus-patcher-<windows-x64.exe / macos / linux-x64>` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest), hacé doble clic (o arrastrá tu archivo encima) y elegí tu firmware. Detecta 1G vs 2G automáticamente. |
| **C. Script de Python** | Desarrolladores | `python3 scripts/apply_patch.py auto ENTRADA SALIDA` (detecta con `dist/`; o pasá `dist/pixo-plus-v1.3.2-mini2g.ipepatch` / `-mini1g.ipepatch`). Python 3.9+, solo biblioteca estándar. |

Las aplicaciones precompiladas no están firmadas: macOS puede pedirte permitirlas en Ajustes del Sistema → Privacidad y seguridad, y Windows SmartScreen puede mostrar «Más información → Ejecutar de todas formas». Siempre podés usar `scripts/apply_patch.py`.

1. Poné el iPod en **Disk Mode** (`Menu + Select` para reiniciar, luego `Select + Play/Pause`).
2. Volcá tu firmware original (y guardá una copia):
   ```sh
   ipodpatcher -r stock_mdfw.bin                          # partición de firmware completa
   # o crudo: MacPod = partición 2 (Apple_MDFW), WinPod = partición 1
   sudo dd if=/dev/sdX2 of=stock_mdfw.bin bs=1M           # Linux (macOS: /dev/rdiskXs2, bs=1m)
   ```
3. Aplicá el parche con la opción A, B o C. Para la opción C:
   ```sh
   python3 scripts/apply_patch.py auto stock_mdfw.bin pixo-plus_mdfw.bin
   # o indicá explícitamente el parche de tu generación:
   python3 scripts/apply_patch.py dist/pixo-plus-v1.3.2-mini2g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
   python3 scripts/apply_patch.py dist/pixo-plus-v1.3.2-mini1g.ipepatch iPod_3.1.4.1.ipsw iPod_3.1.4.1_pixo-plus.ipsw
   ```
   Entradas aceptadas: volcado MacPod de 32 MiB · WinPod de 39,19 MiB (`41.094.144` B) · imagen `!ATA` compacta · `.ipsw` de Apple/HP · `osos` crudo (`ipodpatcher -rb`). Las entradas `1.4.1` original y con Album View preaplicado producen un `osos` idéntico bit a bit. La salida se verifica por hash antes de escribirse y nunca se sobrescriben archivos.
4. Flasheá el mismo tipo de archivo que volcaste:
   ```sh
   ipodpatcher -w pixo-plus_mdfw.bin                      # partición completa
   ipodpatcher -wb pixo-plus_osos.bin                     # solo osos crudo
   sudo dd if=pixo-plus_mdfw.bin of=/dev/sdX2 bs=1M conv=fsync   # alternativa cruda
   ```

Comprobación: un volcado MacPod 2G original debe producir `1792d985…a8df87`, y un `Firmware-3.2.6.1`/`6.2.6.1` de 1G debe producir `cd97f05c…c7499f` (ver tabla).

## Compilar desde el código fuente

Necesita `arm-none-eabi-gcc` + binutils y Python con `pyelftools`.

```sh
sudo apt install gcc-arm-none-eabi binutils-arm-none-eabi   # o: brew install arm-none-eabi-gcc
# Mini 2G (por defecto):
cp /ruta/a/tu/stock_mdfw.bin baselines/stock_mdfw.bin       # ver baselines/README.md
python3 scripts/build_enhanced_141.py
python3 scripts/verify_build_141.py && python3 scripts/verify_battery_precision.py

# Mini 1G [Experimental] (escribe en build/mini1g/):
python3 scripts/build_enhanced_141.py --target mini1g --input baselines/mini1g/3.1.4.1/Firmware-3.2.6.1
python3 scripts/verify_mini1g_m1b.py && python3 scripts/verify_mini1g_m2.py && python3 scripts/verify_mini1g_m3.py

# Generación de .ipepatch dual y verificación cruzada:
python3 scripts/make_ipepatch.py && python3 scripts/verify_ipepatch.py
```

Sumas SHA-256 canónicas congeladas (`v1.3.2`):

| Objetivo | Archivo | SHA-256 |
|---|---|---|
| `mini2g` | `dist/pixo-plus-v1.3.2-mini2g.ipepatch` (`98.230` B) | `59a506590f75fd2f54aa24161bd97fb3ce2c535520c7c6315c4697a44f1167c0` |
| `mini2g` | `mini2g_141_enhanced_mdfw.bin` (MacPod 32 MiB) | `1792d985c95d37d099f015f6bee001bdf30e0536e9144cdb7134dce7f9a8df87` |
| `mini2g` | `mini2g_141_enhanced_osos.bin` (`3.697.464` B) | `e67b26714fdb16d6856424342032c3ce078077f42da6a7a09d9e8615a86bf3d9` |
| `mini2g` | `build/enhanced_141.elf` (`203.472` B) | `dc1bf301b2e20cfb97239dc82536c64f78f0a01f7d544ecca17dacebd511668f` |
| `mini1g` `[Exp.]` | `dist/pixo-plus-v1.3.2-mini1g.ipepatch` (`98.333` B) | `c78ec14cc9292b36630e64f513af28a2ca3f74f780d12977ee2f98017fa6dc7c` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_fw.bin` (`4.803.584` B `!ATA` compacto) | `cd97f05cf6d7bd06341722d242afb5efe85e069fdacab752409f993d5cc7499f` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_osos.bin` (`3.697.584` B) | `25739f0923e7cc515acc9456f9d8edf342e4fd3593901fd8720d6306d8def18a` |
| `mini1g` `[Exp.]` | `build/mini1g/enhanced_141.elf` (`203.592` B) | `e83c2236555722a0404747c692fe875130ae48f0b76b57335128361a5f7445c3` |

`osos` de `mini2g` crece de `3.402.816` a `3.697.464` B; `osos` de `mini1g` crece de `3.402.984` a `3.697.584` B.

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `patches/enhanced_141/` | fuentes C / ASM, `common/fw_addrs.h` (macros `mini2g`/`mini1g`) y linker script |
| `scripts/` | constructor multiobjetivo, verificadores, `make_ipepatch.py`, `apply_patch.py`, `pixo_patcher.py`, `pixo_flasher.py`, `verify_ipepatch.py` |
| `web/` | parcheador en el navegador con autodetección (página estática + Pyodide; local) |
| `.github/workflows/` | compila y adjunta los ejecutables y los `.ipepatch` al publicar |
| `dist/` | `.ipepatch` redistribuibles `v1.3.2` (sin bytes de Apple) |
| `docs/` | manuales (ES/EN) y referencia de arquitectura multiobjetivo |
| `baselines/`, `build/`, `extracted/` | locales, ignorados por git |

## Créditos

- **sd-zhang** — [ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced) (MIT): reproducción gapless y arquitectura de parches Pixo.
- **rea.tools** — el ecosistema `.ipepatch` que sigue este formato de distribución.
- **`miniwithAlbumV2-2G`** — el diseño de 32 bytes de Album View detrás de `album_view`.
- Rockbox `ipodpatcher` — herramienta de lectura/escritura de firmware.

## Licencia y aviso legal

Código bajo [licencia MIT](LICENSE). Apple, iPod e iPod mini son marcas de Apple Inc.; este proyecto no está afiliado. Los `.ipepatch` contienen solo nuestro código, recursos y registros de edición; debés aportar tu propio firmware.
