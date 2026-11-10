# Metadatos, cámaras y tarjetas

## Archivos de sistema de tarjeta (copiar a `_asistente/tarjetas`, no organizar)
`MEDIAPRO.XML`, `CUEUP.XML`, `STATUS.BIN`, `AVIN0001.BNP/.INT/.BK`, `INDEX.MIF`,
carpetas `AVF_INFO`, `CANONMSC`. En Sony, `GENERAL/SUB/THMBNL/AMBIENT/MISC` solo son
de tarjeta si cuelgan de `PRIVATE`, `M4ROOT` o `XDROOT`.
Descartar: `Thumbs.db`, `desktop.ini`, `._*`, `~$*`, `System Volume Information`,
`$RECYCLE.BIN`. La v1 recorría todo con `rglob` en vez de detectar DCIM/AVCHD.

**Auxiliares de un clip** (viajan con él): mismo nombre o sufijo Sony `M01`/`R01`,
extensiones `.xml .thm .xmp .lrf .srt .aae .cpi .bim`.

## Perfiles por marca (un módulo por marca, lista explícita para PyInstaller)
- **Sony** `C0001M01.XML` (NonRealTimeMeta): quitar el namespace antes de buscar.
  `Device@manufacturer/modelName/serialNo`, `CreationDate@value`, `Duration@value`
  (fotogramas), `VideoFrame@captureFps/formatFps` (captureFps > formatFps = cámara
  lenta), `Item name="CaptureGammaEquation"` (s-log3-cine…), `RecordingMode@type`.
  Timecode en `LtcChangeTable/LtcChange@value`, BCD "FFSSMMHH": `00364203` →
  `03:42:36:00`. Bit 0x40 de FF = drop frame. Máscaras hh 0x3F, mm/ss 0x7F, ff 0x3F.
- **Grabadoras BWF** (Zoom, Tascam): TC = `time_reference` (muestras desde medianoche)
  ÷ samplerate. Equipo: `encoded_by`, `originator` o `coding_history` (`T=`). Fecha =
  `date` + `creation_time` (hora local).
- **iPhone**: `com.apple.quicktime.creationdate` lleva zona horaria. Pista `apac`
  (audio espacial, 4 canales) que Premiere **no ve**.
- **Android**: `com.android.manufacturer/model`. **Canon**: `ColorProfiles` con "c-log".

## ffprobe
`ffprobe -v error -show_format -show_streams -of json <archivo>`. Acepta la salida
aunque el código de retorno no sea 0 si trae `streams`.
- Rotación: `side_data_list[].rotation` o tag `rotate`; en 90/270 intercambia ancho/alto.
- Timecode: tag del stream de vídeo, pista de datos `tmcd` o `format.tags`.
- HDR: `color_transfer` `arib-std-b67` = HLG, `smpte2084` = PQ; Dolby Vision en
  side_data ("dovi").
- Separa la interpretación en funciones puras (`ficha_desde_ffprobe(dict)`) para
  testear con JSON escrito a mano.

## VFR (bug real con iPhone 17 Pro Max)
- VFR si `r_frame_rate` ≠ `avg_frame_rate` (tolerancia relativa 0,0005) **o** si la
  media no es un fps estándar (p. ej. 29,952 = `56400/1883`; tolerancia 0,002 fps).
- Excepción: entrelazado 25i (nominal 50, media 25) no es VFR.
- Respaldo: `ffprobe -select_streams v:0 -read_intervals %+20 -show_entries
  packet=pts_time -of csv=p=0`, ordenar (fotogramas B) y marcar VFR si >2 % de los
  intervalos se desvían >15 %.

## Timecode
Contar fotogramas con base entera `round(fps)`. Drop frame solo a 29,97 y 59,94 (`;`):
se saltan 2 números por minuto (4 a 59,94) salvo cada 10 min. 23,976 sin drop, base 24.
Fps como fracción exacta (`30000/1001`), nunca float.

## Fechas
Prioridad: cámara > EXIF original > `creation_time` > mtime. Todo a hora local. Fecha
anterior al año mínimo fiable o futura → aviso "fecha sospechosa". El "día de rodaje"
empieza a las 05:00 (configurable).

## exiftool
Rutas en un argfile UTF-8 (`-@ lista.txt -charset filename=utf8`): las tildes y la
"º" fallaban en Windows. `-api QuickTimeUTC=1 -d %Y-%m-%dT%H:%M:%S%z`, lotes de 100.
Si falla, nunca para la ingesta.

## Nombres seguros
NFKD → ASCII, º→o, ñ→n, &→y, espacios→`_`, evitar reservados (CON, PRN, COM1…),
máximo 120 caracteres.

## Clips cortados
Comprobación profunda: `ffmpeg -v error -sseof -3 -i X -f null -` (errores = final roto).
