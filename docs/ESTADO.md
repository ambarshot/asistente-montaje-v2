# Estado del proyecto

_Última actualización: 2026-11-10_

## Hecho
- **Fase A — Skills instaladas** en `.claude/skills/`: webapp-testing, skill-creator, xlsx,
  docx (de anthropics/skills) y hallmark (de Nutlope/hallmark). Revisadas.
- CLAUDE.md, este archivo y repositorio privado ambarshot/asistente-montaje-v2.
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
- **Fase C** — Brainstorming → docs/PLAN.md (arquitectura, tecnología, fases, mejoras sobre v1).
  Usar `docs/v1-lecciones.md` como punto de partida (no hace falta releer la v1).
- Fases de implementación según el PLAN.

## Decisiones tomadas
- No se instala frontend-design: el diseño se hace con Hallmark.
- Hallmark: NO usar su generación de imágenes por IA (`imagegen.mjs`, envía a Together AI)
  ni instalar su hook de edición (`install-hook.mjs`) salvo que el usuario lo pida.
- Skills propias sin pruebas automáticas por ahora; se afinan al usarlas.
- **ffmpeg LGPL** en el instalador. Sin libx264/libx265: por CPU se usa QSV/AMF si hay
  GPU Intel/AMD y, si no, ProRes (proxies: ProRes Proxy; CFR: ProRes 422 HQ, ocupa mucho).

## Problemas abiertos
- XML: el prototipo de la v1 nunca se comprobó en Premiere (colores de marcador y
  subclip sin confirmar).
- Barrido: pendiente el aviso "Borroso o barrido" que la v1 dejó planeado.

## Siguiente paso concreto
Empezar la Fase C: brainstorming del plan con `docs/v1-lecciones.md` y las skills.
