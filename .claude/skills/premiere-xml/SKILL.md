---
name: premiere-xml
description: Cómo generar y probar XML de montaje para editores sin plugins — FCP7 XML (xmeml, lo importan Premiere Pro, DaVinci Resolve y FilmCraft) y FCPXML (Final Cut Pro / DaVinci). Úsala siempre que se escriba, lea, depure o pruebe código que exporte secuencias, bins, clips, marcadores, timecode, rutas pathurl o audio multicanal a un editor, aunque el usuario solo diga "exportar a Premiere", "que se abra en DaVinci", "la secuencia sale desplazada" o "Premiere no encuentra los archivos".
---

# XML de montaje (FCP7 xmeml y FCPXML)

La app no depende de ningún editor: entrega un XML que el montador importa. Si el XML
está mal, el editor suele fallar en silencio (clips offline, desfase de fotogramas,
audio mudo), así que la corrección se demuestra con tests y con una importación real.

> **Estado:** la v1 llegó a generar **un XML de prueba para Premiere** (sin commit; el
> script se conserva en `references/v1_xml_prueba.py`, el XML se perdió). Probaba
> marcadores de clip y de secuencia, colores de marcador, un subclip, una ruta con
> tildes y una secuencia vertical 2160x3840 a 30 fps. **El resultado en Premiere no
> quedó documentado**: nada de esto está confirmado. Cuando una importación real
> confirme o desmienta algo, apúntalo en "Comprobado en editores".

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
- Color de marcador sin confirmar. **Plan B** si Premiere no lo importa: prefijo en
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
- (vacío: rellenar tras cada prueba real con versión del editor y resultado)
