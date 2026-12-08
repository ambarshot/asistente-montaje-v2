"""Quién se compara con quién y cómo se forman los grupos (Fase 5). Sin sonido: `comparar` es falso."""

from datetime import datetime, timedelta
from fractions import Fraction
from pathlib import Path

from asistente.fichas import Ficha
from asistente.plan_sincronia import Mudo, hay_algo_que_sincronizar, sincronizar_fichas
from asistente.sincronia import Encaje

HORA = datetime(2026, 11, 10, 21, 0, 0)


def ficha(nombre, camara, empieza, dura, tipo="video", reloj=0.0):
    """`empieza`: segundo real en que arrancó; `reloj`: lo que adelanta el reloj de ese aparato."""
    return Ficha(Path("D:/Evento") / camara / nombre, tipo, Fraction(25) if tipo == "video" else None,
                 int(dura * 25) if tipo == "video" else 0, Fraction(dura), 1920, 1080, 0, None, 2, 48000,
                 HORA + timedelta(seconds=empieza + reloj), camara, False, (2,))


class Mundo:
    """Sabe cuándo empezó de verdad cada clip y contesta como lo haría la comparación por sonido."""

    def __init__(self, *fichas_con_inicio, dudosos=(), mudos=(), flojos=()):
        self.inicio = {f.ruta: t for f, t in fichas_con_inicio}
        self.fichas = [f for f, _ in fichas_con_inicio]
        self.dudosos, self.mudos, self.flojos = set(dudosos), set(mudos), set(flojos)
        self.llamadas = []

    def comparar(self, ref, clip, esperado):
        self.llamadas.append((ref.ruta.name, clip.ruta.name))
        for f in (ref, clip):
            if f.ruta.name in self.mudos:
                raise Mudo(f)
        desfase = self.inicio[clip.ruta] - self.inicio[ref.ruta]
        solape = min(float(ref.duracion), desfase + float(clip.duracion)) - max(0.0, desfase)
        if solape < 3:
            return Encaje(0.0, 0.1, 0.0, None, "sin_encaje")
        if clip.ruta.name in self.flojos:   # mucho ruido: no llega a encajar, pero se parece a su sitio
            return Encaje(desfase, 0.3, solape, None, "sin_encaje")
        if clip.ruta.name in self.dudosos or ref.ruta.name in self.dudosos:
            return Encaje(desfase, 0.45, solape, None, "dudoso", alternativa=desfase + 16)
        return Encaje(desfase, 0.9, solape, None, "seguro")


def mundo(*tripletas, **mas):
    """(nombre, cámara, empieza, dura[, tipo])"""
    return Mundo(*[(ficha(n, c, t, d, *resto), t) for n, c, t, d, *resto in tripletas], **mas)


def colocadas(r):
    return {c.ficha.ruta.name: (c.grupo, round(c.inicio, 3)) for c in r.colocadas}


def test_modo_cancion():
    m = mundo(("tema.wav", "Música", 0, 200, "audio"), ("T1.MP4", "A", 0, 200), ("T2.MP4", "A", 60.5, 40),
              ("T3.MP4", "B", -3, 30), ("otro.wav", "Zoom", 500, 30, "audio"))
    r = sincronizar_fichas(m.fichas, m.fichas[0].ruta, m.comparar)
    assert r.modo == "cancion" and r.grupos == 1
    assert colocadas(r) == {"tema.wav": (0, 0.0), "T1.MP4": (0, 0.0), "T2.MP4": (0, 60.5), "T3.MP4": (0, -3.0)}
    assert all(ref == "tema.wav" for ref, _ in m.llamadas)     # cada toma, solo contra la canción
    assert "otro.wav" not in [clip for _, clip in m.llamadas]
    assert r.fuera == []


def test_grabadora_con_dos_camaras_un_grupo():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", 10, 300), ("A002.MP4", "A", 320, 200),
              ("B001.MP4", "B", 5.2, 500))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert r.modo == "directo" and r.grupos == 1
    assert colocadas(r) == {"ZOOM0001.WAV": (0, 0.0), "A001.MP4": (0, 10.0), "A002.MP4": (0, 320.0),
                            "B001.MP4": (0, 5.2)}


def test_la_camara_que_empieza_antes_que_la_grabadora():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", -8, 300))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert colocadas(r) == {"A001.MP4": (0, 0.0), "ZOOM0001.WAV": (0, 8.0)}   # el grupo empieza en su primer clip


def test_dos_camaras_sin_grabadora():
    m = mundo(("A001.MP4", "A", 0, 400), ("A002.MP4", "A", 500, 100), ("B001.MP4", "B", 30, 100),
              ("B002.MP4", "B", 520, 50))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert r.grupos == 2
    assert colocadas(r) == {"A001.MP4": (0, 0.0), "B001.MP4": (0, 30.0), "A002.MP4": (1, 0.0), "B002.MP4": (1, 20.0)}


def test_dos_batallas_dos_grupos():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 300, "audio"), ("ZOOM0002.WAV", "Zoom", 1000, 300, "audio"),
              ("A001.MP4", "A", 5, 280), ("B001.MP4", "B", 8, 250), ("A002.MP4", "A", 1010, 200),
              ("B002.MP4", "B", 990, 280))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert r.grupos == 2
    assert colocadas(r) == {"ZOOM0001.WAV": (0, 0.0), "A001.MP4": (0, 5.0), "B001.MP4": (0, 8.0),
                            "B002.MP4": (1, 0.0), "ZOOM0002.WAV": (1, 10.0), "A002.MP4": (1, 20.0)}


def test_empieza_por_la_referencia_de_hora_mas_cercana():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 300, "audio"), ("ZOOM0002.WAV", "Zoom", 1000, 300, "audio"),
              ("ZOOM0003.WAV", "Zoom", 2000, 300, "audio"), ("A001.MP4", "A", 2010, 100))
    sincronizar_fichas(m.fichas, None, m.comparar)
    assert m.llamadas == [("ZOOM0003.WAV", "A001.MP4")]       # y para en el primer «seguro»


def test_segunda_vuelta_coloca_por_otra_camara():
    """C no coincide con la grabadora (ya se había parado), pero sí con B, que está colocada."""
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 100, "audio"), ("B001.MP4", "B", 50, 200), ("C001.MP4", "C", 150, 60))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert r.grupos == 1
    assert colocadas(r) == {"ZOOM0001.WAV": (0, 0.0), "B001.MP4": (0, 50.0), "C001.MP4": (0, 150.0)}


def test_dudoso_queda_fuera_con_motivo_y_candidato():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", 10, 300), ("B001.MP4", "B", 200, 12),
              dudosos={"B001.MP4"})
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert "B001.MP4" not in colocadas(r)
    (fuera,) = r.fuera
    assert fuera.ficha.ruta.name == "B001.MP4"
    assert "más de un sitio" in fuera.motivo
    assert fuera.referencia.ruta.name == "ZOOM0001.WAV"
    assert fuera.encaje.estado == "dudoso" and fuera.encaje.alternativa == 216
    assert (fuera.candidato.grupo, fuera.candidato.inicio) == (0, 200.0)   # dónde iría, en el grupo


def test_sin_encaje_queda_fuera_sin_candidato():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", 10, 300), ("B001.MP4", "B", 5000, 30))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    (fuera,) = r.fuera
    assert fuera.ficha.ruta.name == "B001.MP4" and fuera.candidato is None
    assert "No coincide" in fuera.motivo


def test_clip_mudo_queda_fuera_y_se_sigue():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("Dron.MP4", "Dron", 10, 300), ("B001.MP4", "B", 20, 100),
              mudos={"Dron.MP4"})
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert colocadas(r) == {"ZOOM0001.WAV": (0, 0.0), "B001.MP4": (0, 20.0)}
    (fuera,) = r.fuera
    assert fuera.ficha.ruta.name == "Dron.MP4" and fuera.sin_sonido and "sonido" in fuera.motivo
    assert [par for par in m.llamadas if par[1] == "Dron.MP4"] == [("ZOOM0001.WAV", "Dron.MP4")]   # no se insiste


def test_referencia_muda_no_tumba_nada():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("ZOOM0002.WAV", "Zoom", 0, 600, "audio"),
              ("A001.MP4", "A", 10, 300), mudos={"ZOOM0001.WAV"})
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert colocadas(r)["A001.MP4"][1] == 10.0


def test_clips_de_la_misma_camara_no_se_comparan():
    m = mundo(("A001.MP4", "A", 0, 100), ("A002.MP4", "A", 50, 100), ("B001.MP4", "B", 5000, 50),
              ("B002.MP4", "B", 6000, 50))
    sincronizar_fichas(m.fichas, None, m.comparar)
    camara = {f.ruta.name: f.camara for f in m.fichas}
    assert m.llamadas and all(camara[a] != camara[b] for a, b in m.llamadas)


def test_nada_que_sincronizar():
    una = [ficha("A001.MP4", "A", 0, 100), ficha("A002.MP4", "A", 200, 100)]
    assert not hay_algo_que_sincronizar(una, None)
    assert hay_algo_que_sincronizar(una + [ficha("B001.MP4", "B", 0, 100)], None)
    assert hay_algo_que_sincronizar(una + [ficha("ZOOM0001.WAV", "Zoom", 0, 100, "audio")], None)
    tema = ficha("tema.wav", "Música", 0, 100, "audio")
    assert hay_algo_que_sincronizar([una[0], tema], tema.ruta)
    assert not hay_algo_que_sincronizar([tema], tema.ruta)
    m = Mundo(*[(f, 0) for f in una])
    r = sincronizar_fichas(una, None, m.comparar)
    assert (r.colocadas, r.fuera, r.grupos, m.llamadas) == ([], [], 0, [])


def test_grabadora_en_archivos_por_pista_mismo_sitio():
    """Zoom que escribe un archivo por micro: misma toma, misma duración → van juntos sin compararlos."""
    m = mundo(("ZOOM0001_Tr1.WAV", "Zoom", 0, 600, "audio"), ("ZOOM0001_Tr2.WAV", "Zoom", 0, 600, "audio"),
              ("ZOOM0001_LR.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", 10, 300))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert colocadas(r) == {"ZOOM0001_Tr1.WAV": (0, 0.0), "ZOOM0001_Tr2.WAV": (0, 0.0), "ZOOM0001_LR.WAV": (0, 0.0),
                            "A001.MP4": (0, 10.0)}
    assert len(m.llamadas) == 1


def test_audio_de_grabadora_sin_ninguna_camara_queda_fuera():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("ZOOM0002.WAV", "Zoom", 5000, 60, "audio"),
              ("A001.MP4", "A", 10, 300))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert [f.ficha.ruta.name for f in r.fuera] == ["ZOOM0002.WAV"]
    assert "Ninguna cámara" in r.fuera[0].motivo


def test_clip_de_la_camara_de_referencia_que_va_solo_es_su_propio_grupo():
    """Sin grabadora, la cámara A hace de guía: lo que grabó ella sola sigue en la secuencia."""
    m = mundo(("A001.MP4", "A", 0, 100), ("A002.MP4", "A", 500, 100), ("B001.MP4", "B", 10, 50))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert colocadas(r) == {"A001.MP4": (0, 0.0), "B001.MP4": (0, 10.0), "A002.MP4": (1, 0.0)}
    assert r.fuera == []


def test_avisar_recibe_cada_comparacion():
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", 10, 300), ("B001.MP4", "B", 20, 100))
    vistos = []
    sincronizar_fichas(m.fichas, None, m.comparar, avisar=lambda hechos, total: vistos.append((hechos, total)))
    assert vistos == [(0, 2), (1, 2), (2, 2)]


def test_sin_encaje_dice_a_que_sitio_se_parecia_mas():
    """Pedido por el autor: lo que no encaja (mucho ruido) sale también con su mejor candidato."""
    m = mundo(("ZOOM0001.WAV", "Zoom", 0, 600, "audio"), ("A001.MP4", "A", 10, 300), ("B001.MP4", "B", 200, 12),
              flojos={"B001.MP4"})
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    (fuera,) = r.fuera
    assert "No coincide" in fuera.motivo and fuera.encaje.estado == "sin_encaje"
    assert fuera.referencia.ruta.name == "ZOOM0001.WAV"
    assert (fuera.candidato.grupo, fuera.candidato.inicio, fuera.candidato.encaje.confianza) == (0, 200.0, 0.3)


def test_sin_encaje_con_la_cancion_tambien_lleva_candidato():
    m = mundo(("tema.wav", "Música", 0, 200, "audio"), ("T1.MP4", "A", 60, 40), flojos={"T1.MP4"})
    r = sincronizar_fichas(m.fichas, m.fichas[0].ruta, m.comparar)
    (fuera,) = r.fuera
    assert fuera.candidato.inicio == 60 and fuera.referencia.ruta.name == "tema.wav"
    assert "T1.MP4" not in colocadas(r)


def test_grabadora_y_camara_en_la_misma_carpeta_si_se_comparan():
    """Material real (Fase 5 T12): sin marca en los metadatos, la «cámara» es el nombre de la carpeta, y la
    grabadora y la cámara pueden llamarse igual. Un audio suelto y un vídeo nunca son el mismo aparato."""
    m = mundo(("ZOOM0001.WAV", "Rodaje", 0, 120, "audio"), ("C0001.MP4", "Rodaje", 10, 30))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert ("ZOOM0001.WAV", "C0001.MP4") in m.llamadas
    assert colocadas(r) == {"ZOOM0001.WAV": (0, 0.0), "C0001.MP4": (0, 10.0)}


def test_clip_demasiado_corto_lo_dice():
    """Material real (Fase 5 T12): 8 tomas de 1–3 s salían como «no tiene sonido», y sí tenían."""
    m = mundo(("tema.wav", "Música", 0, 200, "audio"), ("T1.MP4", "A", 5, 2.4), ("T2.MP4", "A", 9, 10),
              mudos=("T1.MP4", "T2.MP4"))
    r = sincronizar_fichas(m.fichas, m.fichas[0].ruta, m.comparar)
    motivos = {x.ficha.ruta.name: x.motivo for x in r.fuera}
    assert motivos["T1.MP4"].startswith("Dura menos de 3 s") and motivos["T2.MP4"] == "No tiene sonido para comparar."
    m = mundo(("ZOOM.WAV", "Zoom", 0, 200, "audio"), ("C1.MP4", "A", 5, 2.4), mudos=("C1.MP4",))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert r.fuera[-1].motivo.startswith("Dura menos de 3 s") or any(
        x.motivo.startswith("Dura menos de 3 s") for x in r.fuera if x.ficha.ruta.name == "C1.MP4")


def test_toma_de_grabadora_por_pistas_sin_camara_queda_fuera():
    """Revisión de la Fase 5: dos archivos por micro de una toma sin cámara no forman un grupo de solo audio."""
    m = mundo(("ZOOM0001_Tr1.WAV", "Zoom", 0, 100, "audio"), ("ZOOM0001_Tr2.WAV", "Zoom", 0, 100, "audio"),
              ("ZOOM0002_Tr1.WAV", "Zoom", 500, 100, "audio"), ("ZOOM0002_Tr2.WAV", "Zoom", 500, 100, "audio"),
              ("C0001.MP4", "A", 10, 30))
    r = sincronizar_fichas(m.fichas, None, m.comparar)
    assert r.grupos == 1
    assert {x.ficha.ruta.name for x in r.fuera} == {"ZOOM0002_Tr1.WAV", "ZOOM0002_Tr2.WAV"}


def test_archivos_por_micro_se_comparan_una_vez():
    """Revisión de la Fase 5: con 4 archivos por micro, un clip que no casa no se compara 4 veces."""
    m = mundo(*[(f"ZOOM0001_Tr{n}.WAV", "Zoom", 0, 100, "audio") for n in range(1, 5)], ("B.MP4", "A", 900, 30))
    sincronizar_fichas(m.fichas, None, m.comparar)
    assert len(m.llamadas) == 1
