"""Proyecto de prueba para Premiere: un clip 4K y un clip vertical de móvil con fps variable,
importados y pasados por Preparar (con la gráfica si la hay).

Uso: .venv\\Scripts\\python scripts\\proyecto_preparar_de_prueba.py [carpeta]   (por defecto C:\\prueba\\Preparar)
Borra y rehace esa carpeta entera: no pongas nada tuyo dentro.
"""

import shutil
import subprocess
import sys
from pathlib import Path

from asistente.importar import importar
from asistente.plan_importacion import analizar
from asistente.plantillas import cargar_plantillas
from asistente.preparar import preparar
from asistente.proyecto import crear_proyecto
from asistente.rutas import buscar_herramienta

VFR = "select='not(eq(mod(n\\,7)\\,3))*not(eq(mod(n\\,11)\\,5))'"


class Ctx:
    def progreso(self, hecho, total, texto):
        print(f"  {texto}", flush=True)

    def incidencia(self, texto):
        print(f"  ! {texto}", flush=True)

    def detalle(self, **campos):
        pass

    def comprobar_cancelado(self):
        pass


def ffmpeg(*args):
    subprocess.run([str(buscar_herramienta("ffmpeg")), "-v", "error", "-y", *args], check=True)


def main():
    raiz = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\prueba\Preparar")
    if raiz.exists():
        shutil.rmtree(raiz)
    sony = raiz / "Tarjetas" / "Sony" / "PRIVATE" / "M4ROOT" / "CLIP"
    iphone = raiz / "Tarjetas" / "iPhone" / "DCIM" / "100APPLE"
    sony.mkdir(parents=True)
    iphone.mkdir(parents=True)

    print("Creando el clip 4K (C0001.MP4)…")
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=3840x2160:rate=25:duration=8",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=8:sample_rate=48000",
           "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-ac", "2",
           "-timecode", "10:00:00:00", "-metadata", "creation_time=2026-11-10T10:00:00Z", str(sony / "C0001.MP4"))

    print("Creando el clip vertical de móvil con fps variable (IMG_0100.MOV)…")
    base = raiz / "base.mov"
    # Imagen de pie de verdad (1080×1920), guardada tumbada + marca de giro, como un iPhone en vertical.
    ffmpeg("-f", "lavfi", "-i", "testsrc=size=1080x1920:rate=30:duration=8",
           "-f", "lavfi", "-i", "sine=frequency=660:duration=8:sample_rate=48000",
           "-vf", f"transpose=2,{VFR}", "-fps_mode", "vfr", "-c:v", "libx265", "-preset", "fast", "-pix_fmt", "yuv420p10le",
           "-x265-params", "log-level=error", "-tag:v", "hvc1", "-c:a", "aac", "-ac", "2", str(base))
    ffmpeg("-display_rotation", "-90", "-i", str(base), "-map", "0", "-c", "copy",
           "-metadata", "com.apple.quicktime.make=Apple", "-metadata", "com.apple.quicktime.model=iPhone 15",
           "-metadata", "creation_time=2026-11-10T11:00:00Z", "-movflags", "use_metadata_tags",
           "-timecode", "11:00:00:00", str(iphone / "IMG_0100.MOV"))
    base.unlink()

    print("Creando el proyecto e importando…")
    proyecto = crear_proyecto(raiz, "Prueba Preparar", "cortometraje", cargar_plantillas()["dia_camara"])
    plan = analizar(Ctx(), proyecto, [raiz / "Tarjetas"], "copiar", None)
    importado = importar(Ctx(), proyecto, plan["importacion"])

    print("Preparando (fps fijos, proxies y XML)…")
    r = preparar(Ctx(), proyecto, {"cfr": {"activo": True}, "proxies": {"activo": True, "solo_pesados": True},
                                   "xml": {"activo": True}})
    print()
    print("Proyecto:        ", proyecto)
    print("XML rápido:      ", importado["xml"])
    print("XML preparado:   ", r["xml"])
    print("Informe:         ", r["informe_html"])
    print("Vídeo hecho con: ", r["codificador"]["texto"])
    print("Pasos:           ", r["pasos"])
    for carpeta in ("Convertidos", "Proxies"):
        for archivo in sorted((proyecto / carpeta).rglob("*.*")):
            print(f"{carpeta + ':':17}", archivo)


if __name__ == "__main__":
    main()
