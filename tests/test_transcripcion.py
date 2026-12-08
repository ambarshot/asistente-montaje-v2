"""Transcripción ya hecha: glosario (aplicar y deshacer), buscar y timecodes. Sin Whisper."""

import copy
from fractions import Fraction

import pytest

from asistente.transcripcion import Transcripcion, aplicar_glosario, buscar, decidir, leer_glosario, tc_de
from asistente.voz import Frase, Palabra, Resultado


def _frase(texto, inicio=0.0):
    palabras, t = [], inicio
    for i, w in enumerate(texto.split()):
        palabras.append(Palabra(t, t + 0.3, (" " if i else "") + w))
        t += 0.4
    return Frase(inicio, t, texto, palabras)


def _t(*textos):
    return Transcripcion(Resultado("es", 1.0, 60, 50, [_frase(x, 10.0 * n) for n, x in enumerate(textos)]))


@pytest.mark.parametrize("escrito, termino, si", [
    ("Agustin", "Agustín", True), ("Ana", "Ane", False), ("Agustina", "Agustín", False),
    ("barata", "burrata", False), ("Valensia", "Valencia", False), ("Agustín", "Agustín", False),
    ("Castellari", "Castellarri", True)])
def test_decidir_tabla(escrito, termino, si):
    assert decidir(escrito, termino) is si


def test_leer_glosario():
    assert leer_glosario(" José \n\nANA\nana\nCastellarri ") == ["José", "ANA", "Castellarri"]


def test_glosario_anadir_y_quitar_vuelve_al_original():
    t = _t("Hoy viene Agustin a Castellari.", "Agustin, ven.")
    antes = copy.deepcopy(t.resultado)
    assert aplicar_glosario(t, ["Agustín", "Castellarri"]) == (3, 0)
    assert [f.texto for f in t.resultado.frases] == ["Hoy viene Agustín a Castellarri.", "Agustín, ven."]
    assert aplicar_glosario(t, ["Agustín", "Castellarri"]) == (0, 0)      # otra vez: nada nuevo
    assert aplicar_glosario(t, ["Castellarri"]) == (0, 2)
    assert [f.texto for f in t.resultado.frases] == ["Hoy viene Agustin a Castellarri.", "Agustin, ven."]
    aplicar_glosario(t, [])
    assert [f.texto for f in t.resultado.frases] == [f.texto for f in antes.frases]
    assert Transcripcion.desde_dict(t.a_dict()) == t


def test_buscar_sin_tildes_ni_mayusculas():
    t = _t("Hola, José.", "Esto no", "JOSE ha venido")
    r = buscar({"C/a.mp4": ("a.mp4", t, None, Fraction(25))}, "jose")
    assert [(c.nombre, round(c.inicio, 1), c.tc) for c in r] == [("a.mp4", 0.4, "00:00:00:10"),
                                                                ("a.mp4", 20.0, "00:00:20:00")]


def test_buscar_palabra_entera_y_frases():
    t = _t("La joseta no cuenta", "dijo que vendría mañana")
    assert buscar({"a": ("a", t, None, None)}, "jose") == []
    assert len(buscar({"a": ("a", t, None, None)}, "que   vendria")) == 1
    assert buscar({"a": ("a", t, None, None)}, "  ,, ") == []


def test_tc_con_timecode_del_clip():
    assert tc_de(2.0, "10:00:00:00", Fraction(25)) == "10:00:02:00"
    assert tc_de(0.5, None, Fraction(25)) == "00:00:00:12" or tc_de(0.5, None, Fraction(25)) == "00:00:00:13"


def test_glosario_con_limites():
    from asistente.transcripcion import MAX_TERMINOS, leer_glosario
    lista = leer_glosario("\n".join(f"Nombre{i}" for i in range(MAX_TERMINOS + 50)) + "\n" + "x" * 300)
    assert len(lista) == MAX_TERMINOS and all(len(t) <= 80 for t in lista)


def test_quitar_un_termino_lo_saca_de_repasados():
    t = _t("Hoy viene Agustin.")
    aplicar_glosario(t, ["Agustín", "Castellarri"])
    t.repasados = ["Agustín", "Castellarri"]
    aplicar_glosario(t, ["Castellarri"])
    assert t.repasados == ["Castellarri"]
