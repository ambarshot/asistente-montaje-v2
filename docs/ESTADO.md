# Estado del proyecto

_Última actualización: 2026-11-10_

## Hecho
- **Fase A — Skills instaladas** en `.claude/skills/`: webapp-testing, skill-creator, xlsx,
  docx (de anthropics/skills) y hallmark (de Nutlope/hallmark). Revisadas.
- CLAUDE.md, este archivo y repositorio privado ambarshot/asistente-montaje-v2.
- **Fase C — Plan aprobado** en `docs/PLAN.md` (arquitectura, tecnología, 11 fases, mejoras
  sobre la v1). Reglas fijas añadidas a CLAUDE.md.
- **Fase B — Skills propias** creadas a partir de la v1 (`.claude/skills/`):
  - `medios-camaras`: tarjetas, metadatos, VFR, copia segura, proxies/CFR, audio
    espacial del iPhone, muestras de test.
  - `transcripcion`: Whisper, glosario, buscar/reemplazar con deshacer, SRT, TXT/DOCX.
  - `premiere-xml`: xmeml y FCPXML, con el prototipo de XML de la v1.
  - `empaquetado-windows`: PyInstaller + Inno Setup, descargas de primer uso,
    codificadores disponibles en ffmpeg LGPL.
  - `accesibilidad`: teclado, lector de pantalla, mensajes claros, pruebas.
  - Lecciones de la v1 en `docs/v1-lecciones.md` (incluye nitidez y barrido).

## Pendiente
- Fases 1 a 11 de implementación según `docs/PLAN.md` (aprobado). Orden: 1 esqueleto e
  instalador · 2 XML · 3 importar · 4 preparar · 5 sonido y ritmo · 6 voz · 7 análisis y
  selects · 8 visionado y partes · 9 texto · 10 subtítulos finales · 11 cierre.

## Decisiones tomadas
- No se instala frontend-design: el diseño se hace con Hallmark.
- Hallmark: NO usar su generación de imágenes por IA (`imagegen.mjs`, envía a Together AI)
  ni instalar su hook de edición (`install-hook.mjs`) salvo que el usuario lo pida.
- Skills propias sin pruebas automáticas por ahora; se afinan al usarlas.
- **ffmpeg GPL** como programa aparte (cambia la decisión LGPL anterior): libx264/libx265
  por CPU para todos; ProRes ya no hace falta. Obligación: texto de la licencia y código
  fuente junto al instalador. La tabla de la skill `empaquetado-windows` aún habla de
  LGPL: actualizarla en la Fase 1.
- Ventana con pywebview (WebView2) + servidor local + interfaz HTML sin framework;
  plan B PySide6/QtWebEngine si falla el arrastre de carpetas (se comprueba en la Fase 1).
- Entran: sincronizar por sonido, beats/BPM, montaje por texto, quitar silencios, notas
  buena/mala, parte de script (cortos), SRT de la pieza final (siempre con el glosario
  de nombres propios). Fuera: .srt por clip y agrupar tomas repetidas.
- "Sonido y ritmo" es la Fase 5: videoclips y eventos son el trabajo más frecuente.

## Problemas abiertos
- XML: el prototipo de la v1 nunca se comprobó en Premiere (colores de marcador y
  subclip sin confirmar).
- Barrido: pendiente el aviso "Borroso o barrido" que la v1 dejó planeado.

## Siguiente paso concreto
Empezar la Fase 1 (esqueleto e instalador): primero su plan detallado de tareas con
superpowers:writing-plans, a partir de `docs/PLAN.md`.
