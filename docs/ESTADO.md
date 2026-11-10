# Estado del proyecto

_Última actualización: 2026-11-10 (Fase 2 terminada; falta la prueba real en Premiere y DaVinci)_

## Fase 2 — XML cuanto antes: qué hay
- Botón **Crear XML** tras elegir carpeta: lee la carpeta con ffprobe (sin copiar ni
  tocar nada) y escribe dos archivos: **XML FCP7** (Premiere y DaVinci) y **FCPXML 1.10**
  (Final Cut y DaVinci). Bins por día de rodaje → cámara, secuencia **Todo el material**
  en orden de rodaje, y botón **Abrir carpeta**.
- Se guardan en `Documentos\Asistente de montaje\XML\` (plan B mientras no haya
  proyectos; en la Fase 3 irán a la subcarpeta `XML` del proyecto). Nunca dentro del
  material y nunca se sobrescribe un XML anterior (añade " (2)").
- Lo raro (archivo roto, vídeo de fps variable…) se apunta en "Cosas raras" y se sigue.
- Las fotos se cuentan pero no entran en el XML. El sonido suelto (grabadora) va a su
  bin, no a la secuencia (la sincronía es la Fase 5).
- Formato de la secuencia: el más repetido; `construir_proyecto` ya acepta el formato
  del perfil (los perfiles llegan en la Fase 4).
- 173 pruebas automáticas pasan. Revisión final de código hecha y arreglada.
- Instalador: `dist\instalador\AsistenteMontaje-0.2.0-instalador.exe`.
- **XML de prueba** (las 9 comprobaciones): `pruebas-xml\Prueba XML — Premiere y DaVinci.xml`
  y `pruebas-xml\Prueba XML — Final Cut y DaVinci.fcpxml`, con sus muestras en
  `pruebas-xml\Prueba XML ñ á º\`. Se regeneran con
  `.venv\Scripts\python scripts\xml_de_prueba.py`.

## Pendiente de el autor: la prueba real (pasos en el último mensaje de la Fase 2)
Importar el XML de prueba en Premiere y en DaVinci y contar el resultado de cada
comprobación; exportar desde Premiere un XML con marcadores de 3 colores y dejarlo en
`pruebas-xml\colores-premiere.xml`. Con eso se apunta lo confirmado en la skill
`premiere-xml` ("Comprobado en editores") y se ajustan los colores de marcador.

### Dudas que resuelve esa prueba
- ¿Qué forma de color de marcador lee Premiere (`<color>`, `<pproColor>` o ninguna)?
- Clips de otros fps en la secuencia (B001 a 29,97 en secuencia a 25): ¿duración correcta?
- ¿Vertical del iPhone se ve de pie? ¿Subclip correcto? ¿DaVinci lee el FCPXML (eventos
  como bins, marcadores de secuencia puestos en el clip)?

## Detalles menores aplazados (revisión final de la Fase 2)
- FCPXML: archivos de solo sonido con duración que no cae en borde de fotograma.
- Extensiones de vídeo poco comunes (.m4v .mpg .webm .3gp .mod .wmv) se ignoran sin aviso.
- Un nombre de archivo con caracteres Unicode "rotos" podría tumbar la escritura del XML.
- El título "Cosas raras (se han saltado…)" no encaja con el aviso de fps variable.
- Si falla el arranque de "Crear XML", el mensaje dice "la revisión".

## Decisiones tomadas sin ti (Fase 1)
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
  biblioteca) junto al instalador. **Decidido por el autor (2026-11-10):** guardar
  también el código fuente de x264, x265 y demás bibliotecas que lleva ffmpeg.
  **Pendiente: hacerlo antes de repartir el instalador fuera del círculo cercano**
  (ampliar `preparar_herramientas.py` para descargar y fijar esos códigos).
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
- **Fase 1** — esqueleto e instalador. Probada por el autor: instala, arrastrar carpeta y
  ventana bien. Arreglados los 8 detalles de su revisión.
- **Fase 2** — XML FCP7 y FCPXML (arriba). Plan en `docs/PLAN.md`.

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
- **GPL completa antes de repartir:** guardar el código fuente de x264/x265 y demás
  bibliotecas de ffmpeg junto al instalador (decisión de el autor, ver arriba).
- XML: pendiente la prueba real en Premiere y DaVinci (colores de marcador, subclip,
  fps mezclados, vertical). Ver arriba.
- Barrido: pendiente el aviso "Borroso o barrido" (Fase 7).

## Siguiente paso concreto
Con el resultado de la prueba de el autor: apuntar lo confirmado en `premiere-xml`,
ajustar colores de marcador si hace falta y empezar la **Fase 3 — Importar de verdad**
con su plan detallado.
