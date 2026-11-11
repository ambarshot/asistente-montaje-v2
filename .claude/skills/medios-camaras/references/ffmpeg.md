# Recetas de ffmpeg

## Llamada base
`ffmpeg -hide_banner -nostdin -v error -progress pipe:1 -nostats ...`
Progreso desde `out_time_us`. stderr en otro hilo. `CREATE_NO_WINDOW`, `stdin=DEVNULL`.
Construye los argumentos en una función pura (`argumentos(...) -> list[str]`) y
testéala sin ejecutar ffmpeg.

## Detección de capacidades (v2: `codificadores.py`)
- La v2 usa **ffmpeg GPL** (programa aparte, nunca enlazado): `libx264` y `libx265` están.
- Cada codificador (NVENC, Quick Sync, AMF y CPU; 8 y 10 bits) se prueba de verdad una vez
  (0,1 s de negro) y se guarda en `codificadores.json` con la huella del ffmpeg; se repite
  si cambia ffmpeg o pasan 30 días. `ASISTENTE_SIN_GPU=1` fuerza la CPU (tests).
- Orden: gráfica (NVENC → QSV → AMF) y **siempre la CPU al final**. Si la gráfica falla con
  un clip, ese clip se repite con el siguiente y el informe lo dice.
- CPU: `libx264` para CFR de 8 bits y proxies (libx265 por CPU es demasiado lento);
  `libx265` solo para CFR de 10 bits.
- Decodificadores de audio disponibles: `ffmpeg -decoders`.

## Proxies (para "Adjuntar proxies" de Premiere)
Deben coincidir con el original en nombre, número de fotogramas, timecode y canales
por pista.
- Flags: `-noautorotate -fps_mode passthrough -timecode <tc> -map_metadata -1 -f mov`.
- Vídeo: ProRes Proxy `-c:v prores_ks -profile:v 0 -vendor apl0 -pix_fmt yuv422p10le`,
  o `h264_nvenc -preset p4 -rc vbr -cq 28`. Por CPU (v2): `libx264 -preset fast -crf 26`.
- v2: lado largo 1280 con la **misma relación de aspecto exacta** y lados pares
  (4096×2160 → 1024×540), `setsar=1`; timecode leído del propio archivo; vertical: se
  conserva la marca de giro (`-noautorotate`). Si el clip se convirtió a fps fijos, el
  proxy se hace **del convertido** (hay que vincular el convertido antes de adjuntarlo).
- Audio: `pcm_s16le`. Si una pista no se puede leer → `anullsrc` con los mismos canales.
- Fijar color con `setparams=color_primaries=…:color_trc=…:colorspace=…` (algunos
  códecs lo pierden).
- No incluir la pista `apac` del iPhone: Premiere no la ve y rechaza el proxy.

## VFR → CFR
- `-fps_mode cfr -r <fps de la mayoría de clips de esa cámara>` (29,97 → `30000/1001`).
- GPU: `hevc_nvenc -preset p6 -tune hq -rc vbr -cq 16 -b:v 0 -maxrate 400M -bufsize 800M`.
  10 bits (`-profile:v main10 -pix_fmt p010le`) solo si el original es HDR o ya era
  10 bits. Por CPU (v2): `libx264 -crf 16` (8 bits) o `libx265 -crf 16` (10 bits).
- Siempre `-tag:v hvc1 -c:a copy -movflags +write_colr+use_metadata_tags`, `-map 0:a?`
  (todas las pistas, también la `apac` del iPhone copiada tal cual) y `-timecode`.
- Al recodificar, ffmpeg gira la imagen: el convertido de un vertical sale de pie
  (1080×1920, sin marca de giro). Comprobado con `psnr` contra la imagen de pie.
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
