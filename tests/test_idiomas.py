import string

import pytest


@pytest.mark.parametrize(("sistema", "esperado"), [("es-MX", "es"), ("en-GB", "en"), ("fr-FR", "en")])
def test_idioma_del_sistema(monkeypatch, sistema, esperado):
    from asistente import idiomas

    monkeypatch.setattr(idiomas, "_idioma_sistema", lambda: sistema)
    assert idiomas.idioma_actual() == esperado


def test_eleccion_persistente_y_codigo_invalido(monkeypatch):
    from asistente import idiomas

    monkeypatch.setattr(idiomas, "_idioma_sistema", lambda: "es-ES")
    idiomas.cambiar_idioma("en")
    assert idiomas.idioma_actual() == "en"
    with pytest.raises(ValueError):
        idiomas.cambiar_idioma("../otro")
    assert idiomas.idioma_actual() == "en"


def test_catalogos_con_las_mismas_claves_y_huecos():
    from asistente import idiomas

    def campos(texto):
        return {campo for _, campo, _, _ in string.Formatter().parse(texto) if campo is not None}

    es, en = idiomas.textos("es"), idiomas.textos("en")
    assert idiomas.idiomas_disponibles() == {"es": "Español", "en": "English"}
    assert es.keys() == en.keys()
    assert es
    for clave in es:
        assert campos(es[clave]) == campos(en[clave]), clave


def test_traduce_y_recurre_al_espanol_si_falta_la_clave(monkeypatch):
    from asistente import idiomas

    idiomas.cambiar_idioma("en")
    assert idiomas.t("copia.verificando", n=4) == "Verifying 4 files."
    catalogos = {"en": {}, "es": idiomas.textos("es")}
    monkeypatch.setattr(idiomas, "textos", catalogos.__getitem__)
    assert idiomas.t("copia.verificando", n=4) == "Verificando 4 archivos."
    assert idiomas.t("clave.inexistente") == "clave.inexistente"
