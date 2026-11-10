# Estado del proyecto

_Última actualización: 2026-11-10 (Fase 2 CERRADA con el visto bueno de el autor)_

## Fase 2 — XML cuanto antes: qué hay
- Botón **Crear XML** tras elegir carpeta: lee la carpeta con ffprobe (sin copiar ni
  tocar nada) y escribe dos archivos: **XML FCP7** (Premiere y DaVinci) y **FCPXML 1.10**
  (Final Cut y DaVinci). Bins por día de rodaje → cámara, secuencia **Todo el material**
  en orden de rodaje, y botón **Abrir carpeta**.
- Se guardan en `Documentos\Asistente de montaje\XML\` (plan B mientras no haya
  proyectos; en la Fase 3 irán a la subcarpeta `XML` del proyecto). Nunca dentro del
  material y nunca se sobrescribe un XML anterior (añade " (2)").
- **Formatos de vídeo que se leen:** MP4, MOV, M4V, MXF, MTS/M2TS (AVCHD), MPG, 3GP, AVI,
  MKV y otros menos comunes (probados con archivos reales: MTS, MXF, MPG, 3GP, M4V).
- **Nada se salta en silencio:** lo que no se puede leer y lo que no es vídeo ni sonido
  sale en "Cosas a revisar" (lo segundo, en una línea agrupada por tipo de archivo).
- Las fotos se cuentan pero no entran en el XML. El sonido suelto (grabadora) va a su
  bin, no a la secuencia (la sincronía es la Fase 5).
- Formato de la secuencia: el más repetido; `construir_proyecto` ya acepta el formato
  del perfil (los perfiles llegan en la Fase 4).
- Marcadores con los colores reales de Premiere: rojo y azul; el verde va sin color.
- 195 pruebas automáticas pasan. Instalador: `dist\instalador\AsistenteMontaje-0.2.0-instalador.exe`.

## Probado por el autor
- **Premiere 27.0:** el XML (forma nueva, "como lo exporta Premiere") importa sin error:
  una sola "Todo el material", clips en orden de rodaje, sonido en A1, marcadores
  verde/rojo/azul, subclip, bins con ñ, fps mezclados y timecode.
- **Premiere 26.3:** rechazaba el XML con la forma antigua ("El proyecto parece dañado").
  No se pudo acotar la causa (se actualizó a la 27.0 antes). La forma nueva no se ha
  probado en 26.x.

## Fallo conocido: vídeo vertical de móvil sale tumbado en Premiere
El mismo vídeo, importado directo en Premiere se ve de pie; importado por nuestro XML se
ve tumbado. Decisión de el autor: se deja así y se gira a mano. La app avisa en "Cosas a
revisar" de cada clip con giro. **Falta** una referencia exportada por Premiere con el
vídeo importado directo (la que se intentó salió del clip importado por XML y no vale).
Se revisará con material real de móvil. Detalle en la skill `premiere-xml`.

## Pendiente de probar
1. **Premiere 26.x** (PC del instituto o de un compañero): importar, cada uno en un
   proyecto nuevo, `C:\prueba\1-un-clip.xml` … `7-completo.xml` (y `A`, `B` si falla el 1).
   Si alguno falla, probar también `0-formato-antiguo-rechazado-por-26.3.xml` y apuntar el
   primero que falla. Se regeneran con `.venv\Scripts\python scripts\xml_diagnostico.py`.
2. **DaVinci Resolve:** sin probar (ni el .xml ni el .fcpxml).
3. **Vídeo vertical** con material real de móvil (ver fallo conocido).
Lo que se confirme se apunta en la skill `premiere-xml` → "Comprobado en editores".

## Detalles menores aplazados (revisión final de la Fase 2)
- FCPXML: archivos de solo sonido con duración que no cae en borde de fotograma.
- Un nombre de archivo con caracteres Unicode "rotos" podría tumbar la escritura del XML.
- Audio de más de 2 canales (grabadoras, MXF con varias pistas mono): en la secuencia
  solo entra la primera pista (mono o estéreo). Se tratará en la Fase 5.
- Colores de marcador que faltan (naranja, amarillo…): hay que leerlos de un XML
  exportado por Premiere antes de usarlos (Fase 7).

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
- **Fase 2** — XML FCP7 y FCPXML (arriba). Cerrada el 2026-11-10. Plan en `docs/PLAN.md`.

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
- XML: vídeo vertical de móvil tumbado en Premiere (fallo conocido); Premiere 26.x y
  DaVinci sin probar (arriba).
- Barrido: pendiente el aviso "Borroso o barrido" (Fase 7).

## Siguiente paso concreto
**Fase 3 — Importar de verdad** (proyecto, tarjetas por marca, copia verificada,
clasificación, informe, reanudar), empezando por su plan detallado. Recordar: los XML
pasan a guardarse en la subcarpeta `XML` del proyecto.
