# Publicar en GitHub para recibir opiniones — diseño

## Para qué
Que otras personas prueben la app y digan qué falla y qué cambiarían. Hay dos públicos:
- **Montadores**: descargan el instalador, lo usan con su material y cuentan qué pasó.
- **Programadores**: leen el código, abren incidencias y proponen cambios.

El éxito se mide por las opiniones útiles que lleguen, no por las estrellas.

## Objetivos
1. Revisar el repositorio actual (código y los 94 commits) para que no se publique nada delicado.
2. Licencia GPL-3.0.
3. Portada (README) en español, al nivel de los repositorios conocidos.
4. 3 o 4 animaciones cortas (3-4 s) de la app real.
5. Banner de portada hecho con IA (fal.ai). El usuario lo genera con el prompt que se le da.
6. Vías para dar opiniones: plantillas de incidencias, Debates y formulario sin cuenta.
7. Release 1.0.1 «beta» con el instalador .exe.
8. Repositorio público (este paso lo hace el usuario).

## Lo que no se hace
- No se cambia el funcionamiento de la app.
- No se firma el .exe (cuesta dinero): se explica en la portada el aviso de SmartScreen.
- No hay traducción al inglés por ahora.

## Lo que contaría como fracaso
- Publicar una clave, una ruta o un nombre personal, nombres de clientes o proyectos reales,
  o material de vídeo.
- Capturas o animaciones que no muestren la app tal como es. La IA solo se usa para el banner
  decorativo, nunca para retocar capturas.
- Que un montador no sepa por dónde empezar o cómo contar un fallo.

## Enfoques
- **A (elegido): hacer público este repositorio.** Se conserva la historia y se sigue
  trabajando en el mismo sitio. Antes hay una auditoría completa del historial. Si sale algo
  que no se puede limpiar bien, se pasa a B.
- B: repositorio nuevo con un único commit inicial. Es más seguro, pero se pierde la historia
  y habría que mantener dos sitios.

## Decisiones
- Enfoque A y licencia GPL-3.0 (decididos por el usuario).
- **Auditoría** (mi decisión): la hace un revisor independiente con contexto limpio. Busca
  claves y tokens, rutas de usuario (`C:\Users\...`), correos, nombres de clientes o proyectos
  reales (p. ej. el nombre del corto de prueba en docs y tests), material o binarios grandes, y archivos de
  configuración local. Lo que encuentre en los archivos actuales se arregla. Lo que esté solo
  en el historial se valora con el usuario: o se reescribe el historial o se pasa a B.
- **Archivos sin seguimiento** `AGENTS.md` y `.agents/` (mi decisión): se dejan fuera y se
  añaden a `.gitignore`.
- **CLAUDE.md, docs/PLAN.md, ESTADO.md y skills** (mi decisión): se publican, porque explican
  cómo se hizo y son útiles para un programador. Se revisan en la auditoría.
- **Animaciones** (mi decisión): se graban con Playwright sobre la interfaz real, que se sirve
  desde el servidor local, usando un proyecto de demostración con clips generados con ffmpeg
  y nunca material real. Se pasan de vídeo a GIF con ffmpeg (paleta optimizada, menos de
  ~3 MB cada uno) en `docs/imagenes/`. Propuesta: (1) arrastrar la carpeta de la tarjeta,
  (2) progreso con cancelar, (3) informe final, (4) partes y guion. Si una pantalla no se puede
  mostrar sin el proceso real, se usa una captura fija.
- **Banner** (mi decisión): 1280×640 (también vale como imagen social del repositorio). Mesa
  de montaje con modo oscuro y tonos de la marca, con hueco para el logo y el título, que se
  ponen encima después para que el texto quede perfecto. Se entrega el prompt para fal.ai.
- **Portada**: logo y frase; banner; qué hace en tres líneas; animaciones; funciones;
  requisitos (Windows 10/11, NVIDIA opcional); «Descargar» que lleva a Releases; aviso de
  SmartScreen con los pasos; cómo dar opiniones (formulario, incidencias, Debates); estado
  beta; cómo ejecutar desde el código (para programadores); licencias (GPL-3.0 y ffmpeg).
- **Opiniones**: `.github/ISSUE_TEMPLATE/` con formularios en español: «Algo va mal» (qué
  hacías, qué pasó, qué esperabas, versión, equipo/GPU, adjuntar el informe de la app) e
  «Idea o mejora». También `config.yml` con enlaces al formulario y a Debates, y
  `CONTRIBUTING.md` corto. El usuario crea el formulario de Google con las preguntas que se
  le dan y se enlaza.
- **Release**: etiqueta `v1.0.1`, Release normal con «beta» en el título (`/releases/latest` ignora las pre-releases), con el instalador y notas
  sacadas de ESTADO.md. Se crea con `gh` cuando el usuario lo apruebe.

## Lo que hace el usuario (con pasos exactos)
- Generar el banner en fal.ai con el prompt que se le da.
- Crear el formulario de Google.
- Activar Debates y poner el repositorio en público (o aprobar que se haga con `gh`).

## Lo que se deja al programador
Redacción de la portada, el orden exacto de las animaciones y el guion de cada grabación.
