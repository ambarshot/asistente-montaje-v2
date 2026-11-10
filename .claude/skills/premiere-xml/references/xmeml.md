# FCP7 XML (xmeml) — referencia práctica

Estructura mínima que importan Premiere y DaVinci. Usa como modelo un XML exportado
por el propio Premiere (Archivo → Exportar → Final Cut Pro XML) cuando haya dudas: es
la fuente de verdad.

## Esqueleto
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4">
  <project>
    <name>Proyecto</name>
    <children>
      <bin>
        <name>Cámara A</name>
        <children>
          <clip id="masterclip-1"> ... </clip>
        </children>
      </bin>
      <sequence id="sequence-1"> ... </sequence>
    </children>
  </project>
</xmeml>
```
Sin `<project>` también vale una `<sequence>` directamente bajo `<xmeml>`.

## Tiempo
```xml
<rate><timebase>30</timebase><ntsc>TRUE</ntsc></rate>
```
| fps real | timebase | ntsc |
|---|---|---|
| 23,976 | 24 | TRUE |
| 24 | 24 | FALSE |
| 25 | 25 | FALSE |
| 29,97 | 30 | TRUE |
| 30 | 30 | FALSE |
| 50 | 50 | FALSE |
| 59,94 | 60 | TRUE |

Timecode:
```xml
<timecode>
  <rate><timebase>30</timebase><ntsc>TRUE</ntsc></rate>
  <string>01:00:00;00</string>
  <frame>107892</frame>          <!-- fotogramas reales desde 00:00:00;00 -->
  <displayformat>DF</displayformat> <!-- o NDF -->
  <reel><name>A001</name></reel>  <!-- opcional -->
</timecode>
```
`frame` en DF no es hh*3600*30…: hay que restar los números saltados. Calcúlalo con el
módulo de timecode y testea 00:10:00;00 (17982) y 01:00:00;00 (107892) a 29,97 DF.

## Archivo (`<file>`)
```xml
<file id="file-1">
  <name>C0001.MP4</name>
  <pathurl>file://localhost/D%3a/Rodaje%20d%C3%ADa%201/C0001.MP4</pathurl>
  <rate><timebase>25</timebase><ntsc>FALSE</ntsc></rate>
  <duration>1500</duration>          <!-- fotogramas totales del archivo -->
  <timecode>...</timecode>
  <media>
    <video>
      <samplecharacteristics>
        <rate>...</rate>
        <width>3840</width><height>2160</height>
        <anamorphic>FALSE</anamorphic>
        <pixelaspectratio>square</pixelaspectratio>
        <fielddominance>none</fielddominance>
      </samplecharacteristics>
    </video>
    <audio>
      <samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics>
      <channelcount>2</channelcount>
    </audio>
  </media>
</file>
```
- `pathurl`: Premiere exporta `file://localhost/` + unidad con `:` codificado (`%3a`) +
  ruta con `/`. Genera con: `"file://localhost/" + quote(ruta.as_posix(), safe="/")`
  (lo que usó la v1). Salida real de la v1:
  `file://localhost/D%3A/WORK/.../Prueba%20XML%20%C3%B1%20%C3%A1/Plano%20de%20prueba%20%C3%B1%20%C3%A1.MOV`
  (`:`→`%3A`, espacio→`%20`, ñ→`%C3%B1`, á→`%C3%A1`). Si un editor no lo acepta,
  prueba `file:///D:/...` y apunta el resultado en SKILL.md.
- Rutas de red: `\\servidor\carpeta` → `file://servidor/carpeta/...`.
- Segunda aparición del mismo archivo: solo `<file id="file-1"/>`.

## Secuencia
```xml
<sequence id="sequence-1">
  <name>Selección</name>
  <duration>750</duration>
  <rate>...</rate>
  <timecode>... 01:00:00:00 ...</timecode>
  <media>
    <video>
      <format><samplecharacteristics>(rate, width, height, pixelaspectratio…)</samplecharacteristics></format>
      <track>
        <clipitem id="clipitem-1">
          <masterclipid>masterclip-1</masterclipid>
          <name>C0001</name>
          <enabled>TRUE</enabled>
          <duration>1500</duration>   <!-- del archivo origen -->
          <rate>...</rate>
          <start>0</start><end>250</end>   <!-- posición en la secuencia -->
          <in>100</in><out>350</out>       <!-- dentro del archivo -->
          <file id="file-1">...</file>
          <link>...</link>
        </clipitem>
      </track>
    </video>
    <audio>
      <numOutputChannels>2</numOutputChannels>
      <format><samplecharacteristics><depth>16</depth><samplerate>48000</samplerate></samplecharacteristics></format>
      <track>
        <clipitem id="clipitem-2">
          ... mismos start/end/in/out ...
          <file id="file-1"/>
          <sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack>
          <link>...</link>
        </clipitem>
      </track>
    </audio>
  </media>
</sequence>
```
- `end - start == out - in` siempre (sin cambios de velocidad).
- Un hueco en la pista = simplemente no hay clipitem en ese rango.
- Estéreo en Premiere: una pista de audio con `trackindex` 1 (y si el archivo trae dos
  pistas mono, dos clipitems con trackindex 1 y 2 en pistas distintas).

## Vínculo vídeo-audio (`<link>`)
Dentro de cada clipitem enlazado, un `<link>` por miembro (incluido él mismo):
```xml
<link>
  <linkclipref>clipitem-1</linkclipref>
  <mediatype>video</mediatype><trackindex>1</trackindex><clipindex>1</clipindex>
</link>
<link>
  <linkclipref>clipitem-2</linkclipref>
  <mediatype>audio</mediatype><trackindex>1</trackindex><clipindex>1</clipindex>
  <groupindex>1</groupindex>
</link>
```
`clipindex` = posición (1-based) del clipitem dentro de su pista.

## Marcadores
```xml
<marker><comment>texto</comment><name>Buena toma</name><in>30</in><out>45</out></marker>
```
`out = -1` para marcador de un punto; con rango, `out` > `in`. Dónde van:
- **Marcador de clip (bin):** hijo directo de `<clip>`.
- **Marcador de secuencia:** hijo de `<sequence>`.
- **Marcador en un clip de la línea de tiempo:** hijo de ese `<clipitem>`.

**Color (confirmado con un XML exportado por Premiere 26.3).** Premiere solo escribe
`<pproColor>`, un entero ABGR sin signo, como último hijo del `<marker>`:
```xml
<marker><comment></comment><name></name><in>4</in><out>-1</out>
  <pproColor>4281740498</pproColor>   <!-- rojo  = 0xFF362CD2 → #D22C36 -->
</marker>
<pproColor>4294741314</pproColor>     <!-- azul  = 0xFFFC8D42 → #428DFC -->
<!-- verde: color por defecto → SIN <pproColor> -->
```
No escribas `<color>` RGBA: Premiere 27.0 lo acepta, pero Premiere nunca lo exporta y
es sospechoso del rechazo de la 26.3. Otros colores: exportar uno desde Premiere y
copiar el número (tabla en `asistente/xmeml.py`, `COLORES_PPRO`).

## Forma exacta que exporta Premiere (imitarla)
Leído de `pruebas-xml/colores-premiere.xml` (Premiere 26.3):
- `<sequence id explodedTracks="true">` con hijos en este orden: `uuid`, `duration`,
  `rate`, `name`, `media`, `timecode`, `marker…`.
- Cada `<track>` termina con `<enabled>TRUE</enabled><locked>FALSE</locked>`; las de
  audio añaden `<outputchannelindex>`.
- Una pista estéreo son **dos** `<track premiereTrackType="Stereo"
  currentExplodedTrackIndex="0|1" totalExplodedTrackCount="2">`; el clip estéreo es un
  `clipitem premiereChannelType="stereo"` en cada una, con `sourcetrack/trackindex`
  1 y 2, y los tres clipitems (vídeo + 2 de audio) enlazados entre sí con `<link>`.
- `<audio>` lleva `<outputs>` con dos `<group>` (index 1 y 2, numchannels 1).
- `clipitem`: `masterclipid, name, enabled, duration, rate, start, end, in, out,
  pproTicksIn, pproTicksOut, …, file, …`. Ticks = fotogramas × 254016000000 / fps.
- El `rate` del `clipitem` es el de la secuencia aunque el `<file>` tenga otro.
- `pathurl` con la unidad en minúscula codificada (`C%3a`); `%3A` también importa.

## Clip maestro y subclip en un bin
```xml
<clip id="masterclip-a">
  <masterclipid>masterclip-a</masterclipid>
  <ismasterclip>TRUE</ismasterclip>
  <name>C0001</name><duration>300</duration><rate>...</rate>
  <in>-1</in><out>-1</out>
  <media>
    <video><track><clipitem id="..."><file id="file-a">...</file></clipitem></track></video>
    <audio><track><clipitem id="..."><file id="file-a"/>...</clipitem></track></audio>
  </media>
  <marker>...</marker>
</clip>

<!-- subclip: mismo masterclipid, no es master, con in/out y subclipinfo -->
<clip id="subclip-b">
  <masterclipid>masterclip-a</masterclipid>
  <ismasterclip>FALSE</ismasterclip>
  <name>C0001 (subclip)</name>
  <in>60</in><out>150</out>
  <subclipinfo><startoffset>60</startoffset><endoffset>150</endoffset></subclipinfo>
  ...
</clip>
```
En la v1: `endoffset = duración_total − out` (fotogramas que sobran al final). Sin
confirmar en Premiere.

## Secuencia vertical (probada en la v1, sin resultado)
`format/samplecharacteristics`: `rate 30/FALSE`, `width 2160`, `height 3840`,
`anamorphic FALSE`, `pixelaspectratio square`, `fielddominance none`. Audio:
`depth 16`, `samplerate 48000`. Una pista V y una A, enlazadas en los dos sentidos.

## Comprobaciones antes de dar por bueno un generador
- Parsear el resultado y recorrer todos los `<file id>`: cada id definido una sola vez.
- Todos los `pathurl` decodificados existen en disco (en la prueba real).
- Ninguna duración/in/out negativa ni decimal.
