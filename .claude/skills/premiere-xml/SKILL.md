---
name: premiere-xml
description: Cómo generar y probar XML de montaje para editores sin plugins — FCP7 XML (xmeml, lo importan Premiere Pro, DaVinci Resolve y FilmCraft) y FCPXML (Final Cut Pro / DaVinci). Úsala siempre que se escriba, lea, depure o pruebe código que exporte secuencias, bins, clips, marcadores, timecode, rutas pathurl o audio multicanal a un editor, aunque el usuario solo diga "exportar a Premiere", "que se abra en DaVinci", "la secuencia sale desplazada" o "Premiere no encuentra los archivos".
---

# XML de montaje (FCP7 xmeml y FCPXML)

La app no depende de ningún editor: entrega un XML que el montador importa. Si el XML
está mal, el editor suele fallar en silencio (clips offline, desfase de fotogramas,
audio mudo), así que la corrección se demuestra con tests y con una importación real.

> **Estado (2026-11-10):** la v2 genera el XML (`src/asistente/xmeml.py`, `fcpxml.py`) y
> ya hay una prueba real en **Premiere 27.0** (todo bien) y un rechazo en **Premiere
> 26.3**. Lo confirmado y lo pendiente está en "Comprobado en editores" (al final):
> léelo antes de tocar el escritor. Cuando otra importación real confirme o desmienta
> algo, apúntalo ahí. El script de la v1 sigue en `references/v1_xml_prueba.py`.

## Qué formato usar
- **FCP7 XML (xmeml v4)**: formato principal. Lo importan Premiere, DaVinci y (según
  su documentación) FilmCraft. Una sola implementación cubre casi todo.
- **FCPXML (1.9/1.10)**: para Final Cut Pro y como alternativa en DaVinci. Premiere
  **no** lo importa.
- Detalle de cada formato: `references/xmeml.md` y `references/fcpxml.md`. Léelos antes
  de escribir el generador.

## Reglas que evitan los fallos típicos
1. **Todo en fotogramas enteros del timebase.** En xmeml, `start/end/in/out/duration`
   son fotogramas contados con `timebase` entero (30 para 29,97). Nunca segundos ni
   decimales. Convierte una sola vez, en un módulo puro (`timecode`), y testéalo.
2. **NTSC explícito.** 23,976 → timebase 24 + `<ntsc>TRUE</ntsc>`; 29,97 → 30 + TRUE;
   59,94 → 60 + TRUE. En FCPXML es una fracción exacta: `frameDuration="1001/30000s"`.
   Guarda los fps como fracción (`30000/1001`), nunca como float.
3. **Drop frame solo en 29,97 y 59,94** (separador `;`). 23,976 es siempre NDF (así lo
   hace Premiere). El timecode de origen del clip va en `<timecode>` del `<file>`.
4. **Rutas absolutas y bien codificadas.** Construye la URL desde `pathlib` con
   `urllib.parse.quote` (espacios → `%20`, tildes → UTF-8 en %XX). Ver formato exacto
   en las referencias. Prueba siempre con una ruta con espacios, tildes, `ñ` y `º`.
5. **Canales de audio reales.** Declara las pistas y canales que el editor VERÁ, no las
   que hay en el archivo: Premiere ignora la pista `apac` (audio espacial de iPhone,
   4 canales) y ve el clip como solo estéreo. Usa los datos de ffprobe filtrados.
6. **Un `<file>` se define una vez** (con todo su contenido) y después se referencia
   con `<file id="..."/>`. Repetir la definición o usar ids distintos para el mismo
   archivo crea duplicados u offline en Premiere.
7. **Ids únicos y estables** (`clipitem-1`, `file-1`…). Genera los ids de forma
   determinista para que dos exportaciones iguales den el mismo XML (facilita tests).
8. **Escribe con una librería XML** (`xml.etree.ElementTree` o lxml), nunca con
   concatenación de cadenas: así los `&`, `<` y comillas de los nombres se escapan solos.
   Declara `encoding="UTF-8"` y añade el `<!DOCTYPE xmeml>`.

## Conclusiones de la investigación de la v1 (antes de probar)
- Premiere **no** importa .fcpxml → FCP7 xmeml es el formato para Premiere.
- **No hay forma fiable de que los proxies lleguen ya vinculados por XML**: el
  montador usa "Adjuntar proxies" en Premiere (por eso los proxies deben coincidir
  exactamente; ver `medios-camaras`).
- OTIO (OpenTimelineIO) se descartó: añade dependencia y no resuelve lo específico
  de Premiere.
- Color de marcador: **confirmado** (ver "Comprobado en editores"); el plan B ya no
  hace falta. Era: si Premiere no lo importa, prefijo en
  el nombre del marcador (`[IMAGEN] …`, `[SONIDO] …`).
- Clip de iPhone: `channelcount 2` (se había puesto 6 y se corrigió: Premiere no ve
  la pista espacial).

## Primera prueba real pendiente (lista de la v1, reutilizable)
Pedir al usuario que importe el XML de prueba y compruebe, uno a uno:
1. Importa sin errores. 2. Marcadores en el clip del bin. 3. Colores de marcador.
4. Subclip de 3 s que empieza en el segundo 2. 5. El archivo con tildes en la ruta no
sale offline. 6. La secuencia suena. 7. La secuencia es 2160×3840 a 30 fps.
8. Marcadores de secuencia. 9. Marcador en un clip dentro de la secuencia.

## Arquitectura recomendada
- Modelo neutro en Python (dataclasses): `Proyecto → Bins → Clips/Secuencias →
  Pistas → Items`, con tiempos en fotogramas y fps como `Fraction`.
- Un escritor por formato (`xmeml.py`, `fcpxml.py`) que solo traduce ese modelo.
  Ninguna lógica de negocio dentro del escritor.
- El modelo se construye a partir de las fichas de ffprobe (ver skill
  `medios-camaras`), no leyendo los archivos dentro del escritor.

## Cómo probar
- **Tests unitarios (sin vídeo):** construye el modelo a mano, genera el XML, vuelve a
  parsearlo y comprueba con XPath: timebase/ntsc, duraciones, in/out, pathurl
  decodificado == ruta original, número de canales, unicidad de ids, escapado de
  nombres raros (`&`, `<`, emojis, tildes).
- **Snapshot:** guarda un XML de referencia pequeño en `tests/datos/` y compara (con
  ids deterministas). Si cambia, revisa el diff a mano antes de aceptarlo.
- **Prueba real (la hace el usuario):** pide pasos numerados: importar en Premiere y
  en DaVinci, comprobar que ningún clip sale offline, que el timecode del primer
  fotograma coincide y que el audio suena en todas las pistas. Anota el resultado
  aquí abajo.

## Comprobado en editores
### Premiere Pro 27.0 — importa bien (2026-11-10, formato "antiguo" de la v2)
XML de prueba de `scripts/xml_de_prueba.py` con `<project>` + bins + clips maestros +
2 secuencias. Importó sin errores y el autor dio por buenas las 13 comprobaciones:
- Bins con ñ, tildes y º; ningún clip offline (`pathurl` `file://localhost/C%3A/...`).
- Marcadores de clip (bin), de secuencia y en un clip de la línea de tiempo.
- Subclip con `<subclipinfo>` (3 s desde el segundo 2).
- Secuencia vertical 2160×3840 a 30 fps; secuencia "Todo el material" a 25 fps.
- Clip a 29,97 en secuencia a 25 con `clipitem` en el `rate` de la secuencia e in/out
  en fotogramas de la secuencia: duración correcta, sin negro.
- Timecode de origen (25 NDF y 29,97 DF), vídeo vertical con rotación, sonido.
- Colores: se vieron bien `<color>` RGBA (rojo), `<pproColor>` y los dos a la vez.
También importaron sueltos: un clip maestro sin bins, una `<sequence>` directamente
bajo `<xmeml>` y un `<clip>` sin `<project>`.

### Premiere Pro 27.0 — formato nuevo "como Premiere" (2026-11-10): confirmado
`7-completo.xml` con la forma nueva: importa sin error, una sola "Todo el material",
clips en orden de rodaje, sonido, marcadores verde/rojo/azul y subclip bien. Los clips
estéreo en dos pistas (`premiereChannelType="stereo"`) se unen en un solo clip en A1.

### FALLO CONOCIDO — vídeo vertical de móvil sale tumbado por XML (Premiere 27.0)
- **Resuelto para los clips de móvil con fps variable** (Fase 4): el convertido sale de pie y
  Premiere lo ve bien (probado 2026-11-12, ver «Proxies y vertical convertido»). Lo de abajo
  sigue valiendo para verticales con fps fijos, que no se convierten.
- El mismo archivo (1920×1080 guardado + marca de giro, como un iPhone en vertical):
  importado **directo** en Premiere se ve **de pie**; importado **por nuestro XML**
  se ve **tumbado**, llenando la pantalla, con la imagen de lado.
- Nuestro XML declara en el `<file>` el tamaño ya girado (`width 1080`, `height 1920`)
  y no lleva nada sobre el giro. No se sabe qué espera Premiere.
- **Falta la referencia buena:** importar el vídeo directo en Premiere, ponerlo en una
  secuencia, exportar "Final Cut Pro XML" y leer cómo escribe el giro (¿tamaño sin
  girar?, ¿un `<filter>` de rotación?, ¿atributo propio?). El intento que se hizo
  partía del clip importado por XML, así que no vale.
- Decisión de el autor (2026-11-10): se deja así; gira a mano. La app avisa en "Cosas a
  revisar" de cada clip con giro (`montaje.incidencias_de`). Se revisará con material
  real de móvil. Al arreglarlo, quitar ese aviso.

### Lecciones de las muestras de prueba (no repetir)
- Una pista AAC de 4 canales **no** imita la `apac` del iPhone: Premiere sí la ve y el
  clip sale con audio en A1 y A2. La muestra "iPhone" lleva solo la pista estéreo.
- La muestra vertical debe tener contenido realmente vertical (generar 1080×1920,
  `transpose=2`, y luego `-display_rotation -90 … -c copy`); si no, no se distingue
  "giro respetado" de "giro ignorado". Comprobar con el filtro `psnr` contra el origen.
- `-c copy` en ese segundo paso pierde `creation_time`: volver a pasar `-metadata`.
- Los marcadores y el subclip de prueba van en el primer clip **de la secuencia** (el
  primero rodado), no en el primero del primer bin (orden alfabético).
- Si alguien ve una secuencia que no cuadra, comprobar antes su duración contra el
  XML: Premiere crea una secuencia nueva con el nombre del primer elemento si se
  arrastra una selección al panel de línea de tiempo o al botón "Nuevo elemento".

### Colores de marcador reales (leídos de un XML exportado por Premiere 26.3)
Premiere **solo escribe `<pproColor>`** (entero ABGR sin signo) y nunca `<color>`:
- Rojo: `4281740498` (la suposición de la v1 era correcta).
- Azul: `4294741314`.
- Verde: es el color por defecto → el marcador va **sin** etiqueta de color.
Los demás colores (naranja, amarillo, blanco, cian, morado…) no se han leído todavía:
para añadir uno, exportar desde Premiere un marcador de ese color y copiar el número.
El archivo de referencia está en `pruebas-xml/colores-premiere.xml` (no va a git).

### Premiere Pro 26.3 — RECHAZÓ el formato antiguo; causa sin confirmar
El mismo XML que la 27.0 importa daba en la 26.3 "Error al importar archivo… El
proyecto parece dañado y no se puede abrir" (falla al convertir el XML en .prproj; el
nombre del archivo no influye). No se pudo acotar: el autor actualizó a la 27.0 antes de
probar los XML numerados. Sospechosos, sin demostrar: `<color>` dentro de `<marker>`,
los clips maestros/subclip con `clipitem` mínimos, o un fallo propio de la 26.3.
**Respuesta (sin probar en 26.x):** el escritor imita ahora lo que exporta Premiere:
orden `uuid, duration, rate, name, media, timecode, marker`; pistas con
`<enabled>`/`<locked>`; audio estéreo en dos pistas (`premiereTrackType="Stereo"`,
`outputchannelindex`, `premiereChannelType`, `<outputs>`); `pproTicksIn/Out`
(254016000000 ticks por segundo); solo `<pproColor>`.
**Pendiente:** (1) volver a importar el formato nuevo en la 27.0 para confirmar que
sigue entrando; (2) probar en un PC con 26.x los XML numerados de
`scripts/xml_diagnostico.py` (1 a 7, A y B) y el antiguo
`0-formato-antiguo-rechazado-por-26.3.xml`, y apuntar aquí el primero que falle.

### Bins que siguen la plantilla y bins vacíos — comprobado en Premiere 27.0 (2026-11-11)
Desde la Fase 3 los bins del XML son las carpetas del proyecto (p. ej. `01_BRUTOS › día ›
cámara`, `02_SONIDO › DIRECTO › día › grabadora`) y las secuencias de la app van dentro de
un bin **«Secuencias»**, el último (sus clips ya están definidos antes). Probado por el autor
con `scripts\xml_bins_de_prueba.py`:
- Importa sin errores; clips en su bin anidado; «Todo el material» dentro de «Secuencias».
- **Premiere BORRA los bins vacíos** (`<bin><name>MUSICA</name><children/></bin>`): no
  apareció ninguno.
- **Un bin con una secuencia vacía dentro SÍ se conserva.** Decisión de el autor: cada bin
  vacío (carpetas fijas de la plantilla) lleva una secuencia mínima
  **«(vacío, puedes borrarla)»**, con el formato de «Todo el material» y un id propio
  (uuid distinto) para que Premiere no las junte.
- **Premiere junta las secuencias vacías que se llaman igual** (probado 2026-11-11 con 9 bins
  vacíos: solo quedó EFECTOS, el primero). Por eso cada relleno se llama
  **«(vacío) <bin>, puedes borrarla»** (si el bin se repite, «GUION 2»). **Confirmado** con
  `scripts\xml_vacios_de_prueba.py`: salen los 9 bins vacíos de la plantilla Ficción.
- Una secuencia vacía sale con duración 00:00:00:00 y fin de medio **23:00:00:01** aunque el
  XML diga `<duration>1</duration>`: Premiere calcula la duración con lo que hay dentro.
- Probado meter 1 fotograma de generador FCP7 (`<generatoritem>` con effectid `slug` o
  `Color`): la secuencia sí dura 00:00:00:01 (fin 00:00:00:00), **pero Premiere crea en el
  bin elementos sueltos «Slug» / «Color» de 12:00:00:00** y saca el aviso «Compruebe el
  informe de resultados de conversión de FCP» con un elemento «Resultados de la conversión».
- **Decisión de el autor (2026-11-11): secuencia de relleno VACÍA.** El 23:00:00:01 es solo
  cosmético; no queremos «Slug»/«Color» repartidos por el proyecto. No meter generadores.

### Stringouts por día y por cámara y sub-bins (Fase 4)
- Además de «Todo el material», `construir_proyecto(..., stringouts=STRINGOUTS)` crea una
  secuencia por día y otra por cámara (clips seguidos, en orden de rodaje, sin hueco), en
  sub-bins **«Secuencias › Por día»** y **«Secuencias › Por cámara»** (`Secuencia.carpeta`).
  Cada stringout es opcional (ajustes `dia` / `camara` del paso «Crear XML»).
- Los XML de diagnóstico ya probados se generan con `stringouts=()` para no cambiarlos.
- el autor los probó en Premiere 27.0 durante la Fase 4 (tarea 2) con
  `scripts\xml_stringouts_de_prueba.py`.

### XML «rápido» y XML «preparado» (Fase 4)
- Importar escribe `<Proyecto> — rápido para empezar — Premiere y DaVinci.xml`; Preparar
  escribe `<Proyecto> — preparado — …` con los clips convertidos a fps fijos (`Convertidos\`,
  misma carpeta y nombre que el original), **solo si hay algún convertido**.
- Importar los dos en el mismo proyecto de Premiere **duplica los clips**. Para pasar de uno
  a otro sin duplicar: clips afectados → Desconectar → Vincular material → `Convertidos`.
- El convertido de un vertical de móvil sale **de pie** (1080×1920, sin marca de giro) y el
  XML preparado lo declara así: evita el fallo del vertical tumbado (confirmado abajo).
  Proyecto de prueba: `scripts\proyecto_preparar_de_prueba.py` (4K + vertical VFR).

### Proxies y vertical convertido — comprobado en Premiere 27.0 (2026-11-12)
Con `scripts\proyecto_preparar_de_prueba.py` (C0001 4K y IMG_0100 vertical de móvil VFR):
- **XML rápido:** «Adjuntar proxies» acepta el proxy del 4K; con «Alternar proxies» se ve
  bien y el timecode sigue en 10:00:00:00. IMG_0100: Desconectar → Vincular material al
  convertido **sin avisos**; después se ve **de pie** con los números derechos; su proxy
  (hecho del convertido) aceptado tras vincular.
- **XML preparado** en un proyecto nuevo: IMG_0100 de pie; los dos proxies aceptados.
- **El fallo del vertical tumbado queda resuelto para los clips de móvil convertidos.**
  Sigue abierto para verticales que no pasan por «Convertir a fps fijos» (fps fijos de origen).
- **Trampa de «Adjuntar proxies»:** con «Volver a vincular otros automáticamente» marcado,
  si un clip de la selección no tiene su proxy en la misma carpeta (p. ej. el del iPhone
  antes de vincular el convertido), Premiere lo busca **por todo el disco** y tarda
  muchísimo. Orden correcto: primero los proxies de los clips normales; los de los
  convertidos, después de vincularlos y seleccionando solo esos (lo dice el informe).

### DaVinci Resolve — sin probar
Ni el XML FCP7 ni el FCPXML. Dudas: ¿trae las dos secuencias?, ¿los eventos del
FCPXML salen como bins?, marcadores de secuencia (en FCPXML van en el clip).

### FilmCraft y Final Cut — sin probar

### Varias pistas, 4 canales y audio desactivado — comprobado en Premiere 27.0 (2026-11-13)
Con `scripts\xml_multipista_de_prueba.py` (`C:\prueba\Multipista`), todo bien a la primera:
- **Varias pistas de vídeo:** una `<track>` de vídeo por `Pista` del modelo; cada clip en su sitio.
- **Clips de más de 2 canales** (vídeo PCM de 4 canales y WAV de 4 canales): el `<file>` lleva un
  `<audio>` por canal (`<channelcount>1` + `<audiochannel><sourcechannel>n`), y la secuencia una
  pista `premiereTrackType="Mono"` por canal con `<sourcetrack><trackindex>1…4`. Premiere los
  muestra en 4 pistas mono («Can. 1» a «Can. 4»). **La hipótesis era correcta; no hizo falta
  la referencia exportada por Premiere.**
- **Los estéreo se juntan:** las dos pistas `premiereTrackType="Stereo"` de cada clip estéreo
  salen como UNA pista estéreo en Premiere (por eso 2 cámaras estéreo + 2 clips de 4 canales
  dan 10 pistas, no 12). Es lo esperado.
- **Audio desactivado:** `<enabled>FALSE</enabled>` en los `clipitem` de audio → el clip está
  pero no suena. El vídeo enlazado sigue activo.
- **Marcadores:** 80 marcadores de secuencia (verde sin color, azul con `pproColor`) y los
  mismos en el clip maestro de un WAV: bien los dos.
- **Un clip en una secuencia de «Secuencias › Sin sincronizar»** no se duplica en su bin.
- **Multicámara:** anidar la secuencia apilada → clic derecho → Multicámara → Habilitar funciona.
