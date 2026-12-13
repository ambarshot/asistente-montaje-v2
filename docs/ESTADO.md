# Estado del proyecto

_Última actualización: 2026-12-13 (Mise 1.1.0: nuevo nombre y app en español e inglés, publicada)._

## Nuevo nombre: Mise (1.1.0)

- La app se llama **Mise** (de *mise en place*). Repositorio: `ambarshot/mise-video` (GitHub redirige el
  antiguo). Instalador `Mise-<versión>-setup.exe`, `Mise.exe`.
- **No cambian** (para no perder nada al actualizar): la carpeta de datos `%APPDATA%\AsistenteMontajeV2`,
  el AppId del instalador y el AppUserModelID `Ambarshot.AsistenteMontaje.2`. Al actualizar desde la 1.0,
  el instalador quita el `AsistenteMontaje.exe` viejo y sus accesos directos.
- **Probado por el autor (2026-12-14):** instalada encima de la 1.0.1. Solo queda «Mise» en Inicio, escritorio
  y Aplicaciones; los proyectos antiguos se abren igual; el cambio de idioma funciona.
- Las animaciones del README son de la 1.0 (cabecera con el nombre antiguo): regrabarlas con
  `tests/grabar_demos.py` cuando haga falta.

## App en español e inglés (1.1.0)

- Hecha por Codex con el plan `docs/superpowers/plans/2026-12-13-app-en-ingles.md`; revisión independiente
  con 12 hallazgos, todos arreglados con test (`tests/test_revision_idiomas.py`).

- «Acerca de» permite elegir idioma con el teclado. La app recuerda la elección. La primera vez usa el idioma de Windows, con inglés como alternativa si no está disponible.
- Los proyectos nuevos usan el idioma elegido para sus carpetas. Los anteriores se abren con sus nombres originales. Los partes y las hojas de visionado se leen en ambos idiomas.
- Interfaz, mensajes, informes, XML, plantillas de serie, transcripciones e instalador disponibles en los dos idiomas. [Guía en español](Guia-de-instalacion.md) y [guía en inglés](Installation-guide.md).
- La revisión independiente comprobó la compatibilidad con plantillas previas y detectó problemas de lectura en rutas de red y tras cierres bruscos. Se corrigieron con pruebas de regresión. Las rutas de red se simulan en las pruebas.
- Para regenerar el instalador con las herramientas guardadas, ejecuta `scripts\build.ps1 -SinInternet`.

## Publicación en GitHub (2026-12-13)
Hecho: licencia GPL-3.0, README con 4 animaciones (`tests/grabar_demos.py` las vuelve a grabar),
CONTRIBUTING, plantillas de fallo/idea, licencias de todas las dependencias en el instalador
(`scripts/licencias.py`, aviso LGPL de PyAV), nombres reales de rodajes cambiados por inventados,
nombre del autor y correo quitados (también del historial, reescrito con git-filter-repo; copia del
historial antiguo en `C:\dev\asistente-montaje-v2-respaldo-antes-de-publicar.bundle`).
`tests/test_publicacion.py` vigila que no vuelvan datos personales. Instalador 1.0.1 regenerado.

**Pendiente (manual, del autor):**
1. ~~Portada~~: hecha (`docs/imagenes/portada.jpg`, fondo de Krea 3 + logo y título; el original de 5 MB `banner.png` no se sube).
2. ~~Formulario de opiniones~~: hecho (Google Forms, enlazado en README y `config.yml`).
3. ~~Debates y etiquetas~~: hecho.
4. ~~Público y Release v1.0.1~~: hecho (2026-12-13).
5. Borrar `C:\Rodajes` (rodaje inventado de las animaciones).

## 1.0.1 — arreglos tras probar la 1.0.0 con Faro (2026-12-09)
1. **Secuencias numeradas** en el orden del montaje: bin `00_Stringouts` (Todo el material, Por día,
   Por cámara), `01_Sincronizado` / `01_Multicámara` / `01_Videoclip — …`, `02_Selects`,
   `03_Assembly`, `99_Sin sincronizar`. Nombres en `montaje.py`.
2. **Multicámara** solo si algún grupo tiene vídeo de dos cámaras a la vez. En Faro salía porque
   C0363_stabilized contaba como otra cámara («SIN ESTABILIZAR»).
3. **WAV debajo en Selects y Assembly** (`sonido_debajo.py`). Causa: el Assembly solo ponía el WAV
   que nombraba el parte y Selects nunca lo hacía. Ahora sale de la sincronía (si el parte nombra
   uno del mismo grupo, manda ese).
4. **Derivados** (`_stabilized`, `_edit`, `_v2`, `copia`…): cámara y fecha de su original; sin
   original y sin datos de cámara → «Cámara desconocida» + aviso (`camaras.py`).
5. **Fechas**: no era UTC. La Zoom sin fecha puesta graba 01/01/2008 00:19 y la regla «antes de las
   5:00 cuenta como el día anterior» la llevaba a 2007-12-31. Revisado el resto: las fechas de
   cámara se pasan a hora local (las Sony traen UTC de verdad y se convierten bien); informes y
   nombres usan la hora del PC. La única hora desplazada era el marcador «Grupo N — HH:MM» de la
   secuencia sincronizada, que cogía la hora de la grabadora: ahora la del vídeo. Fechas de 2008 o
   antes, o un sonido a más de 60 días de los vídeos → carpeta «Sin fecha fiable» + aviso
   (`fechas.py`). Decisión: «Sin fecha fiable» y no «el día de los vídeos con los que sincroniza»,
   porque al copiar todavía no se ha sincronizado y no quiero adivinar.
6. **Proxies** `C0298_Proxy.mov`: «_Proxy» es el sufijo que pone el propio Premiere, y según los
   foros «Adjuntar proxies» los reconoce todos de una vez (con «Nombre de archivo» marcado y la
   extensión desmarcada). Sin probar en tu Premiere: es la prueba 9 de la lista. Si se rompe, volver
   al nombre igual al clip es cambiar una línea (`pasos/proxies.py`, `SUFIJO`). Los proxies ya
   hechos con el nombre antiguo se quedan como están.
7. **Prompt para la IA**: pide un ARCHIVO .xlsx descargable (hoja «Parte», columnas exactas, sin
   código); si no puede, CSV con «;» en un único bloque. Nuevo cuadro «O pega aquí la tabla…» en
   «Partes y guion»: acepta CSV o tabla markdown, la guarda como «Documentos\Parte pegado.csv» y la
   revisa igual que un archivo.
8. **Instalador**: el AppId ya era fijo desde la 0.3 (en este PC solo hay una entrada). Ahora el
   nombre lleva la versión («Asistente de montaje 1.0.1»), y si encuentra otra instalación con otro
   AppId (por usuario o para todos) pregunta si la desinstala; nunca toca proyectos ni material.
9. **Icono de la barra de tareas**: la 1.0.0 ya llevaba el icono en el .exe y el AppUserModelID.
   Lo más probable es la caché de iconos de Windows (el .exe se llamaba igual y antes llevaba el
   icono de PyInstaller). Ahora el AppUserModelID se fija lo primero, y el instalador avisa a
   Windows de que refresque los iconos.

Revisión independiente de la 1.0.1 (subagente, requesting-code-review). Arreglado, con su test:
- Crítico: con el XML de Sony (número de serie), el estabilizado iba a «Sony ZV-E10 2» → ahora hereda
  también la serie del original y va a la misma carpeta.
- Varios WAV grabados a la vez (H4n en 4CH, Zoom H5/H6/F) se pisaban en una pista de Selects/Assembly
  → ahora van en «Sonido», «Sonido (2)»…
- Al pegar la respuesta entera de la IA, la frase final («¿algo más?») salía como fila → se ignora.
- Instalador: en modo silencioso nunca desinstala otra sin preguntar, y solo ofrece quitar una
  instalación si en su carpeta está nuestro .exe.
- Un solo aviso para todos los archivos sin fecha fiable (no 40 iguales); sin aviso falso al rehacer
  un proxy de la 1.0.0.
Aplazado (poco probable, anotado): el sonido de cámara se apaga en todo el clip aunque el WAV cubra
solo una parte; una cámara con la fecha mal (no 2008) haría parecer dudosa a una grabadora buena;
derivados encadenados («_stabilized_v2») o cuyo original se importó en otra importación van a
«Cámara desconocida»; tabla markdown sin «|» al principio.

## Plan reorganizado (el autor, 2026-12-08)
Versión 1 = Fases 5, 6 (voz), 7 (selects), 8 (visionado, «Partes y guion», assembly) y 11 (instalador
final), encadenadas sin pedir visto bueno de cada plan. Versión 2: Fase 9 (montaje por texto) y 10
(subtítulos). Detalle en `docs/PLAN.md`.

## Fase 6 — Voz: qué hay (instalador 0.6.0, 127 MB)
- Paso **Transcribir** en Preparar (encendido en reel, entrevista y corto): Whisper en este ordenador.
  La primera vez descarga el modelo (con NVIDIA: large-v3, 2,9 GB, y 1,5 GB de librerías; sin NVIDIA:
  medium o small). Lo ya transcrito no se repite (salvo si cambias el idioma).
- `Documentos\Transcripción — <proyecto>.txt` y `.docx`, con el timecode de cada frase.
- Vista **Transcripción** (botón en Preparar): buscar en todo lo dicho y glosario de nombres propios;
  cambiar el glosario corrige al momento, sin volver a transcribir.
- Prueba real (entrevista, RTX 3060): 4 clips, 368 frases, 167 s contando las descargas. Texto bueno.
  Los timecodes tipo «00:00:20:45» son correctos: esos vídeos van a 50 fps.

**Decisiones (tomadas sin ti):**
1. Se transcriben cámara y grabadora (salen las dos en el documento): mejor que adivinar cuál vale.
2. Al cambiar el idioma se repite la transcripción; al cambiar de modelo, no (si no, pasar al
   procesador por un fallo de la gráfica lo repetiría todo).
3. Glosario de 500 términos como mucho, de 80 letras: uno enorme pegado por error tardaría minutos.

**Revisión independiente (subagente):** sin críticos. Arreglados con su test (rojo → verde):
1. Un fallo pasajero de ffmpeg (disco lleno, tiempo) dejaba el clip como «sin voz» para siempre.
2. Un clip que fallaba paraba todo el paso; si la gráfica fallaba al transcribir (p. ej. sin memoria
   con DaVinci abierto) no pasaba al procesador. Ahora: se anota, se pasa al procesador y se sigue.
3. No había progreso dentro de un clip largo (ahora dice el %).
4. Un modelo o unas librerías descargadas a medias contaban como listas para siempre.
5. Con el Word de la transcripción abierto, el paso «fallaba» y el glosario decía que no se guardó.
   Ahora avisa «Cierra … en Word: lo pondré al día la próxima vez».
6. Cambiar el idioma no volvía a transcribir.
Menores arreglados: término quitado del glosario seguía como «repasado»; «Se dice 500 veces» → «500 o
más»; GB con coma; `--comprobar` carga de verdad el filtro de voz. **Aplazados:** deshacer una
corrección cuya palabra ya no está se olvida sin avisar; filtro «www/youtube» heredado de la v1;
cancelar mientras carga el modelo puede tardar 1–2 minutos.

## Fase 11 — Instalador final (terminada, instalador 1.0.0)
- **GPL completa** (lo que decidiste el 2026-11-10): `scripts\fuentes_gpl.py` lee la receta de
  BtbN que ya estaba fijada, saca las bibliotecas que entran en nuestro ffmpeg (win64,
  gpl-shared, 9.0) con su commit o revisión exactos y baja cada código fuente una vez a
  `.herramientas\fuentes-gpl\`. La lista (origen, versión y huella) va en
  `empaquetado\fuentes-gpl.json`. La build los copia a
  `dist\instalador\codigo-fuente-ffmpeg\bibliotecas\` y **se para si falta alguno**.
  Lame y Xvid están en Subversion: se bajan por WebDAV, sin instalar svn.
- **Revisión independiente (2026-12-08), arreglado con su test:**
  1. **Grave:** faltaba código dentro de algunas bibliotecas: submódulos (openssl, zimg, libjxl,
     libplacebo, mbedtls, glib), las dependencias de shaderc, el subproyecto de glib, las de
     Rust de librsvg y rav1e, y el modelo de voz de libopus. Ahora se bajan y quedan dentro (11
     archivos «-completo»), 108 en total, 1,7 GB. La lectura de la receta es estricta: si BtbN
     añade un paso que no entiendo, se para en vez de callarse.
  2. Si cambia la receta de ffmpeg y no se vuelve a bajar el código fuente, la build se para.
  3. «Imagen buena, audio malo» ya no cuenta como mala en ningún sitio:
     - en el bin sale en azul como «Imagen buena, audio malo (parte)»;
     - entra en «Selects» según su análisis;
     - Visionado la muestra así.
     Una toma buena con audio malo lleva el aviso en el Assembly.
  4. La copia junto al instalador se comprueba (una copia cortada se repite) y se quitan las viejas.
  5. Guía: el Assembly lleva las tomas buenas de cada plano, con su sonido si se sincronizó; «la
     app no manda nada a ninguna IA» (Whisper funciona en tu equipo).
- **Guía para tus compañeros:** `docs\Guia-de-instalacion.md`. La build la deja junto al instalador
  como «Cómo instalar y usar.txt»: requisitos, SmartScreen, primer proyecto, parte de script,
  dónde queda todo y qué hacer si algo falla.
- **Para repartir el instalador**, pasa la carpeta `dist\instalador\` entera: el .exe, la guía y
  `codigo-fuente-ffmpeg` (o guárdala tú y entrégala a quien la pida, durante 3 años).
- **Logo (2026-12-09):** `assets/logo.svg` (tuyo). `scripts/icono.py` dibuja `assets/logo.ico`
  (16, 32, 48, 64, 128 y 256 px) sin instalar nada. Va en el .exe, el instalador, la ventana y
  la barra de tareas, y en la cabecera de la app a 28 px.
  - **A 16 px se usa `assets/logo-pequeno.svg`:** en el original el corte (5 de 100) queda como un
    píxel pardo y no se ve. La versión pequeña tiene el corte más ancho y alineado a los
    píxeles, así que queda una columna limpia de fondo. A 32 px y más se ve bien el original.
    Hay un test que lo comprueba.
  - **Colores:** el azul claro del logo es casi igual que el acento de Hallmark (diferencia
    invisible), así que la cabecera usa el acento. El fondo y el naranja son tokens nuevos
    (`--color-marca-fondo`, `--color-marca-naranja`).
  - La guía «Cómo instalar y usar» es solo texto (.txt), así que no lleva el logo.
- **Perfiles:** repasados con lo visto en el material real; sin cambios. Encajan: transcribir
  donde se habla (corto, entrevista, reel), ritmo en videoclip y reel, proxies salvo en
  entrevista, y analizar en todos (nunca bloquea el XML).
- **Accesibilidad:** repaso de todas las pantallas. Todos los controles tienen nombre, el foco
  se ve, los avisos se leen en voz alta, las tablas tienen cabeceras y cada pantalla tiene su
  título. Las 40 pruebas de teclado están en verde y sloplint da 0 fallos.

## Fase 7 — Análisis y selects (terminada, instalador 0.7.0)
- Paso **Analizar y Selects** (encendido en todos): mide cada clip (imagen a 5 muestras/s y sonido),
  avisos como marcadores (rojo: desenfocado, borroso, movida, sub/sobreexpuesto, saturado, silencio;
  azul: barrido) y una nota 0–100 por tramo con su porqué. Secuencia **«Selects»**: los mejores tramos
  (nota ≥ 70, ajustable en Preparar, 3 por clip como mucho), en orden de rodaje.
- Prueba real: videoclip (35 clips) 66 s; corto (13) 27 s. Repetir con otra nota: al momento.
- **Ajustado con material real** (cada uno con su test): la canción masterizada salía «saturada» de
  principio a fin (ya no se avisa en la canción); la cámara en mano daba decenas de «barridos» (ahora
  exige un movimiento más claro y de 1,5 s, y junta los seguidos); el informe cuenta los repetidos
  («Barrido intencionado: 9 veces») en vez de listarlos.
- **Revisión independiente (2026-12-08): arreglado, cada uno con su test:**
  - «Audio saturado» se medía mezclando a mono (ffmpeg suma los canales): ahora se mide cada canal
    (los dos primeros). Un estéreo limpio y alto ya no sale saturado; un solo canal recortado sí se avisa;
    dos canales en fase opuesta ya no salen como «Silencio». La caché del análisis pasa a la versión 2
    (se vuelve a medir una vez).
  - Medidas guardadas dañadas o imposibles de guardar (disco lleno) ya no paran el paso.
  - Un clip negro, quemado, movido o desenfocado casi entero se queda en 40 como mucho: no entra en
    Selects. Por qué: un solo defecto restaba 25–30 y el tramo seguía llegando a 70.
  - El marcador «Nota N» de cada select caía en el fotograma 0 en Premiere: ahora va en su sitio.
  - Avisos en los WAV de la grabadora (y los beats en la canción, en FCPXML) al ritmo de la secuencia,
    igual en los dos XML; los marcadores no pasan del final del clip.
  - «Silencio» solo se avisa en clips en los que Transcribir encontró voz. Por qué: en recursos y en la
    grabadora el silencio es normal y llenaba Premiere de marcadores rojos.
  - Tramos de menos de 2 s no entran en Selects; con menos de 2 muestras/s (clips de más de 20 min) no se
    juzga «movida» ni «barrido»; la barra avanza dentro de cada clip («Analizando X… (40 %)»); se borran
    los restos `.npz.tmp`.
  - No hecho (decidido): partir los tramos también por los avisos (mejora, no fallo; para la v2) y mover
    los pesos por tipo de trabajo a `perfiles.py` (no cambia nada para el usuario).

## Fase 8 — Visionado, partes y assembly (terminada, instalador 0.8.0)
- Pestaña **«Partes y guion»** (desde Preparar): «Copiar prompt para tu IA» (la app no usa IA: solo
  copia el texto), plantilla en Excel o CSV (se guarda en `Documentos` del proyecto y se abre su
  carpeta), y «Revisar la tabla»: enseña qué ha entendido (clip, sonido, escena, plano, toma, nota,
  dudoso) y lo que no cuadra **antes** de guardar nada; «Usar este parte» lo guarda y deja una copia en
  `Documentos\Partes`.
- Pestaña **«Visionado»**: cada vídeo con lo que dice el parte y tu nota (buena, mala, dudosa) y tu
  comentario, que se guardan al momento. La tuya manda y el parte nunca la pisa. «Abrir en Excel» y
  «Traer las notas de Excel…» para hacerlo en la hoja.
- En el XML: marcadores «Buena (parte)» / «Mala (tuya)»… en cada clip; **«Assembly»** con las tomas
  buenas por escena y plano (si un plano no tiene buena, la última que no sea mala, en rojo) y su WAV
  sincronizado debajo con el sonido de cámara silenciado; «Selects» respeta tus notas.
- Decisiones: 1) **Tres niveles** (cambiado por el autor, 2026-12-08): buena > imagen buena con audio
  malo > mala. En el Assembly gana en cada plano la mejor que haya; si es una de imagen buena con
  audio malo, entra con el marcador rojo «Audio malo: busca sonido de otra toma o un wild» (en
  rodajes reales pasa mucho). Si un plano solo tiene dudosas, gana la de imagen buena: es imagen
  segura. Una nota tuya en Visionado manda sobre esto. 2) Los «dudosos» de filas de clips que no
  están en el proyecto no se avisan (ruido de otras jornadas). 3) El nombre del sonido se casa por sus
  números: «Mono 07» → 080101-007.wav; si hay varios iguales, desempata con la sincronía.
- **Prueba con el parte real** (página 5 de SCRIPT_FARO.pdf, pasada a tabla como lo haría tu IA):
  18 filas; 7 con su clip; 11 de otros clips ignoradas sin error. Cuadra con el LEEME: buenas C0342
  (pl. 24 t. 2) y C0346 (pl. 25 t. 4); C0341 imagen buena y sonido malo; C0343, C0344, C0345 y C0347
  malas; aviso «El parte dice que C0347 tiene el sonido MONO-080101-008 y no está en el material».
  La sincronía por sonido da exactamente las mismas parejas que el parte (C0341→002 … C0346→007).
  Assembly: C0342 + 080101-003.wav y C0346 + 080101-007.wav; el plano 26 queda fuera (solo toma mala).

- **Revisión independiente (2026-12-08): arreglado, cada uno con su test:**
  1. Importar el parte de otra jornada borraba lo de la anterior. Ahora **se añade**; hay un botón
     aparte «Sustituir el parte anterior», que dice cuántos clips perderían sus datos.
  2. Dos filas del mismo clip: se avisa («Las filas 2 y 3 son del mismo clip C0341…») y vale la última.
  3. Tablas que no se leían: con un título encima de la cabecera, con las líneas ``` de la respuesta de
     la IA, CSV guardado por Excel en español, «Texto Unicode» (.txt), celdas combinadas (escena o
     plano), cabeceras «Nº clip / Nº plano», columna «Audio» con el nombre del WAV, «24.0», fechas y
     timecodes que Excel guarda como fecha u hora.
  4. Cruce más prudente: el timecode solo busca en clips del mismo día; «C0012» ya no casa con
     IMG_0012; «080102-002» (otro día) ya no casa con 080101-002; C0001 de dos cámaras usa la columna
     «camara» y, si no la hay, avisa en vez de elegir uno al azar. Si faltan muchos clips en el parte,
     un solo aviso resumido.
  5. Assembly: solo se silencia el sonido de cámara de las tomas con su WAV debajo (antes una toma
     sin WAV quedaba muda). En Final Cut/DaVinci (FCPXML) el sonido silenciado ahora no suena (también
     arregla la Multicámara de la Fase 5). Los avisos del Assembly («plano 26: todas malas», «no hay
     Assembly») llegan al informe.
  6. No se pisa lo que rellenas: la plantilla, si ya existe, se deja; la hoja de visionado, si la has
     tocado en Excel, se crea otra al lado («(2)»). Botón renombrado a «Crear hoja para Excel».
  7. Mensajes claros en vez de errores internos: Excel roto o renombrado, plantilla abierta en Excel.
     Si al traer la hoja se borran notas tuyas, se avisa. Reimportar el mismo parte no crea copias.

## Fase 5 — Sonido y ritmo: qué hay (instalador 0.5.0)
- Pasos nuevos en Preparar: **Sincronizar por sonido** (canción en videoclip; grabadora y cámaras
  entre sí en el resto) y **Beats de la canción** (marcadores verde/azul, ajustes mitad/doble,
  desplazar, cada cuántos). Secuencias «Videoclip — <canción>», «Multicámara», «Sincronizado» y
  «Sin sincronizar», con el audio de más de 2 canales entero. Informe con lo que quedó fuera y dónde iría.
- `scripts\probar_material_real.py <carpeta> <destino>`: pasa cada caso por la app (sin copiar ni tocar
  nada) e imprime solo números. Resultados en `C:\prueba\pruebas-app\` (un proyecto por caso).

## Prueba con material real (Fase 5 T12, 2026-12-08) — `C:\prueba\brutos-reales`
**No había ningún LEEME.txt** (busqué en `C:\prueba` y subcarpetas): no he podido comparar con la
respuesta correcta. Lo que ha decidido la app, para que lo compruebes:
1. **Videoclip** (34 tomas + canción): canción «tema demo_cancion.mp4», 95 BPM (ritmo poco claro:
   confianza 30 %), 221 marcadores. **Colocadas 11** (todas las tomas largas, al 100 %).
   **Fuera 15** tomas cortas (3–10 s, entre las 21:39 y las 22:09) con poca seguridad; 6 de ellas
   (MVI_4552, 4553, 4555, 4556, 4560, 4561) apuntan a ≈ 00:02:21 de la canción: compruébalo.
   **8 de menos de 3 s** (MVI_4540, 4541, 4547, 4562, 4563, 4565, 4566, 4567): no se comparan.
2. **Evento multicámara**: las 9 tomas de las 2 cámaras colocadas contra la grabadora
   (R_20261010-173950.wav, casi 3 h), un solo grupo; la primera cámara entra en 02:23:58:00.
3. **Entrevista**: las 3 tomas colocadas contra ENTREVISTA_LUCIA.wav (00:00, 04:35, 09:01).
4. **No deben sincronizar**: nada colocado (bien). El .prproj sale en «Cosas a revisar».
5. **Móvil**: nada colocado; IMG_4971 sin sonido; los 3 clips de fps variable convertidos.
6. **Otros** (Word y PNG): no hay vídeo; no se prepara nada (bien).
7. **Cortometraje**: 6 tomas colocadas cada una con su WAV de la grabadora; **C0347 queda fuera**
   (no coincide con nada: parece que no tiene WAV).

Arreglado con lo encontrado (cada uno con su test): grabadora y cámara en la misma carpeta no se
comparaban; los clips de menos de 3 s decían «no tiene sonido».

### Comparación con el LEEME (2026-12-08, ya guardado)
Repetida solo la sincronía (reutiliza lo escuchado, sin transcribir). Original intacto.
- **Videoclip — cuadra.** Las 11 colocadas, al 100 %. Las otras 23 quedan en «Sin sincronizar», como
  pide el LEEME para los recursos: 15 con seguridad entre 24 y 49 % (ruido, no canción) y 8 de menos
  de 3 s. Ninguna se queda en tierra de nadie salvo **MVI_4553** («creo que sé dónde va», 45 %): es
  la única que conviene mirar. Tomas a mitad de canción (el LEEME no lo sabe): la app colocó
  MVI_4571 en 01:53 y el resto al principio.
- **Batallas — cuadra.** 9 de 9 contra la grabadora en un grupo, así que las dos cámaras quedan
  sincronizadas entre sí. Lo confirmas tú en Premiere.
- **Entrevista — cuadra.** 3 de 3, cada una en su punto.
- **No deben sincronizar — cuadra.** Nada colocado; el .prproj va a «revisar» y sale en el informe.
- **Móvil — cuadra.** Nada se sincroniza (el LEEME no lo pide), y los 3 Android se convierten a fps
  fijos. Que salgan de pie solo se ve en Premiere.
- **Otros — no cuadraba del todo.** **`roto.mp4` no está en la carpeta** (el LEEME lo cita). Lo probé
  con un archivo roto mío en otra carpeta: sale en «Cosas a revisar» y la app sigue. Fallo
  encontrado y arreglado, con su test: con «usar el material donde está» decía «lo copio a la carpeta
  de revisar», y en ese modo no se copia nada. El Word y la imagen se reconocen como documento y
  foto. En ese modo se quedan donde están; si copias, van a sus carpetas.
- **Corto — cuadra a medias.** Los 6 con su WAV y C0347 fuera. El LEEME pide **avisar de que falta
  080101-008**: sin el parte la app no puede saber que existe. Queda para la Fase 8, que cruza el
  parte con el material.

## Revisión independiente de la Fase 5 (subagente, 2026-12-08)
Sin críticos. Arreglados con su test (rojo → verde):
1. Una toma de grabadora por pistas sin cámara formaba un «grupo» de solo audio en la Multicámara.
2. Un clip se comparaba con cada archivo por micro de la misma toma (lento con grabaciones largas).
3. El informe nombraba «Sin sincronizar» aunque no existiera; ahora, si no encaja nada, lo dice.
4. Un fallo pasajero de ffmpeg quedaba guardado como «sin sonido» para siempre.
**Menores aplazados:** pista mono con clip estéreo al compactar; segunda vuelta sin límite de hora;
timecode del candidato recortado a 0 si empieza antes que la canción; FCPXML no desactiva el audio de
cámara; «Añadir canción» sin progreso ni cancelar; se puede analizar otra pista que la que ve el
editor; las pistas por micro de la grabadora suenan todas a la vez.

## Pendiente de probar por el autor (1.0.1: Premiere y Windows, todo junto)
Los proyectos de prueba están en `C:\prueba\pruebas-app\` («Prueba 1_videoclip» … «Prueba 7_cortometraje»).
Lo que la app decidió en cada caso está en «Prueba con material real» y «Comparación con el LEEME».

Windows
1. Instala `C:\dev\asistente-montaje-v2\dist\instalador\AsistenteMontaje-1.0.1-instalador.exe`
   encima (sin desinstalar). Si pregunta por otra instalación, contesta Sí.
2. Configuración → Aplicaciones → Aplicaciones instaladas → busca «Asistente»: debe haber **una**
   sola, «Asistente de montaje 1.0.1».
3. Si tenías la app anclada a la barra de tareas, desánclala. Abre la app desde el menú Inicio:
   el icono de la barra de tareas, el de Alt+Tab y el del menú Inicio deben ser el logo, no Python.
   (Si aún sale el viejo, reinicia el PC una vez: es la caché de iconos de Windows.)

Faro desde cero (lo que me contaste)
4. Crea un proyecto nuevo de tipo corto e importa la carpeta de Faro entera.
   - Los WAV de la Zoom deben ir a «Sin fecha fiable», no a 2007-12-31, y el informe lo avisa.
   - C0363_stabilized debe ir a la carpeta de la ZV-E10 (o a «Cámara desconocida» si no está
     C0363), nunca a «SIN ESTABILIZAR».
5. Preparar → Empezar (con Proxies activado). En la carpeta Proxies, los archivos se llaman
   `C0298_Proxy.mov` y así.

Premiere 27.0 — un proyecto nuevo por caso
6. Importa `XML\<proyecto> — preparado — Premiere y DaVinci.xml`. En el bin «Secuencias»:
   `00_Stringouts` (dentro: Todo el material, Por día, Por cámara), `01_Sincronizado`,
   `02_Selects`, `03_Assembly`, `99_Sin sincronizar`, en ese orden. En Faro no debe haber
   «Multicámara» ni una cámara «SIN ESTABILIZAR» en «Por cámara».
7. Faro, `03_Assembly` y `02_Selects`: cada clip con su WAV debajo y el audio de cámara apagado
   (como en `01_Sincronizado`). ¿Cuadran labios y claqueta?
8. Faro, `01_Sincronizado`: los marcadores «Grupo N — HH:MM» deben llevar la hora del vídeo
   (de la tarde), no 00:xx.
9. Proxies: selecciona todos los clips de vídeo → clic derecho → Proxy → Adjuntar proxies → deja
   marcado solo «Nombre de archivo» → elige el primer `_Proxy.mov`. ¿Se adjuntan **todos** de una
   vez? Si no, dímelo: la alternativa es volver al mismo nombre que el clip.
10. Para Prueba 1, 2, 3, 5 y 7 (en `C:\prueba\pruebas-app\`): ábrelo en la app → Preparar →
    Empezar, e importa su XML «preparado». En cada `01_Sincronizado` o `01_Multicámara`, reproduce
    3 o 4 sitios: ¿labios y golpes cuadran?
11. Videoclip (`01_Videoclip — …`): ¿los marcadores verdes caen en el golpe? En `99_Sin
    sincronizar`, escucha **MVI_4553**, **MVI_4551**, **MVI_4552**, **MVI_4561** y **MVI_4549**:
    ¿suena la canción en alguna? Si sí, ¿en qué minuto?
12. Evento: `01_Multicámara` → anídala → clic derecho → Multicámara → Habilitar. ¿Cambias de cámara
    y siguen en sincronía?
13. Móvil: ¿los clips verticales salen de pie?
14. Videoclip, `02_Selects`: el marcador «Nota N» de cada trozo, ¿dentro del trozo? Los rojos
    («Desenfocado», «Imagen movida»…), ¿están donde pasa? Apunta 2 o 3 mal.

«Partes y guion»
15. «Copiar prompt para tu IA» → pégalo en ChatGPT o Claude con la foto de **otra** página del parte.
    ¿Te da un .xlsx para descargar? Si sí: «Elegir tabla…». Si te da texto: pégalo en el cuadro
    nuevo → «Revisar el texto pegado». ¿Se lee bien? ¿Marca lo dudoso?
16. Dime para los casos 1 al 7 si lo que decidió la app es correcto.

## Fase 4 — Preparar: qué hay (instalador 0.4.0)
- **XML con stringouts:** además de «Todo el material», una secuencia por día y otra por
  cámara, en «Secuencias › Por día» y «Secuencias › Por cámara». Bins vacíos con su
  secuencia «(vacío) …, puedes borrarla» (sin «Slug» ni «Color»).
- **Pantalla Preparar** (después de Importar, botón «Siguiente: Preparar»): cada paso con
  su interruptor, ya puesto según el tipo de trabajo (proxies apagados en entrevista); lo
  elegido se recuerda en el proyecto. Dice qué gráfica usará. Progreso por paso con
  «Clip 4 de 20: … Quedan unos 6 min», Cancelar o Esc. Al acabar: errores arriba con su
  consejo (como en Importar), cosas a revisar, Ver informe, Abrir carpeta del XML.
- **Convertir a fps fijos:** solo clips de fps variable (móviles). Va a
  `Convertidos\<carpeta del clip>\<mismo nombre>`, mismas pistas de audio copiadas tal cual
  (también la espacial del iPhone), 10 bits conservados, vertical de pie. Se comprueba
  con ffprobe (fps, duración, pistas) antes de darlo por bueno.
- **Proxies:** lado largo 1280 con la misma forma exacta, mismos fps, fotogramas, timecode
  y pistas (sin la espacial), H.264 + PCM, en `Proxies\…`. Por defecto solo clips pesados
  (más de 1920×1080, HEVC o 10 bits).
- **XML «preparado»:** solo si hay convertidos (si no, el «rápido» ya vale).
- **Gráfica o procesador:** se prueba una vez y se recuerda (NVENC → Quick Sync → AMF →
  CPU). Si la gráfica falla con un clip, se repite con el procesador y el informe lo dice.
- **Lo ya hecho no se repite** (tabla `derivados`), también tras cancelar, cerrar o un
  disco lleno («No queda espacio en …»: para sin dejar archivos a medias).
- **Informe de preparación** en `Informes\`: errores, qué hizo cada paso y con qué, cómo
  adjuntar proxies y cómo pasar del XML rápido a los convertidos sin duplicar clips.
- Proyecto de prueba para Premiere: `scripts\proyecto_preparar_de_prueba.py` → crea
  `C:\prueba\Preparar` (un 4K y un vertical de móvil con fps variable, ya preparados).

## Probado por el autor (Fase 4, Premiere 27.0, 2026-11-12) — todo bien
- **XML rápido:** proxy del 4K aceptado; con «Alternar proxies» se ve bien y el timecode sigue
  en 10:00:00:00. Vertical de móvil: Desconectar → Vincular material al convertido sin
  avisos, se ve de pie; su proxy aceptado (después de vincular).
- **XML preparado** en un proyecto nuevo: el vertical de pie; los dos proxies aceptados.
- **Trampa de Premiere:** con «Volver a vincular otros automáticamente», si un clip de la
  selección no tiene su proxy en la misma carpeta, Premiere lo busca por todo el disco y
  tarda muchísimo. El informe ya dice el orden: primero los clips normales; los convertidos,
  después de vincularlos y solo esos.

## Revisión independiente de la Fase 4 (subagente, 2026-11-12)
Sin fallos críticos. Arreglados, cada uno con su test:
1. Lo ya hecho se apuntaba con la ruta completa: si el disco cambiaba de letra o se movía el
   proyecto, se repetía todo y salían «(2)». Ahora va relativo al proyecto.
2. Dos clips con el mismo nombre en el mismo bin se pisaban el proxy. Ahora el segundo es
   «X (2).mov» y el informe dice que se adjunta a mano.
3. Un error del sistema en un clip (archivo abierto en Premiere, ruta larga, datos raros)
   paraba el paso entero. Ahora se anota ese clip y se sigue.
4. Soltar una carpeta durante una preparación cambiaba de proyecto. Ahora no deja (pantalla y
   servidor).
5. Cada pasada con convertidos dejaba otro «preparado (2)», «(3)»… Ahora se reescribe el mismo.
**Detalles menores aplazados:** reducción de clips de medidas raras (p. ej. 1920×1081), si
`taskkill` tarda más de 10 s, `-y` si un «.parte» no se pudo borrar, barra quieta en un clip
muy largo por CPU, convertido sin apuntar si se cierra justo al terminar, informe cuando se
cancela, vídeos sin fps sin aviso, reintentar cada vez los clips que fallan, Empezar activo
mientras cargan los pasos, comprobación de 409 no atómica, primera detección de la gráfica
no cancelable.

## Pendiente de probar (Fase 4)
1. Instalador 0.4.0 en un PC sin NVIDIA (debe decir «el procesador» y funcionar igual).
2. Material real de iPhone (fps variable) por Importar → Preparar.

## Fase 3 — Importar de verdad: qué hay
- **Pantalla Proyecto:** crear (nombre, dónde, tipo de trabajo, plantilla de carpetas) o
  abrir uno reciente u otro. Al elegir el tipo se propone su plantilla (Cortometraje →
  Ficción, Reel → Reel / redes…) y se puede cambiar.
- **Plantillas de carpetas:** «Por día y cámara» (`Material\fecha\cámara`) y las 5 de la
  v1. Editor para crear, duplicar, editar y borrar las propias; las de serie nunca se
  sobrescriben (se guarda una copia «(mía)»).
- **Importar:** soltar o añadir varias tarjetas/carpetas → «Revisar antes de copiar»
  (cámaras, días, repetidos, avisos, espacio en cada disco; si no cabe, no deja copiar y
  dice por qué) → «Copiar y verificar».
- **Tarjetas:** Sony, Canon, Panasonic, AVCHD, GoPro, DJI y DCIM, aunque estén dentro de
  otras carpetas. Los archivos que acompañan a un clip (XML de Sony, LRV/THM…) viajan con él.
  Cámaras del mismo modelo se separan por número de serie («Sony ILME-FX3 2»). Si dos
  móviles sin número de serie caen en la misma carpeta, hay aviso.
- **Repetidos solo por contenido** (tamaño + huella xxh64), nunca por nombre. Si dos clips
  se llaman igual, el segundo se guarda como «C0001 (2).MP4».
- **Copia verificada:** se lee el original una vez, se escribe en `.parte`, se relee del
  disco sin la memoria de Windows y se compara la huella; solo entonces toma su nombre.
  Copia de seguridad opcional en otro disco (`<copia>\<proyecto>\…`).
- **Mientras copia:** archivo actual, si está copiando o verificando, cuántos van y
  tiempo que queda. Cancelar (o Esc) deja todo limpio; **Continuar** sigue sin repetir lo
  verificado (también tras disco lleno, tarjeta desconectada o cierre de la app).
- **Al terminar:** los errores salen arriba, en color de aviso, con consejo («no formatees
  la tarjeta…»). XML en `Proyecto\XML\` (con todo lo importado en el proyecto) e informe
  en `Proyecto\Informes\` (HTML y CSV para Excel).
- **Usar el material donde está** (sin copiar): solo crea el XML, con aviso de no mover ni
  renombrar los originales.
- Sin proyecto sigue estando lo de la Fase 2: «Solo crear un XML de una carpeta» (los XML
  van a `Documentos\Asistente de montaje\XML\`).
- **Bins del XML = carpetas de la plantilla** (p. ej. `01_BRUTOS › día › cámara`,
  `02_SONIDO › DIRECTO › día › grabadora`), también sin copiar. Las carpetas fijas de la
  plantilla (`02_SONIDO › MUSICA`…) salen como bins con una secuencia mínima
  «(vacío, puedes borrarla)», porque Premiere borra los bins vacíos. Las secuencias de la
  app van al bin **«Secuencias»** (el último; también en el XML sin proyecto).
- 359 pruebas automáticas pasan (incluidas las de teclado). Instalador:
  `dist\instalador\AsistenteMontaje-0.3.0-instalador.exe`.

## Probado por el autor (Fase 3, instalador 0.3.0, 2026-11-11)
Con su cortometraje real (varias cámaras, sonido aparte, parte de script): revisar antes
de copiar, copia verificada, Cancelar y Continuar, informe, originales sin cambios y el XML
en Premiere 27.0 sin clips sin conexión. Todo bien. Pidió los bins por plantilla (hecho).

**Bins en Premiere 27.0 (probado):** bins anidados y «Secuencias» bien; los bins vacíos
los borra, pero conserva un bin con una secuencia dentro → relleno «(vacío, puedes
borrarla)» (decisión del autor). La secuencia vacía salía acabando en 23:00:00:01: ahora
dura 1 fotograma desde 00:00:00:00 (falta confirmarlo en Premiere). Detalle en la skill
`premiere-xml`; XML de prueba: `.venv\Scripts\python scripts\xml_bins_de_prueba.py`.

**Secuencias automáticas acordadas:** stringouts por día y cámara (Fase 4), sincronizada y
multicámara apilada que el autor convierte en Premiere (Fase 5), selects (Fase 7), assembly
del corto desde el parte de script (Fase 8), por texto o guion (Fase 9). Todas al bin
«Secuencias».

## Revisión final de la Fase 3
Un revisor independiente no encontró nada que toque los originales. Arreglados sus 7
fallos importantes, cada uno con su prueba:
- Dos copias a la vez de la misma importación (doble clic, o Continuar con otra en marcha).
- Un clip daba por «repetido» aunque su copia anterior se hubiera borrado del proyecto.
- Un nombre ocupado en la carpeta de la copia de seguridad bloqueaba también la copia principal.
- Un archivo ilegible paraba toda la revisión (ahora se anota y se intenta copiar).
- Calcular huellas de clips grandes no se podía cancelar hasta acabar el archivo.
- Si fallaba el original de un clip repetido en otra tarjeta, ahora se copia esa otra copia.
- Fotos RAW/HIF y archivos raros dentro de `DCIM` quedaban escondidos; ahora van a Fotos o a Revisar.

**Detalles menores aplazados:** el XML y el informe se escriben después de dar la
importación por terminada (si fallan, no hay informe); al empezar se borran todos los
`.parte` del proyecto (también uno que fuera material con esa extensión); si la relectura
sin caché no es posible, se verifica con lectura normal sin decirlo en el informe; si
falta el disco de destino al crear carpetas, el mensaje dice «no encuentro el original»;
en el CSV, nombres que empiezan por `=`, `+`, `-` o `@` Excel los puede tomar como
fórmulas; una plantilla con la carpeta «_asistente » (con espacio final) pasa la
comprobación; «Continuar» describe siempre el resultado como copia.

## Fase 2 — XML cuanto antes
- Botón **Crear XML** tras elegir carpeta: lee la carpeta con ffprobe (sin copiar ni
  tocar nada) y escribe dos archivos: **XML FCP7** (Premiere y DaVinci) y **FCPXML 1.10**
  (Final Cut y DaVinci). Bins por día de rodaje → cámara, secuencia **Todo el material**
  en orden de rodaje, y botón **Abrir carpeta**.
- Sin proyecto se guardan en `Documentos\Asistente de montaje\XML\`; con proyecto
  (Fase 3), en su subcarpeta `XML`. Nunca dentro del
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
- 195 pruebas automáticas pasaban al cerrar la Fase 2 (instalador 0.2.0).

## Probado por el autor
- **Premiere 27.0:** el XML (forma nueva, "como lo exporta Premiere") importa sin error:
  una sola "Todo el material", clips en orden de rodaje, sonido en A1, marcadores
  verde/rojo/azul, subclip, bins con ñ, fps mezclados y timecode.
- **Premiere 26.3:** rechazaba el XML con la forma antigua ("El proyecto parece dañado").
  No se pudo acotar la causa (se actualizó a la 27.0 antes). La forma nueva no se ha
  probado en 26.x.

## Fallo conocido: vídeo vertical de móvil sale tumbado en Premiere
El mismo vídeo, importado directo en Premiere se ve de pie; importado por nuestro XML se
ve tumbado. Decisión del autor: se deja así y se gira a mano. La app avisa en "Cosas a
revisar" de cada clip con giro. **Falta** una referencia exportada por Premiere con el
vídeo importado directo (la que se intentó salió del clip importado por XML y no vale).
Se revisará con material real de móvil. Detalle en la skill `premiere-xml`.
**RESUELTO para los clips de móvil convertidos (Fase 4, probado por el autor 2026-11-12):** el
convertido de Preparar sale de pie y Premiere lo ve de pie, tanto con el XML «preparado» como
con Desconectar → Vincular material desde el XML rápido. Sigue abierto solo para verticales
con fps fijos de origen (no se convierten).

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
- **Fase 3** — Importar de verdad (arriba). Terminada el 2026-11-11. Plan en `docs/PLAN.md`.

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
- XML: vídeo vertical tumbado en Premiere solo para verticales con fps fijos (los de móvil
  con fps variable quedan resueltos por Preparar); Premiere 26.x y DaVinci sin probar (arriba).
- Barrido: pendiente el aviso "Borroso o barrido" (Fase 7).

## Siguiente paso concreto
1. Cuando pueda: instalador 0.4.0 en un PC sin NVIDIA y material real de iPhone (arriba).
2. **Fase 5 — sincronizar el sonido** (audio de la grabadora bajo su cámara) según `docs/PLAN.md`.
