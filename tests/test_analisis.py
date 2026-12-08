"""Análisis puro (Fase 7): medidas sintéticas → avisos, tramos y nota explicada."""

import numpy as np

from asistente.analisis import Evento, Medidas, eventos, referencia_nitidez, tramos

PASO = 0.2


def medidas(segundos=10.0, nitidez=100.0, media=120.0, dx=0.0, audio_db=-20.0):
    n = int(segundos / PASO)
    mov = np.zeros((n, 3), np.float32)
    mov[:, 0], mov[:, 2] = dx, 0.5
    m_audio = int(segundos / 0.05)
    return Medidas(PASO, 320, np.full(n, media, np.float32), np.zeros(n, np.float32),
                   np.full(n, nitidez, np.float32), mov, np.zeros(n, np.float32),
                   0.05, np.full(m_audio, audio_db, np.float32), np.full(m_audio, audio_db + 3, np.float32))


def tipos(evs):
    return [(e.tipo, e.inicio, e.fin) for e in evs]


def test_clip_bueno_sin_avisos_y_nota_100():
    m = medidas()
    evs = eventos(m)
    assert evs == []
    t = tramos(m, evs, 10.0)
    assert [(x.inicio, x.fin, x.nota) for x in t] == [(0.0, 5.0, 100), (5.0, 10.0, 100)]


def test_desenfoque_en_medio():
    m = medidas()
    m.nitidez[20:35] = 10.0          # del 4 al 7
    evs = eventos(m)
    assert tipos(evs) == [("desenfoque", 4.0, 7.0)]
    t = tramos(m, evs, 10.0)
    assert t[0].nota == 60 and "−40: Desenfocado del 0:04 al 0:07" in t[0].razones


def test_todo_desenfocado_es_intencionado():
    m = medidas()
    m.nitidez[:40] = 10.0
    assert eventos(m) == []


def test_sub_y_sobreexpuesto():
    m = medidas()
    m.medias[:10] = 10.0
    m.medias[30:45], m.quemados[30:45] = 220.0, 0.6
    assert {e.tipo for e in eventos(m)} >= {"subexpuesto", "sobreexpuesto"}


def test_imagen_movida():
    m = medidas()
    rng = np.random.default_rng(3)
    m.movimiento[10:30, 0] = rng.normal(0, 40, 20)   # tirones grandes de 2 a 6 s
    evs = [e for e in eventos(m) if e.tipo == "movida"]
    assert evs and evs[0].inicio <= 2.4 and evs[0].fin >= 5.6


def test_barrido_intencionado_no_resta():
    m = medidas(dx=8.0)              # 2,5 % del ancho cada muestra, siempre a la derecha
    evs = eventos(m)
    assert [e.tipo for e in evs] == ["barrido"]
    t = tramos(m, evs, 10.0)
    assert t[0].nota == 100 and any("no resta" in r for r in t[0].razones)


def test_borroso_por_barrido():
    m = medidas()
    m.movimiento[15:30, 0] = 8.0
    m.nitidez[15:30] = 10.0
    assert "borroso_barrido" in [e.tipo for e in eventos(m)]


def test_audio_saturado_y_silencio():
    m = medidas()
    m.sostenido_db[40:60] = 0.0
    m.rms_db[100:200] = -70.0        # 5 s
    assert {e.tipo for e in eventos(m)} == {"saturado", "silencio"}


def test_cortes_parten_los_tramos():
    m = medidas(segundos=12.0)
    m.cambio[30] = 0.8               # corte a los 6 s
    m.movimiento[30, 2] = 0.05
    evs = eventos(m)
    assert ("corte", 6.0, 6.0) in tipos(evs)
    assert [(x.inicio, x.fin) for x in tramos(m, evs, 12.0)] == [(0.0, 6.0), (6.0, 12.0)]


def test_tramo_corto_se_une_y_premio_de_nitidez():
    m = medidas(segundos=3.0, nitidez=200.0)
    evs = [Evento("corte", 1.0, 1.0)]
    t = tramos(m, evs, 3.0, nitidez_proyecto=100.0)
    assert [(x.inicio, x.fin, x.nota) for x in t] == [(0.0, 3.0, 100)]
    assert referencia_nitidez(m) == 200.0
    t = tramos(medidas(segundos=3.0, nitidez=150.0), [], 3.0, pesos={"desenfoque": 40}, nitidez_proyecto=100.0)
    assert t[0].nota == 100 and t[0].razones == ["+5: más nítido que la media del proyecto"]


def test_medidas_ida_y_vuelta(tmp_path):
    m = medidas()
    m.guardar(tmp_path / "a" / "x.npz")
    otra = Medidas.cargar(tmp_path / "a" / "x.npz")
    assert otra.paso == m.paso and otra.ancho == 320 and np.array_equal(otra.nitidez, m.nitidez)
    assert Medidas.cargar(tmp_path / "no.npz") is None and not list(tmp_path.rglob("*.tmp"))


def test_vaiven_de_camara_en_mano_no_es_barrido():
    m = medidas(dx=4.0)              # 1,25 % del ancho cada muestra: deriva de cámara en mano
    assert eventos(m) == []


def test_barrido_corto_no_cuenta_y_seguidos_se_juntan():
    m = medidas()
    m.movimiento[5:11, 0] = 8.0      # 1,2 s: demasiado corto
    m.movimiento[20:30, 0] = 8.0     # 2 s
    m.movimiento[33:43, 0] = 8.0     # 2 s, tras 0,6 s de parón
    assert [(e.tipo, e.inicio, e.fin) for e in eventos(m)] == [("barrido", 4.2, 8.6)]   # la dirección se confirma a la segunda muestra


def test_aviso_de_un_instante_se_dice_en():
    from asistente.analisis import texto_evento
    assert texto_evento(Evento("saturado", 0.0, 0.05)) == "Audio saturado en 0:00"
    assert texto_evento(Evento("saturado", 3.0, 5.0)) == "Audio saturado del 0:03 al 0:05"


def test_medidas_danadas_se_vuelven_a_medir(tmp_path):
    ruta = tmp_path / "x.npz"
    medidas().guardar(ruta)
    ruta.write_bytes(ruta.read_bytes()[:100])          # truncado (cierre brusco)
    assert Medidas.cargar(ruta) is None
    ruta.write_bytes(b"")
    assert Medidas.cargar(ruta) is None


def test_clip_negro_entero_no_llega_a_selects():
    m = medidas(media=3.0)
    t = tramos(m, eventos(m), 10.0)
    assert t and all(x.nota < 70 for x in t)
    assert any("casi todo el tramo" in r for r in t[0].razones)


def test_un_defecto_pequeno_no_veta():
    from asistente.analisis import Evento
    t = tramos(medidas(), [Evento("subexpuesto", 0.0, 1.0)], 8.0)
    assert t[0].nota == 75


def test_clip_largo_con_pocas_muestras_no_juzga_el_movimiento():
    """A 1 muestra/s entre fotogramas pasa demasiado: ni «movida» ni «barrido» serían de fiar."""
    m = medidas(segundos=120.0)
    m.paso = 1.0
    n = len(m.nitidez)
    m.medias, m.quemados, m.nitidez, m.cambio = (np.resize(x, 120) for x in (m.medias, m.quemados, m.nitidez,
                                                                              m.cambio))
    m.movimiento = np.zeros((120, 3), np.float32)
    m.movimiento[:, 2] = 0.5
    m.movimiento[::2, 0] = 40.0                           # vaivén enorme entre muestras
    assert n and not {e.tipo for e in eventos(m)} & {"movida", "barrido"}
