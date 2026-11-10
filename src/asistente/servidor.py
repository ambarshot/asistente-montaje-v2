"""Servidor local: la interfaz habla con la lógica a través de él.

Solo escucha en 127.0.0.1 y toda la API exige la clave de sesión (cabecera X-Clave),
para que ninguna otra página abierta en el PC pueda usarla.
"""

import os
import secrets
import socket

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel

from asistente import __version__, acerca
from asistente.carpetas import CarpetaNoValida, validar_carpeta
from asistente.crear_xml import crear_xml
from asistente.inventario import revisar_carpeta
from asistente.rutas import ruta_recurso
from asistente.salida import carpeta_xml
from asistente.trabajos import GestorTrabajos



def _crear_xml(ctx, ruta):
    # Sin proyecto todavía (Fase 3): plan B, Documentos\Asistente de montaje\XML.
    return crear_xml(ctx, ruta, carpeta_xml())


TRABAJOS = {"revisar": revisar_carpeta, "xml": _crear_xml}


def abrir_en_explorador(carpeta) -> None:
    os.startfile(carpeta)  # noqa: S606 - solo carpetas que decide la app, nunca la página


class PeticionCarpeta(BaseModel):
    ruta: str = ""


class PeticionTrabajo(BaseModel):
    tipo: str
    ruta: str = ""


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

    @app.exception_handler(CarpetaNoValida)
    async def carpeta_no_valida(_: Request, error: CarpetaNoValida):
        return JSONResponse(status_code=422, content={"mensaje": error.mensaje, "detalle": error.detalle})

    @app.get("/", response_class=HTMLResponse)
    def inicio():
        html = (carpeta_web / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("{{CLAVE}}", clave), headers={"Cache-Control": "no-store"})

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
        funcion = TRABAJOS.get(peticion.tipo)
        if funcion is None:
            raise CarpetaNoValida("Ese trabajo no existe.", f"Tipo: {peticion.tipo}")
        ruta = validar_carpeta(peticion.ruta)
        return {"id": gestor.lanzar(peticion.tipo, funcion, ruta)}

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
