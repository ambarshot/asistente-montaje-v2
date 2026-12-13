# Cómo colaborar

¡Gracias por querer echar una mano! Este proyecto está en **beta** y lo que más falta hace son opiniones de uso real.

## Si montas vídeo

- **Algo va mal:** abre una [incidencia «Algo va mal»](../../issues/new/choose). Adjunta el informe de la importación; no hace falta que subas tu material.
- **Una idea:** usa la plantilla «Idea o mejora».
- **Sin cuenta de GitHub:** el formulario corto que enlaza la [portada](README.md#cómo-dar-tu-opinión).

## Si programas

Necesitas Windows 10/11, Python 3.12, [uv](https://docs.astral.sh/uv/) y ffmpeg/ffprobe en el PATH (o en `tools/`, con `scripts\preparar_herramientas.py`).

```powershell
uv venv --python 3.12
uv pip install -e ".[dev]"
.venv\Scripts\python -m asistente          # abre la app
.venv\Scripts\python -m pytest -q          # todos los tests
.venv\Scripts\python -m pytest -q -m "not interfaz"   # sin las pruebas de pantalla (necesitan Edge)
```

Cómo está organizado: [docs/PLAN.md](docs/PLAN.md) (arquitectura y fases) y [docs/ESTADO.md](docs/ESTADO.md) (lo último que se hizo).

Reglas de la casa (también en [CLAUDE.md](CLAUDE.md)):

- **El material original no se toca nunca:** se copia y se verifica.
- **Todo local:** nada se sube a internet.
- **Tests primero** en la lógica importante. Sin material real: muestras pequeñas generadas con ffmpeg.
- **Un archivo raro no cuelga la app:** se anota en el informe y se sigue.
- Textos de la interfaz en español sencillo, y accesible con teclado.

Para cambios grandes, abre antes una incidencia o un debate y lo hablamos.

Al contribuir aceptas que tu código se publique con la misma licencia del proyecto ([GPL-3.0](LICENSE)).
