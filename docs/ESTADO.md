# Estado del proyecto

_Última actualización: 2026-11-10 (Fase 1, trabajo nocturno sin visto bueno)_

## Para el autor por la mañana

### Qué ha quedado hecho
- **Fase 1 completa**: app con ventana oscura en español, servidor local privado,
  pantalla "Trae el material" (soltar o elegir carpeta → "Revisar carpeta" con
  progreso y Cancelar → tabla de qué hay), ventana "Acerca de" con versiones y
  licencias, y **primer instalador .exe** con ffmpeg/ffprobe GPL y sus licencias.
- "Revisar carpeta" es el trabajo de prueba: cuenta vídeo, audio, fotos y otros, y
  su tamaño. **Solo lee nombres y tamaños**: no abre, no mueve y no cambia nada.
- 56 pruebas automáticas pasan (lógica, servidor y pantalla con el Edge del PC,
  incluido el recorrido solo con teclado). Revisión de diseño de Hallmark: limpia.
- La build entera se hace con un solo comando (`scripts\build.ps1`) y comprueba el
  .exe antes de crear el instalador.

### Dónde está el instalador
`C:\dev\asistente-montaje-v2\dist\instalador\AsistenteMontaje-0.1.0-instalador.exe`
(65 MB; instalada ocupa unos 212 MB). Al lado, la carpeta `codigo-fuente-ffmpeg\`:
**si pasas el instalador a alguien, pásale también esa carpeta** (lo exige la GPL).

### Cómo instalarlo y probarlo
1. Abre la carpeta `C:\dev\asistente-montaje-v2\dist\instalador\`.
2. Doble clic en `AsistenteMontaje-0.1.0-instalador.exe`.
3. Si sale "Windows protegió su PC": pulsa **Más información** → **Ejecutar de todas
   formas** (pasa porque el instalador no está firmado).
4. Sigue el asistente (no pide permisos de administrador). Marca "Abrir Asistente de
   montaje" al final.
5. Comprueba que se abre una ventana oscura con el título "Trae el material".
6. **Arrastra una carpeta** (por ejemplo, una copia de una tarjeta o cualquier carpeta
   con vídeos) desde el Explorador de Windows y suéltala encima de la ventana.
   Debe aparecer "Carpeta elegida" con su nombre y su ruta.
7. Pulsa **Revisar carpeta**. Debe verse la barra de progreso y, al terminar, la tabla
   con Vídeo, Audio, Fotos, Otros y el Total.
8. Prueba **Cancelar** con una carpeta grande (o pulsa Esc mientras revisa): debe
   decir "Cancelado. No se ha cambiado nada."
9. Pulsa **Elegir carpeta…**: debe abrirse el selector de carpetas de Windows.
10. Arrastra **un archivo** suelto (no una carpeta): debe decir "Eso es un archivo, no
    una carpeta…".
11. Pulsa **Acerca de**: debe mostrar la versión 0.1.0, ffmpeg y ffprobe con su
    versión (no "No encontrado") y la lista de licencias. Esc lo cierra.
12. Prueba solo con teclado: Tab recorre "Saltar al contenido", "Acerca de", "Elegir
    carpeta…"; Enter los activa.
13. Si puedes, repite los pasos 1–7 en el PC de un compañero.
14. Para desinstalar: Configuración de Windows → Aplicaciones → "Asistente de montaje".

### Qué tienes que comprobar tú (yo no he podido)
- **Arrastrar una carpeta de verdad desde el Explorador** (paso 6). Es lo único que
  no se puede automatizar: he probado la ventana real y todo lo que pasa *después*
  de soltar, pero no el gesto de arrastrar del propio Windows. Si al soltar sale
  "No he podido leer la ruta de lo que has soltado", apúntalo: es el aviso del
  plan B (cambiar el marco a Qt, PLAN.md §2).
- Que el instalador funcione en tu PC (no lo he instalado aquí: instalaría fuera de
  la carpeta del proyecto, y me pediste no tocar nada fuera).
- Que nada se ve mal en tu pantalla (la pantalla del PC estaba bloqueada y no he
  podido ver la ventana real; sí he visto la página en Edge, que es el mismo motor).
- El registro de la app está en `%APPDATA%\AsistenteMontajeV2\registro.log` por si
  algo falla.

## Decisiones tomadas sin ti
- **Carpeta de datos `AsistenteMontajeV2`**: la v1 ya usa `%APPDATA%\AsistenteMontaje`
  (con ajustes, modelos y CUDA). Así la v2 nunca la toca. Una prueba mía llegó a crear
  ahí un `registro.log` nuevo (solo eso, de 480 bytes); lo borré y no toqué nada más.
- **Fuente del sistema (Segoe UI)** en vez de Mona Sans del tema: la app va sin
  conexión y así no hay que descargar ni empaquetar fuentes.
- **Tema de Hallmark "Midnight"** (azul noche, un solo acento azul claro): es el que
  mejor encaja con una herramienta de vídeo en modo oscuro.
- **ffmpeg BtbN 9.0.2 "gpl-shared"** en vez del estático: ffmpeg y ffprobe comparten
  las DLL y la descarga baja de 195 a 86 MB. Tiene libx264, libx265, NVENC, Quick Sync y AMF.
- **Copia del código fuente de ffmpeg** (y de los scripts de BtbN que fijan cada
  biblioteca) junto al instalador. **Decisión tuya pendiente:** la revisión final
  señala que, para cumplir la GPL del todo, faltaría o bien guardar también el código
  de x264/x265 y demás bibliotecas, o bien poner en el aviso a quién pedirlo (un
  correo o nombre concreto). Mientras solo lo uséis tú y compañeros cercanos no es
  urgente; antes de repartirlo más, dime cuál prefieres.
- **Seguridad del servidor local**: además de la clave de sesión, solo acepta
  peticiones dirigidas a `127.0.0.1` (lo pidió la revisión final).
- **Inno Setup portátil** (paquete NuGet `Tools.InnoSetup` 6.7.3 de V. Slavik) dentro
  de `.herramientas\`: no hay que instalar nada en el sistema.
- **Sin exiftool todavía**: no hace falta hasta leer metadatos (Fase 2/3).
- **Si falta WebView2**, el instalador avisa y ofrece abrir la página de Microsoft, en
  vez de instalarlo él solo (no descarga nada por su cuenta).
- **Trabajos en hilos** en esta fase, con cancelar cooperativo. Los procesos aparte
  con límite de tiempo llegan con el motor de pasos (Fase 4).
- **Esc cancela la revisión en marcha** (regla de la skill de accesibilidad). Como
  solo lee, cancelar por error no hace daño.
- **Sin icono propio** de momento (usa el de Python/Windows). Cuando quieras, dame
  uno o lo diseño.
- Las pruebas de la pantalla usan el **Edge del sistema** (mismo motor que la ventana),
  así no se descarga ningún navegador.

## Hecho (fases anteriores)
- **Fase A** — skills instaladas en `.claude/skills/`.
- **Fase B** — skills propias a partir de la v1 (`medios-camaras`, `transcripcion`,
  `premiere-xml`, `empaquetado-windows`, `accesibilidad`) y `docs/v1-lecciones.md`.
- **Fase C** — plan aprobado en `docs/PLAN.md`.
- **Fase 1** — esqueleto e instalador (arriba). Plan detallado en `docs/PLAN.md`.

## Cómo se trabaja con el código
- Entorno: `.venv` (Python 3.12, creado con uv). Cachés y herramientas en
  `.herramientas\` (no va a git).
- Tests: `.venv\Scripts\python -m pytest -q`.
- Instalador: `powershell -ExecutionPolicy Bypass -File scripts\build.ps1`.
- Probar la ventana real sin arrastrar a mano: `.venv\Scripts\python scripts\prueba_ventana.py`.

## Decisiones tomadas (con visto bueno)
- No se instala frontend-design: el diseño se hace con Hallmark.
- Hallmark: NO usar su generación de imágenes (`imagegen.mjs`) ni su hook de edición
  (`install-hook.mjs`) salvo que el usuario lo pida.
- ffmpeg GPL como programa aparte; libx264/libx265 por CPU para todos.
- Ventana con pywebview (WebView2) + servidor local + interfaz HTML sin framework;
  plan B PySide6/QtWebEngine si falla el arrastre de carpetas.
- Entran: sincronizar por sonido, beats/BPM, montaje por texto, quitar silencios, notas
  buena/mala, parte de script, SRT de la pieza final con glosario. Fuera: .srt por clip
  y agrupar tomas repetidas.

## Problemas abiertos
- Arrastre real de carpetas desde el Explorador: pendiente de tu prueba (arriba).
- Detalles menores de la revisión final, aplazados (ninguno rompe nada hoy):
  un bucle de "unión" NTFS en una tarjeta tumbaría la revisión entera en vez de
  anotarlo; rutas escritas a mano relativas (`.` o `D:`) no se rechazan; si el
  servidor interno no arranca, la ventana sale en blanco sin aviso; al soltar varias
  carpetas se usa la primera sin decirlo; los trabajos terminados no se borran de
  memoria; el instalador no limpia archivos viejos al actualizar; un aviso de error
  puede leerse dos veces con lector de pantalla; quedan algunos px sueltos en el CSS.
  Propuesta: arreglarlos al empezar la Fase 2 (son pequeños).
- XML: el prototipo de la v1 nunca se comprobó en Premiere (colores de marcador y
  subclip sin confirmar). Se resuelve en la Fase 2.
- Barrido: pendiente el aviso "Borroso o barrido" (Fase 7).

## Siguiente paso concreto
Cuando des el visto bueno a la Fase 1 (y al arrastre): **Fase 2 — XML cuanto antes**,
empezando por su plan detallado a partir de `docs/PLAN.md`.
