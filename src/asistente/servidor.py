"""Servidor local: la interfaz habla con la lógica a través de él.

Solo escucha en 127.0.0.1 y toda la API exige la clave de sesión (cabecera X-Clave),
para que ninguna otra página abierta en el PC pueda usarla.
"""

import json
import os
import secrets
import socket

import uvicorn
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from asistente import __version__, acerca, idiomas
from asistente.carpetas import CarpetaNoValida, validar_carpeta
from asistente.crear_xml import crear_xml
from asistente import plantillas, proyecto as proyectos
from asistente.importar import _fichas_del_proyecto, importar
from asistente import cancion
from asistente import bd
from asistente.codificadores import detectar
from asistente.pasos import PASOS
from asistente.pasos import transcribir as voz_proyecto
from asistente.transcripcion import buscar as buscar_en_transcripciones, leer_glosario
from asistente.derivados import clave as clave_de_ruta
from asistente.notas import NOTAS_VALIDAS, clips_con_parte, poner_nota
from asistente.parte import TablaIlegible, guardar_texto_pegado
from asistente.plantilla_parte import PROMPT, plantilla_csv, plantilla_xlsx
from asistente.visionado import exportar_hoja, filas_visionado, importar_hoja, revisar_parte, sincronizados, usar_parte
from asistente.perfiles import pasos_del_proyecto
from asistente.preparar import codificador_previsto, preparar
from asistente.rutas import buscar_herramienta
from asistente.plan_importacion import analizar
from pathlib import Path
from asistente.inventario import revisar_carpeta
from asistente.rutas import ruta_recurso
from asistente.salida import carpeta_xml
from asistente.trabajos import ErrorParaUsuario, GestorTrabajos



def _crear_xml(ctx, ruta):
    # Sin proyecto todavía (Fase 3): plan B, Documentos\Asistente de montaje\XML.
    return crear_xml(ctx, ruta, carpeta_xml())


TRABAJOS = {"revisar": revisar_carpeta, "xml": _crear_xml}


def abrir_en_explorador(carpeta) -> None:
    os.startfile(carpeta)  # noqa: S606 - solo carpetas que decide la app, nunca la página


class PeticionCarpeta(BaseModel):
    ruta: str = ""


class PeticionIdioma(BaseModel):
    codigo: str


class PeticionTrabajo(BaseModel):
    tipo: str
    ruta: str = ""
    origenes: list[str] = []
    modo: str = "copiar"
    copia: str = ""
    importacion: int = 0
    crear_xml: bool = True


class PeticionProyecto(BaseModel):
    padre: str = ""
    nombre: str = ""
    tipo: str = ""
    plantilla: str = ""


class PeticionPreparar(BaseModel):
    pasos: dict = {}


class PeticionCancion(BaseModel):
    ruta: str | None = None


class PeticionAnadirCancion(BaseModel):
    origen: str = ""


class _SinTrabajo:
    """Contexto mínimo para copiar la canción fuera de un trabajo (es un archivo pequeño)."""

    def progreso(self, *_):
        pass

    def comprobar_cancelado(self):
        pass


class PeticionGlosario(BaseModel):
    texto: str = ""


class PeticionAbrir(BaseModel):
    que: str = ""


class PeticionTabla(BaseModel):
    ruta: str = ""
    sustituir: bool = False


class PeticionTexto(BaseModel):
    texto: str = ""


class PeticionFormato(BaseModel):
    formato: str = "xlsx"


class PeticionNota(BaseModel):
    clip: str = ""
    nota: str = ""
    comentario: str = ""


def _plantilla_a_dict(p) -> dict:
    return {**p.a_dict(), "de_serie": p.de_serie}


def crear_app(clave: str, gestor: GestorTrabajos) -> FastAPI:
    app = FastAPI(title="Asistente de montaje", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.gestor = gestor
    # Solo se acepta "127.0.0.1" como Host: frena el "DNS rebinding" (una web externa
    # que resuelva a 127.0.0.1 para leer la clave de la página).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1"])
    carpeta_web = ruta_recurso("web")

    def exigir_clave(x_clave: str | None = Header(default=None)):
        if not x_clave or not secrets.compare_digest(x_clave, clave):
            raise HTTPException(status_code=403, detail="Clave de sesión incorrecta")

    app.state.proyecto = None  # el proyecto abierto lo guarda el servidor, nunca lo dicta la página

    def proyecto_abierto() -> Path:
        if app.state.proyecto is None:
            raise ErrorParaUsuario("Primero crea o abre un proyecto.")
        return app.state.proyecto

    @app.exception_handler(ErrorParaUsuario)
    async def error_para_usuario(_: Request, error: ErrorParaUsuario):
        return JSONResponse(status_code=422, content={"mensaje": error.mensaje, "detalle": error.detalle})

    @app.exception_handler(plantillas.PlantillaNoValida)
    async def plantilla_no_valida(_: Request, error: plantillas.PlantillaNoValida):
        return JSONResponse(status_code=422, content={"mensaje": "La plantilla tiene errores.",
                                                      "errores": error.errores, "detalle": ""})

    @app.exception_handler(CarpetaNoValida)
    async def carpeta_no_valida(_: Request, error: CarpetaNoValida):
        return JSONResponse(status_code=422, content={"mensaje": error.mensaje, "detalle": error.detalle})

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        html = (carpeta_web / "index.html").read_text(encoding="utf-8")
        # Los mismos datos que sirve /api/textos están disponibles desde el primer dibujo.
        catalogo = json.dumps(catalogo_web(), ensure_ascii=False).replace("<", "\\u003c")
        html = html.replace("{{CLAVE}}", clave).replace("{{TEXTOS}}", catalogo)
        return HTMLResponse(html, headers={"Cache-Control": "no-store"})

    @app.get("/api/textos", dependencies=[Depends(exigir_clave)])
    def catalogo_web():
        codigo = idiomas.idioma_actual()
        catalogo = {**idiomas.textos("es"), **idiomas.textos(codigo)}
        return {
            "codigo": codigo,
            "idiomas": idiomas.idiomas_disponibles(),
            "textos": {k: v for k, v in catalogo.items() if k.startswith("web.")},
        }

    @app.post("/api/textos", dependencies=[Depends(exigir_clave)])
    def guardar_idioma(peticion: PeticionIdioma):
        if gestor.hay_en_marcha():
            return JSONResponse(status_code=409, content={"clave": "web.idioma.trabajo-activo"})
        try:
            idiomas.cambiar_idioma(peticion.codigo)
        except ValueError:
            return JSONResponse(status_code=422, content={"clave": "web.idioma.no-disponible"})
        except OSError:
            return JSONResponse(status_code=500, content={"clave": "web.idioma.no-guardado"})
        return catalogo_web()

    app.mount("/web", StaticFiles(directory=carpeta_web), name="web")


    @app.get("/api/salud", dependencies=[Depends(exigir_clave)])
    def salud():
        return {"version": __version__}

    @app.post("/api/carpeta", dependencies=[Depends(exigir_clave)])
    def carpeta(peticion: PeticionCarpeta = PeticionCarpeta()):
        ruta = validar_carpeta(peticion.ruta)
        return {"ruta": str(ruta), "nombre": ruta.name or str(ruta)}

    @app.post("/api/trabajos", dependencies=[Depends(exigir_clave)])
    def lanzar(peticion: PeticionTrabajo):
        if peticion.tipo == "importar" and gestor.hay_en_marcha("preparar"):
            return JSONResponse(status_code=409, content={
                "mensaje": "Hay una preparación en marcha. Espera a que termine o cancélala.", "detalle": ""})
        if peticion.tipo in ("analizar", "importar") and gestor.hay_en_marcha("analizar", "importar"):
            return JSONResponse(status_code=409, content={
                "mensaje": "Ya hay una revisión o una copia en marcha. Espera a que termine o cancélala.",
                "detalle": ""})
        if peticion.tipo == "analizar":
            proyecto = proyecto_abierto()
            if not peticion.origenes:
                raise ErrorParaUsuario("Añade al menos una tarjeta o carpeta.")
            origenes = [validar_carpeta(o) for o in peticion.origenes]
            copia = validar_carpeta(peticion.copia) if peticion.copia.strip() else None
            return {"id": gestor.lanzar("analizar", analizar, proyecto, origenes, peticion.modo, copia)}
        if peticion.tipo == "importar":
            return {"id": gestor.lanzar("importar", importar, proyecto_abierto(), peticion.importacion,
                                        peticion.crear_xml)}
        funcion = TRABAJOS.get(peticion.tipo)
        if funcion is None:
            raise CarpetaNoValida("Ese trabajo no existe.", f"Tipo: {peticion.tipo}")
        ruta = validar_carpeta(peticion.ruta)
        return {"id": gestor.lanzar(peticion.tipo, funcion, ruta)}

    @app.get("/api/proyectos/recientes", dependencies=[Depends(exigir_clave)])
    def recientes():
        return proyectos.recientes()

    def sin_trabajo_del_proyecto():
        # Cambiar de proyecto a mitad de una copia o una preparación dejaría el trabajo con el viejo
        # y «Ver informe» / «Abrir XML» abrirían las carpetas del nuevo.
        if gestor.hay_en_marcha("importar", "preparar"):
            return JSONResponse(status_code=409, content={
                "mensaje": "Hay una copia o una preparación en marcha. Espera a que termine o cancélala "
                           "antes de cambiar de proyecto.", "detalle": ""})
        return None

    @app.post("/api/proyectos", dependencies=[Depends(exigir_clave)])
    def crear(peticion: PeticionProyecto = PeticionProyecto()):
        if (ocupado := sin_trabajo_del_proyecto()) is not None:
            return ocupado
        padre = validar_carpeta(peticion.padre)
        plantilla = plantillas.cargar_plantillas().get(peticion.plantilla)
        if plantilla is None:
            raise ErrorParaUsuario("Elige una plantilla de carpetas de la lista.", peticion.plantilla)
        if not peticion.nombre.strip():
            raise ErrorParaUsuario("Escribe un nombre para el proyecto.")
        ruta = proyectos.crear_proyecto(padre, peticion.nombre, peticion.tipo, plantilla)
        return abrir(PeticionCarpeta(ruta=str(ruta)))

    @app.post("/api/proyectos/abrir", dependencies=[Depends(exigir_clave)])
    def abrir(peticion: PeticionCarpeta = PeticionCarpeta()):
        if (ocupado := sin_trabajo_del_proyecto()) is not None:
            return ocupado
        ruta = validar_carpeta(peticion.ruta)
        datos = proyectos.abrir_proyecto(ruta)
        app.state.proyecto = ruta
        proyectos.anotar_reciente(ruta)
        return datos

    @app.get("/api/proyectos/pasos", dependencies=[Depends(exigir_clave)])
    def pasos_preparar():
        con = bd.abrir_bd(proyecto_abierto())
        try:
            ajustes = pasos_del_proyecto(con, bd.leer_dato(con, "tipo_trabajo"))
        finally:
            con.close()
        return [{"id": p.id, "nombre": p.nombre, "descripcion": p.descripcion,
                 "activo": bool(ajustes[p.id].get("activo")),
                 "ajustes": {k: v for k, v in ajustes[p.id].items() if k != "activo"}} for p in PASOS]

    def sonido_del_proyecto(con, proyecto: Path) -> dict:
        fichas, carpetas = _fichas_del_proyecto(con, proyecto)
        return cancion.resumen(con, proyecto, fichas, carpetas, bd.leer_dato(con, "tipo_trabajo"))

    @app.get("/api/proyectos/sonido", dependencies=[Depends(exigir_clave)])
    def sonido():
        proyecto = proyecto_abierto()
        con = bd.abrir_bd(proyecto)
        try:
            return sonido_del_proyecto(con, proyecto)
        finally:
            con.close()

    @app.post("/api/proyectos/cancion", dependencies=[Depends(exigir_clave)])
    def elegir_cancion(peticion: PeticionCancion = PeticionCancion()):
        proyecto = proyecto_abierto()
        if gestor.hay_en_marcha("preparar", "importar"):
            raise ErrorParaUsuario("Hay una preparación o una copia en marcha. Espera a que termine para "
                                   "cambiar la canción.")
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            cancion.elegir_por_clave(con, proyecto, fichas, peticion.ruta)
            return sonido_del_proyecto(con, proyecto)
        finally:
            con.close()

    @app.post("/api/proyectos/cancion/anadir", dependencies=[Depends(exigir_clave)])
    def anadir_cancion(peticion: PeticionAnadirCancion = PeticionAnadirCancion()):
        proyecto = proyecto_abierto()
        if gestor.hay_en_marcha("preparar", "importar"):
            raise ErrorParaUsuario("Hay una preparación o una copia en marcha. Espera a que termine para "
                                   "añadir la canción.")
        origen = Path(peticion.origen) if peticion.origen else None
        if origen is None or not origen.is_file():
            raise ErrorParaUsuario("No encuentro ese archivo. Elige la canción otra vez.", peticion.origen)
        ffprobe = buscar_herramienta("ffprobe")
        if ffprobe is None:
            raise ErrorParaUsuario("Falta una pieza de la app (ffprobe). Vuelve a instalarla.")
        con = bd.abrir_bd(proyecto)
        try:
            cancion.anadir(_SinTrabajo(), con, proyecto, origen, ffprobe)
            return sonido_del_proyecto(con, proyecto)
        finally:
            con.close()

    @app.get("/api/proyectos/glosario", dependencies=[Depends(exigir_clave)])
    def ver_glosario():
        proyecto = proyecto_abierto()
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            return {"texto": "\n".join(voz_proyecto.glosario_del_proyecto(con)),
                    "transcritos": len(voz_proyecto.transcritos(con, proyecto, fichas))}
        finally:
            con.close()

    @app.post("/api/proyectos/glosario", dependencies=[Depends(exigir_clave)])
    def cambiar_glosario(peticion: PeticionGlosario = PeticionGlosario()):
        proyecto = proyecto_abierto()
        if gestor.hay_en_marcha("preparar"):
            raise ErrorParaUsuario("Hay una preparación en marcha. Espera a que termine para cambiar el glosario.")
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            return voz_proyecto.guardar_glosario(con, proyecto, fichas, bd.leer_dato(con, "nombre") or proyecto.name,
                                                 leer_glosario(peticion.texto))
        finally:
            con.close()

    @app.get("/api/proyectos/buscar", dependencies=[Depends(exigir_clave)])
    def buscar_dicho(q: str = ""):
        proyecto = proyecto_abierto()
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            hallados = buscar_en_transcripciones(voz_proyecto.transcritos(con, proyecto, fichas), q[:200])
        finally:
            con.close()
        return [{"clip": c.nombre, "tc": c.tc, "frase": c.frase} for c in hallados[:500]]

    # ---------- Partes y guion, y Visionado (Fase 8) ----------
    def _tabla_elegida(peticion: PeticionTabla) -> Path:
        ruta = Path(peticion.ruta) if peticion.ruta else None
        if ruta is None or not ruta.is_file() or ruta.suffix.lower() not in (".csv", ".xlsx", ".xlsm", ".txt"):
            raise ErrorParaUsuario("Elige una tabla CSV o Excel (.xlsx).", peticion.ruta)
        return ruta

    def _documentos(proyecto: Path) -> Path:
        carpeta = proyecto / "Documentos"
        carpeta.mkdir(parents=True, exist_ok=True)
        return carpeta

    @app.get("/api/partes/prompt", dependencies=[Depends(exigir_clave)])
    def prompt_parte():
        return {"texto": PROMPT}

    @app.post("/api/partes/plantilla", dependencies=[Depends(exigir_clave)])
    def plantilla_parte(peticion: PeticionFormato = PeticionFormato()):
        proyecto = proyecto_abierto()
        if peticion.formato not in ("xlsx", "csv"):
            raise ErrorParaUsuario("Formato desconocido.", peticion.formato)
        ruta = _documentos(proyecto) / f"Plantilla del parte de script.{peticion.formato}"
        ya_estaba = ruta.exists()          # quizá ya la has rellenado: nunca se pisa
        if not ya_estaba:
            try:
                (plantilla_xlsx if peticion.formato == "xlsx" else plantilla_csv)(ruta)
            except PermissionError as error:
                raise ErrorParaUsuario("Cierra la plantilla en Excel y vuelve a pulsar el botón.") from error
        abrir_en_explorador(ruta.parent)
        return {"ruta": str(ruta), "ya_estaba": ya_estaba}

    @app.post("/api/partes/pegar", dependencies=[Depends(exigir_clave)])
    def pegar_tabla(peticion: PeticionTexto = PeticionTexto()):
        """La tabla que la IA devolvió como texto (CSV o markdown) se guarda como CSV en Documentos y se revisa
        igual que un archivo."""
        proyecto = proyecto_abierto()
        try:
            ruta = guardar_texto_pegado(peticion.texto, _documentos(proyecto))
        except TablaIlegible as error:
            raise ErrorParaUsuario(str(error)) from error
        return {"ruta": str(ruta)}

    @app.post("/api/partes/revisar", dependencies=[Depends(exigir_clave)])
    def revisar_tabla(peticion: PeticionTabla = PeticionTabla()):
        proyecto = proyecto_abierto()
        ruta = _tabla_elegida(peticion)
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            r = revisar_parte(ruta, fichas, sincronizados(con, proyecto), clips_con_parte(con, proyecto))
        finally:
            con.close()
        r.pop("_cruce", None)
        return r

    @app.post("/api/partes/usar", dependencies=[Depends(exigir_clave)])
    def usar_tabla(peticion: PeticionTabla = PeticionTabla()):
        proyecto = proyecto_abierto()
        if gestor.hay_en_marcha("preparar"):
            raise ErrorParaUsuario("Hay una preparación en marcha. Espera a que termine para usar el parte.")
        ruta = _tabla_elegida(peticion)
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            r = usar_parte(con, proyecto, ruta, fichas, sincronizados(con, proyecto), peticion.sustituir)
            r.pop("_cruce", None)
            return r
        finally:
            con.close()

    @app.get("/api/visionado", dependencies=[Depends(exigir_clave)])
    def ver_visionado():
        proyecto = proyecto_abierto()
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            return filas_visionado(con, proyecto, fichas)
        finally:
            con.close()

    @app.post("/api/visionado/nota", dependencies=[Depends(exigir_clave)])
    def cambiar_nota(peticion: PeticionNota = PeticionNota()):
        proyecto = proyecto_abierto()
        if peticion.nota not in NOTAS_VALIDAS:
            raise ErrorParaUsuario("La nota tiene que ser buena, mala o dudosa.", peticion.nota)
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            ficha = next((f for f in fichas if f.tipo == "video" and clave_de_ruta(f.ruta, proyecto) == peticion.clip), None)
            if ficha is None:
                raise ErrorParaUsuario("No encuentro ese clip en el proyecto.", peticion.clip)
            poner_nota(con, proyecto, ficha.ruta, peticion.nota, peticion.comentario)
            return next(f for f in filas_visionado(con, proyecto, fichas) if f["clip"] == peticion.clip)
        finally:
            con.close()

    @app.post("/api/visionado/hoja", dependencies=[Depends(exigir_clave)])
    def crear_hoja_visionado():
        proyecto = proyecto_abierto()
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            ruta = exportar_hoja(con, proyecto, fichas)
        finally:
            con.close()
        abrir_en_explorador(ruta.parent)
        return {"ruta": str(ruta)}

    @app.post("/api/visionado/hoja/importar", dependencies=[Depends(exigir_clave)])
    def importar_hoja_visionado(peticion: PeticionTabla = PeticionTabla()):
        proyecto = proyecto_abierto()
        ruta = Path(peticion.ruta) if peticion.ruta else None
        if ruta is None or not ruta.is_file() or ruta.suffix.lower() not in (".xlsx", ".xlsm"):
            raise ErrorParaUsuario("Elige la hoja de visionado (.xlsx).", peticion.ruta)
        con = bd.abrir_bd(proyecto)
        try:
            fichas, _ = _fichas_del_proyecto(con, proyecto)
            return importar_hoja(con, proyecto, fichas, ruta)
        finally:
            con.close()

    @app.post("/api/preparar", dependencies=[Depends(exigir_clave)])
    def lanzar_preparar(peticion: PeticionPreparar = PeticionPreparar()):
        proyecto = proyecto_abierto()
        if gestor.hay_en_marcha("preparar", "importar"):
            return JSONResponse(status_code=409, content={
                "mensaje": "Ya hay una preparación o una copia en marcha. Espera a que termine o cancélala.",
                "detalle": ""})
        return {"id": gestor.lanzar("preparar", preparar, proyecto, peticion.pasos)}

    @app.get("/api/codificador", dependencies=[Depends(exigir_clave)])
    def codificador():
        ffmpeg = buscar_herramienta("ffmpeg")
        if ffmpeg is None:
            raise ErrorParaUsuario("Falta ffmpeg en la instalación. Vuelve a instalar la app.")
        return codificador_previsto(detectar(ffmpeg))

    @app.get("/api/tipos", dependencies=[Depends(exigir_clave)])
    def tipos():
        orden = ("cortometraje", "reel", "videoclip", "evento", "entrevista")
        return [{"id": t, "nombre": t.capitalize(), "plantilla": plantillas.PLANTILLA_POR_TIPO[t]} for t in orden]

    @app.get("/api/plantillas", dependencies=[Depends(exigir_clave)])
    def lista_plantillas():
        todas = plantillas.cargar_plantillas()
        orden = sorted(todas.values(), key=lambda p: (p.id != plantillas.PLANTILLA_POR_DEFECTO,
                                                      not p.de_serie, p.nombre.lower()))
        return [_plantilla_a_dict(p) for p in orden]

    @app.post("/api/plantillas", dependencies=[Depends(exigir_clave)])
    def guardar_plantilla(datos: dict = Body(default={})):
        return _plantilla_a_dict(plantillas.guardar_plantilla(datos))

    @app.delete("/api/plantillas/{id_}", dependencies=[Depends(exigir_clave)])
    def borrar_plantilla(id_: str):
        plantillas.borrar_plantilla(id_)
        return {"ok": True}

    @app.post("/api/abrir", dependencies=[Depends(exigir_clave)])
    def abrir_carpeta(peticion: PeticionAbrir = PeticionAbrir()):
        # Solo rutas que conoce el servidor (el proyecto abierto); la página no puede pedir otras.
        if peticion.que not in ("proyecto", "xml", "informe"):
            raise ErrorParaUsuario("No sé qué abrir.", peticion.que)
        if app.state.proyecto is None:
            return JSONResponse(status_code=409, content={"mensaje": "No hay ningún proyecto abierto.", "detalle": ""})
        proyecto = app.state.proyecto
        if peticion.que == "proyecto":
            destino = proyecto
        elif peticion.que == "xml":
            destino = carpeta_xml(proyecto)
        else:
            informes = sorted((proyecto / "Informes").glob("*.html"), key=lambda r: r.stat().st_mtime)
            if not informes:
                return JSONResponse(status_code=404, content={"mensaje": "Todavía no hay ningún informe.",
                                                              "detalle": ""})
            destino = informes[-1]
        abrir_en_explorador(destino)
        return {"ok": True}

    @app.post("/api/abrir-salida", dependencies=[Depends(exigir_clave)])
    def abrir_salida():
        # No acepta rutas de la página: solo abre la carpeta donde la app guarda los XML.
        carpeta = carpeta_xml()
        if not carpeta.is_dir():
            return JSONResponse(status_code=404, content={
                "mensaje": "Todavía no hay ningún XML guardado.", "detalle": str(carpeta)})
        abrir_en_explorador(carpeta)
        return {"ok": True}

    @app.get("/api/trabajos/{id_}", dependencies=[Depends(exigir_clave)])
    def estado(id_: str):
        info = gestor.obtener(id_)
        if info is None:
            raise HTTPException(status_code=404, detail="Ese trabajo no existe")
        return info

    @app.post("/api/trabajos/{id_}/cancelar", dependencies=[Depends(exigir_clave)])
    def cancelar(id_: str):
        if not gestor.cancelar(id_):
            raise HTTPException(status_code=404, detail="Ese trabajo no existe")
        return {"ok": True}

    @app.get("/api/acerca", dependencies=[Depends(exigir_clave)])
    def datos_acerca():
        return acerca.info_acerca()

    return app


def puerto_libre() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def config_servidor(app: FastAPI, puerto: int) -> uvicorn.Config:
    # log_config=None: en la app sin consola no hay stdout y la configuración por
    # defecto de uvicorn fallaría al escribir en él.
    return uvicorn.Config(app, host="127.0.0.1", port=puerto, log_level="warning", access_log=False, log_config=None)
