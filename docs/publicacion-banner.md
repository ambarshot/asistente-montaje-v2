# Banner de la portada (para generarlo en fal.ai)

Lo que hay que hacer:
1. En fal.ai, elige **Nano Banana 3**. Si no está, sirve **GPT Image 2.6 Sunburst**.
2. Ajustes de Nano Banana 3: tamaño personalizado **1280×640**, thinking **medium** y formato **PNG**.
   Con GPT Image: tamaño **1536×768**, quality **high**, complexity **medium** y formato **png**.
3. Referencia (opcional): sube `assets/logo.svg` exportado como PNG para que coja el azul del logo. No hace falta.
4. Copia el prompt de abajo tal cual. Genera 3 o 4 versiones y quédate con la que deje la mitad izquierda más limpia.
5. Guárdalo como `docs/imagenes/banner.png` y avísame: yo pongo encima el logo y el título.

## Prompt

```
Create a wide cinematic banner illustration for a desktop app that organizes film footage for video editors.

Scene: a calm, dark editing suite seen at night. On the right half, a clean desk surface in deep navy (#0b1230) holds three camera memory cards and a small portable audio recorder, arranged in a loose diagonal. From the cards, thin luminous lines in soft cyan (#7cc8f0) flow toward the right edge and resolve into a neat stylized editing timeline: parallel horizontal tracks of rounded clip blocks, perfectly aligned, with one thin amber (#f0a840) waveform track running underneath them. The lines suggest chaos becoming order: tangled near the cards, straight and tidy at the timeline.

Composition: 2:1 landscape. The entire left half is quiet negative space — a smooth deep navy (#0b1230) to slightly lighter navy (#161f45) gradient with very subtle film grain, kept clear for a logo and title to be placed later. Subject matter sits in the right 55% of the frame.

Style: refined flat-meets-3D product illustration, soft volumetric rim light from the top right, gentle cyan glow on the timeline, low contrast background, crisp edges on the foreground objects, premium and calm rather than flashy. Color palette limited to navy #0b1230, cyan #7cc8f0, ice white #eef4fb and a single amber accent #f0a840.

Constraints: no text, no letters, no numbers, no logos, no watermarks, no brand names on the cards or recorder, no people, no screens with readable UI.
```

## Si sale algo raro

Cambia una sola cosa y vuelve a generar desde la que más te guste. Por ejemplo:
- Si la mitad izquierda sale cargada: `Make the left half an empty smooth navy gradient. Change nothing else.`
- Si salen letras en las tarjetas: `Remove all text and markings from the memory cards and recorder. Change nothing else.`
- Si el naranja se come el azul: `Reduce the amber to the single waveform line only. Change nothing else.`
