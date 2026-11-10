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
