# Pixo Plus — Firmware mejorado para el iPod mini (1.ª y 2.ª gen.)

[English](README.md) · [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) · [User Manual](docs/USER_MANUAL.md) · [Arquitectura](docs/ARCHITECTURE.md) · [Notas de versión](RELEASE_NOTES.md)

**Pixo Plus** mejora el firmware `1.4.1` de Apple para las dos generaciones del **iPod mini** (modelo `A1051`). Conserva la interfaz y los controles clásicos del iPod y añade reproducción continua sin pausas (*gapless*), un ecualizador con preajustes que no satura, cola de reproducción en directo, búsqueda en la biblioteca, letras incrustadas, salvapantallas con reloj en espera, control fino de volumen para auriculares sensibles, un contador de reproducciones fiel a lo escuchado e interfaz completa en seis idiomas (`English`, `Español`, `Deutsch`, `Français`, `Italiano`, `Português`).

- **iPod mini de 2.ª generación (`2005`, `PP5022`, `7.1.4.1`)** — **Probado en hardware** (`v1.4.0`).
- **iPod mini de 1.ª generación (`2004`, `PP5020`, Apple `3.1.4.1` y HP `6.1.4.1`)** — **`[Experimental]`** (todas las funciones compiladas y verificadas en emulación; agradecemos los reportes en hardware real).

Funciona en iPods formateados en Mac (`HFS+`) o en Windows (`FAT32`), tanto con el Microdrive original como con modificaciones CompactFlash, SD o iFlash. Aquí no se distribuye firmware de Apple: aplicas un archivo `.ipepatch` sobre tu propio firmware original directamente en el navegador o con una utilidad independiente.

## ¿Qué generación de iPod mini tengo?

Ambas generaciones llevan **`A1051`** grabado detrás (y tanto el `3.1.4.1` de Apple como el `6.1.4.1` de HP en 1.ª gen. usan el mismo firmware `PP5020`):

| Generación | Estado | Cómo distinguirla | IPSW oficial `1.4.1` (SHA-256) |
|---|---|---|---|
| **iPod mini 2G (`2005`)** | Probado en hardware | Lleva `4GB` o `6GB` grabados detrás; iconos de la rueda del color de la carcasa | [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (`8811a6c7…49ae9`) |
| **iPod mini 1G (`2004`)** | `[Experimental]` | Solo 4 GB (sin capacidad grabada detrás); iconos de la rueda en gris | Apple: [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (`2fe8d980…5abc2`)<br>HP: [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (`1db1cd67…ca25b`) |

No hace falta adivinar al parchear: el parcheador web, `pixo-plus-patcher`, `pixo-plus-flasher` y `apply_patch.py auto` detectan automáticamente si tu archivo es de 1.ª o de 2.ª generación y rechazan parches que no correspondan.

## Funciones principales

Consulta el [Manual de Usuario](docs/MANUAL_DE_USUARIO.md) para ver todos los controles y ajustes en detalle, o [Arquitectura](docs/ARCHITECTURE.md) para los módulos e información técnica.

### Sonido y auriculares
- **Reproducción sin pausas (Gapless):** enlace continuo con precisión de muestra en archivos ALAC, AAC (`.m4a`) y MP3 con etiqueta LAME, con reactivación anticipada para Microdrive y adaptadores CF/SD/iFlash.
- **Ecualizador sin saturación (`Ajustes → Sonido → EQ`):** sustituye el ecualizador por software de Apple por uno en el coprocesador con margen antirecorte integrado, 9 preajustes (`Desactivado`, `Rock`, `Acústica`, `Jazz`, `Clásica`, `Electrónica`, `Refuerzo graves`, `Refuerzo voz`, `Refuerzo agudos`), ajuste manual de graves y agudos (`-6` a `+9 dB`), modos de graves `Adaptativo` / `130 Hz` / `200 Hz` y frecuencia de agudos seleccionable (`4`, `8` o `10 kHz`).
- **Curva IEM, balance y mezcla mono (`Ajustes → Sonido → Salida audio`):** amplía el rango bajo de auriculares hasta `-79 dB` en pasos finos de `0,5 dB` para monitores intraurales sensibles, añade balance L/R de 13 pasos y mezcla mono, y los desactiva automáticamente por la salida de línea del Dock.
- **Límite de volumen y límite UE (`Ajustes → Sonido`):** techo de volumen en el amplificador de auriculares aplicado después de `Ajuste volumen` (*Sound Check*), además de la opción `Límite vol. UE` para desbloquear al instante los `+9 dB` completos de auriculares en unidades europeas sin reiniciar.
- **Modo del conector (`Ajustes → Sonido → Conector`):** permite elegir `Pausar`, `Reanudar` (reanuda al volver a enchufar si fue la desconexión lo que pausó la música) o `No`. También habilita la pausa automática al desconectar auriculares en el iPod mini de 1.ª gen., donde Apple la dejó desactivada de fábrica.
- **Adaptadores Bluetooth de 30 patillas `[Experimental]` (`Ajustes → Sonido → Adaptador BT`):** alimentación manual de `3,3 V` por el Pin 18 del Dock (con apagado automático en reposo) y control opcional de volumen con la rueda (`Vol. rueda`) en la salida de línea para transmisores Bluetooth sencillos sin batería como WyMod AeroStream (**no** adaptadores con chip MFi de Apple como Kokkia). Pendiente de prueba en transmisores físicos; agradecemos reportes en GitHub Issues.

### Cola, exploración y búsqueda
- **Cola de reproducción en directo:** mantén pulsado el **botón central** sobre cualquier canción, álbum o lista (incluidas listas inteligentes) para elegir `A continuación` o `Al final` sin cortar lo que está sonando. Desde `Cola actual` puedes saltar a cualquier pista pendiente, adelantarla, quitarla o vaciar el resto sin alterar tus listas guardadas.
- **Búsqueda en la biblioteca (`Música → Buscar`):** busca al instante en Artistas, Álbumes y Canciones directamente en memoria sin encender el disco e ignorando mayúsculas y tildes (también se puede añadir al menú principal).
- **Ver álbum y Ver artista:** salta desde `Ahora suena` o desde cualquier canción o álbum a su disco o discografía, y vuelve con una sola pulsación de `MENU` a la lista y fila exactas donde estabas.
- **Listas más cómodas:** salto alfabético rápido `#` / `A–Z` al girar rápido la rueda, orden por año o título (`Título`, `Año+`, `Año-`) independiente para artistas y `Música → Álbumes`, ocultación en `Música → Artistas` de quienes solo aparecen en recopilatorios, y separadores `Disco 1` / `Disco 2` en álbumes múltiples.

### Ahora suena, podcasts y audiolibros
- **Ahora suena en tres líneas:** muestra Título, Artista y Álbum a la vez (`3 lín.` / `2 lín.` en `Ajustes → Pantalla → Ahora suena`).
- **Letras incrustadas:** pulsa el **botón central** en `Ahora suena` para leer letras en texto plano o sincronizadas (`.lrc`) guardadas en archivos MP4/ALAC (`©lyr`) y MP3 (`USLT`, `ULT`, `SYLT`).
- **Smart Scrobble:** suma una reproducción tras escuchar el 50 % de la canción o 4 minutos (lo que ocurra antes), no se deja engañar al adelantar la barra y guarda los datos en el archivo estándar `Play Counts` para iTunes, listas inteligentes y herramientas como iOpenPod.
- **Omitir al mezclar:** respeta la marca *«Omitir al mezclar»* de tus pistas al reproducir en `Aleatorio canciones`.
- **Podcasts y audiolibros:** separa podcasts y audiolibros (`.m4b` / `.aa`) de los menús de música y del modo aleatorio, muestra fechas de publicación y títulos de capítulo en `Ahora suena`, e incorpora `Desde el inicio`, cambio rápido de velocidad en audiolibros y saltos configurables de `10s` a `60s` (`Salto podcast`).

### Sistema, reloj y pantalla
- **Salvapantallas (`Ajustes → Pantalla → Salvapantallas`):** reloj en espera de bajo consumo con estilos `Clásico` y `Plus` (`15s`, `30s` o `1m`) que solo refresca la pantalla una vez por minuto con batería, ignora toques en el bolsillo con `Hold`, despierta con cualquier botón o giro sin cambiar el volumen por accidente y funciona sobre `Bloqueo pantalla`.
- **Porcentaje de batería (`Ajustes → Pantalla → % batería`):** indicador `0%–100%` en la esquina superior derecha (o dentro de `Ajustes → Acerca de` cuando el porcentaje superior está desactivado).
- **Extras y mejoras de uso diario:** **Cronómetro** con centésimas y 64 vueltas en segundo plano, **Bloqueo pantalla** con código de 4 dígitos (se desbloquea al conectar por USB/FireWire en modo de disco), temporizador **Pomodoro**, apagado al **Fin de canción**, **Luz de alarma** parpadeante, accesos configurables en el **Menú principal**, **Mant. Menú** (`Inicio` o `Luz`), 5 velocidades de desplazamiento de texto (`Vel. texto`), submenús ordenados en `Ajustes` (`Sonido`, `Pantalla`, `Reproducción`) y mejoras de estabilidad para el LCD y la Click Wheel.

## Cómo instalar

### Opción 1: Parchear el IPSW oficial y actualizar con iTunes o Finder (Lo más sencillo)

1. Descarga el `.ipsw` oficial `1.4.1` de tu generación (conserva una copia sin modificar por si alguna vez quieres volver al firmware de fábrica):
   - **Mini 2G:** [`iPod_7.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2690.20060912.PdMin/iPod_7.1.4.1.ipsw) (SHA-256 `8811a6c77cd478c1051c1a3de0aef26b2f341abdd76ae040a046c49d6a949ae9`)
   - **Mini 1G (Apple) `[Experimental]`:** [`iPod_3.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2688.20060912.iDMni/iPod_3.1.4.1.ipsw) (SHA-256 `2fe8d980cb7d7d54adcc53ef715b2753020f24120a6eb7552a9fc1d8ae95abc2`)
   - **Mini 1G (HP) `[Experimental]`:** [`iPod_6.1.4.1.ipsw`](https://secure-appldnld.apple.com/iPod/SBML/osx/bundles/061-2689.20060912.ipDmn/iPod_6.1.4.1.ipsw) (SHA-256 `1db1cd67c939d22c4a43f6dc5674de2922af81ede0159290143a18e527eca25b`)
2. Parchéalo en el [parcheador en el navegador](https://rosselman.github.io/ipod-mini-pixo-plus/web/) (se ejecuta localmente en tu equipo) o con la aplicación `pixo-plus-patcher` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest).
3. Conecta el iPod, abre iTunes (o Finder en macOS), mantén pulsada la tecla **Opción** (Mac) o **Mayús / Shift** (Windows), haz clic en **Actualizar** (mantiene tu música) o **Restaurar** (borra el iPod) y elige el `.ipsw` parcheado. En cualquier caso, haz antes una copia de seguridad de tu música.
4. Al reiniciar el iPod, comprueba que `Ajustes → Acerca de` indique **`1.4.1 Plus`**.

### Opción 2: Asistente de flasheo directo (Sin iTunes)

Descarga `pixo-plus-flasher-<windows-x64.exe / macos / linux-x64>` desde la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) y coloca [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (de Rockbox) en la misma carpeta. Pon el iPod en modo de disco (Disk Mode) y ejecútalo con permisos de administrador (`sudo` en macOS/Linux):

```sh
sudo ./pixo-plus-flasher-linux-x64          # añade --device /dev/sdX si no lo detecta solo
```

Guarda una copia de seguridad en `~/pixo-plus-backups/`, detecta si es 1G o 2G, comprueba que sea `1.4.1` original, aplica el parche, pide confirmación con `YES`, lo escribe y verifica la lectura. Para volver atrás, usa `--restore <copia>.bin`. (Si la detección automática de unidad falla en tu sistema, usa la Opción 3).

### Opción 3: Volcado y escritura manual con `ipodpatcher`

> [!WARNING]
> Guarda siempre tu volcado original de respaldo, carga la batería al menos al 50 % y no desconectes el iPod durante la escritura.

Necesitas [`ipodpatcher`](https://www.rockbox.org/wiki/IpodPatcher) (Rockbox) y cualquiera de estas tres herramientas para aplicar el parche:

| Herramienta | Ideal para | Uso |
|---|---|---|
| **A. Parcheador web** | No instalar nada | Abre **https://rosselman.github.io/ipod-mini-pixo-plus/web/**, arrastra tu volcado 1G o 2G y descarga el archivo parcheado |
| **B. App de escritorio** | Sin Python | Descarga `pixo-plus-patcher-<windows-x64.exe / macos / linux-x64>` de la [última versión](https://github.com/Rosselman/ipod-mini-pixo-plus/releases/latest) y abre o arrastra encima tu volcado |
| **C. Script en Python** | Terminal / scripts | `python3 scripts/apply_patch.py auto ENTRADA SALIDA` (Python 3.9+, solo biblioteca estándar) |

*(Nota: los ejecutables no están firmados digitalmente; macOS puede pedirte autorizarlos en Ajustes del Sistema → Privacidad y seguridad, y Windows SmartScreen puede mostrar «Más información → Ejecutar de todas formas»).*

1. Pon el iPod en **Disk Mode** (mantén `MENU + Select` hasta que se reinicie y, al salir la manzana, mantén `Select + Reproducir/Pausa`).
2. Extrae tu firmware actual y guarda una copia en lugar seguro:
   ```sh
   ipodpatcher -r stock_mdfw.bin                          # partición de firmware completa
   # o lectura directa de partición (MacPod = partición 2, WinPod = partición 1):
   sudo dd if=/dev/sdX2 of=stock_mdfw.bin bs=1M           # Linux (macOS: /dev/rdiskXs2, bs=1m)
   ```
3. Aplica el parche con A, B o C. Desde Python:
   ```sh
   python3 scripts/apply_patch.py auto stock_mdfw.bin pixo-plus_mdfw.bin
   # o indicando explícitamente el parche:
   python3 scripts/apply_patch.py dist/pixo-plus-v1.4.0-mini2g.ipepatch stock_mdfw.bin pixo-plus_mdfw.bin
   python3 scripts/apply_patch.py dist/pixo-plus-v1.4.0-mini1g.ipepatch iPod_3.1.4.1.ipsw iPod_3.1.4.1_pixo-plus.ipsw
   ```
   Admite volcados MacPod de 32 MiB, WinPod de 39,19 MiB (`41.094.144` B), imágenes compactas `!ATA`, paquetes `.ipsw` de Apple/HP e imágenes `osos` sueltas (`ipodpatcher -rb`), incluidos volcados que ya tuvieran el parche Album View. Verifica el SHA-256 antes de guardar y nunca sobrescribe archivos existentes.
4. Escribe la imagen parcheada en el iPod:
   ```sh
   ipodpatcher -w pixo-plus_mdfw.bin                      # partición completa
   ipodpatcher -wb pixo-plus_osos.bin                     # si extrajiste solo osos (-rb)
   sudo dd if=pixo-plus_mdfw.bin of=/dev/sdX2 bs=1M conv=fsync   # alternativa directa
   ```

## Compilar desde el código fuente

Requiere `arm-none-eabi-gcc`, `binutils-arm-none-eabi` y Python 3 con `pyelftools`.

```sh
sudo apt install gcc-arm-none-eabi binutils-arm-none-eabi   # macOS: brew install arm-none-eabi-gcc

# Mini 2G (por defecto):
cp /ruta/a/tu/stock_mdfw.bin baselines/stock_mdfw.bin       # ver baselines/README.md
python3 scripts/build_enhanced_141.py
python3 scripts/verify_build_141.py && python3 scripts/verify_battery_precision.py

# Mini 1G [Experimental] (escribe en build/mini1g/):
python3 scripts/build_enhanced_141.py --target mini1g --input baselines/mini1g/3.1.4.1/Firmware-3.2.6.1
python3 scripts/verify_mini1g_m1b.py && python3 scripts/verify_mini1g_m2.py && python3 scripts/verify_mini1g_m3.py

# Generar y verificar ambos paquetes .ipepatch:
python3 scripts/make_ipepatch.py && python3 scripts/verify_ipepatch.py
```

Sumas SHA-256 oficiales de `v1.4.0`:

| Destino | Archivo | SHA-256 |
|---|---|---|
| `mini2g` | `dist/pixo-plus-v1.4.0-mini2g.ipepatch` (`108.726` B) | `5b56ed95642cfe5a394f42bfed0f32acb805e177b25cfdd25e85b2d88a81e93b` |
| `mini2g` | `mini2g_141_enhanced_mdfw.bin` (MacPod 32 MiB) | `53f52ccef6745f3bdaca6fc225558d32f99345ea1e5fc05993980b37b88a635c` |
| `mini2g` | `mini2g_141_enhanced_osos.bin` (`3.722.920` B) | `fdb8772bb6706cb115c051f701ab89415cb9e893075f18ec65af02e866340079` |
| `mini2g` | `build/enhanced_141.elf` (`233.384` B) | `b3bb3d898f0f8dd8094c45ae4a077e395686ad7c25b0b50534bc11425533e42f` |
| `mini1g` `[Exp.]` | `dist/pixo-plus-v1.4.0-mini1g.ipepatch` (`108.813` B) | `f1216dd640efa1abdfcb2eafff7011c5a2c6db40f28f472226ad851788cc199d` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_fw.bin` (`4.829.184` B `!ATA` compacto) | `b025a787e1a242e911ee888e0c6e2cb29af15b81cfcc25eac7e4e9e4d9f6bbb7` |
| `mini1g` `[Exp.]` | `mini1g_141_enhanced_osos.bin` (`3.723.044` B) | `522837fdea07d9463472a735bbdaa84cada5c99e24bc9026cd50f22a9577b402` |
| `mini1g` `[Exp.]` | `build/mini1g/enhanced_141.elf` (`233.524` B) | `fc8e511097aec5a74e225aa576e366834f5f7dc6910f67befbf4911cfee47407` |

## Estructura del repositorio

| Ruta | Contenido |
|---|---|
| `patches/enhanced_141/` | Módulos C/ASM para ARM, `common/fw_addrs.h` (`mini2g` / `mini1g`) y script de enlazado |
| `scripts/` | Constructor, suites de verificación, `make_ipepatch.py`, `apply_patch.py`, `pixo_patcher.py`, `pixo_flasher.py` |
| `web/` | Parcheador estático en el navegador (Pyodide, ejecución local) |
| `dist/` | Parches `.ipepatch` redistribuibles `v1.4.0` (sin código de Apple) |
| `docs/` | Manuales de usuario (ES/EN) y documentación técnica de arquitectura |
| `.github/workflows/` | Compilación automatizada de ejecutables y activos `.ipepatch` |
| `baselines/`, `build/`, `extracted/` | Entradas locales y archivos generados al compilar (ignorados por git) |

## Créditos

- **sd-zhang** — [ipod-enhanced](https://github.com/sd-zhang/ipod-enhanced) (MIT): reproducción gapless y arquitectura base de parches Pixo en 4G.
- **rea.tools** — formato `.ipepatch` utilizado para distribuir los parches.
- **`miniwithAlbumV2-2G`** — inspiración para el diseño de tres líneas en `Ahora suena`.
- **Rockbox `ipodpatcher`** — herramienta de lectura y escritura de la partición de firmware.

## Licencia

Publicado bajo la [licencia MIT](LICENSE). Apple, iPod e iPod mini son marcas comerciales de Apple Inc.; este proyecto es independiente y no está afiliado con Apple.
