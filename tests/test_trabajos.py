import threading
import time

from asistente.trabajos import GestorTrabajos


def esperar(gestor, id_, estados=("terminado", "cancelado", "error"), limite=5):
    fin = time.monotonic() + limite
    while time.monotonic() < fin:
        info = gestor.obtener(id_)
        if info["estado"] in estados:
            return info
        time.sleep(0.01)
    raise AssertionError(f"El trabajo no acabó: {gestor.obtener(id_)}")


def test_termina_con_resultado():
    gestor = GestorTrabajos()
    id_ = gestor.lanzar("suma", lambda ctx, a, b: a + b, 2, 3)
    info = esperar(gestor, id_)
    assert info["estado"] == "terminado"
    assert info["resultado"] == 5
    assert info["tipo"] == "suma"
    assert info["error"] is None


def test_progreso_visible():
    gestor = GestorTrabajos()
    seguir = threading.Event()

    def trabajo(ctx):
        ctx.progreso(3, 10, "Revisando 3 de 10")
        ctx.incidencia("Un archivo raro")
        seguir.wait(5)

    id_ = gestor.lanzar("prueba", trabajo)
    fin = time.monotonic() + 5
    while gestor.obtener(id_)["hecho"] != 3 and time.monotonic() < fin:
        time.sleep(0.01)
    info = gestor.obtener(id_)
    assert info["estado"] == "en_marcha"
    assert (info["hecho"], info["total"], info["texto"]) == (3, 10, "Revisando 3 de 10")
    assert info["incidencias"] == ["Un archivo raro"]
    seguir.set()
    assert esperar(gestor, id_)["estado"] == "terminado"


def test_cancelar():
    gestor = GestorTrabajos()

    def eterno(ctx):
        while True:
            ctx.comprobar_cancelado()
            time.sleep(0.01)

    id_ = gestor.lanzar("eterno", eterno)
    assert gestor.cancelar(id_) is True
    info = esperar(gestor, id_)
    assert info["estado"] == "cancelado"
    assert info["texto"] == "Cancelado. No se ha cambiado nada."


def test_excepcion_es_error_y_sigue():
    gestor = GestorTrabajos()

    def roto(ctx):
        raise ValueError("fallo interno")

    info = esperar(gestor, gestor.lanzar("roto", roto))
    assert info["estado"] == "error"
    assert info["error"]["mensaje"] == "Algo ha fallado en este trabajo. La app sigue funcionando."
    assert "fallo interno" in info["error"]["detalle"]
    # La app sigue: otro trabajo funciona
    assert esperar(gestor, gestor.lanzar("ok", lambda ctx: 1))["estado"] == "terminado"


def test_id_desconocido():
    gestor = GestorTrabajos()
    assert gestor.obtener("nada") is None
    assert gestor.cancelar("nada") is False


def test_trabajos_viejos_se_olvidan():
    gestor = GestorTrabajos(guardar_terminados=3)
    seguir = threading.Event()
    lento = gestor.lanzar("lento", lambda ctx: seguir.wait(5))
    ids = []
    for n in range(6):
        ids.append(gestor.lanzar("suma", lambda ctx, a: a, n))
        esperar(gestor, ids[-1])
    assert [gestor.obtener(i) is not None for i in ids] == [False, False, False, True, True, True]
    assert gestor.obtener(lento)["estado"] == "en_marcha"  # el que sigue en marcha no se toca
    seguir.set()
    esperar(gestor, lento)


def test_error_para_el_usuario_conserva_su_mensaje():
    from asistente.trabajos import ErrorParaUsuario

    def trabajo(ctx):
        raise ErrorParaUsuario("No he encontrado vídeos en esta carpeta.", "0 vídeos")

    gestor = GestorTrabajos()
    info = esperar(gestor, gestor.lanzar("x", trabajo))
    assert info["estado"] == "error"
    assert info["error"] == {"mensaje": "No he encontrado vídeos en esta carpeta.", "detalle": "0 vídeos"}
    assert info["texto"] == "No he encontrado vídeos en esta carpeta."


def test_cancelar_todos_espera_a_que_acaben():
    import threading
    from asistente.trabajos import GestorTrabajos
    gestor, limpiado = GestorTrabajos(), threading.Event()

    def largo(ctx):
        try:
            while True:
                ctx.comprobar_cancelado()
                time.sleep(0.01)
        finally:
            time.sleep(0.1)  # p. ej. borrando sus .parte
            limpiado.set()

    id_ = gestor.lanzar("largo", largo)
    time.sleep(0.05)
    assert gestor.cancelar_todos(espera=5) is True
    assert limpiado.is_set() and gestor.obtener(id_)["estado"] == "cancelado"


def test_cancelar_todos_sin_trabajos():
    from asistente.trabajos import GestorTrabajos
    assert GestorTrabajos().cancelar_todos(espera=1) is True


def test_hay_en_marcha_por_tipo():
    gestor = GestorTrabajos()
    soltar = threading.Event()
    id_ = gestor.lanzar("importar", lambda ctx: soltar.wait(5))
    assert gestor.hay_en_marcha("importar", "analizar")
    assert not gestor.hay_en_marcha("xml")
    soltar.set()
    esperar(gestor, id_)
    assert not gestor.hay_en_marcha("importar")
