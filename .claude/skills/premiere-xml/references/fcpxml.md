# FCPXML — referencia práctica

Para Final Cut Pro y DaVinci Resolve. Premiere no lo importa. Usa la versión 1.9 o
1.10 salvo que una prueba real diga otra cosa (DaVinci no siempre acepta la última).

## Diferencias clave con xmeml
- Tiempos **racionales en segundos**: `"3003/30000s"`, `"10s"`, `"0s"`. Nada de
  fotogramas sueltos. Con 29,97: un fotograma = `1001/30000s`; N fotogramas =
  `N*1001/30000s` (simplifica la fracción con `Fraction`).
- Todo valor de tiempo debe caer en borde de fotograma del formato; si no, FCP avisa
  o redondea.
- Recursos (`format`, `asset`) se declaran una vez en `<resources>` y se citan por id.

## Esqueleto (1.10)
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE fcpxml>
<fcpxml version="1.10">
  <resources>
    <format id="r1" name="FFVideoFormat3840x2160p2997"
            frameDuration="1001/30000s" width="3840" height="2160" colorSpace="1-1-1 (Rec. 709)"/>
    <asset id="r2" name="C0001" start="0s" duration="1500/25s"
           hasVideo="1" hasAudio="1" format="r1" audioSources="1" audioChannels="2" audioRate="48000">
      <media-rep kind="original-media" src="file:///D:/Rodaje%20d%C3%ADa%201/C0001.MP4"/>
    </asset>
  </resources>
  <library>
    <event name="Rodaje">
      <project name="Selección">
        <sequence format="r1" tcStart="3600s" tcFormat="DF" audioLayout="stereo" audioRate="48k">
          <spine>
            <asset-clip ref="r2" name="C0001" offset="3600s" start="100/25s"
                        duration="250/25s" tcFormat="NDF">
              <marker start="120/25s" duration="1/25s" value="Buena toma"/>
            </asset-clip>
          </spine>
        </sequence>
      </project>
    </event>
  </library>
</fcpxml>
```
- `offset`: posición en la línea de tiempo (incluye `tcStart`).
- `start`: punto de entrada dentro del archivo, en el tiempo del asset (incluye el
  timecode de origen si el asset tiene `start` distinto de 0).
- Antes de 1.9 la ruta iba en `asset@src`; desde 1.9 va en `<media-rep>`.
- `src`: `file:///D:/...` con `quote()` (aquí sí `file:///`, tres barras).
- Los "bins" se representan con `<event>` (uno por grupo) o con `<keyword>` dentro
  del asset-clip. Elige uno y apúntalo en SKILL.md cuando se pruebe.
- Huecos: `<gap offset=… duration=…/>` en el spine (el spine no admite saltos).
- Audio en otra pista: clips conectados con `lane="-1"` dentro del clip principal.
