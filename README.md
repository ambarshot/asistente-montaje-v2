<div align="center">

<img src="docs/imagenes/portada.jpg" alt="Mise: mise en place for video editors. From memory cards to your edit, copied, sorted and synced, originals untouched" width="100%">

***Mise en place* para montadores de vídeo:** como un cocinero antes de cocinar, lo deja todo listo antes de montar.

**Arrastras las tarjetas del rodaje y te devuelve el proyecto ordenado, sincronizado y listo para abrir en Premiere, DaVinci Resolve o Final Cut.**

Para Windows · Gratis y de código abierto · Todo en tu ordenador, sin subir nada

*A free, offline assistant for video editors on Windows. Version 1.1 and later support English and Spanish. Open About to change the language. Feedback in English is welcome.* [Installation guide](docs/Installation-guide.md)

[**⬇ Descargar la beta**](https://github.com/ambarshot/mise-video/releases/latest) · [Cómo instalarla](docs/Guia-de-instalacion.md) · [Dar mi opinión](#cómo-dar-tu-opinión)

</div>

---

> [!NOTE]
> **Esto es una beta y busco gente que la pruebe.** Si montas vídeo, úsala en un proyecto de verdad y cuéntame qué falla, qué sobra y qué echas en falta. [Aquí está cómo](#cómo-dar-tu-opinión).
>
> Desde la versión 1.1 puedes elegir español o inglés en «Acerca de».

## Qué hace

Se encarga del trabajo tedioso que hay antes de montar, para que empieces directamente a montar:

1. **Copia el material sin tocar el original.** Cada archivo se comprueba después de copiarlo.
2. **Lo ordena.** Separa por día y por cámara, detecta repetidos y archivos raros, y te avisa de lo que no cuadra.
3. **Lo prepara.** Pasa los vídeos a fps fijos, crea proxies, sincroniza el sonido de la grabadora por la forma de onda, saca el ritmo de la canción y transcribe las voces.
4. **Te da las secuencias hechas** en un XML que se abre en tu editor, sin plugins: todo el material, por día, por cámara, sincronizado, multicámara, selects y, si hay parte de script, el primer montaje del corto.

Está pensada para proyectos pequeños: reels, videoclips, eventos, entrevistas y cortos. Si tienes guion, canción o parte de script, los aprovecha. Si no, funciona igual.

## Cómo se ve

<table>
<tr>
<td width="50%"><img src="docs/imagenes/1-importar.gif" alt="Se suelta la carpeta del rodaje y la app enseña qué ha encontrado: vídeos, sonidos, cámaras y días de rodaje"><br><b>1. Sueltas las tarjetas.</b> Antes de copiar nada, te dice qué hay: cámaras, días, repetidos y avisos.</td>
<td width="50%"><img src="docs/imagenes/2-copiar.gif" alt="Barra de progreso de la copia con botón Cancelar, y al final «Importación terminada» con el XML creado"><br><b>2. Copia y verifica.</b> Lo puedes cancelar cuando quieras. Al acabar ya tienes un primer XML.</td>
</tr>
<tr>
<td width="50%"><img src="docs/imagenes/3-partes.gif" alt="Se pega una tabla de parte de script y la app explica qué ha entendido y qué no cuadra"><br><b>3. Lee el parte de script.</b> Pasas la foto del parte a tu IA, pegas la tabla y la app la casa con los clips.</td>
<td width="50%"><img src="docs/imagenes/4-visionado.gif" alt="Tabla de visionado con la nota del parte y la del montador para cada clip"><br><b>4. Visionado.</b> Le pones tu nota y un comentario a cada clip. Tu nota manda sobre la del parte.</td>
</tr>
</table>

## Qué te llevas

- **XML para Premiere Pro, DaVinci Resolve y FilmCraft** (FCP7 XML), y **FCPXML para Final Cut**. Incluyen las carpetas (bins) de tu plantilla y las secuencias:
  - Todo el material, por día y por cámara.
  - Sincronizado: el audio de la grabadora debajo de cada toma.
  - Multicámara, cuando hay dos cámaras grabando a la vez.
  - Videoclip: la canción abajo con cada toma en su sitio, y marcadores en los golpes de ritmo.
  - Selects y Assembly del corto, ordenado por escena, plano y toma a partir del parte.
- **Transcripción** que puedes buscar, con glosario de nombres propios, en .txt y Word.
- **Hoja de visionado** en Excel e **informe** de cada paso.

## Instalar

1. Descarga `Mise-…-setup.exe` de la [última versión](https://github.com/ambarshot/mise-video/releases/latest).
2. Ábrelo. Si Windows dice **«Windows protegió su PC»**, pulsa **«Más información»** y luego **«Ejecutar de todas formas»**. Sale porque el instalador no está firmado (la firma cuesta dinero cada año), no porque tenga nada malo.
3. Sigue los pasos. No pide permisos de administrador.

| Necesitas | |
|---|---|
| Windows 10 u 11 de 64 bits | |
| Unos 500 MB libres | más el sitio de la copia del material |
| Tarjeta NVIDIA | **opcional**: con ella transcribe y convierte más rápido |
| Internet | solo la primera vez que transcribas: baja el modelo de voz (unos GB, una sola vez) |

La [guía de instalación](docs/Guia-de-instalacion.md) lo explica paso a paso, con tu primer proyecto.

## Cómo dar tu opinión

Todo vale: un fallo, una pantalla que no se entiende, una función que te falta o una que sobra.

| Si… | Usa |
|---|---|
| Algo va mal o se cuelga | [Abrir una incidencia «Algo va mal»](https://github.com/ambarshot/mise-video/issues/new?template=fallo.yml) |
| Tienes una idea o cambiarías algo | [Abrir una «Idea o mejora»](https://github.com/ambarshot/mise-video/issues/new?template=idea.yml) |
| Quieres preguntar o comentar cómo la usas | [Debates](https://github.com/ambarshot/mise-video/discussions) |
| No tienes cuenta de GitHub | [El formulario de opinión](https://docs.google.com/forms/d/e/1FAIpQLSeipP3w3bXIguhocxrzyXbkyMjoii9i1dq--I78Nt3tHjSQ5A/viewform) (2 minutos, sin registrarte) |

**No subas tus vídeos ni tu audio.** Si algo falla, adjunta el informe de la importación (carpeta «Informes» del proyecto). Con eso y tu explicación es suficiente.

## Para programadores

Python 3.12 con una interfaz HTML/CSS en una ventana WebView2 (pywebview) y un servidor local (FastAPI). ffmpeg y ffprobe van como programas aparte. Whisper (faster-whisper) se ejecuta en local.

Necesitas también ffmpeg y ffprobe: en el PATH, o en `tools/` con `scripts\preparar_herramientas.py`.

```powershell
uv venv --python 3.12
uv pip install -e ".[dev]"
.venv\Scripts\python -m asistente     # abre la app
.venv\Scripts\python -m pytest -q     # tests (sin material real: muestras generadas con ffmpeg)
```

- Cómo colaborar y reglas de la casa: [CONTRIBUTING.md](CONTRIBUTING.md)
- Arquitectura y fases: [docs/PLAN.md](docs/PLAN.md) · Lo último hecho: [docs/ESTADO.md](docs/ESTADO.md)
- Las animaciones de esta página se graban con la app real: [tests/grabar_demos.py](tests/grabar_demos.py)

## Licencia

[GPL-3.0 o posterior](LICENSE). Puedes usarla, estudiarla, cambiarla y compartirla, siempre que lo que compartas siga siendo libre.
ffmpeg va aparte, con su propia licencia GPL. Los avisos de todo lo que lleva el instalador están en [licencias/](licencias/).
