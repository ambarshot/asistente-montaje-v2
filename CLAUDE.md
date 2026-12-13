# Mise (antes «Asistente de montaje v2») — reglas del proyecto

App de escritorio para Windows que automatiza las tareas tediosas del montador de vídeo.
Estado actual y siguiente paso: **docs/ESTADO.md** (léelo al empezar cada conversación).
Plan general (arquitectura y fases): **docs/PLAN.md**.

## Comunicación
- Siempre en español, sencillo: el usuario no es programador.
- Si el usuario tiene que hacer algo: pasos exactos y numerados.
- Entre opciones técnicas dudosas: recomienda una y explica por qué en dos líneas.
- Respuestas cortas: qué has hecho, qué debe probar el usuario, qué decisión necesitas.
  No repitas código ni planes que ya estén en archivos.

## Forma de trabajar
- Una fase por conversación. Al final de cada fase: PARA y espera visto bueno.
- Cierre de fase: actualizar docs/ESTADO.md → commit con mensaje claro → push → decir
  "Fase terminada: puedes hacer /clear".
- Avisar de hacer /compact si la conversación se alarga.
- Ejecutar planes con superpowers:executing-plans (en esta sesión), no subagent-driven-development.
- Sin git worktrees ni ramas: todo en la rama principal.
- Sin subagentes en paralelo para programar salvo propuesta aprobada. Exploraciones grandes
  (p. ej. revisar la v1) sí van a un subagente que devuelva solo un resumen.
- **Revisión final de cada fase: siempre con un revisor independiente** (un subagente con
  contexto limpio, el modelo más capaz). Lo que encuentre se arregla con su test (rojo →
  verde) antes de cerrar la fase. La regla de arriba es para no programar en paralelo;
  esta revisión sí se hace siempre.
- Hallmark solo en fases con interfaz.

## Ahorro de tokens
- Nunca abrir vídeo, audio, imágenes ni carpetas de material.
- Tests en modo silencioso, mostrando solo fallos (p. ej. `pytest -q`).
- De registros y salidas largas, solo las líneas que importan; leer trozos de archivo.

## Reglas irrenunciables de la app
- Nunca modificar, mover ni borrar el material original: se copia y se verifica.
- Todo local y sin conexión. Nada se sube a internet. El modelo Whisper se descarga
  la primera vez (no va en el instalador).
- Sin depender de un editor: XML FCP7 (Premiere, DaVinci, FilmCraft) y FCPXML. Sin plugins.
- Cada paso del flujo se puede activar/desactivar. Un archivo raro nunca cuelga la app:
  se anota en el informe y se sigue.
- Funciona con NVIDIA (RTX 3060) y sin ella (CPU, modelo según el equipo).
- Entrega final: instalador .exe para usuarios no técnicos. Se regenera en cada fase.
- Proyectos pequeños sin guion garantizado (reel, videoclip, evento, entrevista, corto).
  Guion, canción y parte de script son opcionales: si están, desbloquean funciones.
- Interfaz HTML/CSS dentro de la app de escritorio: sobria, modo oscuro, en español,
  arrastrar y soltar, progreso y cancelar. Accesible (skill `accesibilidad`).
- ffmpeg GPL como programa aparte (nunca enlazado): el instalador lleva el texto de la
  licencia y dónde está el código fuente.

## Calidad del código
- TDD en toda la lógica importante. Tests sin internet y sin material real pesado:
  muestras pequeñas generadas con ffmpeg.
- Módulos pequeños; lógica separada de la interfaz.
- CSS solo con tokens de Hallmark: nada de colores ni tamaños sueltos.
- Fases con interfaz: `hallmark audit` + prueba con webapp-testing (incluido teclado).
- Antes de cada push: comprobar que no se sube ninguna clave ni material de vídeo.

## Referencias
- Versión anterior (SOLO LECTURA, no tocar): C:\dev\asistente-montaje
- Repositorio: ambarshot/mise-video (público, GPL-3.0)
- Skills del proyecto: .claude/skills/
