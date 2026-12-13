Asistente de montaje — cómo instalarlo y empezar
================================================

Qué hace: copia el material de rodaje sin tocar el original, lo ordena, prepara lo que hace
falta (fps fijos, proxies, sincronía de sonido, ritmo, transcripción, notas de calidad) y te
da un XML que se abre en Premiere, DaVinci Resolve o Final Cut con todo colocado.
Todo pasa en tu ordenador: no sube nada a internet.


1. Qué necesitas
----------------
- Windows 10 u 11 de 64 bits.
- Unos 500 MB para la app, y sitio en el disco donde guardes los proyectos (la copia del
  material ocupa lo mismo que el original; los proxies, bastante menos).
- Microsoft Edge WebView2. Viene con Windows 11 y casi siempre con Windows 10. Si falta, el
  instalador te avisa y te ofrece abrir la página de Microsoft para bajarlo.
- Tarjeta NVIDIA: opcional. Con ella, transcribir y convertir va más rápido. Sin ella
  funciona igual, solo que más despacio.
- Internet, solo la primera vez que transcribas (ver el punto 4).


2. Instalar
-----------
1. Haz doble clic en «AsistenteMontaje-…-instalador.exe».
2. Si Windows dice «Windows protegió su PC»: pulsa «Más información» y luego «Ejecutar de
   todas formas». Sale porque el instalador no está firmado (la firma cuesta dinero cada
   año), no porque tenga nada malo.
3. Sigue los pasos. No pide permisos de administrador: se instala solo para tu usuario.
4. Al terminar, marca «Abrir Asistente de montaje».
5. Para cambiar el idioma de la app, abre «Acerca de», elige «Español» o «English» y pulsa
   «Aplicar idioma». Los proyectos mantienen los nombres de carpeta con los que nacieron.

Para actualizar: instala la versión nueva encima, sin desinstalar antes. Sustituye a la anterior
(en «Aplicaciones instaladas» queda una sola, con su número de versión). Si encuentra una
instalación antigua con otro nombre interno, te pregunta si la quita; tus proyectos y tu
material no se tocan.

Para desinstalar: Configuración de Windows → Aplicaciones → Asistente de montaje → Desinstalar.
Tus proyectos no se borran.


3. Primer proyecto, paso a paso
-------------------------------
1. **Proyecto.** Escribe el nombre, elige la carpeta donde guardarlo y el tipo de trabajo
   (cortometraje, reel, videoclip, evento o entrevista). El tipo solo decide qué pasos vienen
   encendidos; luego los puedes cambiar.
2. **Importar.** Arrastra las tarjetas o carpetas (o pulsa «Añadir carpeta…»). Pulsa
   «Revisar antes de copiar»: te dice qué ha encontrado. Después, «Copiar y verificar».
   Cada archivo se comprueba después de copiarlo; el original no se toca nunca.
3. **Preparar.** Enciende o apaga cada paso y pulsa «Empezar». Puedes cancelar cuando
   quieras (también con la tecla Esc): lo ya hecho no se repite la próxima vez.
4. Al acabar, pulsa «Abrir carpeta del XML» e importa el archivo en tu editor:
   - Premiere o DaVinci: «… — Premiere y DaVinci.xml» (Archivo → Importar).
   - Final Cut (o DaVinci): «… — Final Cut y DaVinci.fcpxml».
   Hay dos: «rápido para empezar» (sale enseguida) y «preparado» (con los convertidos y todo
   lo de Preparar). Usa el «preparado» cuando exista.

Desde Preparar también tienes:
- **Transcripción:** buscar qué se dice en todo el material, glosario de nombres propios y
  documentos .txt o Word.
- **Partes y guion:** para el parte de script (ver el punto 5).
- **Visionado:** poner tu nota (buena, mala, dudosa) y un comentario a cada clip. Tu nota
  manda siempre sobre la del parte.

¿Solo quieres un XML de una carpeta, sin copiar nada? En la primera pantalla, «Solo crear un
XML de una carpeta».


4. La primera transcripción
---------------------------
La primera vez, la app baja el modelo de voz (y, si tienes NVIDIA, unas bibliotecas de la
tarjeta). Son unos cuantos GB y solo se baja una vez. Después ya funciona sin conexión.


5. Parte de script (opcional)
-----------------------------
1. En «Partes y guion», pulsa «Copiar prompt para tu IA».
2. Pégalo en ChatGPT, Claude o la que uses, junto con la foto o el PDF del parte. La app no
   manda nada a ninguna IA: solo te da el texto.
3. Si te devuelve un Excel, descárgalo y pulsa «Elegir tabla…» → «Revisar la tabla». Si te
   devuelve texto (una tabla o un bloque con punto y coma), cópialo entero, pégalo en el cuadro
   «O pega aquí la tabla…» y pulsa «Revisar el texto pegado». También puedes rellenar a mano la
   plantilla de Excel o CSV de la app.
4. Mira lo que ha entendido y los avisos; si está bien, «Usar este parte».
5. Vuelve a Preparar → Empezar. El XML trae las notas del parte en cada clip y la secuencia
   «03_Assembly»: las tomas buenas de cada plano (o la mejor que haya), con su sonido debajo si
   se ha sincronizado. Una toma con imagen buena y audio malo entra con un aviso para que
   busques sonido de otra toma.

Si el rodaje tiene varias jornadas, importa un parte por jornada: se van sumando.


6. Dónde queda cada cosa
------------------------
Dentro de la carpeta del proyecto:
- El material copiado, ordenado por tipo (vídeo, sonido, fotos, documentos).
- «XML»: los archivos para el editor.
- «Informes»: qué se hizo, con qué y qué hay que revisar.
- «Documentos»: transcripciones, partes y hojas de visionado.
- «Revisar»: archivos raros o rotos que la app no ha sabido usar.
- «Proxies» y «Convertidos», si se han hecho. Cómo enlazarlos en el editor lo explica el
  informe de preparación.
  Los proxies se llaman como el clip con «_Proxy» al final (C0298_Proxy.mov).

En el editor, el bin «Secuencias» va en el orden del montaje:
- 00_Stringouts: todo el material seguido, y por día y por cámara.
- 01_Sincronizado (01_Multicámara si dos cámaras graban a la vez; 01_Videoclip en un videoclip):
  cada clip con el sonido de la grabadora debajo y el de la cámara apagado.
- 02_Selects: los mejores trozos, también con su sonido de la grabadora debajo.
- 03_Assembly: las tomas buenas del parte, por escena y plano.
- 99_Sin sincronizar: lo que la app no se atrevió a colocar.
Si un sonido tiene una fecha imposible (grabadora sin la fecha puesta), va a la carpeta
«Sin fecha fiable» y el informe lo avisa. Pon la fecha y la hora a la grabadora antes de rodar.


7. Si algo falla
----------------
- Los avisos de la app dicen qué ha pasado y qué hacer. Lee también el informe.
- Si la hoja de visionado o la plantilla está abierta en Excel, ciérrala y repite.
- Si la app se cierra o hace algo raro, pásale a quien te dio el instalador el archivo
  `registro.log`. Para encontrarlo, escribe `%APPDATA%\AsistenteMontajeV2` en la barra de
  direcciones del Explorador.


8. Licencias
------------
La app lleva ffmpeg y ffprobe (licencia GPL versión 3) como programas aparte. Sus licencias
están en el menú Inicio, en «Asistente de montaje - licencias». El código fuente de ffmpeg y
de todas sus bibliotecas va en la carpeta «codigo-fuente-ffmpeg», junto al instalador. Si no
te la han pasado, pídesela a quien te dio el instalador: se entrega gratis durante al menos
tres años.
