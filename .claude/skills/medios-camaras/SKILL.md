---
name: medios-camaras
description: Conocimiento probado en la v1 sobre material de rodaje — estructura de tarjetas (Sony, Canon, iPhone, Android, grabadoras BWF), lectura de metadatos con ffprobe/exiftool, timecode, fechas, rotación, HDR, VFR, copia segura verificada con xxh64, proxies y conversión VFR→CFR con ffmpeg/NVENC, audio espacial del iPhone y muestras de test generadas con ffmpeg. Úsala siempre que se toque ingesta, copia, clasificación, análisis, proxies o tests con clips, aunque solo se mencione "importar la tarjeta", "el iPhone sale raro", "la copia" o "ffmpeg". (La transcripción tiene su propia skill: `transcripcion`.)
---

# Material de cámaras y procesado

Todo esto se aprendió con material real en la v1 (C:\dev\asistente-montaje, solo
lectura). Son problemas que costaron horas: respétalos aunque parezcan exagerados.

## Principios
1. **El original es sagrado.** Nunca se escribe, mueve ni renombra. Toda ruta de
   destino se valida con `realpath` + `normcase` para que no caiga dentro del origen,
   y la copia de seguridad no puede quedar dentro del proyecto (ni anidada: en la v1
   salieron rutas tipo `reels_jose/reels_jose`).
2. **Un archivo raro nunca para el proceso.** Cada error se anota por archivo (fase:
   lectura, escritura, verificación, análisis) y se sigue. Solo se aborta por disco
   lleno (`ENOSPC`) o cancelación del usuario.
3. **Clasifica por las pistas reales, no por la extensión.** Un `.mp4` con solo audio
   es audio, no un corrupto. Las fotos salen en ffprobe como "vídeo" sin duración.
4. **Toda salida pasa por un temporal `.parte`** y se verifica antes de `os.replace`
   (copias, proxies, CFR, descargas).
5. **Resultados cacheados llevan número de VERSION.** Si sube, se rehace lo antiguo.
6. **Subprocesos en Windows:** lista de argumentos (nunca `shell=True`),
   `creationflags=CREATE_NO_WINDOW`, `stdin=DEVNULL`, stderr leído en otro hilo.

## Audio espacial del iPhone (pista `apac`): leer siempre que haya material de iPhone
Los iPhone recientes graban **dos pistas de audio**: una estéreo normal (AAC) y otra de
audio espacial de 4 canales con códec `apac` (Apple Positional Audio Codec). Se
detecta en ffprobe por `codec_name == "apac"` (o `codec_tag_string` "apac").
**Premiere Pro ignora la pista `apac`: para Premiere el clip solo tiene la pista
estéreo.** Y ffmpeg normalmente tampoco sabe decodificarla (comprobar con
`ffmpeg -decoders`). Consecuencias en cada paso:
- **XML:** declarar solo la pista estéreo (1 pista, 2 canales). Si el XML declara la
  de 4 canales, no cuadra con lo que ve Premiere.
- **Proxies:** deben tener exactamente las pistas y canales que ve Premiere → solo la
  estéreo. En la v1, Premiere rechazaba al "Adjuntar proxies" los que llevaban la
  pista extra.
- **VFR→CFR:** aquí sí se conserva con `-c:a copy` (sin decodificar): el archivo
  nuevo sustituye al original y debe llevar todo lo que llevaba.
- **Transcripción y análisis de audio:** usar la pista estéreo (primera legible de
  ≤2 canales).
- **Informe:** no es un error ni un archivo raro; como mucho, una nota informativa.

## Dónde mirar según la tarea
- **Vídeo vertical de móvil (giro): FALLO CONOCIDO en el XML (v2, 2026-11-10).** El
  archivo se guarda tumbado con una marca de giro (ffprobe: `rotation` −90/90). Importado
  directo en Premiere 27.0 se ve de pie; importado por nuestro XML se ve tumbado. Sin
  resolver: detalle y qué falta por averiguar en la skill `premiere-xml` ("Fallo
  conocido"). Mientras tanto la app avisa en "Cosas a revisar" de cada clip con giro.
  Para tests y pruebas a mano, la muestra vertical debe ser vertical de verdad
  (1080×1920 + `transpose=2` + `-display_rotation -90`) y sin pistas de audio extra.
- Metadatos, cámaras, timecode, fechas, VFR, HDR → `references/metadatos.md`
- Copia segura, verificación, espacio en disco → `references/copia-segura.md`
- Proxies, VFR→CFR, NVENC, recetas de ffmpeg y **muestras para tests** →
  `references/ffmpeg.md`
- Transcripción, subtítulos y glosario → skill aparte `transcripcion`

Lee solo el archivo que toca; cada uno es corto.
