# Lecciones de la v1 (para la Fase C)

Resumen de C:\dev\asistente-montaje (v0.4.0, 16 commits, 129 tests). El detalle técnico
está en las skills `medios-camaras`, `empaquetado-windows`, `accesibilidad` y
`premiere-xml`.

## Qué era
- Python 3.12 + PySide6 con PySide6-Fluent-Widgets. xxhash, numpy, openpyxl, pillow,
  faster-whisper, python-docx. ffmpeg/ffprobe/exiftool en `tools/` o en el PATH.
- Pantallas: Proyecto → Importar material → Preparar (proxies, VFR→CFR, análisis
  técnico, transcripción, hoja de visionado) → Buscar → Ajustes.
- Lógica en `app/core` y `app/media` (perfiles por marca en `camaras/`), interfaz en
  `app/ui` con `QThread` para tareas largas.

## Hasta dónde llegó
Fase 3 de 6 en git. **Sin instalador.** El XML solo llegó a un **prototipo sin commit**
de la Fase 4: un script fuera del repo (copiado a
`.claude/skills/premiere-xml/references/v1_xml_prueba.py`). Generó un XML de prueba
(marcadores de clip y de secuencia, colores, subclip, ruta con tildes, secuencia
2160×3840 a 30 fps). El XML se perdió y **el resultado en Premiere no quedó
documentado**. Se invirtió mucho en análisis y transcripción antes que en lo esencial.

## XML (Fase 4, sin commit)
- Premiere no importa .fcpxml → xmeml v4. OTIO descartado.
- Los proxies no se pueden dejar vinculados por XML: "Adjuntar proxies" a mano.
- Color de marcador (`<color>` RGBA o `<pproColor>`) sin confirmar; plan B: prefijos
  `[IMAGEN]` / `[SONIDO]` en el nombre del marcador.
- Detalle técnico en la skill `premiere-xml`.

## Nitidez y barrido (commiteado en `app/media/deteccion.py`)
- Nitidez = varianza del Laplaciano (4 vecinos) sobre la luma, 5 muestras/s.
  Referencia = percentil 80 de las muestras válidas; solo se juzga si referencia > 20.
- Desenfoque si nitidez < 0,30 × referencia, tramo ≥1 s (huecos de 0,6 s); si afecta a
  >60 % del clip se da por intencionado.
- Filtro "mismo contenido": solo avisa si el tramo se parece >0,8 a una muestra
  cercana (±3 s) nítida (≥0,6 × referencia). **Este filtro se come los barridos.**
- Movida: correlación de fase (confianza ≥0,12), tirón = cambio de desplazamiento /
  ancho, mediana en ventanas de 1 s, umbral 0,05.
- Corte de plano: salto único con imagen estable antes y después (h<0,2), h≥0,5,
  d≥30 y confianza <0,15.
- Calibración del 25-10 (commit fe8d1eb): picos -0,5→-0,1 dBFS, corte 0,45/25 →
  0,5/30 + estable, confianza 0,08→0,12. **Los umbrales de nitidez (0,30 y 0,8) nunca
  se cambiaron en código.**
- Diagnóstico del 1-11: 7 tramos con el 12-24 % de la nitidez normal quedaron fuera
  por el filtro 0,8 (p. ej. IMG_5023 con 0,79). En barridos solo el 20-29 % de las
  muestras de movimiento son fiables.
- **Pendiente, no implementado:** aviso nuevo "Borroso o barrido" para los tramos que
  descarta el filtro, y puntuación por nitidez medida. El "aviso de barrido
  intencionado" no existe en el código.
- Medidas por tramo guardadas en un .npz por clip (VERSION 4) para volver a decidir
  sin leer el vídeo.

## ffmpeg
La v1 usaba el ffmpeg del PATH (gyan.dev 9.0.2 full, **GPL**, con libx264/libx265).
En la v2 se ha decidido LGPL: ver la tabla de codificadores en `empaquetado-windows`.

## Lecciones
1. Priorizar pronto el XML y una build instalable mínima; repetir la build en cada fase.
2. Ingesta y Organizar empezaron separadas y se fusionaron en "Importar" (−1500 líneas):
   diseñar el flujo completo antes de programar pantallas.
3. La copia de seguridad acababa dentro del proyecto (rutas `reels_jose/reels_jose`) y
   quedaba una carpeta intermedia `00_INGESTA`: validar rutas de destino desde el día 1.
4. Clasificar por pistas reales, no por extensión.
5. VFR del iPhone: la media de fps no estándar lo delata.
6. Premiere no ve la pista `apac` del iPhone y rechazaba proxies que la llevaban.
7. Whisper no determinista hasta fijar `temperature=0`; el glosario como `hotwords`
   hacía saltar frases.
8. Resultados cacheados con número de VERSION.
9. Cero accesibilidad: hacerla desde la primera pantalla.
10. Tests de interfaz que arrancan la ventana real eran frágiles; `__pycache__` de
    páginas borradas en el repo (mejorar `.gitignore`).
