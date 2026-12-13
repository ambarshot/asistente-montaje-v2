"""Convierte un trozo de una grabación de pantalla en un GIF ligero para la portada de GitHub.

Uso: .venv\\Scripts\\python scripts\\video_a_gif.py grabacion.webm demo.gif INICIO DURACION
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from asistente.rutas import buscar_herramienta  # noqa: E402


def video_a_gif(origen: Path, destino: Path, inicio: float, duracion: float,
                ancho: int = 960, fps: int = 12) -> Path:
    """Recorta [inicio, inicio+duracion], escala a `ancho` y usa una paleta propia (colores fieles, poco peso)."""
    ffmpeg = buscar_herramienta("ffmpeg")
    if ffmpeg is None:
        raise SystemExit("Falta ffmpeg: instálalo o ejecuta scripts\\preparar_herramientas.py")
    destino = Path(destino)
    destino.parent.mkdir(parents=True, exist_ok=True)
    filtro = (f"fps={fps},scale={ancho}:-1:flags=lanczos,split[a][b];"
              "[a]palettegen=max_colors=128:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle")
    subprocess.run([str(ffmpeg), "-v", "error", "-y", "-ss", f"{inicio:.2f}", "-t", f"{duracion:.2f}",
                    "-i", str(origen), "-filter_complex", filtro, "-loop", "0", str(destino)], check=True)
    return destino


if __name__ == "__main__":
    if len(sys.argv) != 5:
        raise SystemExit(__doc__)
    video_a_gif(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]))
