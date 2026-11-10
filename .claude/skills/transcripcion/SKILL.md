---
name: transcripcion
description: Transcripción local de clips con faster-whisper tal como se resolvió en la v1 — modelo y CUDA/CPU según el equipo, descarga del modelo en el primer uso, ajustes deterministas, glosario de nombres propios, repaso al cambiar el glosario sin retranscribir, buscar y reemplazar con deshacer y registro de correcciones, .srt por clip y transcripción completa en .txt/.docx. Úsala siempre que se toque voz, Whisper, subtítulos, SRT, glosario, correcciones de texto, búsqueda en transcripciones o la GPU para transcribir, aunque solo se diga "los subtítulos salen mal", "añadir un nombre" o "va lento sin NVIDIA".
---

# Transcripción

Todo esto funcionó en la v1 (`app/core/transcribir.py`, `app/core/reemplazar.py`,
`app/media/voz.py`). Idea central: **Whisper no es determinista**. Transcribir otra
vez cambia frases que el montador ya había corregido. Por eso la transcripción se hace
una vez y después solo se **corrige encima**, guardando cada corrección.

## Modelo según el equipo
- NVIDIA (`ctranslate2.get_cuda_device_count() > 0`): `large-v3`, `float16`.
- CPU: `int8`, `cpu_threads = cpu_count - 1`. Modelo `medium` si hay ≥15 GB de RAM y
  ≥8 núcleos; si no, `small`.
- Si CUDA falla al cargar o al transcribir → seguir con CPU, avisando en el informe.
- El modelo (`Systran/faster-whisper-*`, opcional `mobiuslabsgmbh/...-turbo`) se
  descarga la primera vez, nunca va en el instalador: listar con
  `huggingface.co/api/models/{repo}/tree/main`, bajar con `resolve/main`, descarga
  reanudable (`Range`, `.parte`, 416) con SHA-256. Las DLL de CUDA (cuBLAS 12.8.4.1,
  cuDNN 9.6.0.74 desde PyPI): ver skill `empaquetado-windows`.

## Audio de entrada
`ffmpeg -i X -map 0:<idx> -ac 1 -ar 16000 -f f32le -` → numpy. Primera pista legible
de ≤2 canales (nunca la `apac` del iPhone; ver `medios-camaras`).

## Ajustes deterministas
- `temperature=0.0` fija (las de reserva hacían cada pasada distinta).
- `beam_size=5`, `condition_on_previous_text=False`, `word_timestamps=True`,
  `vad_filter=True` (min_silence 500 ms, speech_pad 200 ms),
  `compression_ratio_threshold=2.4`.
- Bucle detectado (compression_ratio > 2,4): repetir **solo ese trozo** con
  `repetition_penalty=1.1`.
- Quitar alucinaciones típicas: "amara org", "subtítulos realizados por", "gracias
  por ver"…

## Glosario de nombres propios
- Se guarda en el proyecto (`glosario: list[str]`), un término por línea, sin vacíos
  ni repetidos.
- **No se pasa como `hotwords` en la transcripción inicial**: hace que Whisper se
  salte frases.
- Corrección automática de cada palabra frente a un término (`_decidir` en la v1):
  - si solo difieren las tildes → corregir;
  - término de <5 letras → no corregir (demasiados falsos positivos);
  - si una es prefijo de la otra → no corregir;
  - si no: Levenshtein ≤1 (≤2 si el término tiene ≥12 letras) **y**
    `SequenceMatcher` ≥ 0,9.
- Repaso con Whisper solo en frases dudosas (parecido ≥ 0,6 a algún término): se
  re-transcribe ese trozo con el glosario como `hotwords` y del resultado **solo se
  injerta el término**, si el resto del texto se parece ≥ 0,8 al original.

## Cambiar el glosario sin retranscribir
- Cada transcripción guarda qué términos se le aplicaron.
- Al cambiar el glosario se calculan términos nuevos y quitados:
  - quitados → deshacer sus correcciones (están registradas);
  - nuevos → repasar solo las frases afectadas; el audio se lee únicamente si hace
    falta repaso.
- Rehacer de cero solo con un botón explícito "Volver a transcribir", y aun así
  reaplicando las correcciones a mano guardadas.

## Almacenamiento y registro de correcciones
`_asistente/transcripciones/<clave>.json`, escrito de forma atómica (`.tmp` +
`replace`): `clip`, `tamano`, `firma{modelo, idioma, version}`, `glosario`,
`resultado`, `correcciones`. Cada corrección:
`Correccion(original, corregida, inicio, origen="glosario" | "a mano")`.
Si cambia la `firma.version`, lo antiguo se considera caducado.

## Buscar y reemplazar (con deshacer)
- Registro en `_asistente/reemplazos.json`:
  `{"reemplazos": [{fecha, mal, bien, cambios: [{clave, inicio, original, nuevo}], glosario?}]}`.
- El usuario elige sitio a sitio qué coincidencias cambiar; se aplican de atrás hacia
  delante dentro de cada texto (para no desplazar posiciones).
- Opción "añadir también al glosario".
- **Deshacer** quita el último reemplazo: localiza cada cambio por clave + tiempo
  (tolerancia ±2 s) y, si añadió término, lo quita del glosario.
- Si un clip se vuelve a transcribir, los reemplazos a mano se **rehacen** solos.

## Subtítulos .srt (uno por clip con voz)
- Máx. 42 caracteres por línea, 2 líneas, 6 s por bloque; cortar en pausas ≥0,8 s; al
  final de frase si el bloque ya pasa de 1,5 s; duración mínima 0,8 s; repartir las
  dos líneas equilibradas.
- Tiempos `HH:MM:SS,mmm`. **UTF-8 con BOM**: así Premiere lee bien las tildes.
- Carpeta `SUBTITULOS`; nombres repetidos → sufijo `_carpeta`. Llevar la lista de
  .srt generados (`_asistente/subtitulos.json`) para borrar solo los propios que
  sobren.

## Transcripción completa (.txt y .docx)
- `Transcripcion_<proyecto>.txt` y `.docx` en `DOCUMENTOS`, clips en orden de
  grabación, sin duplicados idénticos (por checksum).
- TXT (UTF-8 con BOM): cabecera `TRANSCRIPCIÓN · <proyecto>`, línea de resumen, y por
  clip `== nombre ==`, datos `cámara · fecha · duración · igual que …`, frases
  `[TC] texto` (TC = timecode del clip + desfase, al fps del proyecto) o `(sin voz)`.
- DOCX (python-docx): título, un H2 por clip, datos en gris 9 pt, timecode en Consolas
  9 pt gris.
- Reescribir solo si cambia la huella (sha1 guardada en `transcripcion_conjunta.json`):
  evita tocar un archivo que el usuario tenga abierto.

## Tests
- Fixture `autouse` que apunta `APPDATA` a una carpeta temporal y sustituye el motor
  por un `MotorFalso` (resultados fijos). Marcador `voz_real` para las pocas pruebas
  con el modelo de verdad (no corren por defecto: requieren descarga).
- Probar con funciones puras: segmentación SRT, `_decidir`, reemplazar/deshacer,
  cambios de glosario, formato TXT.
