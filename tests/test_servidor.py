import time

import pytest
from fastapi.testclient import TestClient

from asistente import __version__, acerca
from asistente.servidor import config_servidor, crear_app, puerto_libre
from asistente.trabajos import GestorTrabajos

CLAVE = "clave-de-prueba"


@pytest.fixture
def cliente():
    app = crear_app(CLAVE, GestorTrabajos())
    with TestClient(app, base_url="http://127.0.0.1") as c:
        c.headers["X-Clave"] = CLAVE
        yield c


def esperar_fin(cliente, id_):
    for _ in range(500):
        info = cliente.get(f"/api/trabajos/{id_}").json()
        if info["estado"] != "en_marcha":
            return info
        time.sleep(0.01)
    raise AssertionError(info)


def test_sin_clave_403(cliente):
    for metodo, ruta in [("get", "/api/salud"), ("post", "/api/carpeta"), ("get", "/api/acerca")]:
        r = getattr(cliente, metodo)(ruta, headers={"X-Clave": "otra"})
        assert r.status_code == 403
    sin = TestClient(cliente.app, base_url="http://127.0.0.1")
    assert sin.get("/api/salud").status_code == 403


def test_salud(cliente):
    assert cliente.get("/api/salud").json() == {"version": __version__}


def test_index_lleva_clave(cliente):
    r = TestClient(cliente.app, base_url="http://127.0.0.1").get("/")
    assert r.status_code == 200
    assert f'<meta name="clave" content="{CLAVE}">' in r.text
    assert "{{CLAVE}}" not in r.text
    assert TestClient(cliente.app, base_url="http://127.0.0.1").get("/web/app.js").status_code == 200


def test_carpeta_ok_y_ko(cliente, tmp_path):
    carpeta = tmp_path / "Año ñ"
    carpeta.mkdir()
    r = cliente.post("/api/carpeta", json={"ruta": str(carpeta)})
    assert r.status_code == 200
    assert r.json() == {"ruta": str(carpeta), "nombre": "Año ñ"}

    r = cliente.post("/api/carpeta", json={"ruta": str(tmp_path / "no")})
    assert r.status_code == 422
    assert r.json()["mensaje"].startswith("No encuentro esa carpeta.")
    assert "detalle" in r.json()


def test_trabajo_de_principio_a_fin(cliente, tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"12345")
    r = cliente.post("/api/trabajos", json={"tipo": "revisar", "ruta": str(tmp_path)})
    assert r.status_code == 200
    info = esperar_fin(cliente, r.json()["id"])
    assert info["estado"] == "terminado"
    assert info["resultado"]["por_tipo"]["video"] == {"archivos": 1, "bytes": 5}


def test_trabajo_con_carpeta_mala(cliente, tmp_path):
    r = cliente.post("/api/trabajos", json={"tipo": "revisar", "ruta": str(tmp_path / "no")})
    assert r.status_code == 422


def test_trabajo_tipo_desconocido(cliente, tmp_path):
    r = cliente.post("/api/trabajos", json={"tipo": "borrar", "ruta": str(tmp_path)})
    assert r.status_code == 422


def test_cancelar_trabajo(cliente):
    gestor = cliente.app.state.gestor

    def eterno(ctx):
        while True:
            ctx.comprobar_cancelado()
            time.sleep(0.01)

    id_ = gestor.lanzar("eterno", eterno)
    assert cliente.post(f"/api/trabajos/{id_}/cancelar").status_code == 200
    assert esperar_fin(cliente, id_)["estado"] == "cancelado"
    assert cliente.get("/api/trabajos/nada").status_code == 404
    assert cliente.post("/api/trabajos/nada/cancelar").status_code == 404


def test_acerca(cliente, monkeypatch, tmp_path):
    (tmp_path / "GPL-3.0.txt").write_text("GPL", encoding="utf-8")
    monkeypatch.setattr(acerca, "carpeta_licencias", lambda: tmp_path)
    monkeypatch.setattr(acerca, "version_herramienta", lambda n: f"{n} version 9.0")
    datos = cliente.get("/api/acerca").json()
    assert datos["version"] == __version__
    assert datos["herramientas"] == [
        {"nombre": "ffmpeg", "version": "ffmpeg version 9.0"},
        {"nombre": "ffprobe", "version": "ffprobe version 9.0"},
    ]
    assert datos["licencias"] == ["GPL-3.0.txt"]
    assert datos["carpeta_licencias"] == str(tmp_path)


def test_version_herramienta_ausente(monkeypatch):
    monkeypatch.setattr(acerca, "buscar_herramienta", lambda n: None)
    assert acerca.version_herramienta("ffmpeg") is None


def test_solo_localhost():
    puerto = puerto_libre()
    assert 1024 < puerto < 65536
    config = config_servidor(crear_app(CLAVE, GestorTrabajos()), puerto)
    assert config.host == "127.0.0.1"
    assert config.port == puerto


def test_rechaza_otro_host(cliente):
    """Defensa contra 'DNS rebinding': una web que se haga pasar por 127.0.0.1 no
    puede leer la página (ni su clave) ni usar la API."""
    for ruta in ("/", "/api/salud"):
        assert cliente.get(ruta, headers={"Host": "evil.test"}).status_code == 400
    assert cliente.get("/api/salud", headers={"Host": "127.0.0.1:8765"}).status_code == 200


def test_api_xml_de_principio_a_fin(cliente, muestras):
    r = cliente.post("/api/trabajos", json={"tipo": "xml", "ruta": str(muestras)})
    assert r.status_code == 200
    info = esperar_fin(cliente, r.json()["id"])
    assert info["estado"] == "terminado", info
    assert info["resultado"]["xml"].endswith("Rodaje día 1 — Premiere y DaVinci.xml")


def test_abrir_salida_solo_abre_la_carpeta_de_xml(cliente, monkeypatch):
    from asistente import salida, servidor

    abiertas = []
    monkeypatch.setattr(servidor, "abrir_en_explorador", abiertas.append)
    salida.carpeta_xml().mkdir(parents=True)
    r = cliente.post("/api/abrir-salida", json={"ruta": "C:/Windows"})
    assert r.status_code == 200
    assert abiertas == [salida.carpeta_xml()]


def test_abrir_salida_sin_xml_todavia(cliente, monkeypatch):
    from asistente import servidor

    monkeypatch.setattr(servidor, "abrir_en_explorador", lambda c: None)
    r = cliente.post("/api/abrir-salida", json={})
    assert r.status_code == 404
    assert r.json()["mensaje"] == "Todavía no hay ningún XML guardado."


# --- Fase 3: proyectos, plantillas e importación ---
from pathlib import Path  # noqa: E402

from asistente import servidor as modulo_servidor  # noqa: E402


def test_sin_clave_403_rutas_nuevas(cliente):
    for metodo, ruta in [("get", "/api/proyectos/recientes"), ("post", "/api/proyectos"),
                         ("post", "/api/proyectos/abrir"), ("get", "/api/plantillas"),
                         ("post", "/api/plantillas"), ("delete", "/api/plantillas/x"), ("post", "/api/abrir")]:
        assert getattr(cliente, metodo)(ruta, headers={"X-Clave": "otra"}).status_code == 403, ruta


def test_crear_y_abrir_proyecto(cliente, tmp_path):
    r = cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "Mi corto",
                                             "tipo": "cortometraje", "plantilla": "ficcion"})
    assert r.status_code == 200, r.text
    datos = r.json()
    assert datos["nombre"] == "Mi corto" and datos["plantilla"] == "Ficción (corto / largo)"
    assert (tmp_path / "Mi corto" / "01_BRUTOS").is_dir()
    assert cliente.get("/api/proyectos/recientes").json()[0]["nombre"] == "Mi corto"
    r = cliente.post("/api/proyectos/abrir", json={"ruta": str(tmp_path / "Mi corto")})
    assert r.status_code == 200 and r.json()["tipo"] == "cortometraje"
    r = cliente.post("/api/proyectos/abrir", json={"ruta": str(tmp_path)})
    assert r.status_code == 422 and "no es un proyecto" in r.json()["mensaje"]


def test_crear_proyecto_errores(cliente, tmp_path):
    r = cliente.post("/api/proyectos", json={"padre": str(tmp_path / "no existe"), "nombre": "P",
                                             "tipo": "reel", "plantilla": "dia_camara"})
    assert r.status_code == 422
    r = cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "P", "tipo": "reel",
                                             "plantilla": "no-existe"})
    assert r.status_code == 422 and "plantilla" in r.json()["mensaje"]


def test_plantillas_api(cliente):
    lista = cliente.get("/api/plantillas").json()
    assert {p["id"] for p in lista} >= {"dia_camara", "ficcion"} and lista[0]["id"] == "dia_camara"
    assert all("de_serie" in p and "destinos" in p for p in lista)
    r = cliente.post("/api/plantillas", json={"nombre": "", "destinos": {"video": "/x"}})
    assert r.status_code == 422 and len(r.json()["errores"]) >= 2
    r = cliente.post("/api/plantillas", json={"nombre": "Mía", "destinos": {"video": "BRUTOS/{camara}"}})
    assert r.status_code == 200
    id_ = r.json()["id"]
    assert cliente.delete(f"/api/plantillas/{id_}").status_code == 200
    assert cliente.delete("/api/plantillas/dia_camara").status_code == 422


def test_analizar_e_importar_de_principio_a_fin(cliente, rodaje, tmp_path):
    cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "Corto", "tipo": "cortometraje",
                                         "plantilla": "dia_camara"})
    r = cliente.post("/api/trabajos", json={"tipo": "analizar", "origenes": [str(rodaje / "Tarjeta A")],
                                            "modo": "copiar"})
    assert r.status_code == 200, r.text
    analisis = esperar_fin(cliente, r.json()["id"])
    assert analisis["estado"] == "terminado", analisis
    plan = analisis["resultado"]
    assert plan["videos"] == 1 and plan["espacio"][0]["suficiente"]
    r = cliente.post("/api/trabajos", json={"tipo": "importar", "importacion": plan["importacion"]})
    fin = esperar_fin(cliente, r.json()["id"])
    assert fin["estado"] == "terminado", fin
    assert Path(fin["resultado"]["xml"]).parent == tmp_path / "Corto" / "XML"


def test_analizar_sin_proyecto_abierto(cliente, rodaje):
    r = cliente.post("/api/trabajos", json={"tipo": "analizar", "origenes": [str(rodaje)], "modo": "copiar"})
    assert r.status_code == 422 and "proyecto" in r.json()["mensaje"]


def test_analizar_origen_que_no_existe(cliente, tmp_path):
    cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "P", "tipo": "reel",
                                         "plantilla": "dia_camara"})
    r = cliente.post("/api/trabajos", json={"tipo": "analizar", "origenes": [str(tmp_path / "nada")]})
    assert r.status_code == 422


def test_abrir_no_acepta_rutas_de_la_pagina(cliente, tmp_path, monkeypatch):
    abiertas = []
    monkeypatch.setattr(modulo_servidor, "abrir_en_explorador", abiertas.append)
    assert cliente.post("/api/abrir", json={"que": "proyecto"}).status_code == 409  # sin proyecto
    cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "P", "tipo": "reel",
                                         "plantilla": "dia_camara"})
    r = cliente.post("/api/abrir", json={"que": "proyecto", "ruta": "C:/Windows"})
    assert r.status_code == 200 and abiertas == [tmp_path / "P"]
    assert cliente.post("/api/abrir", json={"que": "C:/Windows"}).status_code == 422
    assert cliente.post("/api/abrir", json={"que": "informe"}).status_code == 404  # aún no hay informes
    cliente.post("/api/abrir", json={"que": "xml"})
    assert abiertas[-1] == tmp_path / "P" / "XML"


def test_tipos_con_su_plantilla(cliente):
    r = cliente.get("/api/tipos")
    assert r.status_code == 200
    tipos = {t["id"]: t for t in r.json()}
    assert tipos["cortometraje"]["nombre"] == "Cortometraje"
    assert tipos["cortometraje"]["plantilla"] == "ficcion"
    assert list(tipos)[0] == "cortometraje"


def test_no_deja_dos_importaciones_a_la_vez(cliente, rodaje, tmp_path, monkeypatch):
    import threading as _hilos
    from asistente import servidor as _servidor
    soltar = _hilos.Event()
    monkeypatch.setattr(_servidor, "importar", lambda ctx, *a: soltar.wait(5))
    cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "Corto", "tipo": "cortometraje",
                                         "plantilla": "dia_camara"})
    primero = cliente.post("/api/trabajos", json={"tipo": "importar", "importacion": 1})
    assert primero.status_code == 200
    segundo = cliente.post("/api/trabajos", json={"tipo": "importar", "importacion": 1})
    assert segundo.status_code == 409 and "en marcha" in segundo.json()["mensaje"]
    tercero = cliente.post("/api/trabajos", json={"tipo": "analizar", "origenes": [str(rodaje)], "modo": "copiar"})
    assert tercero.status_code == 409
    soltar.set()
    esperar_fin(cliente, primero.json()["id"])


def _abrir_proyecto(cliente, tmp_path, tipo):
    tmp_path.mkdir(exist_ok=True)
    r = cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "P", "tipo": tipo,
                                             "plantilla": "dia_camara"})
    assert r.status_code == 200, r.text


def test_api_pasos_por_tipo(cliente, tmp_path):
    assert cliente.get("/api/proyectos/pasos").status_code == 422   # sin proyecto
    _abrir_proyecto(cliente, tmp_path / "a", "entrevista")
    pasos = cliente.get("/api/proyectos/pasos").json()
    assert [p["id"] for p in pasos] == ["cfr", "proxies", "sincronizar", "beats", "transcribir", "analizar", "xml"]
    assert all(p["nombre"] and p["descripcion"] for p in pasos)
    por_id = {p["id"]: p for p in pasos}
    assert por_id["proxies"]["activo"] is False and por_id["proxies"]["ajustes"] == {"solo_pesados": True}
    assert por_id["cfr"]["activo"] is True
    _abrir_proyecto(cliente, tmp_path / "b", "reel")
    activos = {p["id"]: p["activo"] for p in cliente.get("/api/proyectos/pasos").json()}
    assert activos["proxies"] is True and activos["beats"] is True and activos["sincronizar"] is True
    assert por_id["beats"]["activo"] is False and por_id["sincronizar"]["ajustes"] == {"compactar": False}


def test_api_codificador(cliente, monkeypatch):
    from asistente import servidor as _servidor
    monkeypatch.setattr(_servidor, "detectar", lambda ffmpeg: {"h264_nvenc": {"8": True}})
    r = cliente.get("/api/codificador")
    assert r.status_code == 200 and "NVIDIA" in r.json()["texto"]


def test_api_preparar(cliente, tmp_path, monkeypatch):
    import threading as _hilos
    from asistente import servidor as _servidor
    soltar = _hilos.Event()
    recibido = []
    monkeypatch.setattr(_servidor, "preparar", lambda ctx, proyecto, pasos: recibido.append((proyecto, pasos))
                        or soltar.wait(5) and {"ok": True})
    assert cliente.post("/api/preparar", json={"pasos": {}}).status_code == 422   # sin proyecto
    _abrir_proyecto(cliente, tmp_path, "reel")
    primero = cliente.post("/api/preparar", json={"pasos": {"proxies": {"activo": False}}})
    assert primero.status_code == 200
    segundo = cliente.post("/api/preparar", json={"pasos": {}})
    assert segundo.status_code == 409 and "en marcha" in segundo.json()["mensaje"]
    importar = cliente.post("/api/trabajos", json={"tipo": "importar", "importacion": 1})
    assert importar.status_code == 409
    otro = tmp_path / "otro"
    otro.mkdir()
    cambiar = cliente.post("/api/proyectos/abrir", json={"ruta": str(tmp_path / "P")})
    assert cambiar.status_code == 409 and "en marcha" in cambiar.json()["mensaje"]   # no se cambia de proyecto
    nuevo = cliente.post("/api/proyectos", json={"padre": str(otro), "nombre": "Q", "tipo": "reel",
                                                 "plantilla": "dia_camara"})
    assert nuevo.status_code == 409
    soltar.set()
    fin = esperar_fin(cliente, primero.json()["id"])
    assert fin["estado"] == "terminado" and fin["tipo"] == "preparar"
    assert recibido == [(tmp_path / "P", {"proxies": {"activo": False}})]


def test_api_sonido_y_cancion(cliente, tmp_path):
    """Preparar pregunta qué hará el paso de sonido, elige la canción y añade una (Fase 5)."""
    import wave
    from asistente.rutas import buscar_herramienta
    if buscar_herramienta("ffprobe") is None:
        pytest.skip("No hay ffprobe")
    assert cliente.get("/api/proyectos/sonido").status_code == 422          # sin proyecto
    _abrir_proyecto(cliente, tmp_path / "a", "videoclip")
    s = cliente.get("/api/proyectos/sonido").json()
    assert s["ofrecer_cancion"] is True and s["cancion"] is None and s["audios"] == []
    assert s["plan"].startswith("No hay nada que sincronizar")

    origen = tmp_path / "tema.wav"
    with wave.open(str(origen), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\1\0" * 8000 * 4)
    r = cliente.post("/api/proyectos/cancion/anadir", json={"origen": str(origen)})
    assert r.status_code == 200, r.text
    assert r.json()["cancion"].endswith("tema.wav") and r.json()["plan"] == "Cada toma con la canción «tema.wav»."
    assert origen.exists()                                                    # el original sigue ahí

    r = cliente.post("/api/proyectos/cancion", json={"ruta": None})
    assert r.json()["cancion"] is None
    r = cliente.post("/api/proyectos/cancion", json={"ruta": "no/existe.wav"})
    assert r.status_code == 422 and "ya no está" in r.json()["mensaje"]
    r = cliente.post("/api/proyectos/cancion/anadir", json={"origen": str(tmp_path / "nada.wav")})
    assert r.status_code == 422 and "No encuentro" in r.json()["mensaje"]


def test_api_sonido_evento_no_ofrece_cancion(cliente, tmp_path):
    _abrir_proyecto(cliente, tmp_path / "b", "evento")
    assert cliente.get("/api/proyectos/sonido").json()["ofrecer_cancion"] is False


def test_api_glosario_y_buscar(cliente, tmp_path):
    """Fase 6: el glosario se guarda limpio y la búsqueda funciona aunque no haya nada transcrito."""
    assert cliente.get("/api/proyectos/glosario").status_code == 422          # sin proyecto
    _abrir_proyecto(cliente, tmp_path / "a", "entrevista")
    assert cliente.get("/api/proyectos/glosario").json() == {"texto": "", "transcritos": 0}
    r = cliente.post("/api/proyectos/glosario", json={"texto": " José \n\njose\nCastellarri"})
    assert r.status_code == 200 and r.json()["glosario"] == ["José", "Castellarri"]
    assert cliente.get("/api/proyectos/glosario").json()["texto"] == "José\nCastellarri"
    assert cliente.get("/api/proyectos/buscar", params={"q": "José"}).json() == []


def test_api_partes_y_visionado(cliente, rodaje, tmp_path, monkeypatch):
    """Fase 8: prompt, plantilla, revisar (sin guardar), usar, visionado, nota y hoja."""
    monkeypatch.setattr(modulo_servidor, "abrir_en_explorador", lambda carpeta: None)
    assert cliente.get("/api/visionado").status_code == 422                     # sin proyecto
    cliente.post("/api/proyectos", json={"padre": str(tmp_path), "nombre": "Corto", "tipo": "cortometraje",
                                         "plantilla": "dia_camara"})
    r = cliente.post("/api/trabajos", json={"tipo": "analizar", "origenes": [str(rodaje / "Tarjeta A")],
                                            "modo": "copiar"})
    plan = esperar_fin(cliente, r.json()["id"])["resultado"]
    esperar_fin(cliente, cliente.post("/api/trabajos", json={"tipo": "importar",
                                                             "importacion": plan["importacion"]}).json()["id"])
    assert "dudoso" in cliente.get("/api/partes/prompt").json()["texto"]
    r = cliente.post("/api/partes/plantilla", json={"formato": "xlsx"})
    assert r.status_code == 200 and Path(r.json()["ruta"]).is_file()
    filas = cliente.get("/api/visionado").json()
    assert len(filas) == 1
    nombre = filas[0]["nombre"]
    tabla = tmp_path / "parte.csv"
    tabla.write_text(f"escena;plano;toma;clip;valoracion\n3;24;1;{Path(nombre).stem};buena\n", encoding="utf-8")
    r = cliente.post("/api/partes/revisar", json={"ruta": str(tabla)})
    assert r.status_code == 200, r.text
    assert r.json()["emparejadas"][0]["clip"] == nombre and "_cruce" not in r.json()
    assert cliente.get("/api/visionado").json()[0]["nota"] == ""                 # revisar no guarda
    assert cliente.post("/api/partes/usar", json={"ruta": str(tabla)}).json()["guardadas"] == 1
    assert cliente.get("/api/visionado").json()[0]["nota"] == "buena"
    r = cliente.post("/api/visionado/nota", json={"clip": filas[0]["clip"], "nota": "mala", "comentario": "no"})
    assert r.status_code == 200, r.text
    assert r.json()["nota"] == "mala" and r.json()["de"] == "tuya"
    assert cliente.post("/api/visionado/nota", json={"clip": filas[0]["clip"], "nota": "quizá"}).status_code == 422
    assert cliente.post("/api/partes/revisar", json={"ruta": str(tmp_path / "no.csv")}).status_code == 422
    r = cliente.post("/api/visionado/hoja")
    assert r.status_code == 200 and Path(r.json()["ruta"]).suffix == ".xlsx"
    r = cliente.post("/api/visionado/hoja/importar", json={"ruta": r.json()["ruta"]})
    assert r.status_code == 200 and r.json()["cambiadas"] == 0


def test_api_partes_no_pisa_y_errores_claros(cliente, tmp_path, monkeypatch):
    monkeypatch.setattr(modulo_servidor, "abrir_en_explorador", lambda carpeta: None)
    _abrir_proyecto(cliente, tmp_path / "a", "cortometraje")
    ruta = Path(cliente.post("/api/partes/plantilla", json={"formato": "csv"}).json()["ruta"])
    ruta.write_text("mi parte rellenado", encoding="utf-8")
    r = cliente.post("/api/partes/plantilla", json={"formato": "csv"}).json()
    assert r["ya_estaba"] and ruta.read_text(encoding="utf-8") == "mi parte rellenado"
    roto = tmp_path / "roto.xlsx"
    roto.write_bytes(b"no es un zip")
    for direccion in ("/api/partes/revisar", "/api/partes/usar", "/api/visionado/hoja/importar"):
        r = cliente.post(direccion, json={"ruta": str(roto)})
        assert r.status_code == 422 and "no es un Excel válido" in r.json()["mensaje"], (direccion, r.text)


def test_api_partes_pegar_texto_de_la_ia(cliente, tmp_path, monkeypatch):
    monkeypatch.setattr(modulo_servidor, "abrir_en_explorador", lambda carpeta: None)
    proyecto = tmp_path / "a"
    _abrir_proyecto(cliente, proyecto, "cortometraje")
    texto = "| escena | plano | toma | clip | valoracion | dudoso |\n|---|---|---|---|---|---|\n| 3 | 24 | 1 | C0341 | buena | ¿toma 7? |\n"
    r = cliente.post("/api/partes/pegar", json={"texto": texto})
    assert r.status_code == 200, r.text
    ruta = Path(r.json()["ruta"])
    assert ruta.parent.name == "Documentos" and proyecto in ruta.parents and ruta.suffix == ".csv"
    r = cliente.post("/api/partes/revisar", json={"ruta": str(ruta)})
    assert r.status_code == 200 and r.json()["filas"] == 1
    r = cliente.post("/api/partes/pegar", json={"texto": "  "})
    assert r.status_code == 422 and "Pega la respuesta" in r.json()["mensaje"]
