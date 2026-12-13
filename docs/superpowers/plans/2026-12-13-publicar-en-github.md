# Publicar en GitHub — plan de trabajo

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Dejar el repositorio listo para hacerse público y recibir opiniones de montadores y programadores.

**Architecture:** No cambia el funcionamiento de la app. Se añaden licencia, portada, plantillas de GitHub y un script que graba animaciones de la interfaz real (servidor local + Playwright/Edge + ffmpeg). Un test de publicación protege que todo lo enlazado exista y que no se cuele nada personal.

**Tech Stack:** Python, pytest, Playwright (Edge del sistema), ffmpeg, Markdown, formularios de incidencias de GitHub (YAML), `gh`.

**Spec:** docs/superpowers/specs/2026-12-13-publicar-en-github-design.md

## Global Constraints
- Licencia GPL-3.0, texto oficial completo en `LICENSE`.
- Todo en español.
- Las animaciones duran 3-4 s cada una, pesan menos de 3 MB y están en `docs/imagenes/`.
- Nunca material real: solo clips generados con ffmpeg en una carpeta temporal.
- La IA solo se usa para el banner (`docs/imagenes/banner.png`, 1280×640). Las capturas son siempre reales.
- `AGENTS.md` y `.agents/` no se publican.
- Nada se hace público ni se crea una Release sin el visto bueno del usuario.
- Tests en silencio: `pytest -q`.

## Review Focus
1. Un enlace o imagen de la portada que apunte a un archivo inexistente: la portada se ve rota. Lo cubre el test de la Tarea 3.
2. Rutas personales (`C:\Users\`, `<usuario>`), correos o nombres de proyectos reales en los archivos publicados. Lo cubre el test de la Tarea 3 sobre los archivos con seguimiento.
3. Plantillas de incidencias con YAML inválido: GitHub las ignora sin avisar. Lo cubre el test de la Tarea 3.
4. Un GIF demasiado pesado: GitHub no lo muestra o tarda en cargar. Lo cubre el test de la Tarea 4.
5. Un equipo sin Edge o sin ffmpeg al grabar: el script debe decir qué falta, no colgarse. Lo cubre el mensaje de error de la Tarea 4.

---

### Tarea 1: Auditoría del código y del historial (revisor independiente)

- [ ] **Paso 1:** Lanzar un subagente con contexto limpio y el modelo más capaz, solo lectura. Debe revisar `git ls-files` y `git log -p --all` buscando: claves y tokens, `.env`, rutas `C:\Users\...`/`<usuario>`, correos, nombres propios de personas, clientes o proyectos reales (p. ej. el nombre del corto de prueba), material de vídeo, audio o imagen ajeno, y blobs grandes. Devuelve una lista: archivo o commit, qué hay, gravedad (bloquea / conviene / da igual).
- [ ] **Paso 2:** Pasar al usuario lo que sea suyo de decidir (p. ej. si el nombre del corto de prueba es un cliente real).

### Tarea 2: Arreglos de la auditoría

- [ ] **Paso 1:** Arreglar en los archivos actuales todo lo marcado como «bloquea» o «conviene». Si algo bloqueante solo está en el historial, parar y decidir con el usuario: reescribir el historial o pasar al plan B.
- [ ] **Paso 2:** `pytest -q` en verde.
- [ ] **Paso 3:** Commit «Publicación: limpieza tras la auditoría».

### Tarea 3: Licencia, gitignore, plantillas y test de publicación

**Files:**
- Create: `LICENSE` (GPL-3.0 oficial), `CONTRIBUTING.md`, `.github/ISSUE_TEMPLATE/fallo.yml`, `.github/ISSUE_TEMPLATE/idea.yml`, `.github/ISSUE_TEMPLATE/config.yml`, `tests/test_publicacion.py`
- Modify: `.gitignore` (+ `AGENTS.md`, `.agents/`), `pyproject.toml` (`license = "GPL-3.0-or-later"`)

- [ ] **Paso 1: Tests que fallan** en `tests/test_publicacion.py`:
  - `test_licencia_gpl3`: `LICENSE` existe y contiene "GNU GENERAL PUBLIC LICENSE" y "Version 3".
  - `test_plantillas_yaml_validas`: cada `.github/ISSUE_TEMPLATE/*.yml` se carga con `yaml.safe_load`; `fallo.yml` e `idea.yml` tienen `name`, `description` y `body`; `config.yml` tiene `blank_issues_enabled: false`.
  - `test_enlaces_locales_del_readme_existen`: cada destino relativo de `](...)` y `src="..."` en `README.md` existe en el repositorio (los `http` se ignoran).
  - `test_sin_datos_personales`: ningún archivo de `git ls-files` (texto) contiene `<usuario>`, `C:\Users\`, `C:/Users/` ni `@gmail.com`. Excepciones explícitas en una lista dentro del test, con su motivo.
- [ ] **Paso 2:** `pytest -q tests/test_publicacion.py`: falla.
- [ ] **Paso 3:** Crear los archivos. `fallo.yml`: «¿Qué intentabas hacer?», «¿Qué pasó?», «¿Qué esperabas?», versión (desplegable 1.0.1/otra), equipo (Windows, con o sin NVIDIA), «Adjunta el informe de la app» (dónde se encuentra). `idea.yml`: «¿Qué te gustaría?», «¿Para qué te serviría?». `config.yml`: enlaces a Debates y al formulario (`URL_FORMULARIO` provisional hasta que el usuario la dé). README provisional mínimo para que el test de enlaces pase.
- [ ] **Paso 4:** `pytest -q`: todo en verde.
- [ ] **Paso 5:** Commit.

### Tarea 4: Animaciones de la app

**Files:**
- Create: `scripts/grabar_demos.py`, `tests/test_grabar_demos.py`, `docs/imagenes/*.gif`

**Interfaces:**
- Produces: `video_a_gif(origen: Path, destino: Path, ancho: int = 960, fps: int = 12) -> Path`, que usa ffmpeg con palettegen/paletteuse.

- [ ] **Paso 1: Test que falla** `test_video_a_gif_pesa_poco`: genera con ffmpeg un vídeo `testsrc` de 3 s a 1200×800, lo convierte y comprueba que el GIF existe, dura unos 3 s (ffprobe) y pesa menos de 3 MB.
- [ ] **Paso 2:** Verlo fallar, implementar y verlo pasar.
- [ ] **Paso 3:** Script `grabar_demos.py`: arranca el servidor como `tests/test_interfaz.py`, genera clips de muestra en una carpeta temporal (estilo skill medios-camaras), simula `window.pywebview`, graba con `record_video_dir` cada escena y la pasa a GIF. Escenas: `1-arrastrar.gif`, `2-progreso.gif`, `3-informe.gif`, `4-partes.gif`. Si falta Edge o ffmpeg, mensaje claro y salida con código 1. Si una escena no se puede grabar sin el proceso real, captura PNG fija.
- [ ] **Paso 4:** Ejecutarlo, revisar cada GIF (fotogramas sueltos, no reproducirlo entero) y ajustar los tiempos.
- [ ] **Paso 5:** `pytest -q`, y commit.

### Tarea 5: Portada y prompt del banner

**Files:** Modify `README.md`; Create `docs/imagenes/PROMPT-banner.md`

- [ ] **Paso 1:** README con el orden del diseño: logo + frase; banner (`docs/imagenes/banner.png`; hasta que exista, se muestra el logo); qué hace; GIFs; funciones; requisitos; «Descargar» (enlace a Releases); SmartScreen paso a paso; cómo dar opiniones; estado beta; ejecutar desde el código (`pip install -e .`, `python -m asistente`, `pytest -q`); licencias (GPL-3.0 + ffmpeg, enlazando `licencias/`).
- [ ] **Paso 2:** Prompt del banner para fal.ai (modelo recomendado, 1280×640, referencia al logo y a los colores de `tokens.css`, sin texto dentro de la imagen) y preguntas del formulario de Google.
- [ ] **Paso 3:** `pytest -q` en verde y commit.

### Tarea 6: Revisión independiente y cierre

- [ ] **Paso 1:** Revisor independiente (contexto limpio, modelo más capaz) sobre todos los cambios y los archivos publicados. Lo que encuentre se arregla con su test (rojo → verde).
- [ ] **Paso 2:** Actualizar `docs/ESTADO.md`, commit y push.
- [ ] **Paso 3:** Dar al usuario los pasos exactos: banner en fal.ai, formulario, activar Debates, hacer público el repositorio y crear la Release 1.0.1 normal con «beta» en el título (`/releases/latest` ignora las pre-releases) (con `gh` si lo aprueba).
