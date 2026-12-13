"""Voz: equipo y modelo, frases inventadas, injertos del glosario y lectura del sonido (sin modelo real)."""

import dataclasses

import numpy as np
import pytest

from ayudas import Ctx
from asistente import voz
from asistente.fichas import ficha_desde_ffprobe
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.voz import Frase, Palabra, Resultado, SinVoz


@pytest.mark.parametrize("gpu, memoria, nucleos, esperado", [
    (True, 8 * 2**30, 4, "large-v3"), (False, 16 * 2**30, 8, "medium"), (False, 16 * 2**30, 4, "small"),
    (False, 8 * 2**30, 16, "small")])
def test_modelo_recomendado_tabla(gpu, memoria, nucleos, esperado):
    assert voz.modelo_recomendado(gpu, memoria, nucleos) == esperado


def test_inventadas():
    assert voz.es_inventada("Subtítulos realizados por la comunidad de Amara.org", 0.0, -0.1)
    assert voz.es_inventada("¡Gracias por ver!", 0.5, -0.2)
    assert not voz.es_inventada("Gracias por venir, José.", 0.0, -0.2)
    assert not voz.es_inventada("Gracias por ver el ensayo con nosotros", 0.0, -0.1)
    assert voz.es_inventada("   ...  ", 0.0, 0.0)


def test_repetitiva():
    assert voz.repetitiva("sí sí sí sí sí sí sí sí sí")
    assert not voz.repetitiva("esto es una frase normal con muchas palabras distintas")


def _frase(texto, inicio=0.0):
    palabras, t = [], inicio
    for i, w in enumerate(texto.split()):
        palabras.append(Palabra(t, t + 0.3, (" " if i else "") + w))
        t += 0.4
    return Frase(inicio, t, texto, palabras)


def test_injertar_solo_el_termino():
    vieja = _frase("Hoy viene Agusttin a la grabación.")
    nueva = _frase("Hoy viene Agustín a grabación.")
    frase, cambios = voz.injertar(vieja, nueva, ["Agustín"])
    assert frase.texto == "Hoy viene Agustín a la grabación."   # lo demás no cambia («la» se queda)
    assert [(c.original, c.nuevo) for c in cambios] == [("Agusttin", "Agustín")]
    assert voz.injertar(_frase("en la boca"), _frase("en la Castellarri"), ["Castellarri"]) is None


def test_puede_tener():
    assert voz.puede_tener("Hoy viene Agusttin", ["Agustín"])
    assert not voz.puede_tener("Hoy viene Agustín", ["Agustín"])
    assert not voz.puede_tener("Hoy viene Ana", ["Ane"])   # términos cortos: no


def test_resultado_ida_y_vuelta_json():
    r = Resultado("es", 0.99, 12.0, 8.5, [_frase("Hola qué tal", 1.0)])
    assert Resultado.desde_dict(r.a_dict()) == r and not r.sin_voz and Resultado("es", 1, 1, 0).sin_voz


def test_leer_audio_de_clip_generado(tmp_path):
    ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("Sin ffmpeg")
    import subprocess
    ruta = tmp_path / "clip.mp4"
    subprocess.run([str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=4",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=4", "-ac", "2", "-shortest", str(ruta)],
                   check=True)
    ficha = ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)
    audio = voz.leer_audio(Ctx(), ffmpeg, ficha, tmp_path / "tmp")
    assert audio.dtype == np.float32 and abs(len(audio) / voz.FRECUENCIA - 4) < 0.1
    assert not list((tmp_path / "tmp").iterdir())
    with pytest.raises(SinVoz):
        voz.leer_audio(Ctx(), ffmpeg, dataclasses.replace(ficha, canales_audio=0), tmp_path / "tmp")


def test_ffmpeg_que_falla_no_es_sin_voz(tmp_path, monkeypatch):
    from asistente.procesos import FfmpegFallido

    def falla(*a, **k):
        raise FfmpegFallido("disco lleno")

    monkeypatch.setattr(voz, "ejecutar_ffmpeg", falla)
    ficha = type("F", (), {"canales_audio": 2, "duracion": 10, "ruta": tmp_path / "x.mp4"})()
    with pytest.raises(voz.LecturaFallida):
        voz.leer_audio(Ctx(), tmp_path / "ffmpeg.exe", ficha, tmp_path / "tmp")
    assert not issubclass(voz.LecturaFallida, SinVoz)


def test_modelo_a_medias_no_esta_listo(tmp_path):
    carpeta = tmp_path / "large-v3"
    carpeta.mkdir()
    for nombre in ("model.bin", "config.json", "tokenizer.json"):
        (carpeta / nombre).write_text("x")
    assert not voz.carpeta_lista(carpeta)                    # falta el vocabulario (se baja el último)
    (carpeta / "vocabulary.json").write_text("x")
    assert voz.carpeta_lista(carpeta)
    vacia = tmp_path / "otra"
    vacia.mkdir()
    (vacia / voz.MARCA_COMPLETO).write_text("{}")
    assert voz.carpeta_lista(vacia)


def test_cuda_a_medias_no_esta_lista(tmp_path, monkeypatch):
    monkeypatch.setattr(voz, "carpeta_cuda", lambda: tmp_path)
    for dll in voz.DLLS_CUDA:
        if dll != "cudnn64_9.dll":
            (tmp_path / dll).write_text("x")
    assert not voz.cuda_lista()
    (tmp_path / "cudnn64_9.dll").write_text("x")
    assert voz.cuda_lista()
