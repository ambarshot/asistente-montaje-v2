# Estado del proyecto

_Última actualización: 2026-11-10_

## Hecho
- **Fase A — Skills instaladas** en `.claude/skills/`: webapp-testing, skill-creator, xlsx,
  docx (de anthropics/skills) y hallmark (de Nutlope/hallmark). Revisadas.
- CLAUDE.md, este archivo y repositorio privado ambarshot/asistente-montaje-v2.

## Pendiente
- **Fase B** — Leer la v1 (C:\dev\asistente-montaje: código, tests, docs, git log) con un
  subagente y crear con skill-creator las skills propias: premiere-xml, medios-camaras,
  empaquetado-windows, accesibilidad (agrupables). Enseñar lista + resumen antes de cerrar.
- **Fase C** — Brainstorming → docs/PLAN.md (arquitectura, tecnología, fases, mejoras sobre v1).
- Fases de implementación según el PLAN.

## Decisiones tomadas
- No se instala frontend-design: el diseño se hace con Hallmark.
- Hallmark: NO usar su generación de imágenes por IA (`imagegen.mjs`, envía a Together AI)
  ni instalar su hook de edición (`install-hook.mjs`) salvo que el usuario lo pida.

## Problemas abiertos
- (ninguno)

## Siguiente paso concreto
Empezar la Fase B: subagente que resuma la v1 y su git log (problemas resueltos incluidos).
