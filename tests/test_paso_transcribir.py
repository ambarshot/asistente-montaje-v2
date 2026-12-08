"""Paso «Transcribir» de principio a fin con un motor falso (sin modelo real ni internet)."""

import json
import os
import subprocess
from datetime import datetime, timedelta

import pytest

from ayudas import Ctx, huella_carpeta
from asistente import bd, voz
from asistente.descargas import ErrorDescarga
from asistente.fichas import ficha_desde_ffprobe
from asistente.pasos import Entorno, ejecutar_pasos
from asistente.pasos import transcribir as paso
from asistente.rutas import buscar_herramienta
from asistente.sonda import sondear
from asistente.trabajos import Cancelado
from asistente.voz import Frase, Palabra, Resultado

SOLO_VOZ = {"cfr": {"activo": False}, "proxies": {"activo": False}, "sincronizar": {"activo": False},
            "beats": {"activo": False}, "transcribir": {"activo": True, "idioma": "es", "modelo": "auto"},
            "xml": {"activo": False}}
HORA = datetime(2026, 11, 10, 10, 0, 0)


def _frase(texto, inicio):
    palabras, t = [], inicio
    for i, w in enumerate(texto.split()):
        palabras.append(Palabra(t, t + 0.3, (" " if i else "") + w))
        t += 0.4
    return Frase(inicio, t, texto, palabras)


class MotorFalso:
    creados = 0

    def __init__(self, nombre, gpu):
        MotorFalso.creados += 1
        self.transcritos, self.repasos = 0, 0

    def transcribir(self, ctx, audio, idioma="es", avance=None):
        self.transcritos += 1
        ctx.comprobar_cancelado()
        return Resultado(idioma, 1.0, len(audio) / voz.FRECUENCIA, 3.0,
                         [_frase("Hola, soy Agustin.", 0.5), _frase("Grabamos en Castellari.", 2.0)])

    def repasar(self, ctx, audio, frases, idioma, glosario, terminos=None):
        self.repasos += 1
        return []

    def cerrar(self):
        pass


@pytest.fixture(scope="session")
def clips(tmp_path_factory):
    ffmpeg, ffprobe = buscar_herramienta("ffmpeg"), buscar_herramienta("ffprobe")
    if ffmpeg is None or ffprobe is None:
        pytest.skip("Sin ffmpeg")
    raiz = tmp_path_factory.mktemp("voz")
    base = [str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=160x90:rate=25:duration=4"]
    subprocess.run(base + ["-f", "lavfi", "-i", "sine=frequency=300:duration=4", "-shortest", str(raiz / "A001.mp4")],
                   check=True)
    subprocess.run(base + ["-f", "lavfi", "-i", "sine=frequency=500:duration=4", "-shortest", str(raiz / "A002.mp4")],
                   check=True)
    subprocess.run(base + ["-an", str(raiz / "mudo.mp4")], check=True)
    return raiz, ffmpeg, ffprobe


@pytest.fixture(autouse=True)
def motor_falso(monkeypatch):
    MotorFalso.creados = 0
    monkeypatch.setattr(paso, "crear_motor", MotorFalso)
    monkeypatch.setattr(voz, "hay_nvidia", lambda: False)
    monkeypatch.setattr(voz, "modelo_listo", lambda nombre: True)


def _entorno(tmp_path, clips):
    import shutil
    raiz, ffmpeg, ffprobe = clips
    origen = tmp_path / "material"
    if not origen.exists():
        shutil.copytree(raiz, origen)
    proyecto = tmp_path / "proyecto"
    (proyecto / "_asistente").mkdir(parents=True, exist_ok=True)
    fichas = []
    for n, ruta in enumerate(sorted(origen.iterdir())):
        f = ficha_desde_ffprobe(sondear(ruta, ffprobe), ruta, ruta.stat().st_mtime)
        import dataclasses
        fichas.append(dataclasses.replace(f, fecha=HORA + timedelta(minutes=n), camara="Cámara A",
                                          tc_inicio="10:00:00:00"))
    return Entorno(proyecto=proyecto, con=bd.abrir_bd(proyecto), ffmpeg=ffmpeg, ffprobe=ffprobe, fichas=fichas,
                   carpetas={f.ruta: ("01",) for f in fichas}, nombre="Faro", tipo="cortometraje")


def test_transcribe_guarda_y_escribe_documentos(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    antes = huella_carpeta(tmp_path / "material")
    bd.poner_dato(entorno.con, "glosario", json.dumps(["Agustín", "Castellarri"]))
    r = ejecutar_pasos(Ctx(), entorno, SOLO_VOZ)["transcribir"]
    assert r.hechos == 3 and r.saltados == 0
    assert r.datos["sin_voz"] == ["mudo.mp4"] and r.datos["modelo"] == voz.modelo_recomendado(False)
    assert r.datos["correcciones"] == 4 and r.datos["dispositivo"] == "el procesador"
    txt = entorno.proyecto / "Documentos" / "Transcripción — Faro.txt"
    texto = txt.read_text(encoding="utf-8-sig")
    assert "[10:00:00:13] Hola, soy Agustín." in texto and "Grabamos en Castellarri." in texto
    assert "== mudo.mp4 ==\nCámara A" in texto and "(sin voz)" in texto
    assert huella_carpeta(tmp_path / "material") == antes
    assert not list((entorno.proyecto / "_asistente" / "tmp").glob("*"))


def test_segunda_vez_no_repite_y_glosario_nuevo_sin_whisper(tmp_path, clips):
    ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_VOZ)
    assert MotorFalso.creados == 1
    entorno = _entorno(tmp_path, clips)
    r = ejecutar_pasos(Ctx(), entorno, SOLO_VOZ)["transcribir"]
    assert r.hechos == 0 and r.saltados == 3 and MotorFalso.creados == 1     # ni se carga el modelo
    bd.poner_dato(entorno.con, "glosario", json.dumps(["Agustín"]))
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_VOZ)["transcribir"]
    assert r.datos["correcciones"] == 2 and MotorFalso.creados == 1          # «Agustin» → «Agustín» sin Whisper


def test_archivo_cambiado_se_repite(tmp_path, clips):
    ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_VOZ)
    cambiado = tmp_path / "material" / "A001.mp4"
    os.utime(cambiado, ns=(cambiado.stat().st_atime_ns, cambiado.stat().st_mtime_ns + 5_000_000_000))
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_VOZ)["transcribir"]
    assert r.hechos == 1 and r.saltados == 2


def test_sin_internet_error_y_los_demas_siguen(tmp_path, clips, monkeypatch):
    monkeypatch.setattr(voz, "modelo_listo", lambda nombre: False)

    def sin_red(*a, **k):
        raise ErrorDescarga("No he podido conectar a internet. Hace falta internet solo la primera vez.")

    monkeypatch.setattr(voz, "descargar_modelo", sin_red)
    entorno = _entorno(tmp_path, clips)
    ctx = Ctx()
    pasos = {**SOLO_VOZ, "xml": {"activo": True, "dia": False, "camara": False}}
    r = ejecutar_pasos(ctx, entorno, pasos)
    assert r["transcribir"].errores and "internet" in r["transcribir"].errores[0]
    assert "xml" in r                                                         # el XML se hace igual


def test_cancelar_sin_restos(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    with pytest.raises(Cancelado):
        ejecutar_pasos(Ctx(cancelar_tras=4), entorno, SOLO_VOZ)
    assert not list((entorno.proyecto / "_asistente" / "tmp").glob("*"))
    filas = entorno.con.execute("SELECT datos FROM transcripciones").fetchall()
    for fila in filas:                                                         # lo guardado, entero
        json.loads(fila["datos"])["resultado"]


def test_informe_tiene_apartado_de_transcripcion(tmp_path, clips):
    from asistente.informe import escribir_informe_preparacion
    entorno = _entorno(tmp_path, clips)
    r = ejecutar_pasos(Ctx(), entorno, SOLO_VOZ)
    html = escribir_informe_preparacion(entorno.proyecto, r, {"texto": "el procesador"}, []).read_text("utf-8")
    assert "<h2>Transcripción</h2>" in html and "3 clips transcritos ahora" in html and "mudo.mp4" in html


def test_guardar_glosario_corrige_y_deshace_al_momento(tmp_path, clips):
    entorno = _entorno(tmp_path, clips)
    ejecutar_pasos(Ctx(), entorno, SOLO_VOZ)
    r = paso.guardar_glosario(entorno.con, entorno.proyecto, entorno.fichas, "Faro", ["Agustín", "Castellarri"])
    assert r["corregidas"] == 4 and r["deshechas"] == 0
    txt = (entorno.proyecto / "Documentos" / "Transcripción — Faro.txt").read_text(encoding="utf-8-sig")
    assert "Agustín" in txt
    r = paso.guardar_glosario(entorno.con, entorno.proyecto, entorno.fichas, "Faro", [])
    assert r["deshechas"] == 4
    assert "Hola, soy Agustin." in (entorno.proyecto / "Documentos" / "Transcripción — Faro.txt").read_text(
        encoding="utf-8-sig")
    hallados = paso.transcritos(entorno.con, entorno.proyecto, entorno.fichas)
    assert [n for n, *_ in hallados.values()] == ["A001.mp4", "A002.mp4", "mudo.mp4"]


# ---- Revisión independiente de la Fase 6 ----

def test_fallo_pasajero_de_ffmpeg_no_queda_como_sin_voz(tmp_path, clips, monkeypatch):
    real = voz.leer_audio

    def falla_a001(ctx, ffmpeg, ficha, tmp):
        if ficha.ruta.name == "A001.mp4":
            raise voz.LecturaFallida("ffmpeg ha tardado demasiado")
        return real(ctx, ffmpeg, ficha, tmp)

    monkeypatch.setattr(voz, "leer_audio", falla_a001)
    ctx = Ctx()
    r = ejecutar_pasos(ctx, _entorno(tmp_path, clips), SOLO_VOZ)["transcribir"]
    assert "A001.mp4" not in r.datos["sin_voz"] and r.hechos == 2 and not r.errores
    assert any("A001.mp4" in i for i in ctx.incidencias)
    monkeypatch.setattr(voz, "leer_audio", real)
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_VOZ)["transcribir"]
    assert r.hechos == 1 and r.saltados == 2                       # se vuelve a intentar


class MotorQueFalla(MotorFalso):
    def transcribir(self, ctx, audio, idioma="es", avance=None):
        if MotorFalso.creados == 1 and self.transcritos == 0:
            self.transcritos += 1
            raise RuntimeError("CUDA failed with error out of memory")
        return super().transcribir(ctx, audio, idioma, avance)


def test_un_clip_que_falla_no_para_los_demas(tmp_path, clips, monkeypatch):
    monkeypatch.setattr(paso, "crear_motor", MotorQueFalla)
    ctx = Ctx()
    r = ejecutar_pasos(ctx, _entorno(tmp_path, clips), SOLO_VOZ)["transcribir"]
    assert r.hechos == 2 and not r.errores and any("A001.mp4" in i for i in ctx.incidencias)


def test_si_la_grafica_falla_al_transcribir_pasa_al_procesador(tmp_path, clips, monkeypatch):
    usados = []

    class MotorGrafica(MotorFalso):
        def __init__(self, nombre, gpu):
            super().__init__(nombre, gpu)
            self.gpu = gpu
            usados.append(gpu)

        def transcribir(self, ctx, audio, idioma="es", avance=None):
            if self.gpu:
                raise RuntimeError("CUDA failed with error out of memory")
            return super().transcribir(ctx, audio, idioma, avance)

    monkeypatch.setattr(paso, "crear_motor", MotorGrafica)
    monkeypatch.setattr(voz, "hay_nvidia", lambda: True)
    monkeypatch.setattr(voz, "cuda_lista", lambda: True)
    ctx = Ctx()
    r = ejecutar_pasos(ctx, _entorno(tmp_path, clips), SOLO_VOZ)["transcribir"]
    assert r.hechos == 3 and usados == [True, False] and r.datos["dispositivo"] == "el procesador"
    assert any("procesador" in i for i in ctx.incidencias)


def test_progreso_dentro_de_un_clip(tmp_path, clips, monkeypatch):
    class MotorConAvance(MotorFalso):
        def transcribir(self, ctx, audio, idioma="es", avance=None):
            avance(0.5)
            return super().transcribir(ctx, audio, idioma, avance)

    monkeypatch.setattr(paso, "crear_motor", MotorConAvance)
    ctx = Ctx()
    ejecutar_pasos(ctx, _entorno(tmp_path, clips), SOLO_VOZ)
    assert any("50 %" in t for t in ctx.textos)


def test_cambiar_idioma_repite(tmp_path, clips):
    ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), SOLO_VOZ)
    otro = {**SOLO_VOZ, "transcribir": {"activo": True, "idioma": "ca", "modelo": "auto"}}
    r = ejecutar_pasos(Ctx(), _entorno(tmp_path, clips), otro)["transcribir"]
    assert r.hechos == 2 and r.saltados == 1          # el mudo no tiene nada que repetir


def test_word_abierto_no_hace_fallar_el_paso(tmp_path, clips, monkeypatch):
    from asistente import documentos
    real = documentos._reemplazar

    def bloqueado(origen, destino):
        if str(destino).endswith(".docx"):
            raise PermissionError(13, "El proceso no tiene acceso al archivo")
        real(origen, destino)

    monkeypatch.setattr(documentos, "_reemplazar", bloqueado)
    entorno = _entorno(tmp_path, clips)
    ctx = Ctx()
    r = ejecutar_pasos(ctx, entorno, SOLO_VOZ)["transcribir"]
    assert r.hechos == 3 and not r.errores
    assert any("Cierra «Transcripción — Faro.docx»" in i for i in ctx.incidencias)
    assert not list((entorno.proyecto / "Documentos").glob("*.tmp"))
    assert (entorno.proyecto / "Documentos" / "Transcripción — Faro.txt").is_file()
