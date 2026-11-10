# Recetas de ffmpeg

## Llamada base
`ffmpeg -hide_banner -nostdin -v error -progress pipe:1 -nostats ...`
Progreso desde `out_time_us`. stderr en otro hilo. `CREATE_NO_WINDOW`, `stdin=DEVNULL`.
Construye los argumentos en una función pura (`argumentos(...) -> list[str]`) y
testéala sin ejecutar ffmpeg.

## Detección de capacidades
- NVENC: probar de verdad una vez y cachear:
  `ffmpeg -f lavfi -i color=black:s=256x256:d=0.1 -c:v h264_nvenc -f null -`
- Decodificadores de audio disponibles: `ffmpeg -decoders`.

## Proxies (para "Adjuntar proxies" de Premiere)
Deben coincidir con el original en nombre, número de fotogramas, timecode y canales
por pista.
- Flags: `-noautorotate -fps_mode passthrough -timecode <tc> -map_metadata -1 -f mov`.
- Vídeo: ProRes Proxy `-c:v prores_ks -profile:v 0 -vendor apl0 -pix_fmt yuv422p10le`,
  o `h264_nvenc -preset p4 -rc vbr -cq 28`. La v1 usaba `libx264 -crf 26` por CPU,
  pero **no está en ffmpeg LGPL**: orden de respaldo en la skill
  `empaquetado-windows` (QSV → AMF → ProRes Proxy).
- Audio: `pcm_s16le`. Si una pista no se puede leer → `anullsrc` con los mismos canales.
- Fijar color con `setparams=color_primaries=…:color_trc=…:colorspace=…` (algunos
  códecs lo pierden).
- No incluir la pista `apac` del iPhone: Premiere no la ve y rechaza el proxy.

## VFR → CFR
- `-fps_mode cfr -r <fps de la mayoría de clips de esa cámara>` (29,97 → `30000/1001`).
- GPU: `hevc_nvenc -preset p6 -tune hq -rc vbr -cq 16 -b:v 0 -maxrate 400M -bufsize 800M`.
  10 bits (`-profile:v main10 -pix_fmt p010le`) solo si el original es HDR o ya era
  10 bits. La v1 usaba `libx265 -crf 16` por CPU, pero **no está en ffmpeg LGPL**:
  respaldo `hevc_qsv` → `hevc_amf` → ProRes 422 HQ (ver `empaquetado-windows`).
- Siempre `-tag:v hvc1 -c:a copy -movflags +write_colr`.
- ProRes 422 ocupa ~25× el original frente a 1,7–2,6× con HEVC: solo como último
  respaldo, avisando antes del espacio.
- Muestras de test: generar con codificadores que estén en LGPL
  (`mpeg4`, `prores_ks`) o marcar `skipif` si falta `libx264` en el ffmpeg de pruebas.
- Verificar después: duración (±1,5 fotogramas), desfase de audio, HDR y 10 bits
  conservados.

## Muestras para tests (lavfi, pocos KB)
- Base: `-f lavfi -i testsrc=size=320x180:rate=25:duration=2 -f lavfi -i
  sine=frequency=440:duration=2 -c:v libx264 -preset ultrafast -pix_fmt yuv420p -c:a aac`
- VFR: `-vf "select='not(eq(mod(n\,7)\,3))*not(eq(mod(n\,11)\,5))'" -fps_mode vfr`
- Tipo iPhone: pista estéreo + pista de 4 canales con `anoisesrc` y
  `pan=quad|c0=c0|c1=c0|c2=c0|c3=c0`, más `-timecode 01:00:00:00`.
- Vertical: `-display_rotation -90 -i entrada.mp4 -c copy salida.mp4`.
- HLG 10 bits: `libx265 -pix_fmt yuv420p10le`, `setparams=...arib-std-b67`,
  `-x265-params colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc`.
- Defectos: concat de negro + saturado (`volume=8`) + silencio (`anullsrc`).
- Corrupto: 5000 bytes a cero. Solo audio: `.mp4` con únicamente `sine`.
- Tarjeta Sony falsa en `tmp_path`: `PRIVATE/M4ROOT/CLIP/C0001.MP4` + `C0001M01.XML`
  + `MEDIAPRO.XML` + `Thumbs.db`.
- Generar una vez por sesión (`scope="session"`) y `skipif` si no hay ffmpeg.
