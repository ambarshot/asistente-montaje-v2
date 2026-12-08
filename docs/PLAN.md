# Plan de la v2 — Asistente de montaje

_Plan de la Fase C, aprobado por el usuario el 2026-11-10._

## 1. Qué es y para quién

App de escritorio para Windows que hace el trabajo tedioso previo al montaje: copia
segura del material, conversión, análisis, transcripción y **líneas de tiempo ya
preparadas** que se abren en cualquier editor. Pensada para proyectos pequeños sin
guion garantizado (reels, videoclips, eventos, entrevistas) y, si hay papeles
(guion, parte de script, canción), los aprovecha.

**Éxito:** arrastro las tarjetas, elijo el tipo de trabajo, pulso un botón y al
volver tengo el proyecto organizado y un XML que abro en Premiere o DaVinci con las
secuencias hechas. Mis compañeros lo instalan con un .exe.

**No es:** un editor de vídeo, un plugin, ni nada que suba material a internet.

**Sería un fracaso si:** toca un original, se cuelga con un archivo raro, o vuelve a
pasar lo de la v1 (mucho análisis y ningún XML ni instalador).

Las reglas fijas están en `CLAUDE.md` y no se repiten aquí.

## 2. Formas de construirla (y la elegida)

| | A. Ventana ligera + interfaz web (**elegida**) | B. PySide6 + QtWebEngine | C. Electron/Tauri + Python |
|---|---|---|---|
| Qué es | Python con `pywebview`: una ventana que usa el motor web que Windows ya trae (WebView2, el de Edge) | Python con Qt, que lleva su propio navegador dentro | Otra tecnología para la ventana y Python por detrás |
| Instalador | El más pequeño (unos 150–200 MB menos que B) | Grande | Grande y dos tecnologías |
| Pruebas | El motor es el mismo que usa webapp-testing | Motor distinto al de las pruebas | Igual que A |
| Riesgo | Menos rodada que Qt; hay que comprobar el arrastre de carpetas | Muy rodada | Complica instalador y mantenimiento |

**Por qué A:** instalador mucho más ligero y lo que se prueba es lo que ve el usuario.
**Red de seguridad:** la ventana es solo un marco de unas 100 líneas; toda la app vive
detrás de un servidor local. Si en la Fase 1 el arrastre de carpetas o WebView2 dan
guerra, se cambia el marco a B sin tocar nada más.

## 3. Arquitectura

```
 Ventana (pywebview)  ──muestra──▶  Interfaz HTML/CSS/JS (tokens de Hallmark)
                                          │  pide cosas / recibe progreso
                                          ▼
                              Servidor local (solo 127.0.0.1)
                                          │
        ┌──────────────┬──────────────┬───┴──────────┬──────────────┐
     proyecto        medios          voz          montaje        exportar
   (datos, cola   (tarjetas, copia, (Whisper,   (puntuación,   (XML FCP7, FCPXML,
    de trabajos,   metadatos, CFR,   glosario,   sincronía,     Excel, Word, SRT)
    informe)       proxies, análisis) búsqueda)  beats, silencios)
                                          │
                       ffmpeg / ffprobe / exiftool (programas aparte)
```

- **Lenguaje:** Python 3.12 (se reutiliza lo aprendido en la v1).
- **Servidor local:** FastAPI + uvicorn, solo accesible desde el propio PC (127.0.0.1,
  puerto al azar y clave de sesión). No abre nada a la red ni dispara el cortafuegos.
- **Interfaz:** HTML + CSS + JavaScript sencillo, sin framework ni paso de compilación.
  Todo el CSS con tokens de Hallmark. Modo oscuro, español, teclado completo.
- **Datos del proyecto:** una base de datos SQLite dentro de la carpeta del proyecto
  (clips, avisos, notas, transcripciones con búsqueda rápida). Las medidas pesadas del
  análisis, en archivos aparte con número de versión (como en la v1).
- **Trabajos largos:** cola propia. Cada clip y cada paso van aislados, con límite de
  tiempo, en procesos aparte: si uno falla o se cuelga, se mata, se anota en el informe
  y se sigue. Se puede cancelar y **reanudar** (lo ya hecho no se repite).
- **Pasos como piezas:** cada paso (copiar, convertir, proxies, analizar, transcribir…)
  es un módulo pequeño con la misma forma: se enciende o apaga, declara de qué depende
  y devuelve resultado o incidencia. Un **perfil** es simplemente una lista de pasos
  encendidos y sus ajustes.
- **Línea de tiempo neutra:** un único modelo interno (bins, clips, secuencias, pistas,
  marcadores, en fotogramas exactos) y un "escritor" por formato: XML FCP7 y FCPXML.
- **Sin dependencias pesadas nuevas:** sincronía por sonido y detección de beats se
  hacen con numpy (ya necesario), no con librerías grandes.

### ffmpeg: versión GPL (decidido)
ffmpeg, ffprobe y exiftool van como **programas aparte** en `tools/`; la app solo los
ejecuta, no mezcla su código. Con la GPL tenemos libx264/libx265 en todos los PCs.

- **Conversión a fps fijos:** NVENC si hay NVIDIA → Quick Sync/AMF si hay Intel/AMD →
  **libx264** por CPU (libx265 para material de 10 bits/HDR). ProRes deja de ser
  necesario: el archivo ocupa parecido al original en vez de 25 veces más.
- **Proxies:** mismo orden, acabando en libx264.
- **Para cumplir la licencia:** carpeta `licencias/` en el instalador con el texto de la
  GPLv3, un aviso de qué ffmpeg es (origen, versión y huella SHA-256) y dónde está su
  código fuente; y un zip de ese código fuente guardado junto a cada instalador que se
  reparta. Lo mismo para exiftool. Visible también en "Acerca de".
- GPL frente a LGPL: las obligaciones prácticas son casi las mismas; la LGPL solo
  compensaría si la app se vendiera cerrada y se quisiera cero dudas legales.

## 4. Flujo y pantallas

Cinco pantallas, diseñadas enteras antes de programar ninguna (lección 2 de la v1):

1. **Proyecto** — crear o abrir. Se elige el tipo de trabajo (reel, videoclip, evento,
   entrevista, cortometraje) y, si los hay, los extras: guion, canción, parte de script.
2. **Importar** — arrastrar tarjetas o carpetas. Copia verificada, clasificación por
   lo que el archivo contiene de verdad y carpetas ordenadas. También permite
   "usar el material donde está" sin copiar.
3. **Preparar** — lista de pasos con interruptor, un botón "Empezar", progreso por
   paso, cancelar, y al final el informe con lo que fue raro.
4. **Visionado** — tabla de clips con puntuación, avisos, **mi nota (buena / mala /
   dudosa) y comentario**, y la transcripción. Aquí están Buscar y el montaje por texto.
5. **Exportar** — qué secuencias y documentos quiero y en qué formato.

Más **Ajustes** (glosario, modelo de voz, carpetas) y **Acerca de** (licencias).

### Qué entrega
- **XML FCP7** (Premiere, DaVinci, FilmCraft) y **FCPXML**, con:
  - Bins iguales a las carpetas de la plantilla del proyecto (desde la Fase 3), con las
    carpetas fijas como bins aunque estén vacías; en cortos, además escena / plano / toma.
  - **Todas las secuencias que genera la app van al bin «Secuencias»** (el último), que
    también sirve para guardar las del montador.
  - Secuencia **Todo el material** en orden de rodaje (Fase 2).
  - **Stringouts por día y por cámara** (Fase 4, con el motor de pasos: cada uno se puede
    activar o desactivar).
  - Secuencia **Selects**: los mejores tramos ya recortados (Fase 7).
  - Secuencia **Sincronizado**: en videoclip, la canción abajo y cada toma alineada en
    su pista; en entrevista/evento/corto, el audio de la grabadora bajo su cámara (Fase 5).
  - Secuencia **Multicámara**: cada cámara en su pista, alineadas por sonido, con el audio
    de la grabadora (Fase 5). Va como secuencia normal con una pista por cámara: el XML
    no crea con seguridad una "secuencia de origen multicámara" de Premiere; el montador
    la convierte (comprobarlo en la Fase 5).
  - **Assembly del corto** desde el parte de script: tomas buenas ordenadas por escena y
    plano (Fase 8, junto al cruce del parte).
  - Secuencia **Sin silencios** y secuencia **Montaje por texto / por guion** (Fase 9).
  - Marcadores: avisos técnicos, buena/mala, **beats de la canción**.
- **Hoja de visionado (Excel)**, **transcripción (Word/TXT)** e **informe** del proceso.
- **Subtítulos .srt de la pieza final.**

### Funciones nuevas o cambiadas
- **Puntuación de selects (0–100)** por tramo: nitidez medida, estabilidad, sonido y
  avisos, con pesos distintos según el perfil. Siempre se explica el porqué de la nota,
  y **mi nota manual manda** sobre la automática.
- **Aviso "Borroso o barrido"** para los tramos que la v1 se tragaba, y **"Barrido
  intencionado"** (movimiento sostenido en una dirección): informa y no resta puntos;
  en reel y videoclip se marca como posible transición.
- **Sincronizar por sonido** comparando el audio de cada toma con la canción o la
  grabadora. Lo que no encaje con seguridad se deja sin colocar y se avisa.
- **Beats y BPM** de la canción como marcadores, con ajuste manual (mitad/doble,
  desplazar) por si la detección no acierta.
- **Montaje por texto:** marco frases en la transcripción y sale la secuencia; con
  guion, las ordena según el guion.
- **Quitar silencios:** secuencia con las pausas recortadas (umbral ajustable).
- **Hoja de visionado como parte de script de posproducción:** columnas de puntuación,
  mi nota y comentario. Se puede **rellenar en Excel y volver a importarla**.
- **Parte de script (cortometrajes):** importar Excel/CSV, indicar una vez qué columna
  es cada cosa (se guarda como plantilla) y cruzarlo con los clips por nombre de clip,
  y si no, por código de tiempo u orden y hora. Lo que no case se enseña para
  resolverlo a mano. Las tomas buenas y malas quedan en la hoja y como marcadores y
  nombres en el XML.
- **SRT de la pieza final:** arrastro el vídeo ya exportado y obtengo el .srt con
  líneas cortas para reels. **Aplica siempre el glosario de nombres propios** del
  proyecto (el mismo de la transcripción), y si cambio el glosario se repasa el .srt
  sin volver a transcribir. Más adelante, opción de sacarlo del
  XML del montaje final reutilizando las correcciones ya hechas.

### Lo que quito o cambio de la v1
- **Fuera:** .srt por clip; ProRes como salida obligada; PySide6-Fluent-Widgets;
  ffmpeg "el que haya en el PATH".
- **Fuera por ahora:** agrupar tomas repetidas (difícil de afinar, poco retorno).
- **Cambia:** el análisis técnico deja de ser el centro. Solo produce avisos y puntos;
  nunca bloquea ni retrasa el XML.
- **Cambia:** las pruebas de interfaz se hacen contra el servidor local con datos
  falsos, no arrancando la ventana real (eran frágiles).

## 5. Fases

Una fase por conversación. Cada una empieza con su plan detallado de tareas, termina
con algo que el usuario puede probar y **vuelve a generar el instalador**.

| Fase | Qué se hace | Qué pruebas tú |
|---|---|---|
| **1. Esqueleto e instalador** | Ventana, servidor local, pantalla base con Hallmark (oscuro, teclado), arrastrar una carpeta, un trabajo de prueba con progreso y cancelar. **Primer instalador .exe** con ffmpeg GPL y licencias. | Instalarlo en tu PC y en el de un compañero; arrastrar una carpeta. |
| **2. XML cuanto antes** | Leer metadatos de una carpeta (sin copiar), modelo de línea de tiempo, XML FCP7 y FCPXML con bins, "Todo el material" y marcadores de prueba. | Abrirlo en Premiere y DaVinci con la lista de 9 comprobaciones (colores de marcador, tildes, vertical…). |
| **3. Importar de verdad** | Proyecto, tarjetas por marca, copia verificada, clasificación, rutas validadas, informe, reanudar. | Importar una tarjeta real; comprobar que el original queda intacto. |
| **4. Preparar** | Motor de pasos con interruptores, fps fijos, proxies, elección automática de codificador, primera versión de perfiles. Stringouts por día y por cámara. | Material de iPhone; probar en un PC sin NVIDIA. |
| **5. Sonido y ritmo** | Sincronizar por sonido, beats/BPM, secuencias Sincronizado y Multicámara (con el audio de la grabadora). | Un videoclip con su canción y un evento con grabadora. |
| **6. Voz** | Descarga del modelo, transcripción, glosario, Buscar, Word/TXT. | Una entrevista corta. |
| **7. Análisis y selects** | Avisos (incluidos borroso/barrido y barrido intencionado), puntuación, secuencia Selects. | Comparar las notas con tu criterio en un proyecto conocido. |
| **8. Visionado y partes** | Pantalla Visionado, notas buena/mala, pestaña «Partes y guion» (plantilla, prompt para tu IA, importar y validar), hoja Excel (exportar y reimportar), parte de script para cortos y assembly (tomas buenas por escena y plano). | Un parte de script real tuyo. |
| **9. Texto** _(versión 2, pendiente)_ | Montaje por texto o por guion, quitar silencios. | Entrevista y reel hablado. |
| **10. Subtítulos finales** _(versión 2, pendiente)_ | SRT a partir de la pieza exportada, con el glosario de nombres propios aplicado. | Un reel terminado con nombres propios. |
| **11. Cierre** | Perfiles afinados, repaso de accesibilidad, manual de usuario, instalador final. | Que un compañero lo instale y use sin ayuda. |

Las fases 1 y 2 son las importantes: resuelven justo lo que la v1 nunca tuvo. "Sonido y
ritmo" va en la 5 porque videoclips y eventos son el trabajo más frecuente. De la 6 en
adelante el orden se puede cambiar según lo que más urja.

### Reorganización (el autor, 2026-12-08): acabar la app ya
**Imprescindible para la versión 1** (se encadenan sin pedir visto bueno de cada plan; cada
plan se escribe aquí abajo y las decisiones van a `docs/ESTADO.md` con su porqué):
1. **Fase 5** — terminar: Tarea 12 (material real en `C:\prueba\brutos-reales\`, solo
   lectura) y Tarea 13 (cierre).
2. **Fase 6** — transcripción (voz).
3. **Fase 7** — análisis y selects.
4. **Fase 8** — visionado, **pestaña «Partes y guion»** (plantilla Excel/CSV, botón «Copiar
   prompt para tu IA», importar y validar la tabla) y assembly del corto. La app no usa
   ninguna IA por dentro: el prompt solo se copia.
   **Parte real (el autor, 2026-12-08):** probar con el parte real
   `C:\prueba\brutos-reales\7_cortometraje\parte_script\SCRIPT_FARO.pdf` (nuestros clips
   C0341–C0347 en la página 5) y releer `C:\prueba\brutos-reales\LEEME.txt` como respuesta
   correcta. Ya no se inventa un parte. La tabla y el prompt deben aguantar partes distintos:
   - varias jornadas en un PDF, cada una de una persona;
   - columnas que faltan o se usan distinto (sin archivo de sonido, sin escena);
   - «lo mismo que arriba» con ↓, '' o rayas;
   - tachones y números corregidos encima;
   - valoraciones: BUENA, MALA, ✓, ✗, «?», subrayado/amarillo, «vídeo ✓ audio ✗»;
   - sonido escrito de varias formas («MONO-080101-002», «Mono 07», «MONO 08») → emparejar
     con el archivo real (080101-002.wav);
   - filas de clips que no están en el material: se ignoran sin error.
   - lo que el parte cita y falta en el material (p. ej. el sonido 080101-008 de C0347) se avisa,
     sin inventarlo.
   El prompt pide a la IA que no invente: lo que no se lea bien va con «dudoso» en una
   columna aparte, para que el autor lo revise antes de importar.
5. **Fase 11** — instalador final (perfiles afinados, repaso de accesibilidad, manual).

Cada fase cierra con revisión independiente (skill `requesting-code-review`, subagente que
no escribió el código), arreglos con su test, ESTADO.md, commit y push.
Solo se para por: pruebas en Premiere (lista con pasos exactos), un bloqueo tras varios
intentos razonables, o una decisión que no se pueda deshacer.

**Pendiente para una versión 2** (no se hacen ahora):
- **Fase 9** — montaje por texto o por guion y quitar silencios.
- **Fase 10** — subtítulos .srt de la pieza final con glosario.

## 6. Qué mejora respecto a la v1

| v1 | v2 |
|---|---|
| Sin instalador; XML solo en un prototipo perdido | Instalador en la fase 1, XML en la 2, y build en cada fase |
| Interfaz Qt difícil de diseñar, cero accesibilidad | HTML/CSS con Hallmark, accesible desde la primera pantalla |
| Pantallas diseñadas sobre la marcha (y fusionadas después) | Flujo completo de 5 pantallas definido antes de programar |
| Tareas en hilos: un archivo raro podía bloquear | Procesos aparte con límite de tiempo, cancelar y reanudar |
| Resultados en archivos sueltos | Base de datos del proyecto con búsqueda rápida |
| Sin perfiles | Perfiles = listas de pasos, fáciles de añadir |
| Barridos invisibles, sin puntuación | Avisos nuevos y puntuación explicada, corregible a mano |
| Sin sincronía, beats, montaje por texto ni partes de script | Incluidos |
| Sin gráfica: ProRes enorme | libx264/libx265 para todos |
| Rutas de destino con sorpresas | Validación de rutas desde la fase 3, con tests de tildes, ñ y otras unidades |

## 7. Riesgos y dudas que se resuelven probando

- **Arrastrar carpetas en pywebview** (obtener la ruta real): se comprueba en la fase 1;
  plan B, QtWebEngine.
- **WebView2 en Windows 10:** casi siempre está; el instalador lo comprueba y, si
  falta, lo instala.
- **Colores de marcador y subclips en Premiere; importación en FilmCraft:** sin
  confirmar. Fase 2; plan B, prefijos en el nombre del marcador.
- **Beats en música real** y **sincronía con audio de cámara malo:** por eso llevan
  ajuste manual y aviso de "no estoy seguro".
- **Cruce del parte de script:** depende de cómo esté hecho el parte; hará falta un
  ejemplo real del usuario en la fase 8.
- **Firma del instalador:** sin certificado saldrá el aviso de SmartScreen; se explica
  en el manual. Comprarlo es decisión del usuario.

## 8. Lo que queda para el plan de cada fase

Nombres exactos de módulos, tablas de la base de datos, fórmulas y pesos de la
puntuación, umbrales, y el diseño visual de cada pantalla (se hace con Hallmark en la
fase 1 y se enseña antes de programar el resto).

---

# Fase 1 — Esqueleto e instalador: plan detallado

> **Para quien lo ejecute:** seguir con superpowers:executing-plans, tarea a tarea, con
> casillas `- [ ]`. Escrito el 2026-11-10 sin visto bueno del usuario (trabajo nocturno
> autorizado); las elecciones dudosas están en `docs/ESTADO.md` → "Decisiones tomadas sin ti".

**Objetivo:** una app que se instala con un .exe, abre una ventana oscura en español,
acepta una carpeta (arrastrándola o con "Elegir carpeta…"), lanza un trabajo de prueba
con progreso y Cancelar, y trae ffmpeg/ffprobe GPL con sus licencias.

**Arquitectura:** paquete Python `asistente` en `src/`. `ventana.py` (marco pywebview)
arranca `servidor.py` (FastAPI en 127.0.0.1, puerto al azar, clave de sesión) y muestra
`web/` (HTML+CSS+JS sin framework). La lógica (`rutas`, `carpetas`, `trabajos`,
`inventario`) no sabe nada de la interfaz.

**Tecnología:** Python 3.12 (`.venv` con uv) · FastAPI + uvicorn · pywebview 6 (WebView2)
· pytest + Playwright (canal `msedge`, el Edge del sistema: mismo motor que WebView2)
· PyInstaller onedir · Inno Setup 6.7.3 portátil (NuGet `Tools.InnoSetup`) · ffmpeg GPL
de BtbN (rama 9.0) · tokens de Hallmark, tema Midnight, ámbito "app".

## Restricciones globales
- Nada fuera de la carpeta del proyecto: cachés de uv, npm, PyInstaller y Playwright
  dentro de `.herramientas/` (ignorada por git). Nada que pida administrador.
- La app solo escucha en `127.0.0.1`; todas las rutas `/api/*` exigen la cabecera
  `X-Clave` con la clave de sesión.
- La lógica nunca abre, mueve ni modifica archivos del material: el trabajo de prueba
  solo lista y lee tamaños (`os.scandir` + `stat`).
- Datos de usuario en `%APPDATA%\AsistenteMontajeV2` (la v1 usa `AsistenteMontaje`: no
  tocarla) (o en `ASISTENTE_DATOS` si está
  definida, para tests). Nunca en la carpeta de instalación.
- Textos al usuario en español sencillo: qué ha pasado / qué hacer / detalle plegado.
- CSS: solo tokens (`tokens.css`); primera línea, el sello de Hallmark.
- Tests: `pytest -q`, sin internet, sin material real.

## Estructura de archivos
```
pyproject.toml                 dependencias y config de pytest
src/asistente/__init__.py      NOMBRE_APP="Asistente de montaje", __version__="0.1.0"
src/asistente/__main__.py      entrada: ventana o --comprobar <json>
src/asistente/rutas.py         ruta_recurso(), carpeta_datos(), buscar_herramienta()
src/asistente/registro.py      log a carpeta_datos()/registro.log
src/asistente/carpetas.py      validar_carpeta()
src/asistente/trabajos.py      Contexto, GestorTrabajos, Cancelado
src/asistente/inventario.py    revisar_carpeta() — el trabajo de prueba
src/asistente/servidor.py      crear_app(clave, gestor) — API + estáticos
src/asistente/ventana.py       pywebview: servidor en hilo, soltar, elegir carpeta
src/asistente/comprobar.py     comprobaciones de arranque (para la build)
src/asistente/web/             index.html, tokens.css, base.css, app.css, app.js
tests/                         un test_*.py por módulo + test_interfaz.py
empaquetado/herramientas.json  URLs fijas + SHA-256 (ffmpeg, código fuente, Inno)
empaquetado/asistente.spec     PyInstaller onedir, sin UPX, sin consola
empaquetado/instalador.iss     Inno Setup por usuario, comprueba WebView2
scripts/preparar_herramientas.py  descarga y verifica tools/ y .herramientas/
scripts/licencias.py           genera licencias/ (avisos ffmpeg y terceros)
scripts/build.ps1              todo en un paso → dist/instalador/*.exe
licencias/GPL-3.0.txt          texto de la GPLv3
```

## Puntos a vigilar (los fija un test de la tarea indicada)
1. Ruta con espacios, tildes, ñ y º → se acepta y se muestra tal cual (Tareas 2 y 3).
2. Soltar un archivo en vez de una carpeta → "Eso es un archivo…", nada se rompe (Tarea 2).
3. Subcarpeta sin permiso → se anota como incidencia y se sigue (Tarea 3).
4. Fallo inesperado en el trabajo → estado `error` con mensaje sencillo; la app sigue (Tarea 4).
5. Otra web del PC llamando a la API sin clave → 403 (Tarea 5).

---

### Tarea 0: Entorno y esqueleto del paquete
**Archivos:** `pyproject.toml`, `src/asistente/__init__.py`, `tests/conftest.py`,
`.gitignore` (añadir `.herramientas/`, `tools/`, `.hallmark/shots/`).
- [ ] `.venv` con uv (Python 3.12) y `UV_CACHE_DIR=.herramientas/uv-cache`.
- [ ] `pyproject.toml`: dependencias `fastapi`, `uvicorn`, `pywebview`; extra `dev`:
  `pytest`, `httpx`, `playwright`, `pyinstaller`. pytest: `testpaths=["tests"]`,
  `pythonpath=["src"]`, marca `interfaz`.
- [ ] `conftest.py`: fixture autouse que pone `ASISTENTE_DATOS` en `tmp_path`.
- [ ] `pytest -q` sin errores. Commit.

### Tarea 1: Rutas
**Archivos:** `src/asistente/rutas.py`, `tests/test_rutas.py`.
**Produce:** `ruta_recurso(*partes) -> Path` (base `sys._MEIPASS` si `sys.frozen`, si no
`src/asistente`); `carpeta_datos() -> Path` (crea si falta; `ASISTENTE_DATOS` o
`%APPDATA%/AsistenteMontajeV2`); `raiz_app() -> Path` (carpeta del exe si frozen; si no, la
raíz del repositorio); `buscar_herramienta(nombre) -> Path | None` (primero
`raiz_app()/tools/<nombre>.exe`, luego `shutil.which`).
- [ ] Tests: `test_recurso_en_desarrollo`, `test_recurso_congelado`,
  `test_datos_usa_variable`, `test_datos_se_crea`, `test_herramienta_prefiere_tools`,
  `test_herramienta_ausente_devuelve_none`.
- [ ] Rojo → implementar → verde. Commit.

### Tarea 2: Validar carpeta
**Archivos:** `src/asistente/carpetas.py`, `tests/test_carpetas.py`.
**Produce:** `validar_carpeta(ruta: str) -> Path` o lanza
`CarpetaNoValida(mensaje, detalle)`. Mensajes exactos:
vacío → "No has indicado ninguna carpeta."; no existe → "No encuentro esa carpeta.
Puede que se haya desconectado el disco o la tarjeta."; es archivo → "Eso es un
archivo, no una carpeta. Arrastra la carpeta que lo contiene."; sin permiso →
"No tengo permiso para abrir esa carpeta.". Quita comillas y espacios de los extremos.
- [ ] Tests para cada caso + `test_tildes_y_espacios` (`"Rodaje Año 2º/Tarjeta ñ"`).
- [ ] Rojo → verde. Commit.

### Tarea 3: Gestor de trabajos
**Archivos:** `src/asistente/trabajos.py`, `tests/test_trabajos.py`.
**Produce:** `class Cancelado(Exception)`; `Contexto` con `progreso(hecho: int, total:
int | None, texto: str)`, `comprobar_cancelado()` (lanza `Cancelado`),
`incidencia(texto: str)`; `GestorTrabajos.lanzar(tipo: str, funcion, *args) -> str` (id)
ejecuta `funcion(ctx, *args)` en un hilo; `obtener(id) -> dict | None` con
`{id, tipo, estado, hecho, total, texto, resultado, incidencias, error}`; estados
`en_marcha | terminado | cancelado | error`; `cancelar(id) -> bool`. `error` =
`{"mensaje": "Algo ha fallado en este trabajo. La app sigue funcionando.", "detalle": str}`
y se escribe en el log. (Procesos aparte con límite de tiempo: Fase 4.)
- [ ] Tests: `test_termina_con_resultado`, `test_progreso_visible`, `test_cancelar`,
  `test_excepcion_es_error_y_sigue`, `test_id_desconocido`.
- [ ] Rojo → verde. Commit.

### Tarea 4: Trabajo de prueba "Revisar carpeta"
**Archivos:** `src/asistente/inventario.py`, `tests/test_inventario.py`.
**Produce:** `revisar_carpeta(ctx, ruta: Path) -> dict` con
`{"archivos": int, "bytes": int, "por_tipo": {"video": {"archivos", "bytes"}, "audio", "foto",
"otros"}}`. Tipos por extensión (minúsculas): vídeo `mp4 mov mxf mts m2ts avi mkv braw
r3d crm insv`, audio `wav mp3 m4a aac flac aif aiff bwf`, foto `jpg jpeg png heic dng arw
cr2 cr3 nef tif tiff`. Dos pasadas: listar (total `None`, "Buscando archivos…") y medir
("Revisando 12 de 340").
- [ ] Tests: `test_cuenta_por_tipo`, `test_no_modifica_nada` (mismo contenido y mtime),
  `test_subcarpeta_sin_permiso_es_incidencia` (monkeypatch de `os.scandir`),
  `test_se_puede_cancelar`.
- [ ] Rojo → verde. Commit.

### Tarea 5: Servidor local
**Archivos:** `src/asistente/servidor.py`, `tests/test_servidor.py`.
**Produce:** `crear_app(clave: str, gestor: GestorTrabajos) -> FastAPI`.
`GET /` sirve `web/index.html` con `{{CLAVE}}` sustituido en `<meta name="clave">`;
`/web/*` estáticos. API (todas con `X-Clave`, si no 403):
`GET /api/salud` → `{"version"}`; `POST /api/carpeta {ruta}` → `{"ruta","nombre"}` o 422
`{"mensaje","detalle"}`; `POST /api/trabajos {tipo:"revisar", ruta}` → `{"id"}`;
`GET /api/trabajos/{id}` → dict del gestor (404 si no existe);
`POST /api/trabajos/{id}/cancelar`; `GET /api/acerca` → versión, ffmpeg/ffprobe
(encontrado, versión) y licencias de `licencias/`.
`puerto_libre() -> int` y `config_servidor(app, puerto) -> uvicorn.Config` con
`host="127.0.0.1"`.
- [ ] Tests: `test_sin_clave_403`, `test_salud`, `test_index_lleva_clave`,
  `test_carpeta_ok_y_ko`, `test_trabajo_de_principio_a_fin`, `test_cancelar_trabajo`,
  `test_acerca`, `test_solo_localhost`.
- [ ] Rojo → verde. Commit.

### Tarea 6: Pantalla (Hallmark, accesible)
**Archivos:** `src/asistente/web/*`, `tests/test_interfaz.py`, `.hallmark/`.
Pantalla única: barra superior (nombre + "Acerca de"); `<h1>`; zona de soltar con texto
y botón "Elegir carpeta…"; carpeta elegida; botón "Revisar carpeta"; `<progress>` con
texto y "Cancelar"; resultado en `<table>`; incidencias; región `aria-live`. Diálogo
`<dialog>` "Acerca de" (versión, ffmpeg, licencias); Esc cierra y el foco vuelve.
JS: `window.asistente.recibirCarpeta(ruta)` (lo llama Python al soltar) y
`window.pywebview.api.elegir_carpeta()` si existe; sin pywebview, el botón muestra un
campo de texto para escribir la ruta. Sondeo del trabajo cada 300 ms.
- [ ] `theme.mjs scaffold midnight --scope app` → tokens; fuente del sistema (Segoe UI).
- [ ] Tests Playwright (Edge del sistema, servidor real en hilo, `pywebview.api` simulado):
  `test_recorrido_con_teclado`, `test_revisar_y_ver_resultado`,
  `test_carpeta_inexistente_mensaje`, `test_cancelar_desde_interfaz`,
  `test_acerca_esc_devuelve_foco`, `test_nombres_accesibles`.
- [ ] `sloplint --scope app --render` sin FAIL. Commit.

### Tarea 7: Ventana y arranque
**Archivos:** `src/asistente/ventana.py`, `src/asistente/__main__.py`,
`src/asistente/comprobar.py`, `src/asistente/registro.py`, `tests/test_comprobar.py`.
`ventana.main()`: registro, gestor, clave `secrets.token_urlsafe(32)`, servidor en hilo,
ventana 1200×800 (mín. 900×600), fondo oscuro, `DOMEventHandler` de `dragover`/`drop`
sobre `document`; en `drop` toma `pywebviewFullPath` del primer elemento y llama
`asistente.recibirCarpeta(<json>)`. API JS `elegir_carpeta()` con `FOLDER_DIALOG`.
`--comprobar <json>`: escribe `{version, ffmpeg, ffprobe, servidor_ok, interfaz_ok}` y sale
con 0 si todo está bien (prueba la build sin abrir ventana).
- [ ] Test `test_comprobar_escribe_json`. Rojo → verde.
- [ ] Arranque real de la ventana unos segundos: sin errores en el log. Commit.

### Tarea 8: Herramientas y licencias
**Archivos:** `empaquetado/herramientas.json`, `scripts/preparar_herramientas.py`,
`scripts/licencias.py`, `licencias/GPL-3.0.txt`, skill `empaquetado-windows` (tabla GPL).
- [ ] `preparar_herramientas.py`: descarga (caché en `.herramientas/descargas`) y comprueba
  SHA-256 de: zip ffmpeg GPL → `tools/ffmpeg.exe`, `tools/ffprobe.exe`; código fuente de
  ffmpeg del mismo commit; NuGet de Inno Setup → `.herramientas/innosetup/`. Si el
  SHA-256 no coincide, para con un mensaje claro.
- [ ] `licencias.py`: `licencias/ffmpeg-AVISO.txt` (origen, versión, SHA-256, código
  fuente) y `licencias/terceros.txt` (paquetes Python incluidos y su licencia).
- [ ] `tools/ffmpeg.exe -encoders` contiene `libx264`, `libx265`, `h264_nvenc`,
  `hevc_nvenc`, `h264_qsv`, `h264_amf`. Commit (sin binarios).

### Tarea 9: Build e instalador
**Archivos:** `empaquetado/asistente.spec`, `empaquetado/instalador.iss`, `scripts/build.ps1`.
- [ ] `.spec` onedir, `console=False`, sin UPX; datos: `asistente/web`, `licencias`;
  `tools/` junto al exe. `PYINSTALLER_CONFIG_DIR` dentro del proyecto.
- [ ] `.iss`: `PrivilegesRequired=lowest`, `{localappdata}\Programs\Asistente de montaje`,
  menú Inicio, desinstalador, licencias, aviso con enlace si falta WebView2;
  salida `dist/instalador/AsistenteMontaje-0.1.0-instalador.exe`.
- [ ] `build.ps1`: tests → herramientas → licencias → PyInstaller → `--comprobar` del exe
  → Inno → zip de fuentes de ffmpeg junto al instalador.
- [ ] Ejecutar `build.ps1`: el `--comprobar` del exe da todo OK. Commit.

### Tarea 10: Cierre
- [ ] Revisión del código de la fase (requesting-code-review, en esta sesión).
- [ ] `docs/ESTADO.md`: hecho, decisiones sin ti, "Para el autor por la mañana".
- [ ] Comprobar que no se sube ninguna clave ni vídeo → commit → push.

---

# Fase 2 — XML cuanto antes: plan detallado

> **Para quien lo ejecute:** superpowers:executing-plans en esta sesión, tarea a tarea,
> casillas `- [ ]`. Escrito el 2026-11-10; **visto bueno de el autor el mismo día** (con los
> cambios en las decisiones 1 y 3).

**Objetivo:** elijo una carpeta, pulso **Crear XML** y obtengo un XML FCP7 (Premiere,
DaVinci) y un FCPXML (Final Cut, DaVinci) con bins por día y cámara y la secuencia
**Todo el material** en orden de rodaje. Sin copiar nada: los XML apuntan a los
archivos donde están. Más un **XML de prueba** con las 9 comprobaciones de la skill.

**Arquitectura:** `ffprobe` lee cada archivo → `fichas` lo convierte en una ficha
(función pura) → `montaje` construye la línea de tiempo neutra (bins, clips,
secuencias, marcadores; tiempos en fotogramas, fps como `Fraction`) → `xmeml` y
`fcpxml` solo la traducen. El trabajo `crear_xml` encadena todo con progreso,
cancelar e incidencias, igual que "Revisar carpeta".

**Tecnología:** lo de la Fase 1 + `xml.etree.ElementTree` (sin dependencias nuevas).

## Restricciones globales
- Las de la Fase 1 siguen valiendo (127.0.0.1 + clave, textos sencillos, CSS con tokens,
  tests sin internet).
- **Nunca se escribe dentro de la carpeta del material.** Destino según la decisión 1.
  Se rechaza un destino que caiga dentro del origen (`realpath` + `normcase`).
- No se sobrescribe nada: si el nombre existe, se añade ` (2)`, ` (3)`… Escritura en
  `.parte` y `os.replace` al final.
- ffprobe: lista de argumentos, `CREATE_NO_WINDOW`, `stdin=DEVNULL`, **30 s por
  archivo**; si falla o se pasa de tiempo → incidencia y se sigue.
- Fps siempre `Fraction` (`30000/1001`), nunca float. Tiempos del XML en fotogramas
  enteros (xmeml) o fracciones en borde de fotograma (FCPXML).
- XML escrito con ElementTree, UTF-8, `<!DOCTYPE xmeml>` / `<!DOCTYPE fcpxml>`, ids
  deterministas (`file-1`, `clipitem-1`…): misma carpeta → mismo XML.
- Pista `apac` del iPhone: no se declara (Premiere no la ve).
- Fotos: no entran en el XML en esta fase (se cuentan en el resultado).

## Decisiones (confirmadas por el autor)
1. **Dónde se guardan los XML:** en la subcarpeta `XML` de la **carpeta del proyecto**
   (la copia organizada, nunca el material original), para que viaje con el proyecto.
   Plan B si todavía no hay proyecto: `Documentos\Asistente de montaje\XML\`. Botón
   "Abrir carpeta" al terminar. En esta fase aún no hay proyectos (llegan en la Fase 3),
   así que se usa el plan B, pero el código ya recibe la carpeta del proyecto.
2. **Bins:** `Día 1 — 10 nov 2026` → `Sony ILME-FX3` (marca y modelo de los metadatos;
   si no hay, el nombre de la carpeta del archivo). Los archivos de solo audio van en su
   bin pero **no** en la secuencia (la sincronía es la Fase 5).
3. **Secuencia "Todo el material":** formato (resolución y fps) **lo decide el perfil del
   trabajo** (p. ej. reel = vertical 1080×1920 aunque se grabe en horizontal); sin perfil,
   el más repetido entre los vídeos. Los perfiles llegan en la Fase 4: aquí
   `construir_proyecto` ya acepta un formato opcional; clips seguidos sin huecos en V1/A1, por fecha y hora → timecode → nombre.
   Clips con otros fps se colocan con su duración real redondeada a fotogramas de la
   secuencia.
4. **FCPXML 1.10:** un `<event>` por bin (`Día 1 — Sony ILME-FX3`) y un evento
   `Secuencias` con el proyecto "Todo el material".
5. **Marcadores:** en el XML real, ninguno todavía (llegan con los avisos, Fase 7). El
   XML de prueba lleva todas las variantes para salir de dudas.

## Estructura de archivos
```
src/asistente/tiempo.py      fps ↔ timebase/ntsc, timecode ↔ fotogramas (DF/NDF), fracciones FCPXML
src/asistente/sonda.py       ejecutar ffprobe con límite de tiempo → dict
src/asistente/fichas.py      Ficha (dataclass) + ficha_desde_ffprobe(datos, ruta, mtime)
src/asistente/montaje.py     modelo neutro + construir_proyecto(fichas, nombre)
src/asistente/xmeml.py       escribir_xmeml(proyecto) -> bytes
src/asistente/fcpxml.py      escribir_fcpxml(proyecto) -> bytes
src/asistente/salida.py      carpeta_salida(), dentro_de(), ruta_libre(), guardar_seguro()
src/asistente/crear_xml.py   trabajo crear_xml(ctx, carpeta, destino) -> dict
src/asistente/prueba_xml.py  anadir_marcas_de_prueba(proyecto) (las 9 comprobaciones)
scripts/xml_de_prueba.py     muestras con ffmpeg + XML de prueba en pruebas-xml/
tests/conftest.py            fixture de sesión `muestras` (ffmpeg lavfi; skipif sin ffmpeg)
tests/datos/                 JSON de ffprobe escritos a mano + XML de referencia
tests/test_{tiempo,sonda,fichas,montaje,xmeml,fcpxml,salida,crear_xml,prueba_xml}.py
```

## Review Focus (cada uno con su test en la tarea indicada)
1. Archivo corrupto o que ffprobe no entiende → incidencia; el resto sale en el XML (T2, T8).
2. Dos `C0001.MP4` de tarjetas distintas → dos `<file>` distintos, ningún id repetido (T5).
3. Nombres con `&`, `<`, comillas, emoji, tildes, `ñ`, `º` y espacios → XML válido y
   `pathurl` decodificado == ruta original (T5, T6).
4. Mezcla de 25 y 29,97 fps, y clip VFR → sin huecos ni solapes; el VFR lleva la
   incidencia "Velocidad de fotogramas variable: puede desfasarse; se arreglará al
   convertir (Fase 4)" (T4).
5. Destino dentro de la carpeta del material, o carpeta sin ningún vídeo → mensaje claro
   y no se escribe nada (T7, T8).

---

### Tarea 1: Tiempo
**Archivos:** `src/asistente/tiempo.py`, `tests/test_tiempo.py`.
**Produce:** `base_y_ntsc(fps: Fraction) -> tuple[int, bool]`; `es_drop(fps) -> bool`
(solo 30000/1001 y 60000/1001); `tc_a_fotogramas(tc: str, fps) -> int`;
`fotogramas_a_tc(n: int, fps) -> str` (`;` si DF); `segundos_a_fotogramas(s: Fraction,
fps) -> int` (al más cercano); `fotogramas_a_fraccion(n, fps) -> str` (`"1001/30000s"`,
`"0s"`, `"10s"`); `fps_desde_texto("30000/1001") -> Fraction`.
- [ ] Tests: tabla de `xmeml.md` (23,976→24/TRUE … 59,94→60/TRUE);
  `tc_a_fotogramas("00:10:00;00", 30000/1001) == 17982`; `"01:00:00;00"` → 107892;
  ida y vuelta 0–200 000 fotogramas a 29,97 DF, 59,94 DF y 25; 23,976 nunca DF;
  `fotogramas_a_fraccion(3, 30000/1001) == "1001/10000s"`.
- [ ] Rojo → verde. Commit.

### Tarea 2: Sonda (ffprobe) y muestras de test
**Archivos:** `src/asistente/sonda.py`, `tests/test_sonda.py`, `tests/conftest.py`.
**Produce:** `sondear(ruta: Path, ffprobe: Path, limite: float = 30) -> dict`
(`-v error -show_format -show_streams -of json`; acepta salida con `streams` aunque el
código no sea 0; si no, lanza `SondaFallida(mensaje, detalle)`).
Fixture de sesión `muestras` (`tmp_path_factory`; `skipif` sin `tools/ffmpeg.exe`):
`h25.mp4` 320×180 25 fps 2 s, TC 01:00:00:00, audio estéreo; `n2997.mov` 29,97 con TC
`00:59:59;00`; `vertical.mov` con rotación −90 y pista extra de 4 canales; `solo_audio.wav`;
`roto.mp4` (5000 bytes a cero); carpetas `Tarjeta Año 2º & <b>/C0001.MP4` y
`Tarjeta B/C0001.MP4`.
- [ ] Tests: `test_lee_muestra`, `test_roto_lanza_sonda_fallida`, `test_limite_de_tiempo`
  (ffprobe falso que duerme → `SondaFallida` en menos de 2 s con `limite=0.5`).
- [ ] Rojo → verde. Commit.

### Tarea 3: Fichas
**Archivos:** `src/asistente/fichas.py`, `tests/test_fichas.py`, `tests/datos/*.json`.
**Produce:** `@dataclass(frozen=True) Ficha`: `ruta: Path`, `tipo` ("video" | "audio" |
"foto"), `fps: Fraction | None`, `fotogramas: int`, `duracion: Fraction` (s), `ancho`,
`alto` (ya girados), `rotacion: int`, `tc_inicio: str | None`, `canales_audio: int`,
`frecuencia_audio: int`, `fecha: datetime` (local), `camara: str`, `vfr: bool`.
`ficha_desde_ffprobe(datos: dict, ruta: Path, mtime: float) -> Ficha` (pura), con las
reglas de `medios-camaras/references/metadatos.md`: tipo por pistas reales; rotación
90/270 intercambia ancho/alto; TC del stream, `tmcd` o `format.tags`; canales = primera
pista de audio que no sea `apac`; VFR según la regla de la skill; fecha
`com.apple.quicktime.creationdate` > `creation_time` > mtime; cámara = `make` + `model`
(Apple/Android incluidos) y si no, el nombre de la carpeta padre.
- [ ] Tests con JSON a mano: `test_sony_25p_con_tc`, `test_iphone_vertical_apac`
  (2 canales, 1080×1920), `test_vfr_detectado`, `test_25i_no_es_vfr`,
  `test_mp4_solo_audio_es_audio`, `test_foto`, `test_sin_fecha_usa_mtime`,
  `test_camara_desde_carpeta`; y `test_muestra_vertical_real` con la muestra.
- [ ] Rojo → verde. Commit.

### Tarea 4: Modelo y "Todo el material"
**Archivos:** `src/asistente/montaje.py`, `tests/test_montaje.py`.
**Produce (dataclasses):** `Marcador(nombre, comentario, entrada, salida=-1, color=None)`;
`Clip(id, ficha, nombre, marcadores, subclip: tuple[int, int] | None)`;
`Item(clip, inicio, entrada, salida, marcadores)` (fotogramas de la secuencia);
`Secuencia(id, nombre, fps, ancho, alto, items_video, items_audio, marcadores)`;
`Bin(nombre, hijos: list[Bin | Clip])`; `Proyecto(nombre, bins, secuencias)`.
`Formato(ancho, alto, fps)`; `construir_proyecto(fichas: list[Ficha], nombre: str,
formato: Formato | None = None) -> Proyecto` (decisiones 2 y 3);
`incidencias_de(fichas) -> list[str]` (VFR). Ids deterministas por orden de rodaje.
- [ ] Tests: `test_bins_por_dia_y_camara` (el día empieza a las 05:00),
  `test_orden_de_rodaje`, `test_formato_mayoritario`, `test_formato_del_perfil_manda`
  (1080×1920 con clips horizontales), `test_sin_huecos_ni_solapes`
  (25 y 29,97 mezclados), `test_audio_solo_en_bin`, `test_fotos_fuera`,
  `test_vfr_da_incidencia`, `test_ids_deterministas`.
- [ ] Rojo → verde. Commit.

### Tarea 5: Escritor FCP7 (xmeml)
**Archivos:** `src/asistente/xmeml.py`, `tests/test_xmeml.py`, `tests/datos/referencia.xml`.
**Produce:** `escribir_xmeml(p: Proyecto) -> bytes`, según
`.claude/skills/premiere-xml/references/xmeml.md`: `<file>` definido una vez y luego
`<file id/>`; `pathurl` = `file://localhost/` + `quote(ruta.as_posix(), safe="/")`;
`<link>` vídeo↔audio; marcadores de clip, de secuencia y de clipitem; color con
`<color>` RGBA o `<pproColor>` según `Marcador.color`; subclip con `subclipinfo`.
- [ ] Tests (parsear + XPath): `test_doctype_y_utf8`, `test_rate_ntsc`,
  `test_end_menos_start_igual_out_menos_in`, `test_file_definido_una_vez`,
  `test_dos_c0001_ids_distintos`, `test_pathurl_ida_y_vuelta` (espacios, tildes, ñ, º, &),
  `test_nombres_raros_escapados` (`&`, `<`, `"`, emoji), `test_canales_audio`, `test_tc_df`,
  `test_snapshot` (compara con `referencia.xml`; si cambia, revisar el diff a mano).
- [ ] Rojo → verde. Commit.

### Tarea 6: Escritor FCPXML 1.10
**Archivos:** `src/asistente/fcpxml.py`, `tests/test_fcpxml.py`.
**Produce:** `escribir_fcpxml(p: Proyecto) -> bytes`, según `references/fcpxml.md`:
`<format>` por combinación resolución/fps, `<asset>` con `<media-rep src="file:///…">`,
eventos por bin (decisión 4), `spine` con `asset-clip` (lo de solo audio no entra).
- [ ] Tests: `test_tiempos_en_borde_de_fotograma`, `test_offset_incluye_tcStart`,
  `test_start_incluye_tc_origen`, `test_asset_una_vez`, `test_src_ida_y_vuelta`,
  `test_eventos_por_bin`.
- [ ] Rojo → verde. Commit.

### Tarea 7: Salida segura
**Archivos:** `src/asistente/salida.py`, `tests/test_salida.py`.
**Produce:** `carpeta_xml(proyecto: Path | None = None) -> Path` (`proyecto/XML`; sin
proyecto, Documentos del usuario con `SHGetKnownFolderPath` — o `ASISTENTE_SALIDA` en
tests — + `Asistente de montaje\XML`);
`dentro_de(a: Path, b: Path) -> bool` (`realpath` + `normcase`);
`ruta_libre(carpeta: Path, nombre: str) -> Path` (añade ` (2)`…);
`guardar_seguro(ruta: Path, datos: bytes)` (`.parte` → `os.replace`).
- [ ] Tests: `test_xml_en_el_proyecto`, `test_sin_proyecto_va_a_documentos`,
  `test_destino_dentro_del_origen` (también con mayúsculas distintas),
  `test_no_sobrescribe`, `test_sin_restos_parte_si_falla`.
- [ ] Rojo → verde. Commit.

### Tarea 8: Trabajo "Crear XML" y API
**Archivos:** `src/asistente/crear_xml.py`, `src/asistente/inventario.py` (sacar
`listar_archivos(ctx, ruta) -> list[Path]` del listado actual), `src/asistente/servidor.py`,
`tests/test_crear_xml.py`, `tests/test_servidor.py`.
**Produce:** `crear_xml(ctx, carpeta: Path, destino: Path) -> dict` con `{"xml": str,
"fcpxml": str, "carpeta": str, "clips": int, "audios": int, "fotos": int}`. Progreso
"Leyendo 3 de 40", cancelar entre archivos, incidencia por archivo. Sin vídeos → error
"No he encontrado vídeos en esta carpeta." Nombres: `<carpeta> — Premiere y DaVinci.xml`
y `<carpeta> — Final Cut y DaVinci.fcpxml`. API: `POST /api/trabajos {tipo:"xml", ruta}`;
`POST /api/abrir-salida` (abre en el Explorador **solo** la carpeta de salida; no acepta
rutas que lleguen de la página).
- [ ] Tests con `muestras`: `test_xml_de_carpeta_real` (el roto → incidencia, el resto en
  el XML; todos los `pathurl` existen), `test_no_toca_el_origen` (contenido y mtime
  iguales), `test_sin_videos`, `test_cancelar`, `test_api_xml_de_principio_a_fin`.
- [ ] Rojo → verde. Commit.

### Tarea 9: Pantalla (Hallmark, accesible)
**Archivos:** `src/asistente/web/{index.html,app.js,app.css}`, `tests/test_interfaz.py`.
Tras "Carpeta elegida", dos botones: **Crear XML** (primario) y Revisar carpeta
(secundario). Mismo medidor, Cancelar y Esc. Al terminar: "XML creado" con los dos
archivos y para qué editor es cada uno, botón **Abrir carpeta** y la lista de cosas
raras. Foco al título del resultado; anuncio en la región `aria-live`.
- [ ] Tests Playwright: `test_crear_xml_con_teclado`, `test_xml_resultado_y_abrir_carpeta`
  (API simulada), `test_xml_error_sin_videos`.
- [ ] `sloplint --scope app` sin FAIL ni REFLEX. Commit.

### Tarea 10: XML de prueba (las 9 comprobaciones)
**Archivos:** `src/asistente/prueba_xml.py`, `scripts/xml_de_prueba.py`,
`tests/test_prueba_xml.py`, `.gitignore` (`pruebas-xml/`).
`anadir_marcas_de_prueba(p: Proyecto) -> None`: un clip con 3 marcadores (sin color,
`<color>` rojo, `<pproColor>` verde) nombrados con su variante; subclip de 3 s desde el
segundo 2; secuencia vertical 2160×3840 a 30 fps; 2 marcadores de secuencia; 1 marcador
en un clip de la línea de tiempo. El script crea muestras pequeñas en
`C:\dev\asistente-montaje-v2\pruebas-xml\Prueba XML ñ á º\` (25p con TC, 29,97 DF,
vertical tipo iPhone, solo audio, nombre con `&`) y deja el `.xml` y el `.fcpxml` en
`pruebas-xml\` (fuera de la carpeta de muestras).
- [ ] Test: `test_marcas_de_prueba_en_xml` (marcadores, subclip, formato vertical).
- [ ] Ejecutar el script y abrir ambos XML con ElementTree sin errores. Commit.

### Tarea 11: Cierre
- [ ] Versión 0.2.0 (`__init__.py`, `instalador.iss`); `build.ps1` → instalador nuevo.
- [ ] Revisión del código de la fase (requesting-code-review, en esta sesión).
- [ ] Pasos numerados para el autor: importar en Premiere y en DaVinci + las 9
  comprobaciones; además, **exportar desde Premiere un XML con marcadores de 3 colores**
  para leer el valor real de `pproColor`.
- [ ] `docs/ESTADO.md` → comprobar que no se sube ninguna clave ni vídeo → commit → push.
- [ ] Tras la prueba de el autor: apuntar el resultado en `premiere-xml` → "Comprobado en editores".

---

# Fase 3 — Importar de verdad: plan detallado

> **Para quien lo ejecute:** superpowers:executing-plans en esta sesión, tarea a tarea,
> casillas `- [ ]`. Escrito el 2026-11-11; **visto bueno de el autor el mismo día**, con sus
> matices: plantillas de carpetas elegibles y editables (como la v1), aviso de móviles
> sin número de serie mezclados, aviso fuerte en "usar donde está" y repetidos solo por
> contenido (nunca por nombre).

**Objetivo:** creo o abro un proyecto, arrastro una o varias tarjetas o carpetas
(aunque estén desordenadas), la app me enseña qué ha encontrado y cuánto espacio
necesita, copia todo verificado a carpetas ordenadas por día y cámara, deja el XML en
`Proyecto\XML`, escribe un informe y, si se corta, continúa donde lo dejó. El original
nunca se toca.

**Arquitectura:** dos trabajos encadenados. **Analizar** (solo lee: lista, reconoce
tarjetas por marca, pasa ffprobe, decide el destino de cada archivo, detecta repetidos
y calcula espacio) guarda un plan en la base de datos del proyecto. **Importar** ejecuta
ese plan archivo a archivo (copia con lectura única, `.parte`, verificación releyendo
sin la caché de Windows con xxh64) apuntando el estado de cada archivo en SQLite: eso
es lo que permite reanudar. Al final, XML e informe. La lógica no sabe nada de la
pantalla; la pantalla nueva tiene dos vistas: **Proyecto** e **Importar**.

**Tecnología:** lo de las Fases 1–2 + `sqlite3` (de serie) + **`xxhash`** (dependencia
nueva, pequeña) + `ctypes` para `CreateFileW` sin caché, ocultar `_asistente` y detectar
el disco físico.

## Restricciones globales
- Las de las Fases 1–2 siguen valiendo (127.0.0.1 + clave, textos sencillos, CSS con
  tokens, tests sin internet ni material real, ffprobe con 30 s por archivo).
- **El original solo se abre con `"rb"`** y solo lo leen la copia y ffprobe. Ningún
  `os.utime`, `rename`, `remove` ni atributo sobre una ruta de origen. Test
  `huella_carpeta` (tamaño + `mtime_ns` + md5) antes y después en todos los trabajos.
- Destinos validados con `realpath` + `normcase`: el proyecto y la copia de seguridad
  no pueden estar dentro de un origen ni un origen dentro de ellos; la copia de
  seguridad no puede estar dentro del proyecto ni el proyecto dentro de ella.
- Todo lo escrito pasa por `.parte` → verificación → `os.replace`. Nunca se sobrescribe:
  nombre repetido con contenido distinto → ` (2)`. Al cancelar se borran los `.parte`
  propios; al empezar una importación se borran los que quedaran de un cierre brusco.
- Un archivo raro → incidencia (fase: lectura / escritura / verificación / análisis) y
  se sigue. Solo paran: disco lleno (`ENOSPC`), destino desaparecido y Cancelar.
- Ningún archivo desaparece en silencio: todo lo que no es basura se copia a algún
  sitio y sale en el informe.

## Decisiones (confirmadas por el autor)
1. **Carpeta del proyecto = plantilla elegible.** Por defecto, la plantilla "Por día y
   cámara" (abajo). También vienen las 5 de la v1 (Ficción, Reel, Videoclip, Evento,
   Entrevista: `C:\dev\asistente-montaje\app\plantillas\*.json`, adaptadas) y se pueden
   **crear, duplicar y editar** plantillas propias. La plantilla se copia dentro del
   proyecto al crearlo: editarla después no mueve nada de proyectos ya hechos.
   `XML`, `Informes` y `_asistente` no dependen de la plantilla. Plantilla por defecto:
   ```
   <Proyecto>\
     Material\2026-11-10\Sony ILME-FX3\C0001.MP4 (+ C0001M01.XML)
     Material\2026-11-10\Zoom F6\…wav
     Documentos\     parte de script, guion, PDF, Excel, Word…
     Revisar\        lo que ffprobe no pudo leer y lo desconocido (con su ruta original)
     XML\            los XML (decisión de la Fase 2)
     Informes\       informe de cada importación (HTML + CSV)
     _asistente\     base de datos y archivos de sistema de las tarjetas (oculta)
   ```
   Día como fecha ISO (`2026-11-10`) para que el orden no cambie al añadir otro día
   después; el "Día 1 — 10 nov 2026" sigue en los bins del XML. Estructura siempre igual
   aunque haya una sola cámara (el proyecto puede crecer). Nombres originales (no se
   renombra salvo choque).
2. **Dos cámaras del mismo modelo:** si se conoce el número de serie (Sony lo da), la
   segunda se llama `Sony ILME-FX3 2`. Sin número de serie no se pueden distinguir y van
   juntas (los nombres repetidos llevan ` (2)`); **el informe y el resumen avisan** si en
   una carpeta de cámara sin número de serie hay clips de orígenes distintos (otra
   tarjeta o carpeta de primer nivel): "Puede que sean dos aparatos del mismo modelo".
3. **Copia de seguridad opcional** en un segundo disco, escrita a la vez (el original se
   lee una sola vez). Aviso si los dos destinos están en el mismo disco físico.
4. **"Usar el material donde está"** (sin copiar): se analiza igual, el XML apunta al
   original y no se escribe nada en él. **Aviso claro** al elegirlo, en el resumen y en
   el informe: "El XML depende de que no muevas ni renombres los originales ni
   desconectes el disco. Si lo haces, el editor no encontrará los clips."
5. **Archivos repetidos solo por contenido** (mismo tamaño **y** misma huella xxh64,
   nunca por nombre): se copian una vez; el informe lista los demás. Mismo nombre con
   contenido distinto (`C0001.MP4` de dos tarjetas) **siempre se copian los dos**.
   Arrastrar la misma tarjeta dos veces no duplica nada.
6. **Fotos** a la carpeta de su día y cámara con la fecha del archivo (sin exiftool en esta
   fase; si la fecha es mala, se anota). No entran en el XML.
7. **Tipo de trabajo** (reel, videoclip, evento, entrevista, cortometraje) se elige al
   crear el proyecto y se guarda; todavía no cambia nada (perfiles: Fase 4). Guion,
   canción y parte de script como "extras": fuera de esta fase; el parte de script se
   importa como documento a `Documentos\` y se usará en la Fase 8.
8. **Sin proyecto** sigue existiendo "Crear XML de una carpeta" (plan B,
   `Documentos\Asistente de montaje\XML`).
9. Copia en hilo con cancelar cooperativo cada bloque de 8 MB (los procesos aparte con
   límite de tiempo son de la Fase 4; la copia es solo disco).

## Estructura de archivos
```
src/asistente/nombres.py        nombre_seguro(), validar_destinos(), mismo_disco_fisico()
src/asistente/bd.py             abrir_bd(), esquema y versión
src/asistente/plantillas.py     Plantilla, cargar/guardar/validar, destino de cada clase
src/asistente/plantillas_serie/*.json  las de serie (por día y cámara + 5 de la v1)
src/asistente/proyecto.py       crear/abrir proyecto, recientes, ocultar _asistente
src/asistente/tarjetas.py       reconocer tarjetas y clasificar cada archivo de una carpeta
src/asistente/marcas/sony.py    leer C0001M01.XML (modelo, serie, fecha, TC)
src/asistente/fichas.py         (cambia) cámara de grabadoras BWF; ficha ↔ dict
src/asistente/plan_importacion.py  trabajo analizar(): destino de cada archivo, repetidos, espacio
src/asistente/copia.py          copiar_verificado(), huella_archivo(), leer_sin_cache()
src/asistente/importar.py       trabajo importar(): ejecuta el plan, reanuda, XML, informe
src/asistente/crear_xml.py      (cambia) xml_de_fichas() reutilizable desde importar
src/asistente/informe.py        informe HTML + CSV
src/asistente/servidor.py       (cambia) API de proyectos e importación
src/asistente/ventana.py        (cambia) soltar varias carpetas; al cerrar, cancelar y limpiar
src/asistente/web/*             vistas Proyecto e Importar
tests/conftest.py               (cambia) fixture `rodaje` con tarjetas falsas generadas con ffmpeg
tests/test_{nombres,bd,proyecto,tarjetas,sony,plan_importacion,copia,importar,informe}.py
```

## Esquema de la base de datos (`_asistente\proyecto.db`, `VERSION_ESQUEMA = 1`)
- `datos(clave TEXT PRIMARY KEY, valor TEXT)`: nombre, tipo_trabajo, creado, version_esquema.
- `importaciones(id INTEGER PK, creada TEXT, origenes TEXT /*JSON*/, modo TEXT
  /*'copiar'|'donde_esta'*/, copia_seguridad TEXT NULL, estado TEXT
  /*'analizada'|'en_marcha'|'terminada'|'cancelada'|'interrumpida'*/, resumen TEXT /*JSON*/)`
- `archivos(id INTEGER PK, importacion_id INT, origen TEXT, tamano INT, mtime_ns INT,
  clase TEXT /*'video'|'audio'|'foto'|'documento'|'sistema'|'auxiliar'|'revisar'*/,
  destino TEXT /*relativo al proyecto; absoluto si 'donde_esta'*/, huella TEXT NULL,
  estado TEXT /*'pendiente'|'verificado'|'repetido'|'error'*/, repetido_de INT NULL,
  ficha TEXT NULL /*JSON*/, incidencia TEXT NULL, UNIQUE(importacion_id, origen))`
- `camaras(modelo TEXT, serie TEXT, carpeta TEXT, PRIMARY KEY(modelo, serie))`

## Review Focus (cada uno con su test en la tarea indicada)
1. Cerrar la app o desenchufar la tarjeta a mitad de copia → al volver, "Continuar"
   termina sin repetir lo verificado y sin dejar `.parte` (T6).
2. Disco de destino lleno a mitad → para con "No queda espacio en …", lo copiado queda
   verificado y el resto pendiente; el original intacto (T5, T6).
3. Carpeta desordenada: el mismo clip en dos subcarpetas, dos `C0001.MP4` distintos de
   dos tarjetas, un `.mp4` que solo tiene sonido y archivos sin extensión → uno copiado
   una vez, el otro con ` (2)`, el sonido con el sonido y lo desconocido en `Revisar\` (T4, T6).
4. Proyecto dentro de la carpeta del material (o al revés), o copia de seguridad dentro
   del proyecto → mensaje claro antes de escribir nada (T1, T4).
5. Nombres de cámara o de archivo con `:` `?` `*`, tildes, ñ, `CON`, puntos finales o
   rutas muy largas → carpetas válidas en Windows y aviso si la ruta pasa de 240 (T1, T4).

---

### Tarea 1: Nombres y destinos seguros
**Archivos:** `src/asistente/nombres.py`, `tests/test_nombres.py`.
**Produce:** `nombre_seguro(texto: str, maximo: int = 80) -> str` (conserva tildes, ñ y
espacios; quita `<>:"/\|?*` y caracteres de control; sin puntos ni espacios al final;
`CON PRN AUX NUL COM1-9 LPT1-9` → añade `_`; vacío → `"Sin nombre"`);
`validar_destinos(origenes: list[Path], proyecto: Path, copia: Path | None) -> None`
(lanza `ErrorParaUsuario` según la restricción de destinos; usa `salida.dentro_de`);
`mismo_disco_fisico(a: Path, b: Path) -> bool | None`
(`IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS`; `None` si no se puede saber).
- [ ] Tests: `test_nombre_seguro_tabla` (`"Sony: A/B?"`→`"Sony A B"`, `"CON"`→`"CON_"`,
  `"Año 2º."`→`"Año 2º"`, 200 caracteres → 80), `test_proyecto_dentro_del_origen`,
  `test_origen_dentro_del_proyecto`, `test_copia_dentro_del_proyecto`,
  `test_mayusculas_distintas_misma_ruta`, `test_misma_letra_es_mismo_disco`.
- [ ] Rojo → verde. Commit.

### Tarea 2: Proyecto y base de datos
**Archivos:** `src/asistente/bd.py`, `src/asistente/proyecto.py`, `tests/test_bd.py`,
`tests/test_proyecto.py`.
**Produce:** `abrir_bd(proyecto: Path) -> sqlite3.Connection` (crea el esquema; WAL;
`check_same_thread=False` con un candado por conexión); `TIPOS_TRABAJO = ("reel",
"videoclip", "evento", "entrevista", "cortometraje")`;
`crear_proyecto(padre: Path, nombre: str, tipo: str, plantilla: Plantilla) -> Path`
(guarda la plantilla en `datos` como JSON; crea `XML`, `Informes`, `_asistente` y las
`carpetas_a_crear()` de la plantilla, y oculta `_asistente`; si la carpeta existe y no es proyecto → error "Ya existe
una carpeta con ese nombre…"; si es proyecto → lo abre);
`abrir_proyecto(ruta: Path) -> dict` (`{ruta, nombre, tipo, importaciones: [...],
pendiente: id | None}`; sin `_asistente\proyecto.db` → error "Esta carpeta no es un
proyecto del asistente."); `recientes() -> list[dict]` y `anotar_reciente(ruta)`
(`carpeta_datos()/recientes.json`, máx. 10, quita los que ya no existen).
`salida.carpeta_xml(proyecto)` ya devuelve `proyecto/XML` (Fase 2).
- [ ] Tests: `test_crear_estructura`, `test_asistente_oculta`, `test_nombre_con_tildes`,
  `test_carpeta_existente_no_proyecto`, `test_abrir_no_proyecto`, `test_esquema_version`,
  `test_recientes_max_10_y_sin_borrados`, `test_importacion_interrumpida_es_pendiente`,
  `test_plantilla_queda_guardada_en_el_proyecto` (editar la plantilla después no cambia
  la del proyecto).
- [ ] Rojo → verde. Commit (esta tarea va **después** de la 2b).

### Tarea 2b: Plantillas de carpetas
**Archivos:** `src/asistente/plantillas.py`, `src/asistente/plantillas_serie/*.json`,
`empaquetado/asistente.spec` (datos), `tests/test_plantillas.py`.
**Produce:** `CLASES_PLANTILLA = ("video", "audio", "foto", "documento", "revisar")`;
marcadores `{dia}` (fecha ISO del día de rodaje), `{camara}`, `{tarjeta}` (nombre de la
tarjeta o carpeta de origen); `@dataclass Plantilla(id: str, nombre: str, descripcion:
str, destinos: dict[str, str], carpetas: list[str], de_serie: bool)`;
`Plantilla.carpeta_para(clase, dia, camara, tarjeta) -> PurePosixPath` (cada parte por
`nombres.nombre_seguro`; clase sin destino → el de `revisar`);
`Plantilla.carpetas_a_crear() -> list[str]` (fijas + parte fija de cada destino);
`validar(datos: dict) -> list[str]` (errores en español: ruta absoluta, `..`, marcador
desconocido, `XML`/`Informes`/`_asistente` reservados, falta nombre; destino vacío se
rellena con el de la plantilla por defecto); `cargar_plantillas() -> dict[str,
Plantilla]` (de serie + las del usuario en `carpeta_datos()/plantillas/*.json`; una mal
escrita se salta y se anota en el registro); `guardar_plantilla(datos) -> Plantilla`
(valida; id nuevo con `nombre_seguro`; **nunca** sobrescribe una de serie: editarla =
guardar copia propia); `borrar_plantilla(id)` (solo propias); `PLANTILLA_POR_DEFECTO =
"dia_camara"`: `video/audio/foto` → `Material/{dia}/{camara}`, `documento` → `Documentos`,
`revisar` → `Revisar/{tarjeta}`. Las 5 de la v1 se adaptan: `musica`/`graficos` →
`documento`/`foto` según su carpeta; `subtitulos`/`metadatos`/`otros` → `revisar`;
`exports` y `carpetas` → `carpetas`.
- [ ] Tests: `test_por_defecto_destinos`, `test_seis_de_serie_cargan`,
  `test_carpeta_para_limpia_nombres` (`{camara}` = `"Sony: FX3?"`), `test_validar_errores`
  (tabla), `test_guardar_y_cargar_propia`, `test_editar_de_serie_crea_copia`,
  `test_plantilla_rota_se_salta`, `test_borrar_solo_propias`.
- [ ] Rojo → verde. Commit.

### Tarea 3: Tarjetas por marca
**Archivos:** `src/asistente/tarjetas.py`, `src/asistente/marcas/__init__.py`,
`src/asistente/marcas/sony.py`, `src/asistente/fichas.py`, `tests/test_tarjetas.py`,
`tests/test_sony.py`, `tests/test_fichas.py`, `tests/conftest.py`.
**Produce:** `@dataclass Entrada(ruta: Path, relativa: str, tamano: int, mtime_ns: int,
clase: str, tarjeta: str, principal: Path | None)`;
`clasificar(ctx, origen: Path) -> list[Entrada]` (usa `inventario.listar_archivos`).
Reconoce raíces de tarjeta a **cualquier profundidad**: Sony (`PRIVATE\M4ROOT`,
`XDROOT`), Canon (`DCIM` + `CANONMSC`, `CONTENTS\CLIPS0xx`), Panasonic (`PRIVATE\PANA_GRP`,
`PRIVATE\AVCHD`), GoPro (`DCIM\1xxGOPRO`), DJI (`DCIM\DJI_*`, `DCIM\1xxMEDIA`); lo demás es
"carpeta suelta". Clases: medios por `inventario.tipo_de`; `documento` (`pdf doc docx xls
xlsx csv ods odt txt rtf fdx fountain pages numbers`); `sistema` (lista de
`medios-camaras/references/metadatos.md`, solo bajo una raíz de tarjeta); `auxiliar`
(mismo nombre o sufijo `M01`/`R01` y extensión `xml thm xmp lrf srt aae cpi bim`, con
`principal`); basura (`Thumbs.db desktop.ini ._* ~$* .DS_Store`, `System Volume
Information`, `$RECYCLE.BIN`) → no se devuelve y se cuenta en una incidencia; lo demás →
`revisar`. `sony.leer_xml(ruta: Path) -> dict` (`{modelo, serie, fecha, tc, fps}`; sin
namespace; TC BCD con las máscaras de la skill; `None` en lo que falte; XML roto → `{}`).
`fichas`: cámara de sonido = `encoded_by` > `originator` > `coding_history` `T=` antes que
la carpeta; `ficha_a_dict(f) -> dict` y `ficha_de_dict(d) -> Ficha` (ida y vuelta exacta).
Fixture `rodaje` (sesión): tarjeta Sony falsa (`PRIVATE\M4ROOT\CLIP\C0001.MP4` +
`C0001M01.XML` escrito a mano con serie, `MEDIAPRO.XML`, `STATUS.BIN`), segunda tarjeta
Sony con otra serie y otro `C0001.MP4`, carpeta "Móvil Ana" con vertical tipo iPhone, wav
BWF de "Zoom F6" (`-write_bext 1`), `.mp4` solo sonido, `parte de script.xlsx` (bytes
cualquiera), `Thumbs.db`, `notas` sin extensión, un clip copiado dos veces en
subcarpetas, `roto.mp4`.
- [ ] Tests: `test_reconoce_sony_anidada`, `test_sistema_solo_bajo_tarjeta`,
  `test_auxiliar_sigue_a_su_clip`, `test_basura_no_se_devuelve_pero_se_cuenta`,
  `test_documento_y_revisar`, `test_sony_xml_tc_bcd` (`00364203` → `03:42:36:00`),
  `test_sony_xml_roto`, `test_camara_bwf`, `test_ficha_dict_ida_y_vuelta`.
- [ ] Rojo → verde. Commit.

### Tarea 4: Analizar (plan de importación)
**Archivos:** `src/asistente/plan_importacion.py`, `src/asistente/montaje.py`,
`tests/test_plan_importacion.py`.
**Consume:** T1, T2, T3, `sonda.sondear`, `fichas.ficha_desde_ffprobe`,
`montaje._dia_de_rodaje` (pasa a pública: `dia_de_rodaje`).
**Produce:** `analizar(ctx, proyecto: Path, origenes: list[Path], modo: str,
copia: Path | None) -> dict` → crea la fila de `importaciones` (`analizada`) y las de
`archivos` (`pendiente`) y devuelve `{importacion, videos, audios, fotos, documentos,
revisar, repetidos, camaras: [..], dias: [..], bytes_a_copiar, espacio: [{unidad,
necesario, libre, suficiente}], avisos: [..]}`. Reglas:
destino = `plantilla_del_proyecto.carpeta_para(clase, día ISO, carpeta de cámara,
tarjeta) / <nombre>`;
cámara = Sony XML (modelo + serie) > ficha; carpeta de cámara vía tabla `camaras`
(decisión 2); auxiliar = carpeta de su principal; lo que ffprobe no lee → clase
`revisar` (conserva su `<relativa>` debajo); `sistema` →
`_asistente/tarjetas/<importación> <tarjeta>/<relativa>`. Choque de nombre en destino
(en el plan o ya en el proyecto) → ` (2)` al clip **y a sus auxiliares**. Repetidos:
mismo tamaño que otro archivo (del plan o del proyecto) → huella xxh64 del original
en ese momento; igual → `repetido_de`. **El nombre nunca cuenta para repetidos.**
Avisos: carpeta de cámara sin número de serie con clips de orígenes distintos
(decisión 2); `donde_esta` → el aviso de la decisión 4. Espacio = lo que se copia × 1,02 por unidad
(proyecto y copia en la misma unidad suman). Aviso si una ruta destino pasa de 240
caracteres. `modo='donde_esta'`: `destino` = ruta original, nada que copiar, espacio 0.
Volver a analizar con una importación `analizada` sin empezar la sustituye.
- [ ] Tests (con `rodaje`): `test_destinos_por_dia_y_camara`, `test_dos_series_dos_carpetas`,
  `test_repetido_se_copia_una_vez`, `test_c0001_de_dos_tarjetas` (`C0001 (2).MP4` y
  `C0001 (2)M01.XML`), `test_mp4_solo_audio_va_con_sonido`, `test_roto_y_desconocido_a_revisar`,
  `test_espacio_suma_por_unidad`, `test_misma_tarjeta_dos_veces_todo_repetido`,
  `test_donde_esta_no_copia` (y lleva el aviso), `test_nombre_de_camara_raro`,
  `test_no_toca_el_origen`, `test_mismo_nombre_mismo_tamano_distinto_contenido_se_copian_los_dos`,
  `test_movil_sin_serie_de_dos_origenes_avisa`, `test_plantilla_reel_cambia_destinos`.
- [ ] Rojo → verde. Commit.

### Tarea 5: Copia verificada
**Archivos:** `src/asistente/copia.py`, `tests/test_copia.py`, `pyproject.toml`
(`xxhash`), `empaquetado/asistente.spec` (si hace falta `hiddenimports`).
**Produce:** `class DiscoLleno(Exception)`; `class FalloCopia(Exception)` con `fase`
(`lectura|escritura|verificacion`); `huella_archivo(ruta: Path, sin_cache=False) -> str`
(xxh64 hex); `copiar_verificado(origen: Path, destinos: list[Path], avance:
Callable[[int], None], cancelado: Callable[[], bool]) -> str` (huella). Lectura única en
bloques de 8 MB escribiendo a todos los `destino.parte`; `flush` + `fsync`; `os.utime`
**del destino** con las fechas del original; relectura de cada `.parte` con
`leer_sin_cache` (`CreateFileW` + `FILE_FLAG_NO_BUFFERING`, búfer alineado de `mmap`;
si falla, lectura normal y se anota en el registro); huella distinta → borra `.parte` y
`FalloCopia("verificacion")`; igual → `os.replace`. `errno.ENOSPC` o `winerror 112` →
borra `.parte` y `DiscoLleno`. Cancelado → borra `.parte` y `Cancelado`.
- [ ] Tests: `test_copia_identica_y_fecha`, `test_dos_destinos_lectura_unica` (espía
  de `open`: el origen se abre 1 vez), `test_verificacion_falla` (monkeypatch de
  `leer_sin_cache` con otra huella → sin final ni `.parte`), `test_disco_lleno`,
  `test_cancelar_limpia`, `test_sin_cache_igual_que_normal` (archivo de 20 MB + 3 bytes),
  `test_origen_intacto`.
- [ ] Rojo → verde. Commit.

### Tarea 6: Importar, reanudar y XML del proyecto
**Archivos:** `src/asistente/importar.py`, `src/asistente/crear_xml.py`,
`tests/test_importar.py`, `tests/test_crear_xml.py`.
**Consume:** T2, T4, T5. **Produce:** `xml_de_fichas(fichas: list[Ficha], nombre: str,
destino: Path) -> tuple[Path, Path]` (sacado de `crear_xml`, que pasa a usarlo);
`importar(ctx, proyecto: Path, importacion: int, crear_xml: bool = True) -> dict` →
`{copiados, verificados, repetidos, errores, bytes, xml, fcpxml, informe_html,
informe_csv, carpeta}`. Recorre los `pendiente` en el orden del plan; marca `en_marcha`;
borra `.parte` viejos del proyecto; si un destino ya existe con su tamaño y huella →
`verificado` sin copiar; progreso por bytes ("Copiando 12 de 340 · 4,2 de 120 GB · quedan
unos 15 min"); error de un archivo → `error` + incidencia y sigue; `DiscoLleno` o
destino desaparecido → `interrumpida` + `ErrorParaUsuario`; `Cancelado` → `cancelada`.
Al terminar: XML con las fichas de vídeo/sonido verificadas (ruta = destino) en
`Proyecto\XML` con el nombre del proyecto; informe (T7); `terminada`. En `donde_esta`
solo XML e informe. Reanudar = volver a llamar con la misma importación.
- [ ] Tests (con `rodaje`): `test_importa_y_verifica_todo`, `test_xml_apunta_a_las_copias`
  (todos los `pathurl` dentro de `Material\`), `test_cancelar_y_continuar` (cancelar tras
  el 2.º archivo; continuar copia solo el resto: espía de `copiar_verificado`),
  `test_interrumpida_por_cierre` (estado `en_marcha` + `.parte` suelto → se limpia y sigue),
  `test_disco_lleno_para_y_reanuda`, `test_error_de_lectura_sigue`,
  `test_copia_de_seguridad_identica`, `test_donde_esta_solo_xml`, `test_no_toca_el_origen`;
  los de `crear_xml` siguen en verde.
- [ ] Rojo → verde. Commit.

### Tarea 7: Informe
**Archivos:** `src/asistente/informe.py`, `tests/test_informe.py`.
**Produce:** `escribir_informe(proyecto: Path, importacion: int, incidencias: list[str])
-> tuple[Path, Path]` en `Informes\Importación <n> — <AAAA-MM-DD HH-MM>.html|.csv`.
HTML autónomo (CSS en línea a partir de `tokens.css`, oscuro, español): resumen (archivos,
GB, tiempo, cámaras, días, plantilla), **"El material original no se ha modificado"**
(solo se abrió para leer), avisos del análisis (móviles mezclados, "usar donde está"),
cosas a revisar, repetidos (cuál se copió), errores y tabla por
archivo. CSV (`;`, UTF-8 con BOM para Excel): origen, destino, clase, tamaño, huella,
estado, incidencia.
- [ ] Tests: `test_html_y_csv_existen`, `test_csv_abre_en_excel` (BOM y `;`),
  `test_nombres_raros_escapados_en_html`, `test_cuentas_cuadran`.
- [ ] Rojo → verde. Commit.

### Tarea 8: API y ventana
**Archivos:** `src/asistente/servidor.py`, `src/asistente/ventana.py`, `tests/test_servidor.py`.
**Produce (todas con `X-Clave`):** `GET /api/proyectos/recientes`; `POST /api/proyectos
{padre, nombre, tipo, plantilla}`; `GET /api/plantillas`; `POST /api/plantillas {datos}`
(422 con la lista de errores de `validar`); `DELETE /api/plantillas/{id}`; `POST /api/proyectos/abrir {ruta}`; `POST /api/trabajos
{tipo:"analizar", proyecto, origenes, modo, copia}` y `{tipo:"importar", proyecto,
importacion, crear_xml}`; `POST /api/abrir {que: "proyecto"|"xml"|"informe"}` (abre en el
Explorador rutas que **guarda el servidor** del proyecto abierto, nunca las de la página).
Ventana: al soltar envía **todas** las carpetas; al cerrar con un trabajo en marcha, lo
cancela y espera hasta 5 s a que limpie sus `.parte`.
- [ ] Tests: `test_crear_y_abrir_proyecto`, `test_analizar_e_importar_de_principio_a_fin`,
  `test_abrir_no_acepta_rutas_de_la_pagina`, `test_sin_clave_403` (rutas nuevas).
- [ ] Rojo → verde. Commit.

### Tarea 9: Diseño de las vistas (Hallmark) — **parada: capturas a el autor**
**Archivos:** `src/asistente/web/{index.html,app.css}`.
**Proyecto:** "Nuevo proyecto" (nombre, dónde con "Elegir carpeta…", tipo de trabajo,
**plantilla de carpetas** con vista previa en árbol y "Crear o editar plantillas…") ·
**Editor de plantillas** (`<dialog>`): lista (de serie / mías), nombre, un campo por
clase con botones para insertar `{dia}` `{camara}` `{tarjeta}`, carpetas fijas, vista
previa con un ejemplo, errores junto a su campo; Duplicar, Guardar, Borrar (solo propias) ·
"Abrir proyecto" (recientes + "Elegir carpeta…") · enlace secundario "Solo crear un XML
de una carpeta" (lo de la Fase 2). **Importar** (cabecera con el nombre del proyecto y
"Abrir carpeta del proyecto"): lista de orígenes (soltar varias, quitar cada una), modo
(Copiar al proyecto / Usar donde está, este con el aviso de la decisión 4 visible al
elegirlo), copia de seguridad opcional, "Crear XML al
terminar" (marcado) → **Revisar antes de copiar** → resumen (qué hay, cámaras, días,
repetidos, cosas a revisar, **espacio necesario y libre por disco**) → **Copiar y
verificar** → progreso con Cancelar → resultado (informe, XML, abrir carpeta, cosas a
revisar). Aviso "Hay una importación sin terminar" con **Continuar**.
- [ ] Maqueta con datos falsos; capturas de cada estado → **enseñarlas a el autor y esperar
  su visto bueno** antes de la Tarea 10.

### Tarea 10: Interfaz conectada y accesible
**Archivos:** `src/asistente/web/app.js`, `tests/test_interfaz.py`.
- [ ] Conectar las vistas a la API (sondeo 300 ms, Esc cancela, foco al título de cada
  resultado, `aria-live`, errores en lenguaje sencillo con detalle plegado).
- [ ] Tests Playwright: `test_crear_proyecto_con_teclado`, `test_abrir_reciente`,
  `test_importar_de_principio_a_fin` (API simulada), `test_espacio_insuficiente_bloquea`
  (botón desactivado con la razón), `test_continuar_importacion`,
  `test_quitar_origen_con_teclado`, `test_editor_plantillas_con_teclado` (duplicar,
  editar, error junto al campo, guardar, Esc devuelve el foco),
  `test_donde_esta_muestra_aviso`; los de la Fase 2 siguen en verde.
- [ ] `hallmark audit` (sloplint `--scope app`) sin FAIL. Commit.

### Tarea 11: Cierre
- [ ] Versión 0.3.0 (`__init__.py`, `instalador.iss`); `build.ps1` → instalador nuevo y
  `--comprobar` del exe OK (con `xxhash` dentro).
- [ ] Revisión del código de la fase (requesting-code-review, en esta sesión).
- [ ] Pasos numerados para el autor con el cortometraje real y qué comprobar; si hay vídeo
  vertical de móvil, cómo sacar la **referencia de Premiere** (importar directo la copia
  del clip vertical → secuencia → Exportar → Final Cut Pro XML).
- [ ] `docs/ESTADO.md` → comprobar que no se sube ninguna clave ni vídeo → commit → push.

---

# Fase 4 — Preparar: plan detallado

> **Para quien lo ejecute:** superpowers:executing-plans en esta sesión, tarea a tarea,
> casillas `- [ ]`. Escrito el 2026-11-11; **visto bueno de el autor el mismo día**, con sus
> matices (ya incluidos abajo): audio de cámara en los stringouts, el convertido con las
> mismas pistas que ve Premiere, proxies con lado largo 1280 y comprobados como exige
> «Adjuntar proxies», proxies también en reel, y dos XML con nombres claros y aviso.

**Objetivo:** el XML trae, además de «Todo el material», un **stringout por cada día y
por cada cámara**. Después de importar, la pantalla **Preparar** enseña los pasos con un
interruptor cada uno (ya puestos según el tipo de trabajo), pulso **Empezar** y la app
convierte los clips de móvil a fps fijos, hace proxies con la gráfica que haya (o con
el procesador) y deja un XML nuevo que usa los clips convertidos. Se puede cancelar y
continuar sin repetir lo hecho. El original nunca se toca.

**Arquitectura:** primero los stringouts, que solo tocan el modelo de línea de tiempo
(`montaje.py`) y los escritores: así se prueban en Premiere a mitad de fase. Luego el
**motor de pasos**: cada paso es un módulo pequeño con la misma forma (id, nombre, de qué
depende, función que recibe los clips y devuelve lo hecho e incidencias). Un **perfil**
es la lista de pasos encendidos y sus ajustes, uno por tipo de trabajo. Lo hecho se
apunta por clip en la base de datos (tabla `derivados`): eso permite continuar. ffmpeg
corre como proceso aparte con vigilante (si se cuelga se mata, se anota y se sigue) y se
puede cancelar en cualquier momento.

**Tecnología:** lo de las Fases 1–3; ffmpeg GPL de `tools/` (h264/hevc por NVENC, Quick
Sync, AMF o libx264/libx265). Sin dependencias nuevas.

## Restricciones globales
- Las de las Fases 1–3 siguen valiendo (originales solo como entrada de lectura,
  `.parte` → verificación → `os.replace`, nunca sobrescribir, un archivo raro →
  incidencia y se sigue, textos sencillos, CSS con tokens, tests sin internet).
- **ffmpeg nunca escribe junto al original**: solo en `Convertidos\` y `Proxies\` del
  proyecto. Test `huella_carpeta` antes/después del trabajo Preparar completo.
- Todo ffmpeg pasa por `procesos.ejecutar_ffmpeg` (sin ventana, `-nostdin`, progreso por
  `-progress pipe:1`, se mata con su árbol al cancelar o si se cuelga).
- Si un codificador de gráfica falla con un clip, ese clip se repite con el siguiente de
  la lista (al final, CPU) y el informe lo dice: nunca se queda sin hacer por la gráfica.
- Sin NVIDIA todo funciona igual (más lento). `ASISTENTE_SIN_GPU=1` fuerza CPU (para
  probar y para los tests).

## Decisiones (confirmadas por el autor)
1. **Stringouts** (van al bin «Secuencias», en dos sub-bins):
   - `Secuencias › Por día`: una secuencia por día, **todas las cámaras en orden de
     rodaje**, nombre «Día 1 — 10 nov 2026».
   - `Secuencias › Por cámara`: una por cámara, **todos los días en orden de rodaje**,
     nombre «Sony ILME-FX3», con un marcador de secuencia al empezar cada día
     («Día 2 — 11 nov 2026») si hay más de uno.
   - Clips de vídeo **con el audio de su propia cámara** (para visionar); sin el sonido
     suelto de la grabadora (eso es la Fase 5). Clips seguidos sin hueco,
     formato = el más repetido **en esa secuencia** (el móvil vertical tiene su
     stringout vertical), salvo que el perfil fije uno.
   - **No se crean si repiten «Todo el material»**: con un solo día no hay «Por día»;
     con una sola cámara no hay «Por cámara» (el resumen lo dice en una línea).
   - Salen también al importar y en «Solo crear un XML» (sin proyecto).
2. **Convertir a fps fijos (VFR → CFR):** solo los clips con fps variable (móviles). El
   convertido va a `Convertidos\<misma ruta que en el proyecto>` con **el mismo nombre**;
   el XML usa el convertido en el bin donde estaba el original (el original sigue en
   `Material\`, intacto, fuera del XML). fps de destino: el estándar más cercano al más
   repetido de esa cámara. Calidad alta (`-cq 16` / `-crf 16`; 10 bits solo si el
   original lo era), fecha y metadatos conservados. **Premiere tiene que ver
   exactamente las mismas pistas y canales de audio que en el original** (lección del
   audio espacial del iPhone, skill `medios-camaras`). **La pista `apac` se conserva
   copiada tal cual, sin recodificar** (`-c:a copy` de todas las pistas), para que Premiere
   la siga ignorando: test con ffprobe que el convertido tiene **las mismas pistas, con el
   mismo códec**, que el original. En los proxies `apac` se quita. Gráfica → HEVC; CPU 8 bits → libx264 `-crf 16 -preset medium`
   (libx265 es demasiado lento en CPU; solo para 10 bits/HDR).
3. **Proxies** para «Adjuntar proxies» de Premiere: `Proxies\<misma ruta>\<nombre>.mov`,
   H.264 8 bits, **lado largo 1280** (un vertical sale 720×1280, no diminuto); si con
   1280 el tamaño no sale exacto y par, el lado largo más cercano por debajo que sí lo dé
   (4096×2160 → 1024×540), para que la **relación de aspecto sea idéntica** con píxel
   cuadrado. **Mismos fps** (`-fps_mode passthrough`), mismos fotogramas y timecode, y
   **las mismas pistas y canales que ve Premiere** (sin `apac`), sonido `pcm_s16le`,
   `-noautorotate`. Cada una de estas condiciones tiene su test (en la v1 falló aquí). Ajuste «Solo clips pesados» (más
   de 1920×1080, HEVC o 10 bits) **encendido por defecto**. No se vinculan por XML (no es
   fiable): el informe explica en 3 pasos cómo adjuntarlos.
4. **Codificador automático:** se prueba de verdad una vez (0,1 s de negro, 8 y 10 bits)
   y se guarda en `carpeta_datos()/codificadores.json` (se repite si cambia ffmpeg o
   pasan 30 días). Orden: NVENC → Quick Sync → AMF → CPU. Preparar dice cuál usará.
5. **Perfiles (primera versión)** — lo que viene encendido según el tipo; el montador lo
   cambia y se recuerda en el proyecto:

   | Tipo | Fps fijos | Proxies | Stringouts día / cámara | XML |
   |---|---|---|---|---|
   | Reel | sí | sí (pesados) | sí / sí | sí |
   | Videoclip | sí | sí (pesados) | sí / sí | sí |
   | Evento | sí | sí (pesados) | sí / sí | sí |
   | Entrevista | sí | no | sí / sí | sí |
   | Cortometraje | sí | sí (pesados) | sí / sí | sí |
6. **Flujo:** Importar sigue escribiendo su XML (ya con stringouts) para empezar cuanto
   antes. Al terminar ofrece **«Siguiente: Preparar»**; Preparar también se abre desde el
   proyecto. Nombres claros: `<Proyecto> — rápido para empezar — Premiere y DaVinci.xml`
   (al importar) y `<Proyecto> — preparado — Premiere y DaVinci.xml` (al preparar; solo
   si algo cambia respecto al rápido, si no, lo dice y no escribe otro). Aviso en la app y
   en el informe: «Si ya has empezado a montar con el XML rápido, no importes este: se
   duplicarían los clips. Para pasar a los convertidos sin perder lo montado: selecciona
   en Premiere los clips de la lista → Desconectar → Vincular material → elige la carpeta
   `Convertidos`» (la lista de clips afectados va en el informe).
7. **Vigilante de ffmpeg:** se mata si pasa **120 s sin avanzar** o si supera
   `300 s + 30 × duración del clip` (4K por CPU puede ir a 0,2× tiempo real).

## Estructura de archivos
```
src/asistente/montaje.py         (cambia) stringouts; Secuencia.carpeta (sub-bin en «Secuencias»)
src/asistente/xmeml.py           (cambia) sub-bins de «Secuencias»
src/asistente/fcpxml.py          (cambia) varias secuencias en el evento «Secuencias»
src/asistente/procesos.py        matar_arbol() (sale de sonda.py), ejecutar_ffmpeg() con vigilante
src/asistente/codificadores.py   detectar, cachear y elegir codificador; argumentos de cada uno
src/asistente/derivados.py       qué se ha hecho ya por clip y paso (tabla `derivados`)
src/asistente/pasos/__init__.py  Paso, Entorno, ResultadoPaso, PASOS (orden), ejecutar_pasos()
src/asistente/pasos/cfr.py       paso «Convertir a fps fijos»
src/asistente/pasos/proxies.py   paso «Proxies»
src/asistente/pasos/xml.py       paso «Crear XML» (stringouts, usando los convertidos)
src/asistente/perfiles.py        PERFILES por tipo de trabajo; pasos guardados del proyecto
src/asistente/preparar.py        trabajo preparar(): clips del proyecto → motor → informe
src/asistente/informe.py         (cambia) escribir_informe_preparacion()
src/asistente/bd.py              (cambia) VERSION_ESQUEMA = 2, tabla `derivados`
src/asistente/trabajos.py        (cambia) Contexto.detalle(**campos): progreso por paso
src/asistente/servidor.py        (cambia) API de Preparar
src/asistente/web/*              vista Preparar
scripts/xml_stringouts_de_prueba.py   XML para probar en Premiere a mitad de fase
tests/test_{stringouts,procesos,codificadores,derivados,pasos,perfiles,cfr,proxies,preparar_trabajo}.py
```

## Esquema nuevo (`VERSION_ESQUEMA = 2`; un proyecto de la Fase 3 se actualiza al abrirlo)
- `derivados(origen TEXT /*ruta del clip fuente*/, paso TEXT /*'cfr'|'proxy'*/,
  ajustes TEXT /*huella de los ajustes*/, salida TEXT /*relativa al proyecto*/,
  tamano INT, mtime_ns INT /*del clip fuente*/, codificador TEXT,
  estado TEXT /*'hecho'|'error'*/, incidencia TEXT, PRIMARY KEY(origen, paso))`.
- `datos`: clave `pasos` = JSON con los interruptores y ajustes elegidos la última vez.

## Review Focus (cada uno con su test en la tarea indicada)
1. Cancelar a mitad de un clip (o cerrar la app) → ningún `.parte` ni archivo a medias;
   «Empezar» otra vez salta lo hecho y rehace lo cortado (T5, T6).
2. La gráfica se detecta pero falla con un clip concreto (4K 10 bits, controlador) → ese
   clip se hace por CPU y el informe lo dice (T4, T6).
3. Un clip que cuelga ffmpeg o está dañado → el vigilante lo mata, incidencia y se sigue
   con el siguiente (T3, T6).
4. Un día con fps, tamaños y verticales mezclados, o clips de duración 0 → stringouts
   con el formato más repetido, sin clips vacíos y sin fallo (T1).
5. Disco lleno escribiendo proxies → para con «No queda espacio en …», sin restos, lo
   hecho queda apuntado y el original intacto (T7).

---

### Tarea 1: Stringouts en el modelo
**Archivos:** `src/asistente/montaje.py`, `tests/test_stringouts.py`.
**Produce:** `Secuencia.carpeta: tuple[str, ...] = ()` (sub-bin dentro de «Secuencias»);
`STRINGOUTS = ("dia", "camara")`; `construir_proyecto(..., stringouts=STRINGOUTS)` (tupla
vacía = solo «Todo el material»). Ids `secuencia-dia-<n>`, `secuencia-camara-<n>`.
Refactor: colocar clips seguidos pasa a
`_secuencia_seguida(id_, nombre, clips, formato | None) -> Secuencia | None`.
- [ ] Tests: `test_un_stringout_por_dia_con_todas_las_camaras` (2 días, 2 cámaras → 2
  secuencias con `carpeta == ("Por día",)`, nombre «Día 1 — 10 nov 2026», orden de
  rodaje), `test_un_stringout_por_camara_con_marcador_de_dia`,
  `test_un_solo_dia_no_crea_por_dia`, `test_una_sola_camara_no_crea_por_camara`,
  `test_audio_suelto_no_entra`, `test_formato_mayoritario_por_secuencia` (cámara
  vertical → secuencia vertical), `test_clip_de_duracion_cero_no_entra`,
  `test_madrugada_cuenta_como_dia_anterior`, `test_sin_stringouts_igual_que_fase_3`.
- [ ] Rojo → verde. Commit.

### Tarea 2: Escritores y XML de prueba — **parada: el autor prueba en Premiere**
**Archivos:** `xmeml.py`, `fcpxml.py`, `crear_xml.py`, `importar.py`,
`scripts/xml_stringouts_de_prueba.py`, `tests/test_xmeml.py`, `tests/test_fcpxml.py`.
**Produce:** en xmeml, `Secuencias › Por día / Por cámara` como bins anidados (cada clip
se define una vez y las secuencias lo referencian, como ya hace «Todo el material»); en
FCPXML, todas en el evento «Secuencias» con nombre único.
`xml_de_fichas(..., stringouts=STRINGOUTS, etiqueta: str | None = None)` (con proyecto,
`etiqueta="rápido para empezar"` va en el nombre del archivo; sin proyecto, como ahora); el resultado de importar y de crear_xml dice
cuántos stringouts hay.
- [ ] Tests: `test_xmeml_stringouts_en_sub_bins`, `test_xmeml_clip_definido_una_vez` (un
  `<file>` completo por clip aunque salga en 3 secuencias), `test_fcpxml_varias_secuencias`,
  `test_uuid_de_secuencias_distintos`; los tests de referencia siguen en verde.
- [ ] Script que genera `C:\prueba\stringouts.xml` con 2 días × 3 cámaras (una vertical)
  y un bin vacío de plantilla. **Parada:** el autor lo importa en Premiere y comprueba
  sub-bins, stringouts, marcadores de día y que «(vacío, puedes borrarla)» dura 1 fotograma.
- [ ] Commit.

### Tarea 3: Procesos con vigilante
**Archivos:** `src/asistente/procesos.py`, `sonda.py` (usa `matar_arbol`), `trabajos.py`,
`tests/test_procesos.py`.
**Produce:** `matar_arbol(p: Popen) -> None`; `FfmpegFallido(mensaje, detalle)`;
`ejecutar_ffmpeg(ctx, argumentos: list[str], duracion: float,
al_avanzar: Callable[[float], None] | None = None, sin_avance: float = 120,
limite: float | None = None) -> None` (detalle = últimas 20 líneas de stderr; al cancelar
mata y lanza `Cancelado`); `Contexto.detalle(**campos)` (campos extra en el estado del trabajo).
- [ ] Tests (ffmpeg de `tools/`, `skipif` si falta): `test_progreso_avanza`,
  `test_cancelar_mata_el_proceso` (< 3 s), `test_sin_avance_lo_mata` (entrada lavfi con
  `-re` y `sin_avance=1`), `test_error_trae_stderr`, `test_detalle_sale_en_el_estado`.
- [ ] Rojo → verde. Commit.

### Tarea 4: Codificadores
**Archivos:** `src/asistente/codificadores.py`, `tests/test_codificadores.py`.
**Produce:** `CANDIDATOS = {"h264": ["h264_nvenc", "h264_qsv", "h264_amf", "libx264"],
"hevc": ["hevc_nvenc", "hevc_qsv", "hevc_amf", "libx265"]}`;
`detectar(ffmpeg: Path, forzar: bool = False) -> dict[str, dict]` (por codificador:
`{"8": bool, "10": bool}`; caché con ruta + tamaño + mtime de ffmpeg y fecha);
`orden(familia: str, diez_bits: bool) -> list[str]` (disponibles en orden; respeta
`ASISTENTE_SIN_GPU`); `args_video(codificador: str, uso: str /*'cfr'|'proxy'*/,
diez_bits: bool) -> list[str]` (puras, con los valores de las decisiones 2 y 3).
- [ ] Tests: `test_args_por_codificador_tabla`, `test_orden_sin_gpu_solo_cpu`,
  `test_cache_se_reusa_y_caduca`, `test_detectar_con_ffmpeg_real_tiene_libx264`.
- [ ] Rojo → verde. Commit.

### Tarea 5: Lo ya hecho y motor de pasos
**Archivos:** `bd.py`, `src/asistente/derivados.py`, `src/asistente/pasos/__init__.py`,
`src/asistente/pasos/xml.py`, `src/asistente/perfiles.py`, `tests/test_derivados.py`,
`tests/test_pasos.py`, `tests/test_perfiles.py`.
**Produce:** migración v1→v2; `ya_hecho(con, proyecto, origen: Path, paso: str,
ajustes: dict) -> Path | None` (salida si existe, el origen no cambió y los ajustes son
iguales); `apuntar(con, proyecto, origen, paso, ajustes, salida, codificador, estado,
incidencia=None)`; `limpiar_partes(carpeta: Path)`;
`Entorno(proyecto, con, ffmpeg, ffprobe, fichas: list[Ficha], carpetas: dict)`;
`ResultadoPaso(hechos: int, saltados: int, errores: list[str], sustituciones: dict[Path, Ficha])`;
`Paso(id, nombre, descripcion, depende_de: tuple[str, ...], ejecutar: Callable[[ctx, Entorno, dict], ResultadoPaso])`;
`ejecutar_pasos(ctx, entorno, activos: dict[str, dict]) -> dict[str, ResultadoPaso]` (en el
orden de `PASOS`; un paso que falla entero se anota y los demás siguen; publica
`pasos=[{id, nombre, estado, hecho, total}]` con `ctx.detalle`); `PERFILES` (decisión 5);
`pasos_del_proyecto(con, tipo: str) -> dict`; `guardar_pasos(con, pasos: dict)`.
El paso `xml` aplica las `sustituciones` (clip convertido en el bin del original).
- [ ] Tests: `test_migracion_v1_a_v2_conserva_importaciones`, `test_ya_hecho_tabla`
  (origen cambiado, ajustes distintos, salida borrada → `None`),
  `test_paso_que_revienta_no_para_los_demas`, `test_dependencia_apagada_avisa`,
  `test_cancelar_entre_pasos`, `test_perfil_por_tipo`,
  `test_pasos_guardados_mandan_sobre_el_perfil`, `test_paso_xml_usa_sustituciones`.
- [ ] Rojo → verde. Commit.

### Tarea 6: Paso «Convertir a fps fijos»
**Archivos:** `src/asistente/pasos/cfr.py`, `tests/conftest.py` (muestra VFR tipo móvil
con pista de 4 canales y timecode), `tests/test_cfr.py`.
**Produce:** `fps_destino(fichas_de_la_camara: list[Ficha]) -> Fraction`;
`argumentos_cfr(ficha, salida: Path, codificador: str, fps: Fraction) -> list[str]`; el
paso: cada vídeo VFR → `.parte` → verificar con ffprobe (CFR, duración ±1,5 fotogramas,
mismas pistas de audio, 10 bits conservado) → `os.replace` → `apuntar` → sustitución
`dataclasses.replace(ficha, ruta=…, fps=…, fotogramas=…, duracion=…, vfr=False)` (fecha y
cámara de la original). Si falla con la gráfica, repite con el siguiente codificador.
- [ ] Tests: `test_vfr_sale_cfr_con_mismo_sonido`, `test_mismas_pistas_y_codecs_que_el_original`
  (ffprobe: mismo número de pistas de audio, mismo `codec_name` y canales en cada una;
  muestra tipo iPhone: estéreo + 4 canales que hace de `apac`, copiadas sin recodificar), `test_clip_cfr_no_se_toca`,
  `test_segunda_vez_lo_salta`, `test_fallo_de_gpu_repite_por_cpu` (codificador falso que
  falla), `test_clip_danado_incidencia_y_sigue`, `test_cancelar_no_deja_parte`,
  `test_original_intacto` (`huella_carpeta`).
- [ ] Rojo → verde. Commit.

### Tarea 7: Paso «Proxies»
**Archivos:** `src/asistente/pasos/proxies.py`, `tests/test_proxies.py`.
**Produce:** `es_pesado(ficha) -> bool`; `argumentos_proxy(ficha, salida: Path,
codificador: str) -> list[str]`; el paso (sobre el convertido si lo hay): `.parte` →
verificar (mismos fotogramas, timecode y pistas/canales que ve Premiere; lado largo 1280)
→ `os.replace` → `apuntar`. Disco lleno → `ErrorParaUsuario` «No queda espacio en …».
- [ ] Tests: `test_proxy_coincide_con_el_original` (fotogramas, TC, canales),
  `test_proxy_misma_relacion_de_aspecto` (tabla: 3840×2160, 4096×2160, 1920×1080,
  vertical 1080×1920, 1440×1080 → ancho/alto idéntico como fracción, par, SAR 1:1),
  `test_proxy_mismos_fps` (25, 29,97, 50, 23,976 → `r_frame_rate` igual),
  `test_proxy_mismas_pistas_de_audio` (pistas y canales visibles iguales),
  `test_proxy_sin_pista_apac`, `test_solo_pesados`, `test_vertical_conserva_orientacion`,
  `test_usa_el_convertido_si_existe`, `test_disco_lleno_para_sin_restos` (escritura que
  lanza `ENOSPC`), `test_segunda_vez_lo_salta`.
- [ ] Rojo → verde. Commit.

### Tarea 8: Trabajo Preparar, informe y API
**Archivos:** `src/asistente/preparar.py`, `informe.py`, `servidor.py`,
`tests/test_preparar_trabajo.py`, `tests/test_servidor.py`.
**Produce:** `preparar(ctx, proyecto: Path, pasos: dict) -> dict` (`{pasos: {id: {hechos,
saltados, errores}}, xml, fcpxml, informe_html, codificador}`; una sola preparación a la
vez por proyecto); `escribir_informe_preparacion(proyecto, resultados, codificador) -> Path`
(incidencias arriba, qué se hizo en cada paso y con qué, y cómo adjuntar proxies en
Premiere). API: `GET /api/proyectos/pasos` (nombre, descripción, encendido y ajustes),
`POST /api/preparar`, `GET /api/codificador`.
- [ ] Tests: `test_preparar_completo_con_rodaje` (CFR + proxies + XML con el convertido),
  `test_preparar_dos_veces_no_repite`, `test_original_intacto`,
  `test_dos_a_la_vez_rechaza`, `test_api_pasos_por_tipo`.
- [ ] Rojo → verde. Commit.

### Tarea 9: Diseño de la vista Preparar (Hallmark) — **parada: capturas a el autor**
Lista de pasos (interruptor, nombre, una línea de qué hace y, en Proxies, «Solo clips
pesados»), qué gráfica se usará y **Empezar**. Mientras va: progreso por paso
(«Proxies · clip 4 de 20 · quedan 6 min») y Cancelar (y Esc). Al acabar: incidencias
arriba, Abrir carpeta del XML, Ver informe. «Siguiente: Preparar» al final de Importar y
acceso desde el proyecto abierto. Solo tokens de Hallmark.
- [ ] Capturas con datos falsos y **parada** para el visto bueno.

### Tarea 10: Interfaz conectada y accesible
**Archivos:** `web/index.html`, `web/preparar.js`, `web/app.css`,
`tests/test_interfaz_preparar.py`.
- [ ] Interruptores `role="switch"` con nombre accesible; progreso en `aria-live`
  educado; foco al título al cambiar de vista; Esc cancela.
- [ ] Tests con webapp-testing (Edge del sistema, servidor con datos falsos): todo con
  teclado, cancelar con Esc, incidencias anunciadas. `hallmark audit` sin FAIL. Commit.

### Tarea 11: Cierre
- [ ] `pytest -q` en verde; versión 0.4.0; instalador con `scripts\build.ps1` y
  `--comprobar` del exe OK.
- [ ] Revisión del código de la fase (requesting-code-review, en esta sesión).
- [ ] Skills: `premiere-xml` (stringouts y sub-bins), `medios-camaras` (codificadores
  con ffmpeg GPL, libx264 para CFR por CPU).
- [ ] Pasos numerados para el autor: material de iPhone (VFR) en Premiere, adjuntar
  proxies, y el instalador en un PC sin NVIDIA.
- [ ] `docs/ESTADO.md` → comprobar que no se sube ninguna clave ni vídeo → commit → push
  → «Fase terminada: puedes hacer /clear».

---

# Fase 5 — Sonido y ritmo: plan detallado

> **Para quien lo ejecute:** superpowers:executing-plans en esta sesión, tarea a tarea,
> casillas `- [ ]`. Escrito el 2026-11-12; **visto bueno de el autor el mismo día**, con dos
> cambios ya incluidos: en videoclip una pista por toma (compactar es opcional) y los clips
> dudosos van a «Sin sincronizar» con su mejor candidato en el informe.

**Objetivo:** Preparar tiene dos pasos nuevos. **Sincronizar por sonido** compara el sonido
de cada clip con la canción (videoclip) o con la grabadora y las otras cámaras (evento,
entrevista, corto) y deja en el XML una secuencia con todo alineado: «Videoclip» (la canción
abajo y cada toma en su pista) o «Multicámara» / «Sincronizado» (una pista por cámara y el
audio de la grabadora debajo). **Beats de la canción** pone marcadores a ritmo. Lo que no
encaja con seguridad no se coloca y se avisa. De paso, los clips con más de 2 canales (Sony
de 4 canales, grabadoras) entran en las secuencias con **todos** sus canales.

**Arquitectura:** ffmpeg saca de cada clip un sonido mono pequeño (8 kHz) a un temporal del
proyecto; con numpy se calcula una «huella» (energía en 8 bandas, 100 valores por segundo) y
se comparan huellas por correlación: primero en grueso (10 ms), luego en fino sobre el sonido
(menos de 1 ms) al principio y al final del tramo común, que además mide la deriva de
relojes. Un módulo puro decide quién se compara con quién y forma **grupos** (clips que
suenan a lo mismo). Otro módulo puro convierte grupos en secuencias de varias pistas del
modelo neutro; los escritores solo traducen. Los resultados se guardan en la base de datos:
repetir Preparar (p. ej. para ajustar los beats) tarda segundos.

**Tecnología:** lo de las Fases 1–4 + **numpy** (única dependencia nueva; la Fase 6 también
la necesita). Sin librosa, scipy ni similares.

## Restricciones globales
- Las de las Fases 1–4 siguen valiendo. ffmpeg solo **lee** el material; sus temporales van
  a `_asistente\tmp\` (`.parte`, se borran al acabar, al cancelar y al arrancar).
- **Nunca colocar mal en silencio:** ante la duda, el clip queda fuera de la secuencia y sale
  en «Cosas a revisar» y en el informe con el motivo. Mejor 3 sin colocar que 1 mal colocado.
- Memoria acotada: una grabación de 2 horas no debe pasar de ~500 MB ni colgar la app; todo
  cancelable entre clips y dentro de un clip largo.
- Se analiza el sonido que ve el editor: la primera pista que no sea `apac`, todos sus
  canales mezclados a mono.
- Tiempos del XML en fotogramas enteros de la secuencia: el error de colocación máximo es
  medio fotograma (el informe lo dice; es el límite del formato, no de la medida).
- Tests sin material real: sonido sintético con semilla fija (numpy) y ffmpeg.

## Decisiones (confirmadas por el autor)
1. **Qué modo se usa:** si el proyecto tiene **canción** elegida → modo canción (cada vídeo
   contra la canción). Si no → modo directo (grabadora y cámaras entre sí). En videoclip la
   app propone la canción sola (el audio que haya en la carpeta de música de la plantilla; si
   no, el único audio suelto largo) y en Preparar se puede cambiar o **«Añadir canción…»**
   (se copia verificada a la carpeta de música del proyecto; el original no se toca).
2. **Secuencia «Videoclip — <canción>»** (bin «Secuencias»): canción en A1–A2 desde
   00:00:00:00; cada toma colocada donde suena, **una pista de vídeo por toma** (así las
   tomas de la canción entera se pueden montar en multicámara), ordenadas por cámara y orden
   de rodaje. Ajuste **«Compactar pistas»** (apagado de serie): las tomas que no se pisan
   comparten pista, para cuando hay muchas tomas cortas. El audio de cámara de cada toma va debajo, **desactivado**
   (está, pero no suena: solo suena la canción). Una toma que empieza antes que la canción se
   recorta por delante.
3. **Secuencia «Multicámara»** (2 o más cámaras que coinciden) o **«Sincronizado»** (una
   cámara + grabadora): **una pista de vídeo por cámara** (V1 = la cámara con más material),
   audio de cada cámara en sus pistas y la **grabadora en las de abajo**. Si hay grabadora,
   suena ella y el audio de las cámaras va desactivado; si no hay, suena el de V1. Cada
   **grupo** (un momento del rodaje: p. ej. cada batalla) va seguido del anterior con 2 s de
   hueco y un marcador de secuencia «Grupo 3 — 21:40». Es una secuencia normal apilada: tú la
   conviertes en multicámara en Premiere (el informe recuerda los pasos).
4. **Seguro / dudoso:** un encaje es «seguro» si el pico de la correlación destaca claramente
   (valores iniciales: más de 8 veces el ruido de fondo y 1,3 veces el segundo mejor encaje,
   con 3 s o más de sonido común). Si hay dos encajes parecidos (estribillo repetido, base de
   rap en bucle) se mira la hora de grabación para desempatar; si aun así no está claro →
   «dudoso», no se coloca. Los umbrales se ajustan con tu material real (Tarea 12).
   **Los que quedan fuera** (dudosos y sin encaje, no los mudos) van a **«Secuencias › Sin
   sincronizar»**: una secuencia con esos clips seguidos, para tenerlos juntos (un clip no
   puede estar en dos bins sin duplicarse en Premiere, así que siguen también en su bin de
   siempre; comprobarlo en la parada de la Tarea 3). El informe dice de cada uno **dónde cree
   la app que iría**: el mejor candidato, con el timecode de la secuencia, contra qué clip y
   lo seguro que está («poco seguro: 55 %»; «hay otro sitio casi igual de probable en
   00:02:31:10»), para colocarlo a mano.
5. **Deriva de relojes:** se mide (segundos por hora). No se corrige (habría que estirar el
   audio); si en un clip pasa de 1 fotograma, aviso: «La grabadora se va 2 fotogramas en
   48 min: corta el audio por la mitad y recoloca».
6. **Beats:** marcadores de secuencia en «Videoclip» **y** marcadores en el clip de la canción
   (así los ves en cualquier secuencia donde la pongas). Verde = beat, azul = primer tiempo
   de cada compás de 4. Ajustes en Preparar: «Cada beat / cada 2 / solo compases», «Mitad /
   Doble» del tempo, «Desplazar» (± milisegundos) y «El compás empieza en el beat 1–4».
   Cambias un ajuste, pulsas Empezar y el XML se rehace en segundos. Encendido de serie en
   videoclip y reel (si hay canción).
7. **Audio de más de 2 canales:** cada pista de audio del archivo entra entera: mono → 1
   pista de la secuencia; estéreo → 2 (como ahora); 4 canales (Sony, grabadora «poly») → 4
   pistas mono. Vale para **todas** las secuencias (también «Todo el material» y stringouts).
   La forma exacta del XML se copia de **un XML exportado por Premiere** con un clip real de
   4 canales (pedido a el autor); el iPhone sigue como está (solo la estéreo).
8. **FCPXML:** las mismas secuencias, con las pistas como «lanes». Sigue sin probar en
   DaVinci/Final Cut (como el resto del FCPXML).
9. **XML «preparado»:** ahora se escribe también cuando hay secuencias sincronizadas o beats
   (antes solo si había convertidos). Mismo aviso de no importar el rápido y el preparado en
   el mismo proyecto de Premiere.

**Fuera de esta fase:** corregir la deriva, tomas grabadas con el playback a otra velocidad
(se detectan como «no encaja» y se avisa), crear por XML la secuencia multicámara de Premiere
ya convertida, y elegir a mano el desfase de un clip dudoso desde la app.

## Estructura de archivos
```
src/asistente/fichas.py          (cambia) Ficha.pistas_audio: canales de cada pista visible
src/asistente/montaje.py         (cambia) Pista; Secuencia.pistas; canales por clip
src/asistente/xmeml.py           (cambia) varias pistas de vídeo y audio, más de 2 canales, clip desactivado
src/asistente/fcpxml.py          (cambia) lanes, marcadores de beat
src/asistente/sonido.py          sacar mono con ffmpeg (temporal) y calcular la huella
src/asistente/sincronia.py       encajar dos huellas, afinar, deriva, seguro/dudoso (numpy puro)
src/asistente/plan_sincronia.py  quién contra quién, grupos y colocaciones (puro)
src/asistente/ritmo.py           BPM y beats (numpy puro) y ajustes manuales
src/asistente/sincronizado.py    grupos/colocaciones/beats → Secuencia de varias pistas (puro)
src/asistente/cancion.py         proponer, elegir y añadir la canción del proyecto
src/asistente/pasos/sincronizar.py  paso «Sincronizar por sonido»
src/asistente/pasos/beats.py     paso «Beats de la canción»
src/asistente/pasos/xml.py       (cambia) mete las secuencias y marcadores; cuándo se escribe
src/asistente/perfiles.py        (cambia) pasos nuevos por tipo
src/asistente/bd.py              (cambia) VERSION_ESQUEMA = 3
src/asistente/informe.py         (cambia) apartado «Sincronía y beats»
src/asistente/servidor.py, ventana.py, web/*   (cambian) canción y ajustes de los pasos nuevos
scripts/xml_multipista_de_prueba.py   XML para probar en Premiere a mitad de fase
scripts/probar_sincronia.py      mide una carpeta real y compara con una sincronía hecha a mano
tests/sonidos.py                 sonido sintético con semilla (voces, golpes, canción con BPM)
tests/test_{pistas_audio,multipista,sonido,sincronia,plan_sincronia,ritmo,sincronizado,cancion,paso_sincronizar,paso_beats}.py
```

## Esquema nuevo (`VERSION_ESQUEMA = 3`; un proyecto anterior se actualiza al abrirlo)
- `sincronia(clip TEXT, referencia TEXT, desfase REAL /*s: inicio del clip respecto al inicio
  de la referencia*/, confianza REAL, deriva REAL /*s por hora*/, estado TEXT
  /*'seguro'|'dudoso'|'sin_encaje'|'sin_sonido'*/, huella TEXT /*tamaño+mtime de los dos*/,
  version INT, PRIMARY KEY(clip, referencia))` — rutas relativas al proyecto, como `derivados`.
- `ritmo(cancion TEXT PRIMARY KEY, bpm REAL, beats TEXT /*JSON, segundos*/, confianza REAL,
  huella TEXT, version INT)`.
- `datos`: clave `cancion` (ruta relativa). Fichas guardadas sin `pistas_audio` → se leen
  como `(canales_audio,)`.

## Review Focus (cada uno con su test en la tarea indicada)
1. Música repetitiva (estribillo, base en bucle): dos encajes casi iguales → «dudoso» y fuera
   de la secuencia, salvo que la hora de grabación desempate con claridad (T5, T6).
2. Clip mudo, con el audio a cero, sin pista de audio o de menos de 3 s → «sin sonido para
   comparar», incidencia y se sigue (T4, T9).
3. Grabación de 2 horas contra 60 clips cortos → memoria acotada, progreso y cancelar
   responden en menos de 2 s (T4, T9).
4. Solape parcial: el clip empieza antes que la referencia o acaba después → colocado en su
   sitio, recortado sin tiempos negativos ni huecos falsos (T5, T8).
5. Relojes que derivan (grabadora a 48 000,5 Hz reales) → desfase del inicio correcto y aviso
   con la deriva medida (T5).
6. Toma con el playback a otra velocidad, o clip de otro momento que no coincide con nada →
   «sin encaje», nunca un encaje falso (T5).

---

### Tarea 1: Pistas de audio reales en la ficha
**Archivos:** `fichas.py`, `tests/test_pistas_audio.py`, `tests/datos/*.json`.
**Produce:** `Ficha.pistas_audio: tuple[int, ...] = ()` (canales de cada pista de audio en el
orden del archivo, sin `apac`); `canales_audio` sigue siendo la primera (compatibilidad);
ida y vuelta a JSON; ficha antigua sin el campo → `(canales_audio,)` o `()`.
- [ ] Tests con JSON a mano: `test_sony_una_pista_de_4_canales` → `(4,)`,
  `test_mxf_cuatro_pistas_mono` → `(1, 1, 1, 1)`, `test_iphone_sin_apac` → `(2,)`,
  `test_wav_poly_6_canales` → `(6,)`, `test_mudo` → `()`, `test_ficha_antigua_se_lee`.
- [ ] Rojo → verde. Commit.

### Tarea 2: Modelo de varias pistas
**Archivos:** `montaje.py`, `tests/test_multipista.py`.
**Produce:** `@dataclass Pista(nombre: str, items: list[Item], audio_activo: bool = True)`;
`Secuencia.pistas: list[Pista] = []` (vacío = una sola pista con `items`, como hasta ahora);
`Secuencia.todas_las_pistas() -> list[Pista]`; `Secuencia.duracion` cuenta todas;
`canales_de(ficha) -> list[tuple[int, int, str]]`
(`(pista_del_archivo, canal, "mono"|"stereo")`: 1 canal → mono; 2 → pareja estéreo; más de
2 → un mono por canal). Una pista puede llevar clips de solo audio (grabadora, canción).
- [ ] Tests: `test_secuencia_antigua_es_una_pista`, `test_duracion_con_varias_pistas`,
  `test_canales_de_tabla` (`()`, `(1,)`, `(2,)`, `(4,)`, `(1,1,1,1)`, `(2,4)`),
  `test_ids_deterministas_con_pistas`. Los tests de las Fases 2–4 siguen en verde.
- [ ] Rojo → verde. Commit.

### Tarea 3: Escritores multipista y multicanal — **parada: el autor prueba en Premiere**
**Archivos:** `xmeml.py`, `fcpxml.py`, `scripts/xml_multipista_de_prueba.py`,
`tests/test_xmeml.py`, `tests/test_fcpxml.py`, skill `premiere-xml`.
**Antes de escribir:** leer el XML de referencia exportado por Premiere (decisión 7) y copiar
su forma para un `<file>` de 4 canales y sus `clipitem`. Si aún no lo hay, hipótesis de
partida: `<audio>` con `<channelcount>4`, cuatro `clipitem` mono con
`<sourcetrack><trackindex>1…4`, enlazados entre sí y con el vídeo.
**Produce:** en xmeml, una `<track>` de vídeo por `Pista` con vídeo; bloque de pistas de
audio por `Pista` (tantas como el clip con más canales de esa pista); audio de una pista con
`audio_activo=False` → sus `clipitem` de audio con `<enabled>FALSE</enabled>`; los `<link>`
con el `trackindex` real. En FCPXML: pista 1 en el `spine`, las demás como clips conectados
con `lane` (vídeo positivo, audio negativo).
- [ ] Tests: `test_dos_pistas_de_video_y_sus_audios`, `test_clip_de_4_canales_cuatro_pistas`,
  `test_clip_solo_audio_en_pista_de_audio`, `test_audio_desactivado`,
  `test_links_apuntan_a_su_pista`, `test_clip_definido_una_vez_en_varias_pistas`,
  `test_fcpxml_lanes`, `test_referencia_fase_4_no_cambia` (snapshot de siempre, intacto).
- [ ] Script → `C:\prueba\Multipista\` con muestras generadas: 2 cámaras apiladas con desfase
  conocido (un pitido cada 5 s para verlo a ojo), una «grabadora» WAV de 4 canales debajo, un
  clip de vídeo con 4 canales, audio de cámara desactivado y 200 marcadores de beat.
- [ ] **Parada:** el autor lo importa y comprueba (pasos numerados): pistas, que los pitidos
  coinciden, los 4 canales, qué suena y qué no, marcadores verdes/azules, y que al anidarla
  Premiere deja activar Multicámara. Lo que falle se corrige aquí. Apuntar en la skill. Commit.

### Tarea 4: Sonido — sacar mono y huella
**Archivos:** `pyproject.toml` (numpy), `sonido.py`, `tests/sonidos.py`, `tests/test_sonido.py`.
**Produce:** `HZ = 8000`, `HZ_HUELLA = 100`; `SinSonido(Exception)`;
`sacar_mono(ctx, ffmpeg: Path, ficha: Ficha, tmp: Path) -> np.ndarray` (float32; por
`procesos.ejecutar_ffmpeg` a un `.parte` crudo que se borra siempre; lanza `SinSonido` si no
hay pista, dura menos de 3 s o es silencio); `huella(muestras: np.ndarray) -> np.ndarray`
(forma `[n, 8]`, float32: energía logarítmica por banda, derivada y normalizada, calculada
por trozos). En `tests/sonidos.py`: `escena(semilla, segundos) -> np.ndarray`,
`como_camara(sonido, desfase_s, ruido, ganancia, hz_real=48000.0)`, `cancion(bpm, segundos,
con_estribillo=False)`, `guardar_wav(ruta, sonido, canales=1)`, `guardar_clip(ffmpeg, ruta,
sonido, fps=25)`.
- [ ] Tests: `test_mono_de_un_clip_estereo`, `test_mono_de_4_canales`,
  `test_sin_pista_o_silencio_es_sin_sonido`, `test_cancelar_no_deja_temporal`,
  `test_huella_forma_y_determinista`, `test_huella_de_2_horas_no_pasa_de_500_mb` (sonido
  generado por trozos, `tracemalloc`).
- [ ] Rojo → verde. Commit.

### Tarea 5: Encajar dos sonidos
**Archivos:** `sincronia.py`, `tests/test_sincronia.py`.
**Produce:** `@dataclass(frozen=True) Encaje(desfase: float, confianza: float, solape: float,
deriva: float | None, estado: str, alternativa: float | None = None)` (`alternativa` = desfase
del segundo mejor encaje cuando es casi igual de probable; un dudoso conserva su `desfase`
como mejor candidato); `encajar(ref: np.ndarray, clip: np.ndarray,
esperado: float | None = None) -> Encaje` (huellas; correlación por FFT sumando bandas,
normalizada por el solape; `esperado` = desfase según los relojes, solo para desempatar);
`afinar(ref: np.ndarray, clip: np.ndarray, e: Encaje) -> Encaje` (sonido a 8 kHz, ventanas de
20 s al principio y al final del solape, ±50 ms; rellena `deriva`); constantes
`SOLAPE_MINIMO = 3.0`, `PICO_MINIMO = 8.0`, `VENTAJA_MINIMA = 1.3`.
- [ ] Tests (sonido sintético): `test_desfase_conocido` (tabla: 0, 1,234, 37,5, −4,2 s →
  error menor de 2 ms), `test_con_ruido_y_otra_ganancia`,
  `test_solape_parcial_por_delante_y_por_detras`, `test_clip_de_otro_momento_sin_encaje`,
  `test_estribillo_repetido_es_dudoso`, `test_la_hora_desempata_el_estribillo`,
  `test_deriva_medida` (48 000,5 Hz → deriva dentro del 10 %),
  `test_velocidad_distinta_sin_encaje`, `test_menos_de_3_s_comunes_sin_encaje`.
- [ ] Rojo → verde. Commit.

### Tarea 6: Quién contra quién y grupos
**Archivos:** `plan_sincronia.py`, `tests/test_plan_sincronia.py`.
**Produce:** `@dataclass Colocacion(ficha: Ficha, grupo: int, inicio: float, encaje: Encaje |
None)`; `@dataclass Fuera(ficha: Ficha, motivo: str, candidato: Colocacion | None,
referencia: Ficha | None)` (el mejor candidato aunque no sea seguro); `@dataclass
Resultado(modo: str, colocadas: list[Colocacion], fuera: list[Fuera], grupos: int)`; `sincronizar_fichas(fichas: list[Ficha], cancion:
Path | None, comparar: Callable[[Ficha, Ficha, float | None], Encaje], avisar=None) ->
Resultado`. Modo canción: cada vídeo contra la canción (grupo único, `inicio` relativo a la
canción). Modo directo: referencias = audios sueltos; si no hay, los clips de la cámara con
más duración; el resto contra las referencias empezando por las de hora más cercana y parando
en el primer «seguro»; segunda vuelta de los no colocados contra clips ya colocados de otras
cámaras; grupos = clips unidos por encajes; `inicio` relativo al primer clip del grupo.
`hay_algo_que_sincronizar(fichas, cancion) -> bool` (una sola cámara sin audio suelto ni
canción → no).
- [ ] Tests con `comparar` falso (tabla de desfases): `test_modo_cancion`,
  `test_grabadora_con_dos_camaras_un_grupo`, `test_dos_camaras_sin_grabadora`,
  `test_dos_batallas_dos_grupos`, `test_segunda_vuelta_coloca_por_otra_camara`,
  `test_dudoso_queda_fuera_con_motivo_y_candidato`, `test_clips_de_la_misma_camara_no_se_comparan`,
  `test_nada_que_sincronizar`, `test_grabadora_en_archivos_por_pista_mismo_sitio`.
- [ ] Rojo → verde. Commit.

### Tarea 7: Beats
**Archivos:** `ritmo.py`, `tests/test_ritmo.py`.
**Produce:** `@dataclass(frozen=True) Ritmo(bpm: float, beats: tuple[float, ...], confianza:
float)`; `detectar(muestras: np.ndarray, hz: int) -> Ritmo` (fuerza de ataques por flujo
espectral → tempo por autocorrelación con preferencia por 70–180 BPM → beats por
programación dinámica); `ajustar(r: Ritmo, tempo: str = "normal" /*'mitad'|'doble'*/,
desplazar_ms: int = 0, cada: int = 1 /*1|2|4*/, primer_tiempo: int = 1) -> list[tuple[float,
bool]]` (segundo, ¿primer tiempo del compás?); `marcadores(beats, fps) -> list[Marcador]`
(verde «Beat», azul «Compás 12»; sin dos en el mismo fotograma).
- [ ] Tests: `test_bpm_de_cancion_sintetica` (tabla 90, 120, 128, 174 → ±1 BPM, admitiendo
  mitad/doble solo en 174), `test_beats_caen_en_los_golpes` (±30 ms), `test_mitad_y_doble`,
  `test_desplazar`, `test_cada_compas`, `test_silencio_o_sin_ritmo_confianza_baja`,
  `test_marcadores_en_fotogramas_distintos`.
- [ ] Rojo → verde. Commit.

### Tarea 8: De colocaciones a secuencias
**Archivos:** `sincronizado.py`, `tests/test_sincronizado.py`.
**Produce:** `secuencias_sincronizadas(clips: dict[Path, Clip], r: Resultado, formato:
Formato | None, beats: list[Marcador] = (), compactar: bool = False) -> list[Secuencia]`
según las decisiones 2, 3 y 4 (ids `secuencia-videoclip`, `secuencia-multicamara`,
`secuencia-sincronizado`, `secuencia-sin-sincronizar` con `carpeta == ("Sin sincronizar",)`);
`tc_del_candidato(f: Fuera, secuencia: Secuencia, r: Resultado) -> str | None` (timecode de la
secuencia donde iría, para el informe);
`HUECO_ENTRE_GRUPOS = 2` s; redondeo de cada inicio al fotograma más cercano.
- [ ] Tests: `test_videoclip_cancion_abajo_y_tomas_en_su_sitio`,
  `test_una_pista_por_toma_de_serie`, `test_compactar_junta_las_que_no_se_pisan`,
  `test_los_de_fuera_van_a_sin_sincronizar` (y los mudos no), `test_tc_del_candidato`,
  `test_toma_que_empieza_antes_se_recorta`, `test_audio_de_camara_desactivado_con_cancion`,
  `test_multicamara_una_pista_por_camara`, `test_grabadora_abajo_y_suena_ella`,
  `test_sin_grabadora_suena_v1`, `test_grupos_seguidos_con_marcador`,
  `test_una_camara_con_grabadora_se_llama_sincronizado`, `test_fps_mezclados_sin_solapes`,
  `test_los_de_fuera_no_entran`, `test_beats_como_marcadores_de_secuencia`.
- [ ] Rojo → verde. Commit.

### Tarea 9: Pasos, canción, base de datos y XML
**Archivos:** `bd.py`, `cancion.py`, `pasos/sincronizar.py`, `pasos/beats.py`,
`pasos/__init__.py`, `pasos/base.py`, `pasos/xml.py`, `crear_xml.py`, `perfiles.py`,
`preparar.py`, `informe.py`, tests correspondientes.
**Produce:** esquema v3; `cancion.proponer(fichas, carpetas, tipo) -> Path | None`,
`cancion.elegida(con, proyecto, fichas, carpetas, tipo) -> Path | None`,
`cancion.elegir(con, proyecto, ruta | None)`, `cancion.anadir(ctx, con, proyecto, origen:
Path) -> Path` (copia verificada de `copia.py`); `Entorno.resultado_sincronia: Resultado |
None`, `Entorno.ritmo: Ritmo | None`, `Entorno.tipo`; `PASOS = [cfr, proxies, sincronizar,
beats, xml]`; el paso `sincronizar` (huellas en memoria durante el paso, encajes guardados en
`sincronia` y reutilizados si no cambió ningún archivo; progreso «Escuchando 12 de 40» y
«Comparando…»); el paso `beats` (si no hay canción se salta con aviso); el paso `xml` añade
las secuencias y los marcadores del clip de la canción y se escribe si hay convertidos,
secuencias sincronizadas **o** beats; `xml_de_fichas(..., sincronia=None, beats=None)`.
Perfiles: `sincronizar` encendido en todos, con `{"compactar": false}`; `beats` encendido en videoclip y reel, con
`{"cada": 1, "tempo": "normal", "desplazar_ms": 0, "primer_tiempo": 1}`.
Informe: apartado «Sincronía y beats» (colocados con su confianza; de cada clip de fuera, el
motivo y dónde iría: timecode, contra qué clip y lo seguro que está; deriva, BPM, y los pasos para convertir en multicámara en Premiere).
- [ ] Tests: `test_migracion_v2_a_v3`, `test_propone_la_cancion_de_la_carpeta_de_musica`,
  `test_anadir_cancion_copia_y_no_toca_el_original`, `test_paso_videoclip_de_principio_a_fin`
  (canción sintética + 3 tomas → secuencia con desfases correctos al fotograma),
  `test_paso_evento_dos_camaras_y_grabadora`, `test_segunda_vez_no_vuelve_a_escuchar`,
  `test_archivo_cambiado_se_repite`, `test_clip_mudo_incidencia_y_sigue`,
  `test_cancelar_a_mitad_sin_temporales`, `test_nada_que_sincronizar_se_salta_rapido`,
  `test_beats_sin_cancion_avisa`, `test_cambiar_ajuste_de_beats_rehace_solo_el_xml`,
  `test_xml_preparado_si_hay_sincronia`, `test_original_intacto` (`huella_carpeta`),
  `test_informe_dice_lo_que_quedo_fuera_y_donde_iria`.
- [ ] Rojo → verde. Commit.

### Tarea 10: Diseño de los pasos nuevos en Preparar (Hallmark) — **parada: capturas a el autor**
En la lista de pasos: «Sincronizar por sonido» (una línea que dice qué hará en este
proyecto: «Cada toma con la canción *tema.wav*» / «2 cámaras y la grabadora entre sí» /
«No hay nada que sincronizar», y en videoclip la canción con «Cambiar…» y «Añadir canción…»
y la casilla «Compactar pistas»)
y «Beats de la canción» (cada beat/2/compás, Mitad/Doble, Desplazar, El compás empieza en).
Al acabar: «Colocados 18 de 20», los que quedaron fuera con su motivo arriba, y «124 BPM».
- [ ] Capturas con datos falsos y **parada** para el visto bueno.

### Tarea 11: Interfaz conectada y accesible
**Archivos:** `servidor.py`, `ventana.py` (`elegir_archivo`), `web/index.html`,
`web/preparar.js`, `web/app.css`, `tests/test_servidor.py`, `tests/test_interfaz_preparar.py`.
**Produce:** `GET /api/proyectos/cancion` (elegida y candidatas), `POST /api/proyectos/cancion`,
`POST /api/trabajos {tipo: "cancion", ruta}` (añadir, con progreso); `GET /api/proyectos/pasos`
devuelve además la línea de «qué hará» de cada paso.
- [ ] Controles con nombre accesible (grupo de opciones con flechas, campo numérico con
  unidades), anuncios en `aria-live`, todo con teclado. Tests con webapp-testing (Edge del
  sistema): elegir canción, cambiar ajustes de beats, resultado con clips fuera anunciados.
  `hallmark audit` sin FAIL. Commit.

### Tarea 12: Prueba con material real y ajuste de umbrales — **parada: el autor**
**Archivos:** `scripts/probar_sincronia.py`, `sincronia.py` (umbrales), skills.
- [ ] `probar_sincronia.py <carpeta> [--cancion <archivo>] [--a-mano <xml exportado>]`: solo
  lee; imprime una tabla (clip, referencia, desfase, confianza, estado) y, con `--a-mano`, la
  diferencia en fotogramas con la sincronía que hizo el autor. Nunca se abre el material: solo
  números.
- [ ] Pasarlo por las batallas de rap, el videoclip y la entrevista con grabadora; ajustar
  `PICO_MINIMO` y `VENTAJA_MINIMA` para **cero colocaciones falsas**; cada fallo real que
  aparezca se reproduce con sonido sintético en un test (rojo → verde).
- [ ] **Parada:** el autor pasa cada proyecto por la app e importa el XML en Premiere (pasos
  numerados): sincronía a ojo y a oído, convertir en multicámara, beats sobre la canción.

### Tarea 13: Cierre
- [ ] `pytest -q` en verde; versión 0.5.0; numpy dentro del instalador (`asistente.spec`,
  `--comprobar` del exe importa numpy y encaja dos sonidos de prueba); `scripts\build.ps1`.
- [ ] **Revisión independiente** (subagente con contexto limpio, el modelo más capaz); lo que
  encuentre, con su test rojo → verde.
- [ ] Skills: `premiere-xml` (multipista, multicanal, audio desactivado, beats, multicámara),
  `medios-camaras` (sincronía por sonido, 4 canales, deriva).
- [ ] `docs/ESTADO.md` → comprobar que no se sube ninguna clave ni material → commit → push
  → «Fase terminada: puedes hacer /clear».

---

# Fase 6 — Voz (transcripción): plan detallado

> **Para quien lo ejecute:** superpowers:executing-plans en esta sesión, tarea a tarea.
> Escrito el 2026-12-08 sin parada de visto bueno (el autor pidió encadenar las fases
> imprescindibles). Base: skill `transcripcion` y la v1 (`app/media/voz.py`,
> `app/core/descargas.py`, `app/core/transcribir.py`), que funcionaban.

**Objetivo:** Preparar tiene un paso «Transcribir» que pasa la voz de cada clip a texto en
local con faster-whisper; el modelo (y en NVIDIA las DLL de CUDA) se descarga la primera vez.
Hay un **glosario** de nombres propios que corrige sin volver a transcribir, **Buscar** en
todo lo dicho (con el timecode del clip), y la transcripción completa en **TXT y Word** en
`Proyecto\Documentos\`.

**Arquitectura:** `descargas.py` (bajar reanudable con SHA-256), `voz.py` (equipo, modelo,
motor de Whisper; portado de la v1), `transcripcion.py` (puro: frases, glosario, correcciones,
buscar, timecodes), `documentos.py` (TXT/DOCX), paso `pasos/transcribir.py`. Resultados en la
BD (tabla `transcripciones`); lo transcrito no se repite si el archivo no cambia.

**Tecnología:** faster-whisper (ctranslate2), python-docx. Sin hotwords en la primera pasada.

## Restricciones globales
- Las de las fases anteriores. Ninguna IA en la nube: Whisper corre en el PC.
- El modelo y CUDA van a `%APPDATA%\AsistenteMontajeV2\modelos` y `\cuda` (nunca al proyecto
  ni al instalador). Sin internet la primera vez → mensaje claro y los demás pasos siguen.
- Determinista: `temperature=0`, `beam_size=5`, `condition_on_previous_text=False`, VAD
  (500 ms / 200 ms), bucles (compresión > 2,4) se repiten solo en su trozo con
  `repetition_penalty=1.1`; se quitan frases inventadas («amara org», «subtítulos por»…).
- Modelo: NVIDIA → `large-v3` float16; CPU → `medium` int8 si ≥15 GB y ≥8 núcleos, si no
  `small`. Si CUDA falla → CPU y aviso.
- Tests sin modelo real: `MotorFalso`. Marcador `voz_real` (no corre por defecto).

## Decisiones (tomadas sin el autor, apuntadas en ESTADO.md)
1. **Encendido de serie** en entrevista, cortometraje y reel; apagado en videoclip y evento
   (casi todo es música/ambiente). Idioma «Español» de serie; «Automático» y valenciano.
2. **Qué se transcribe:** vídeos y audios sueltos de más de 2 s con sonido; si hay grabadora
   sincronizada con una cámara, se transcriben los dos (el del vídeo sirve para buscar).
3. **Glosario por proyecto** (BD, `datos.glosario`), un término por línea. Al cambiarlo se
   aplica al momento sin Whisper (corrección por parecido de la v1) y se deshace lo de los
   términos quitados. El repaso con Whisper de frases dudosas se hace en el siguiente
   «Empezar» (necesita el modelo).
4. **Documentos:** `Documentos\Transcripción — <proyecto>.txt` (UTF-8 con BOM) y `.docx`,
   clips en orden de rodaje, `[TC] texto` con el timecode del clip. Se reescriben solo si
   cambia el contenido.
5. Sin .srt por clip (decidido en el plan general).

## Esquema (`VERSION_ESQUEMA = 4`)
`transcripciones(clip TEXT PRIMARY KEY /*relativa*/, huella TEXT, firma TEXT /*JSON modelo,
idioma, version*/, glosario TEXT /*JSON*/, resultado TEXT /*JSON frases*/, correcciones TEXT
/*JSON*/)`.

## Review Focus
1. Sin internet la primera vez → error claro en el paso, los demás pasos siguen (T2, T5).
2. Clip sin voz o mudo → «(sin voz)», nunca frases inventadas (T3, T4).
3. Cambiar el glosario dos veces (añadir y quitar) deja el texto como estaba (T4).
4. Cancelar a mitad de un clip largo → no queda nada a medias en la BD ni temporales (T5).
5. Buscar con tildes/mayúsculas distintas encuentra («jose» → «José») (T4).

### Tarea 1: Descargas
**Archivos:** `descargas.py`, `tests/test_descargas.py`. Portado de la v1 con `ctx` en vez de
`Cancelacion`. **Produce:** `Archivo(url, destino, tamano=0, sha256="")`, `ErrorDescarga`,
`descargar(ctx, archivo, avance=None) -> Path`, `descargar_varios(ctx, archivos, avance)`,
`extraer(zip_, destino, filtro) -> list[Path]`, `leer_json(url)`.
- [ ] Tests con servidor HTTP local (`http.server` en hilo): `test_descarga_y_huella`,
  `test_reanuda_con_range`, `test_huella_mala_borra_y_avisa`, `test_sin_conexion_mensaje_claro`,
  `test_cancelar_deja_parte`. Rojo → verde. Commit.

### Tarea 2: Voz (equipo, modelo y motor)
**Archivos:** `voz.py`, `tests/test_voz.py`. Portado de la v1. **Produce:** `MODELOS`,
`modelo_recomendado(gpu, memoria, nucleos) -> str`, `hay_nvidia()`, `modelo_listo(nombre)`,
`descargar_modelo(ctx, nombre, avance)`, `descargar_cuda(ctx, avance)`, `leer_audio(ctx, ffmpeg,
ficha) -> np.ndarray` (16 kHz mono f32, primera pista no `apac`), `Palabra`, `Frase`,
`Resultado`, `es_inventada`, `repetitiva`, `Motor(nombre, gpu)` con `transcribir(ctx, audio,
idioma, avance)` y `repasar(...)`, `puede_tener`, `injertar`, `normalizar`.
- [ ] Tests: `test_modelo_recomendado_tabla`, `test_inventadas`, `test_repetitiva`,
  `test_injertar_solo_el_termino`, `test_leer_audio_de_clip_generado`,
  `test_resultado_ida_y_vuelta_json`. Rojo → verde. Commit.

### Tarea 3: Transcripción (puro)
**Archivos:** `transcripcion.py`, `tests/test_transcripcion.py`. **Produce:**
`Correccion(original, corregida, inicio, origen)`, `Transcripcion(resultado, glosario,
correcciones)`, `leer_glosario(texto) -> list[str]`, `decidir(escrito, termino) -> bool`,
`corregir(frases, glosario) -> list[Correccion]`, `aplicar_glosario(t, glosario) -> int`
(nuevos se corrigen, quitados se deshacen), `buscar(transcripciones: dict[clave, (Transcripcion,
inicio_tc_s, fps)], consulta) -> list[Coincidencia]`, `tc_de(segundos, tc_inicio, fps) -> str`.
- [ ] Tests: `test_decidir_tabla` (tildes sí; <5 letras no; prefijo no; «barata»/«burrata» no),
  `test_glosario_añadir_y_quitar_vuelve_al_original`, `test_buscar_sin_tildes_ni_mayusculas`,
  `test_buscar_palabra_entera`, `test_tc_con_timecode_del_clip`. Rojo → verde. Commit.

### Tarea 4: Documentos TXT y Word
**Archivos:** `documentos.py`, `tests/test_documentos.py`, `pyproject.toml` (python-docx).
**Produce:** `escribir_transcripcion(proyecto, nombre, filas) -> list[Path]` (filas: clip,
cámara, fecha, duración, frases con TC; `(sin voz)` si no hay). Solo reescribe si cambia.
- [ ] Tests: `test_txt_con_bom_y_formato`, `test_docx_se_abre_y_tiene_un_titulo_por_clip`,
  `test_no_reescribe_si_no_cambia`. Rojo → verde. Commit.

### Tarea 5: Paso «Transcribir», BD y perfiles
**Archivos:** `bd.py` (v4), `pasos/transcribir.py`, `pasos/__init__.py`, `perfiles.py`,
`informe.py`, `proyecto.py` (carpeta fija `Documentos`), tests.
**Produce:** paso `transcribir` antes de `xml`, ajustes `{"idioma": "es", "modelo": "auto"}`;
descarga del modelo con progreso («Descargando el modelo de voz: 1,2 de 3,1 GB»), luego
«Transcribiendo 3 de 12: C0003.MP4»; guarda por clip; glosario y repaso; escribe documentos;
apartado «Transcripción» del informe (clips con voz, sin voz, modelo, CPU/GPU, correcciones).
`transcripcion_del_proyecto(con, proyecto) -> dict` para servidor.
- [ ] Tests con `MotorFalso`: `test_migracion_v3_a_v4`, `test_transcribe_y_guarda`,
  `test_segunda_vez_no_repite`, `test_archivo_cambiado_se_repite`, `test_sin_internet_error_y_siguen`,
  `test_cancelar_sin_restos`, `test_mudo_sin_voz`, `test_documentos_escritos`,
  `test_original_intacto`. Rojo → verde. Commit.

### Tarea 6: Servidor e interfaz (glosario, buscar, ajustes)
**Archivos:** `servidor.py`, `web/index.html`, `web/voz.js`, `web/preparar.js`, `web/app.css`,
tests. **Produce:** `GET/POST /api/proyectos/glosario` (guardar aplica al momento y devuelve
cuántas correcciones), `GET /api/proyectos/buscar?q=` (clip, TC, frase), ajustes del paso en
Preparar (idioma; modelo «Automático / Large v3 / Medium / Small»), vista «Transcripción» con
glosario (área de texto + Guardar) y Buscar (resultados en lista, `aria-live`).
- [ ] Tests de servidor y de interfaz (teclado), `hallmark audit` sin FAIL. Commit.

### Tarea 7: Prueba real y cierre
- [ ] Transcribir `3_entrevista` del material real (GPU) y medir tiempo; revisar a ojo 10 frases.
- [ ] Instalador 0.6.0 con faster-whisper y ctranslate2 dentro (`--comprobar` carga ctranslate2).
- [ ] Revisión independiente (requesting-code-review) y arreglos con test; ESTADO.md; commit; push.

---

# Fase 7 — Análisis y selects: plan detallado

> superpowers:executing-plans, tarea a tarea. Escrito el 2026-12-08 sin parada de visto bueno.
> Base: `app\media\deteccion.py` de la v1 (medidas y umbrales probados; la v1 no puntuaba).

**Objetivo:** paso «Analizar» en Preparar que mide cada clip (imagen y sonido) y deja **avisos**
(marcadores rojos en el clip) y una **puntuación 0–100 por tramo, explicada**. Con eso, secuencia
**«Selects»**: los mejores tramos ya recortados, en orden de rodaje. Nunca bloquea ni retrasa el XML.

**Arquitectura:** `analisis.py` (puro: medidas → eventos → tramos → puntuación), `medir.py`
(ffmpeg → medidas numpy; un ffmpeg de imagen y uno de sonido por clip), `selects.py` (tramos →
Secuencia), paso `pasos/analizar.py` antes de `xml`. Medidas en `_asistente\analisis\<clave>.npz`
con `VERSION`; cambiar umbrales recalcula sin releer el vídeo.

## Decisiones (tomadas sin el autor, en ESTADO.md)
1. **Medidas** (de la v1): imagen a 5 muestras/s, 320 px de ancho (180 si vertical), gris; nitidez
   = varianza del Laplaciano; brillo medio y % quemados (≥250); movimiento global por correlación
   de fase (dx, dy, confianza). Sonido a 50 ms: pico, RMS dB y nivel sostenido.
2. **Avisos:** desenfocado (< 0,30 × percentil 80 de la nitidez del clip; >60 % del clip → no se
   avisa), sobreexpuesto (quemados ≥ 0,35 y media > 150), subexpuesto (media ≤ 25), imagen movida
   (mediana en 1 s del cambio de desplazamiento > 0,05 del ancho), audio saturado (sostenido ≥
   −0,1 dBFS), silencio (< −50 dB ≥ 4 s, solo en clips con voz). **Nuevo «Borroso o barrido»**:
   los tramos borrosos que la v1 descartaba por parecerse a lo nítido (ya no se descartan).
   **Nuevo «Barrido intencionado»**: desplazamiento sostenido en una dirección ≥ 1 s con poca
   variación → informa, no resta; en reel y videoclip se marca como posible transición.
3. **Tramos:** el clip se parte en tramos de 2–8 s por cortes de plano y por cambios de aviso.
4. **Puntuación por tramo** = 100 − penalizaciones (pesos por perfil, en `perfiles.py`):
   desenfoque 40, movida 30, sub/sobre 25, audio saturado 20 (10 en videoclip, donde manda la
   canción), silencio 0; + hasta 10 por nitidez por encima de la mediana del proyecto. Cada nota
   lleva su porqué («−40: desenfocado del 0:12 al 0:15»). La nota manual (Fase 8) manda.
5. **Selects:** tramos con nota ≥ 70 (ajustable), de 2 s a 8 s, como mucho 3 por clip, orden de
   rodaje, en «Secuencias › Selects»; marcador con la nota y el porqué. Si hay notas manuales
   (Fase 8): «buena» entra siempre, «mala» nunca.
6. **Colores de marcador:** rojo = aviso, verde = select/beat, azul = compás/barrido (solo los
   comprobados en Premiere).
7. Encendido de serie en todos los tipos; se puede apagar.

## Review Focus
1. Clip negro, de 1 fotograma, sin vídeo o roto → incidencia y se sigue (T2, T4).
2. Vídeo vertical o girado → mide la imagen como se ve (T2).
3. Clip enteramente desenfocado a propósito → no se marca todo como aviso (T1).
4. Cambiar umbrales no vuelve a leer vídeos (T4).
5. Selects nunca sale vacía sin explicar por qué (T3, T4).

### Tarea 1: Análisis puro (eventos, tramos, puntuación)
`analisis.py`, `tests/test_analisis.py`. **Produce:** `Medidas` (dataclass de arrays numpy, con
`guardar(ruta)`/`cargar(ruta)` npz atómico), `Umbrales`, `Evento(tipo, inicio, fin)`,
`eventos(m: Medidas, u: Umbrales) -> list[Evento]`, `tramos(m, eventos) -> list[Tramo]`,
`Tramo(inicio, fin, nota, razones: list[str])`, `puntuar(tramos, pesos, referencia_nitidez)`.
- [ ] Tests con medidas sintéticas: desenfoque en medio, todo desenfocado (no aviso), sub/sobre,
  movida, barrido intencionado (dx constante), borroso por barrido, saturado, silencio,
  puntuación y razones, npz ida y vuelta. Rojo → verde. Commit.

### Tarea 2: Medir con ffmpeg
`medir.py`, `tests/test_medir.py`. `medir(ctx, ffmpeg, ficha, tmp) -> Medidas` (temporal crudo que
se borra siempre; vídeo y audio). Tests con clips generados: patrón nítido vs desenfocado
(`gblur`), negro, vertical con giro, sin audio, cancelar sin temporales.

### Tarea 3: Selects
`selects.py`, `tests/test_selects.py`. `secuencia_selects(clips, analisis: dict[Path, list[Tramo]],
formato, nota_minima=70, max_por_clip=3, notas_manuales=None) -> Secuencia | None` (bin
«Selects»), marcadores rojos de avisos en cada `Clip`. Tests: orden de rodaje, recorte, máximo por
clip, manual buena/mala, nada ≥ nota → None.

### Tarea 4: Paso «Analizar», XML e informe
`pasos/analizar.py`, `pasos/__init__.py`, `pasos/xml.py`, `crear_xml.py`, `perfiles.py`,
`informe.py`. Ajustes `{"nota_minima": 70}`; lo ya medido no se repite; apartado «Análisis y
selects» del informe (avisos por clip, cuántos selects). Tests de principio a fin, umbrales sin
releer, clip roto sigue, original intacto.

### Tarea 5: Pantalla, prueba real y cierre
Ajuste «Nota mínima para Selects» en Preparar; resumen «12 selects, 5 avisos». Prueba con
`C:\prueba\brutos-reales` (tiempos). Instalador 0.7.0, revisión independiente, ESTADO, commit, push.

---

# Fase 8 — Visionado, partes y assembly: plan detallado

> superpowers:executing-plans, tarea a tarea. Escrito el 2026-12-08 sin parada de visto bueno.
> Parte real de prueba: `C:\prueba\brutos-reales\7_cortometraje\parte_script\SCRIPT_FARO.pdf`
> (página 5) y `C:\prueba\brutos-reales\LEEME.txt` como respuesta correcta.

**Objetivo:** el montador mete el parte de script (hecho a mano, pasado a tabla con su IA gracias al
prompt que copia la app), la app lo valida, lo cruza con clips y sonidos, y con eso: notas
buena/mala en cada clip, pantalla Visionado (ver y cambiar notas, hoja Excel de ida y vuelta) y la
secuencia **«Assembly»** del corto (tomas buenas por escena y plano, con su sonido). La app no usa
ninguna IA por dentro.

**Arquitectura:** `parte.py` (puro: formato, leer CSV/XLSX, normalizar, validar), `plantilla_parte.py`
(plantilla CSV/XLSX y texto del prompt), `cruce_parte.py` (puro: filas ↔ clips y sonidos), tabla
`notas` (esquema v5), `assembly.py` (Secuencia), `visionado.py` (lista de clips con nota,
puntuación y avisos; hoja Excel), API en `servidor.py`, vistas `partes.js` y `visionado.js`.

## Formato de la tabla (lo que entiende la app; el prompt pide exactamente esto)
Columnas, en este orden: `jornada`, `fecha`, `escena`, `plano`, `toma`, `camara`, `clip`, `sonido`,
`tc`, `valoracion`, `imagen`, `audio`, `notas`, `dudoso`.
- `valoracion`: `buena`, `mala`, `dudosa` o vacío. `imagen` y `audio`: lo mismo, por separado
  («vídeo ✓ audio ✗» → imagen buena, audio mala, valoración mala salvo que el parte diga otra cosa).
- `dudoso`: qué no se lee bien en esa fila (vacío si todo se lee). La IA nunca inventa.
- La app también acepta: cabeceras con tildes/mayúsculas o sinónimos (`plano`/`pl`, `toma`/`t`/`take`,
  `clip`/`archivo`/`video`, `sonido`/`audio file`/`wav`), `;` o `,`, UTF-8 con o sin BOM, XLSX;
  y, por si la IA no lo resolvió, «lo mismo que arriba» (`↓`, `''`, `"`, `〃`, `-`, `—`, `id.`) se copia
  de la fila de arriba en escena/plano/cámara/fecha/jornada (nunca en clip, sonido, toma ni valoración).
- Valoraciones admitidas: buena/bueno/ok/✓/✔/v/si/sí/b/good/print/circle → buena; mala/malo/✗/✘/x/no/
  m/ng/bad → mala; `?`/dudosa/duda → dudosa.

## Decisiones (tomadas sin el autor, en ESTADO.md)
1. **Prompt fijo con el formato exacto** y reglas: una fila por toma, todas las jornadas, no inventar,
   «lo mismo que arriba» resuelto copiando el valor, tachones → el valor corregido (y anotarlo en
   `dudoso` si hay duda), subrayado/amarillo → buena salvo que diga otra cosa, salida CSV con `;`
   en un bloque de código. Por qué: la tabla debe salir igual de cualquier IA y de cualquier parte.
2. **Cruce por nombre de clip** (normalizado: sin extensión ni mayúsculas; «C341»/«341» casan con
   C0341 si solo hay uno). Si no hay clip: por `tc` contra el timecode de origen de los clips de la
   fecha. Filas sin clip del material → se ignoran y se cuentan («42 filas son de clips que no
   están: normal si el parte tiene más jornadas»), sin error.
3. **Sonido**: se sacan los números del texto («MONO-080101-002» → 080101-002; «Mono 07»/«MONO 08»
   → 7/8) y se casa con el archivo de sonido cuyo nombre acaba en ese número (080101-007). Si el
   número casa con varios, se prefiere el de la misma fecha o el que ya sincronizó con ese clip. Si
   el parte cita un sonido que no está → aviso «El parte dice que C0347 tiene el sonido
   080101-008 y no está en el material» (no se inventa nada).
4. **Notas**: tabla `notas(clip, nota, imagen, audio, comentario, escena, plano, toma, origen)`; lo
   que pone el montador en Visionado (`origen='manual'`) manda sobre el parte y nunca se pisa al
   reimportar.
5. **Assembly** (solo si hay parte con escenas): tomas `buena` ordenadas por escena, plano y toma
   (orden natural: 3 < 10, 24A después de 24). Si un plano no tiene ninguna buena, entra la última
   toma no mala y un marcador rojo «Sin toma buena en el parte». Con sonido sincronizado, el WAV
   va debajo alineado y el audio de cámara silenciado. Marcador por clip «Esc 3 · Pl 24 · T 2».
6. **Selects** respeta las notas (buena siempre, mala nunca) — ya preparado en la Fase 7.
7. **Hoja de visionado** XLSX: una fila por clip con nombre, duración, cámara, escena/plano/toma,
   puntuación (mejor tramo), avisos, mi nota, comentario. Reimportar solo lee «mi nota» y
   «comentario» (por nombre de clip); lo demás lo ignora.

## Review Focus
1. Parte con filas de otras jornadas y clips que no existen → se ignoran sin error (T2).
2. Sonido escrito de 3 formas distintas → casa con el archivo real; sonido citado que falta → aviso (T2).
3. CSV de una IA con cabeceras distintas, `,` o `;`, BOM, filas vacías, celdas «↓» (T1).
4. Reimportar el parte no pisa una nota puesta a mano (T3).
5. Plano sin toma buena → no desaparece del assembly sin avisar (T3).

### Tarea 1: Formato, lectura y validación del parte
`parte.py`, `plantilla_parte.py`, `tests/test_parte.py`. **Produce:** `COLUMNAS`, `Fila` (dataclass
con las 14 columnas + `numero` de fila), `leer_tabla(ruta) -> list[Fila]` (CSV o XLSX),
`normalizar_valoracion(texto) -> str`, `validar(filas) -> list[Aviso]` (`Aviso(fila, texto, grave)`),
`plantilla_csv(ruta)`, `plantilla_xlsx(ruta)`, `PROMPT` (texto). Tests: cabeceras sinónimas, `;`/`,`,
BOM, XLSX, «↓/''/—» copian de arriba solo donde toca, valoraciones (✓, ✗, ?, «vídeo ✓ audio ✗»),
dudoso → aviso no grave, fila sin clip ni tc → aviso, toma repetida → aviso.

### Tarea 2: Cruce con clips y sonidos
`cruce_parte.py`, `tests/test_cruce_parte.py`. `cruzar(filas, fichas, sincronia=None) -> Cruce`
(`emparejadas: list[(Fila, Ficha vídeo, Ficha sonido|None)]`, `ignoradas: int`, `avisos`). Tests:
C0341–C0347 + 080101-002…007 con nombres de sonido «MONO-080101-002», «Mono 07», «MONO 08»; 008
falta → aviso; 30 filas de otra jornada → ignoradas; clip por tc.

### Tarea 3: Notas, assembly y XML
`bd.py` (v5), `notas.py`, `assembly.py`, `crear_xml.py`, `pasos/xml.py`, `tests/test_assembly.py`,
`tests/test_notas.py`. Guardar el cruce como notas (sin pisar las manuales); XML con «Assembly»,
marcadores buena (verde) / mala (rojo) en el clip y Selects con notas manuales.

### Tarea 4: API y hoja de visionado
`servidor.py`, `visionado.py`, `tests/test_visionado.py`, `tests/test_servidor.py`: GET plantilla
(csv/xlsx), GET prompt, POST parte (ruta → validación + cruce, sin guardar), POST parte/usar,
GET visionado, POST nota, GET hoja (xlsx), POST hoja (reimportar).

### Tarea 5: Pantallas «Partes y guion» y «Visionado»
`index.html`, `partes.js`, `visionado.js`, `tests/test_interfaz_partes.py`: todo con teclado,
avisos con aria-live, copiar el prompt al portapapeles con confirmación, tabla de avisos antes de
«Usar este parte», Visionado con nota (buena/mala/dudosa) y comentario por clip.

### Tarea 6: Prueba real y cierre
Pasar la página 5 de SCRIPT_FARO.pdf a tabla siguiendo el prompt (como lo haría la IA del
montador), importarla en `Prueba 7_cortometraje`, comparar con el LEEME (buenas C0342 y C0346;
C0341 imagen buena/sonido malo; malas C0343, C0344, C0345, C0347; aviso de 080101-008).
Instalador 0.8.0, revisión independiente, ESTADO, commit, push.

---

# Fase 11 — Instalador final (plan, 2026-12-08)

**Objetivo:** un instalador 1.0.0 que se pueda repartir a los compañeros: con la GPL completa, una
guía de instalación y uso que entienda alguien no técnico, perfiles afinados con lo aprendido en
las pruebas reales y un repaso de accesibilidad.

## Tareas
1. **Código fuente de las bibliotecas de ffmpeg** (decisión de el autor del 2026-11-10).
   `scripts/fuentes_gpl.py`: lee la receta de BtbN ya fijada (`ffmpeg_scripts` en
   `empaquetado/herramientas.json`), saca qué bibliotecas entran en `win64-gpl-shared` con la
   versión 9.0 y su commit o revisión exactos, descarga cada código fuente una vez a
   `.herramientas/fuentes-gpl/` (git: `fetch --depth 1` del commit; svn: WebDAV en la revisión
   fijada) y escribe `empaquetado/fuentes-gpl.json` (nombre, origen, versión, archivo, SHA-256).
   `build.ps1` los copia a `dist\instalador\codigo-fuente-ffmpeg\bibliotecas\` y **falla** si
   falta alguno. El aviso de ffmpeg dice que están ahí. Tests: lectura de las órdenes de
   descarga (git-mini-clone, git clone + checkout, varios repos, svn) y la comprobación de que
   no falta nada.
2. **Perfiles afinados:** repasar qué pasos vienen encendidos para cada tipo de trabajo con lo
   visto en el material real (p. ej. analizar en videoclip y evento, partes en corto). Test por
   perfil.
3. **Repaso de accesibilidad** de todas las pantallas: teclado, foco, nombres, avisos en
   `aria-live`, contraste (skill `accesibilidad`, pruebas de interfaz y sloplint).
4. **Guía de instalación y primeros pasos** para los compañeros: `docs/Guia-de-instalacion.md`,
   que la build copia junto al instalador como «Cómo instalar y usar.txt». Qué hace falta
   (Windows 10/11, WebView2, espacio, NVIDIA opcional), SmartScreen («Más información →
   Ejecutar de todas formas»: el instalador no está firmado), primera transcripción descarga el
   modelo, el flujo de las pantallas, dónde quedan las cosas, qué hacer si algo falla.
5. **Versión 1.0.0**, revisión independiente (requesting-code-review), arreglos con su test,
   instalador, ESTADO, commit y push.

## Review Focus
- Sin conexión a internet en la build: si las fuentes ya están descargadas, no se baja nada.
- Una descarga cortada a medias no puede quedar como buena (se escribe a `.tmp` y se renombra).
- Un servidor que no deja pedir un commit suelto (`fetch --depth 1`): se clona entero y se saca ese commit.
- Una biblioteca nueva en la receta sin código fuente guardado: la build se para y dice cuál.
- La guía no promete nada que la app no haga (se contrasta con las pantallas).
