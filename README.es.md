# Pixo OS 1.4.1 Plus — Firmware mejorado para el iPod mini 2.ª generación

[English](README.md) · [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) · [User Manual](docs/USER_MANUAL.md) · [Arquitectura](docs/ARCHITECTURE.md) · [Notas de versión](RELEASE_NOTES.md)

40 mejoras (`39` verificadas en hardware + `1` módulo `[Experimental]` para adaptador Bluetooth de 30 patillas) en `5` idiomas completos de interfaz para el firmware final `1.4.1` de Apple en el **iPod mini 2G** (PortalPlayer `PP5022`, modelo `A1051`). Funciona con iPod mini formateados en Mac (`HFS+`) o Windows (`FAT32`), y con modificaciones CompactFlash / SD / iFlash / Microdrive.

No se distribuye nada de Apple: aplicás un `.ipepatch` (solo datos) sobre **tu propio** firmware original. No hace falta compilador ni Windows.

## Funciones (40)

### Audio, gapless y DSP por hardware
- `gapless` — reproducción gapless exacta de AAC / MP3 / ALAC, con pre-activación asíncrona de `-3,5 s` para CF-a-SD / iFlash / Microdrive y traspaso seguro para el COP.
- `hw_tone` — graves / agudos con biquad shelving `Q2.30` Direct Form I en el COP del `PP5022` + contorno de sonoridad adaptativo a `130 Hz`; evita el ecualizador por software de Apple, que satura.
- `iem_audio` — curva IEM híbrida del `WM8711LG` de `-79..+6 dB` en pasos de `0,5 dB`, balance L/R por hardware en 13 pasos, mezcla Mono BIBO sin recorte, bypass automático a nivel unitario en la salida Line-Out del Dock.
- `volume_limit` — tope de volumen por hardware aplicado tras el trim en el `WM8711LG`.
- `bt_accessory` **`[Experimental]`** — `Ajustes → Adaptador BT`: alimentación de `Pin 18 (3.3V)` para transmisores A2DP de 30 patillas sin batería ni autenticación (como WyMod AeroStream V1/V2, **no** adaptadores con chip MFi de Apple como Kokkia), con apagado total a `0 µA` en reposo profundo (manual, temporizado o tras 2 minutos de inactividad); control digital de volumen `Vol. rueda` en Line-Out únicamente con los auriculares de 3,5 mm desconectados (`0 dB` bit a bit en `No`, nunca refuerza por encima de `0 dBFS` y respeta `Límite de volumen` y `Curva IEM`); compatible con Simple Remote Lingo `0x02` (`Play/Pause/Next/Prev`) por el puerto serie del dock. **Todavía no se probó en hardware físico de dongle Bluetooth: agradecemos los comentarios y reportes de errores mediante GitHub Issues.**

### Cola, navegación y biblioteca
- `play_next`, `queue_actions` — *Reproducir a continuación* / *al final* de pistas y álbumes en Música y On-The-Go.
- `playlist_actions` — menú de acciones `Opciones` al mantener Select sobre una lista en `Música → Listas reprod.` (`A continuación`, `Al final`, `Añadir a On-The-Go`; hoja de 2 filas `A continuación` / `Al final` en una lista `On-The-Go` activa con pistas), ignorando listas vacías y evaluando listas inteligentes en vivo.
- `up_next` — visor en vivo de `Playing Queue`: salto directo, `Move to Play Next`, `Remove`, `Clear Upcoming`.
- `browse_actions`, `browse_backstack` — desvíos `MAX_DEPTH = 1` con Hold-Select (`View Album` / `View Artist`) desde Listas, Canciones, Álbumes, OTG y Reproduciendo, con restauración exacta de scroll/consulta y foco en la misma vista (`0x0D59B0`).
- `artist_chrono` — orden de álbumes por `Title` / `Year+` / `Year-`.
- `media_filter` (con `media_actions`) — Música, Podcasts y Audiolibros `.m4b`/`.aa` separados.
- `quick_scroll` (`letters_scroll`, `scroll_hotpaths`, `artists_comp`) — overlay `#` + `A–Z` con diacríticos europeos; `disc_headings` — separadores `Disc N`.
- `np_actions`, `otg_actions`, `sleep_shortcut` — menús de acción con Hold-Select.

### Experiencia de reproducción y voz hablada
- `album_view` — cambio en vivo desde `Ajustes → Ahora suena` entre **`3 lín.`** (`Título`, `Artista`, `Álbum` / fecha de podcast — por defecto) y el modo clásico de fábrica **`2 lín.`** (`Título`, `Artista`), conservando los contadores `Cap. X de Y` en el encabezado en ambos diseños.
- `np_spoken_meta` — programa y fecha de episodios; capítulos `.m4b`/`.aa` y contadores en vivo.
- `skip_guard` — intervalos de salto configurables para Podcasts / Audiolibros.
- `media_restart` — `Start Over` en las hojas de voz hablada.
- `sleep_eot` — temporizador de sueño `End of Track`.
- `jack_resume` — conector de auriculares `Pausar` / `Reanudar` / `No`, con pausa rápida de `60 ms` al desconectar, estabilización de `280 ms` al conectar, confirmación de desplazamiento activo al desconectar y reconciliación autorreparable del GPIO.
- `smart_scrobble` — registra reproducciones y fecha al `50%` o `4 min` (a prueba de saltos) + `|<<` Run-It-Back.

### Sistema, energía y localización
- `header_battery`, `about_battery` — curva de voltaje `Q4` calibrada, bloqueo de arranque del Microdrive, `XX%` arriba a la derecha con iconos Batería / Rayo / Enchufe y eliminación automática de la fila duplicada en `About`.
- `pomodoro`, `timer_recovery`, `alarm_light`, `alarm_pattern`, `clock_shortcuts`.
- `hold_menu` (`Hold MENU` → Inicio; si ya estás en el menú principal, enciende/apaga la luz de fondo del LCD), `menu_scroll` (`Ajustes → Desplaz.` con 5 velocidades de marquesina: `Normal` [por defecto] / `Lento` [paso suave de `4 px` al ritmo de Ahora suena de fábrica] / `Rápido` / `Rápido+` / `No` [recorte estático con `...` de fábrica]), `perf_fixes`, `lcd_serialization`.
- `i18n` — `5` idiomas completos de interfaz (`English`, `Español`, `Deutsch`, `Français`, `Italiano` — `94` claves localizadas / `376` cadenas traducidas, `0` glifos faltantes) con respaldo automático en inglés para los `14` paquetes restantes de fábrica.

## Cómo instalar

### Lo más fácil: parchear el IPSW original de Apple (sin volcado ni `ipodpatcher`)

> [!NOTE]
> Verificado: el archivo oficial de Apple de abajo se parchea al `osos` esperado (`20bbd692…5eea6f`), coincidiendo con el oráculo congelado de `v1.1.0`. Si a vos no te funciona, usá la app de flasheo o el método clásico de abajo, y abrí un issue.

1. Descargá desde Apple el archivo original para el iPod mini 2G, `iPod_7.1.4.1.ipsw`: [https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`).
2. Parchealo con el [parcheador en el navegador](https://rosselman.github.io/ipod-mini-pixo-plus/web/) o la aplicación de un clic de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest). El firmware interno es una imagen `!ATA` compacta que la herramienta maneja sola.
3. Conectá el iPod, abrí iTunes (o el Finder en macOS), mantené **Option** (Mac) o **Shift** (Windows) y hacé clic en **Actualizar** (conserva tu música) o **Restaurar** (borra el iPod); elegí el `.ipsw` parcheado. En ambos casos, hacé antes una copia de tu música.
4. Verificá que `Ajustes → Acerca de` muestre `1.4.1 Plus`.

Si algo sale mal, restaurá el iPod con el `.ipsw` original de Apple de la misma forma. Esa es tu vía de recuperación.

### ¿Sin iTunes? Usá la app «Flash my iPod»

Descargá `pixo141plus-flasher-<windows-x64.exe / macos / linux-x64>` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) y poné [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) al lado. Poné el iPod en Disk Mode y ejecutala como administrador (`sudo` en macOS/Linux):

```sh
sudo ./pixo141plus-flasher-linux-x64          # agregá --device /dev/sdX si no lo detecta
```

Hace una copia de tu firmware (`~/pixo141plus-backups/`), comprueba que sea 1.4.1 original, lo parchea, te pide escribir `YES`, lo escribe y lo vuelve a leer para verificarlo. Para deshacer: `--restore <copia>.bin`. Su flujo se probó con un `ipodpatcher` simulado; si falla en hardware real, usá el método clásico e informalo.

### Método clásico: volcar y flashear con `ipodpatcher`

> [!WARNING]
> Flashear firmware puede dejar el dispositivo inutilizable. Guardá tu volcado original, cargá la batería a ≥ 50% y no desconectes el iPod durante la escritura.

Necesitás tres cosas: **tu propio volcado de firmware**, **una forma de aplicar el parche** (elegí una abajo) e [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) para leer/escribir el iPod. No hace falta compilador. Aquí no se distribuye nada de Apple: el parche solo contiene nuestro código y registros de edición, y tu firmware nunca sale de tu computadora.

**Formas de aplicar el parche (paso 3):**

| Opción | Ideal para | Cómo |
|---|---|---|
| **A. Parcheador en el navegador** | Cualquiera; sin instalar nada | Abrí **https://rosselman.github.io/ipod-mini-pixo-plus/web/**, soltá tu archivo de firmware y descargá el resultado. Se ejecuta localmente en la página. |
| **B. Aplicación precompilada** | Sin Python | Descargá `pixo141plus-patcher-<windows-x64.exe / macos / linux-x64>` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest), hacé doble clic (o arrastrá tu archivo encima) y elegí tu firmware. |
| **C. Script de Python** | Desarrolladores | `python3 scripts/apply_patch.py dist/pixo141plus-v1.1.0.ipepatch ENTRADA SALIDA` (Python 3.9+, solo biblioteca estándar). |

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
   python3 scripts/apply_patch.py dist/pixo141plus-v1.1.0.ipepatch stock_mdfw.bin pixo141plus_mdfw.bin
   ```
   Entradas aceptadas: volcado MacPod de 32 MiB · WinPod de 39,19 MiB (`41.094.144` B) · imagen `!ATA` compacta · `.ipsw` de Apple · `osos` crudo (`ipodpatcher -rb`). Las entradas `1.4.1` original y `miniwithAlbumV2-2G` producen un `osos` idéntico bit a bit. La salida se verifica por hash antes de escribirse y nunca se sobrescriben archivos.
4. Flasheá el mismo tipo de archivo que volcaste:
   ```sh
   ipodpatcher -w pixo141plus_mdfw.bin                    # partición completa
   ipodpatcher -wb pixo141plus_osos.bin                   # solo osos crudo
   sudo dd if=pixo141plus_mdfw.bin of=/dev/sdX2 bs=1M conv=fsync   # alternativa cruda
   ```

Comprobación: un volcado MacPod original debe producir `8ff3f64e…75ebeb` (ver tabla).

## Compilar desde el código fuente

Necesita `arm-none-eabi-gcc` + binutils y Python con `pyelftools`.

```sh
sudo apt install gcc-arm-none-eabi binutils-arm-none-eabi   # o: brew install arm-none-eabi-gcc
cp /ruta/a/tu/stock_mdfw.bin baselines/stock_mdfw.bin       # ver baselines/README.md
python3 scripts/build_enhanced_141.py
python3 scripts/verify_build_141.py
python3 scripts/verify_battery_precision.py
python3 scripts/make_ipepatch.py && python3 scripts/verify_ipepatch.py
```

Salida canónica congelada (entrada MacPod original):

| Archivo | SHA-256 |
|---|---|
| `mini2g_141_enhanced_mdfw.bin` | `8ff3f64e7fd80fdbafe708b3776c57b8b97defad08fa35b01eaaa2a88f75ebeb` |
| `mini2g_141_enhanced_osos.bin` | `20bbd69280226c235d6b3c268d1475483aa0229dc5ff233bb73ce971bb5eea6f` |
| `enhanced_141.elf` | `2608c6a37b4d01f0d421d2046deb037c4912092056f4d9d9cc5dc58749482c9b` |
| `pixo141plus-v1.1.0.ipepatch` | `4b26150b24367b0b8a9a87eac241f73719e7213eaaea54bdec6abdc715f1b267` |

`osos` crece de `3.402.816` a `3.615.164` B (`.text` `88.040` B, quedan `120.388` B libres).

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `patches/enhanced_141/` | fuentes C / ASM y linker script por módulo |
| `scripts/` | constructor, verificadores, `make_ipepatch.py`, `apply_patch.py`, `pixo_patcher.py` (fuente de la app de un clic), `pixo_flasher.py` (flasheo guiado), `verify_ipepatch.py` |
| `web/` | parcheador en el navegador (página estática + Pyodide; se ejecuta localmente) |
| `.github/workflows/` | genera los ejecutables de un clic al publicar una versión |
| `dist/` | `.ipepatch` redistribuible (sin bytes de Apple) |
| `docs/` | manuales (ES/EN) y referencia de arquitectura |
| `baselines/`, `build/`, `extracted/` | locales, ignorados por git |

## Créditos

- **sd-zhang** — [ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced) (MIT): reproducción gapless y arquitectura de parches Pixo.
- **rea.tools** — el ecosistema `.ipepatch` que sigue este formato de distribución.
- **`miniwithAlbumV2-2G`** — el diseño de 32 bytes de Album View detrás de `album_view`.
- Rockbox `ipodpatcher` — herramienta de lectura/escritura de firmware.

## Licencia y aviso legal

Código bajo [licencia MIT](LICENSE). Apple, iPod e iPod mini son marcas de Apple Inc.; este proyecto no está afiliado. El `.ipepatch` contiene solo nuestro código, recursos y registros de edición; debés aportar tu propio firmware.
