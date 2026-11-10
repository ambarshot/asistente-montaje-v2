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
  - Bins ordenados (día / cámara / tipo; en cortos: escena / plano / toma).
  - Secuencia **Todo el material** en orden de rodaje.
  - Secuencia **Selects**: los mejores tramos ya recortados.
  - Secuencia **Sincronizado**: en videoclip, la canción abajo y cada toma alineada en
    su pista; en entrevista/evento, el audio de la grabadora bajo su cámara.
  - Secuencia **Sin silencios** y secuencia **Montaje por texto**.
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
| **4. Preparar** | Motor de pasos con interruptores, fps fijos, proxies, elección automática de codificador, primera versión de perfiles. | Material de iPhone; probar en un PC sin NVIDIA. |
| **5. Sonido y ritmo** | Sincronizar por sonido, beats/BPM, secuencia Sincronizado. | Un videoclip con su canción y un evento con grabadora. |
| **6. Voz** | Descarga del modelo, transcripción, glosario, Buscar, Word/TXT. | Una entrevista corta. |
| **7. Análisis y selects** | Avisos (incluidos borroso/barrido y barrido intencionado), puntuación, secuencia Selects. | Comparar las notas con tu criterio en un proyecto conocido. |
| **8. Visionado y partes** | Pantalla Visionado, notas buena/mala, hoja Excel (exportar y reimportar), parte de script para cortos. | Un parte de script real tuyo. |
| **9. Texto** | Montaje por texto, quitar silencios, guion opcional. | Entrevista y reel hablado. |
| **10. Subtítulos finales** | SRT a partir de la pieza exportada, con el glosario de nombres propios aplicado. | Un reel terminado con nombres propios. |
| **11. Cierre** | Perfiles afinados, repaso de accesibilidad, manual de usuario, instalador final. | Que un compañero lo instale y use sin ayuda. |

Las fases 1 y 2 son las importantes: resuelven justo lo que la v1 nunca tuvo. "Sonido y
ritmo" va en la 5 porque videoclips y eventos son el trabajo más frecuente. De la 6 en
adelante el orden se puede cambiar según lo que más urja.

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
