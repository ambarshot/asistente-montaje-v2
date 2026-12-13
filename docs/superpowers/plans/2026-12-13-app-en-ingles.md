# La app en inglés (y lista para más idiomas) — plan para Codex

> **Para quien lo ejecute (Codex u otro agente):** lee antes `AGENTS.md`/`CLAUDE.md` (reglas del
> proyecto) y `docs/ESTADO.md`. Trabaja en la rama `main`, tarea a tarea, con TDD (test rojo →
> verde) y `pytest -q` al acabar cada tarea. Un commit por tarea. No hagas push: el autor revisa
> primero. Al terminar, la revisión final la hace un revisor independiente (regla del proyecto).

**Objetivo:** que el usuario elija **Español / English** en la app y todo lo que ve y todo lo que
la app crea (carpetas, informes, XML, plantillas) salga en ese idioma. Preparado para añadir más
idiomas solo con un archivo de textos nuevo.

**Arquitectura:** un archivo de textos por idioma (`src/asistente/idiomas/es.json`, `en.json`) con
claves (`"copia.verificando": "Verificando {n} archivos…"`). Una función `t(clave, **datos)` en
`src/asistente/idiomas/__init__.py` para Python, y otra `t()` en `src/asistente/web/i18n.js` para la
interfaz, que recibe el diccionario del servidor (`/api/textos`). El idioma se guarda donde se
guardan hoy los ajustes (mirar `perfiles.py` / `rutas.py`); por defecto, el del Windows (español si
el sistema está en español, si no inglés).

## Reglas que no se pueden romper

- **Nunca modificar, mover ni renombrar material ni proyectos ya creados.** Un proyecto creado en
  español sigue con sus carpetas en español aunque se cambie el idioma: el idioma de las carpetas
  se guarda en el proyecto al crearlo y se respeta siempre después.
- **Leer siempre en los dos idiomas:** el parte de script (columnas, «buena/mala», etc.), las
  plantillas y los proyectos antiguos deben seguir funcionando con encabezados en español aunque
  la app esté en inglés, y aceptar también los encabezados en inglés (`parte.py`, `cruce_parte.py`,
  `notas.py`, `plantilla_parte.py`).
- Los tests actuales que comprueban textos en español **no se borran**: se fijan al idioma `es`
  (fixture) y se añade el mismo caso en `en` donde tenga sentido.
- Todo local, sin conexión: la traducción la hace el agente al escribir `en.json`, no un servicio.
- CSS solo con tokens de Hallmark; accesibilidad intacta (`lang` del `<html>` cambia con el idioma,
  textos de `aria-label` también traducidos).

## Tareas

### 1. Base de idiomas
- Crear `idiomas/__init__.py` con `t(clave, **datos) -> str`, `idioma_actual()`, `cambiar_idioma(codigo)`
  e `idiomas_disponibles()`. Clave que falta en `en` → cae a `es`; clave que falta en ambos →
  devuelve la clave (y un test lo detecta).
- Test: todas las claves de `es.json` existen en `en.json` y viceversa; los `{huecos}` coinciden.
- Test: idioma por defecto según el sistema; el elegido se guarda y se recupera.

### 2. Interfaz (web)
- `src/asistente/web/index.html` y los `.js` (`app.js`, `partes.js`, `preparar.js`, `proyecto.js`):
  sacar todos los textos visibles, `title`, `placeholder` y `aria-*` a claves.
- Selector de idioma en la pantalla de ajustes (o «Acerca de», `acerca.py`), con teclado.
- Test (Playwright, como `tests/` ya hace con webapp-testing): con `en`, ninguna palabra con tildes
  ni «ñ» visible en cada pantalla; el `lang` del documento es `en`.

### 3. Mensajes de Python
- Avisos, errores, progreso y textos de los pasos (`pasos/*.py`, `copia.py`, `importar.py`,
  `comprobar.py`, `analisis.py` (`NOMBRES`), `servidor.py`, `trabajos.py`…).
- Test por módulo con `en` donde ya haya test del mensaje en español.

### 4. Lo que la app crea
- Nombres de carpetas y bins/secuencias: `montaje.py` (`00_Stringouts`, «Todo el material», «Por
  día», «Por cámara», `01_Sincronizado`…), `fechas.py` («Sin fecha fiable»), `documentos.py`,
  `cancion.py`, `proyecto.py` (`Informes`; `XML` y `_asistente` no cambian).
- Informes (`informe.py`), fichas, transcripción `.docx` (`documentos.py`), plantillas de serie
  (`plantillas_serie/*.json`: añadir los nombres en inglés), plantilla del parte y el texto para la
  IA (`plantilla_parte.py`).
- Tests: un proyecto creado en `en` sale con carpetas y XML en inglés; uno creado en `es` y abierto
  con la app en `en` **no cambia ni una carpeta**.

### 5. Instalador y documentación
- `empaquetado/instalador.iss`: añadir inglés a los idiomas del instalador.
- `docs/Guia-de-instalacion.md` → añadir `docs/Installation-guide.md`; README: quitar «coming soon».
- Regenerar el instalador (`scripts\build.ps1`) y subir versión (`src/asistente/__init__.py`).
- Actualizar `docs/ESTADO.md`.

## Hecho cuando
- `pytest -q` sin fallos; el test de claves completas pasa.
- Con la app en inglés no queda ningún texto en español en pantalla, informes ni XML de un proyecto
  nuevo.
- Un proyecto antiguo en español se abre y funciona igual con la app en inglés.
