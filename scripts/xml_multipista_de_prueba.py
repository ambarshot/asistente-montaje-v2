"""XML de prueba para comprobar en Premiere las secuencias de varias pistas (Fase 5).

Uso:  .venv\\Scripts\\python scripts\\xml_multipista_de_prueba.py
Crea C:\\prueba\\Multipista\\ con material generado (nada real):
  - Camara A y Camara B (estéreo), una Sony de 4 canales y una grabadora WAV de 4 canales. Todos
    «graban» lo mismo: un pitido cada 5 s y un reloj en pantalla que marca la misma hora.
  - Un clip que no coincide con nada (Suelto.mp4).
Y el XML «Multipista de prueba.xml» con:
  - «Multicámara de prueba»: una pista de vídeo por cámara, cada una donde le toca; el audio de las
    cámaras desactivado y la grabadora abajo, sonando; marcadores de beat verdes y azules.
  - «Secuencias › Sin sincronizar»: una secuencia con el clip suelto (que sigue también en su bin).
"""

import dataclasses
import sys
from datetime import datetime
from fractions import Fraction
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "src"))
sys.path.insert(0, str(RAIZ / "scripts"))

from xml_de_prueba import X264, ffmpeg  # noqa: E402

from asistente.fcpxml import escribir_fcpxml  # noqa: E402
from asistente.fichas import ficha_desde_ffprobe  # noqa: E402
from asistente.montaje import Bin, Clip, Item, Marcador, Pista, Proyecto, Secuencia  # noqa: E402
from asistente.rutas import buscar_herramienta  # noqa: E402
from asistente.salida import guardar_seguro  # noqa: E402
from asistente.sonda import sondear  # noqa: E402

DESTINO = Path(r"C:\prueba\Multipista")
FPS = 25
BPM = 120
# (carpeta, archivo, empieza en el segundo…, dura, canales, tono del pitido)
CAMARAS = [
    ("Camara A", "A001.mp4", 2.0, 30, 2, 1000),
    ("Camara B", "B001.mp4", 5.2, 20, 2, 1000),
    ("Sony 4 canales", "C0001.mov", 4.0, 15, 4, 1000),
]
GRABADORA = ("Grabadora", "ZOOM0001.WAV", 0.0, 40, 4, 1000)


def _pitidos(desfase: float, segundos: float, canales: int, tono: int) -> list[str]:
    """Un pitido de 0,1 s cada 5 s de la hora común; cada canal con un tono distinto para reconocerlo."""
    canal = lambda n: f"0.5*sin(2*PI*{tono + 300 * n}*t)*lt(mod(t+{desfase}\\,5)\\,0.1)"  # noqa: E731
    expresiones = "|".join(canal(n) for n in range(canales))
    return ["-f", "lavfi", "-i", f"aevalsrc=exprs={expresiones}:s=48000:d={segundos}"]


def _imagen(texto: str, desfase: float, segundos: float) -> list[str]:
    filtro = (f"testsrc2=size=1280x720:rate={FPS}:duration={segundos},"
              f"drawtext=text='{texto}  %{{pts\\:hms\\:{desfase}}}':fontsize=64:fontcolor=white:x=40:y=40:"
              "box=1:boxcolor=black")
    return ["-f", "lavfi", "-i", filtro]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ffprobe = buscar_herramienta("ffprobe")
    if buscar_herramienta("ffmpeg") is None or ffprobe is None:
        sys.exit("Falta ffmpeg/ffprobe en tools\\ (ejecuta scripts\\preparar_herramientas.py).")

    def clip(carpeta: str, nombre: str, numero: int) -> Clip:
        ruta = DESTINO / carpeta / nombre
        ficha = ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)
        ficha = dataclasses.replace(ficha, camara=carpeta, fecha=datetime(2026, 11, 12, 20, 0, numero))
        return Clip(f"clip-{numero}", ficha, nombre)

    pistas, bins = [], []
    for numero, (carpeta, nombre, desfase, segundos, canales, tono) in enumerate(CAMARAS, start=1):
        (DESTINO / carpeta).mkdir(parents=True, exist_ok=True)
        sonido = ["-c:a", "aac", "-ac", "2"] if canales == 2 else ["-c:a", "pcm_s16le"]
        ffmpeg(*_imagen(carpeta, desfase, segundos), *_pitidos(desfase, segundos, canales, tono), *X264, *sonido,
               str(DESTINO / carpeta / nombre))
        c = clip(carpeta, nombre, numero)
        bins.append(Bin(carpeta, [c]))
        pistas.append(Pista(carpeta, [Item(c, round(desfase * FPS), 0, c.ficha.fotogramas)], audio_activo=False))

    carpeta, nombre, desfase, segundos, canales, tono = GRABADORA
    (DESTINO / carpeta).mkdir(parents=True, exist_ok=True)
    ffmpeg(*_pitidos(desfase, segundos, canales, tono), "-c:a", "pcm_s24le", str(DESTINO / carpeta / nombre))
    grabadora = clip(carpeta, nombre, 9)
    beats = [n * 60 / BPM for n in range(int(segundos * BPM / 60))]
    marcas = [Marcador(f"Compás {n // 4 + 1}" if n % 4 == 0 else "Beat", entrada=round(t * FPS),
                       color="azul" if n % 4 == 0 else None) for n, t in enumerate(beats)]
    grabadora.marcadores = list(marcas)
    bins.append(Bin(carpeta, [grabadora]))
    pistas.append(Pista(carpeta, [Item(grabadora, 0, 0, segundos * FPS)]))

    (DESTINO / "Camara A").mkdir(parents=True, exist_ok=True)
    ffmpeg(*_imagen("Suelto", 100, 8), "-f", "lavfi", "-i", "sine=frequency=300:duration=8:sample_rate=48000",
           *X264, "-c:a", "aac", "-ac", "2", str(DESTINO / "Camara A" / "Suelto.mp4"))
    suelto = clip("Camara A", "Suelto.mp4", 8)
    bins[0].hijos.append(suelto)

    multi = Secuencia("secuencia-multicamara", "Multicámara de prueba", Fraction(FPS), 1280, 720, pistas=pistas,
                      marcadores=list(marcas))
    fuera = Secuencia("secuencia-sin-sincronizar", "Sin sincronizar", Fraction(FPS), 1280, 720,
                      items=[Item(suelto, 0, 0, suelto.ficha.fotogramas)], carpeta=("Sin sincronizar",))
    proyecto = Proyecto("Multipista de prueba", bins=bins, secuencias=[multi, fuera])

    from asistente.xmeml import escribir_xmeml
    guardar_seguro(DESTINO / "Multipista de prueba.xml", escribir_xmeml(proyecto))
    guardar_seguro(DESTINO / "Multipista de prueba.fcpxml", escribir_fcpxml(proyecto))
    print(f"Listo: {DESTINO / 'Multipista de prueba.xml'}")
    for c in (i.clip for p in pistas for i in p.items):
        print(f"  {c.nombre}: pistas de audio {c.ficha.pistas_audio}")


if __name__ == "__main__":
    main()
