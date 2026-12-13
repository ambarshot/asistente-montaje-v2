"""Trabajos largos en segundo plano, con progreso, incidencias y cancelar.

Fase 1: cada trabajo corre en un hilo y se cancela de forma cooperativa.
(ffmpeg corre como proceso aparte con vigilante: ver procesos.py.)
"""
from asistente.idiomas import t

import logging
import threading
import time
import traceback
import uuid

registro = logging.getLogger(__name__)

MENSAJE_ERROR = "trabajos.error"
TEXTO_CANCELADO = "trabajos.cancelado"


class Cancelado(Exception):
    """El usuario ha pulsado Cancelar."""


class ErrorParaUsuario(Exception):
    """Fallo previsto, con un mensaje en lenguaje sencillo que se enseña tal cual."""

    def __init__(self, mensaje: str, detalle: str = ""):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.detalle = detalle


class Contexto:
    """Lo que recibe cada trabajo para informar de cómo va."""

    def __init__(self, gestor: "GestorTrabajos", id_: str):
        self._gestor = gestor
        self._id = id_
        self._cancelar = threading.Event()

    def progreso(self, hecho: int, total: int | None, texto: str) -> None:
        self._gestor._actualizar(self._id, hecho=hecho, total=total, texto=texto)

    def detalle(self, **campos) -> None:
        """Campos extra en el estado del trabajo (p. ej. `pasos=[…]` en Preparar)."""
        self._gestor._actualizar(self._id, **campos)

    def incidencia(self, texto: str) -> None:
        self._gestor._anadir_incidencia(self._id, texto)

    def comprobar_cancelado(self) -> None:
        if self._cancelar.is_set():
            raise Cancelado()


class GestorTrabajos:
    def __init__(self, guardar_terminados: int = 20):
        self._guardar = guardar_terminados
        self._lock = threading.Lock()
        self._trabajos: dict[str, dict] = {}
        self._contextos: dict[str, Contexto] = {}
        self._hilos: dict[str, threading.Thread] = {}

    def lanzar(self, tipo: str, funcion, *args) -> str:
        id_ = uuid.uuid4().hex[:12]
        ctx = Contexto(self, id_)
        with self._lock:
            self._trabajos[id_] = {
                "id": id_, "tipo": tipo, "estado": "en_marcha",
                "hecho": 0, "total": None, "texto": t("trabajos.empezando"),
                "resultado": None, "incidencias": [], "error": None,
            }
            self._contextos[id_] = ctx
        hilo = threading.Thread(
            target=self._ejecutar, args=(id_, ctx, funcion, args), daemon=True, name=f"trabajo-{tipo}"
        )
        with self._lock:
            self._hilos[id_] = hilo
        hilo.start()
        return id_

    def obtener(self, id_: str) -> dict | None:
        with self._lock:
            info = self._trabajos.get(id_)
            if info is None:
                return None
            return {**info, "incidencias": list(info["incidencias"])}

    def hay_en_marcha(self, *tipos: str) -> bool:
        with self._lock:
            return any(t["estado"] == "en_marcha" and (not tipos or t["tipo"] in tipos)
                       for t in self._trabajos.values())

    def cancelar(self, id_: str) -> bool:
        with self._lock:
            ctx = self._contextos.get(id_)
            if ctx is None:
                return False
            ctx._cancelar.set()
            return True

    def cancelar_todos(self, espera: float = 5) -> bool:
        """Al cerrar la app: cancela lo que esté en marcha y espera a que limpie (sus «.parte»).

        Devuelve True si todo ha terminado dentro del tiempo de espera."""
        with self._lock:
            hilos = [h for h in self._hilos.values() if h.is_alive()]
            for ctx in self._contextos.values():
                ctx._cancelar.set()
        fin = time.monotonic() + espera
        for hilo in hilos:
            hilo.join(max(0, fin - time.monotonic()))
        return not any(h.is_alive() for h in hilos)

    # --- interno ---
    def _actualizar(self, id_: str, **campos) -> None:
        with self._lock:
            self._trabajos[id_].update(campos)

    def _olvidar_viejos(self, recien_acabado: str) -> None:
        """Solo se recuerdan los últimos trabajos acabados, por orden de llegada al final."""
        with self._lock:
            self._trabajos[recien_acabado] = self._trabajos.pop(recien_acabado)
            acabados = [i for i, t in self._trabajos.items() if t["estado"] != "en_marcha"]
            for id_ in acabados[: max(0, len(acabados) - self._guardar)]:
                del self._trabajos[id_]
                self._contextos.pop(id_, None)
                self._hilos.pop(id_, None)

    def _anadir_incidencia(self, id_: str, texto: str) -> None:
        with self._lock:
            self._trabajos[id_]["incidencias"].append(texto)

    def _ejecutar(self, id_, ctx, funcion, args) -> None:
        try:
            resultado = funcion(ctx, *args)
        except Cancelado:
            self._actualizar(id_, estado="cancelado", texto=t(TEXTO_CANCELADO))
        except ErrorParaUsuario as error:
            registro.info("Trabajo %s parado: %s (%s)", id_, error.mensaje, error.detalle)
            self._actualizar(id_, estado="error", texto=error.mensaje,
                             error={"mensaje": error.mensaje, "detalle": error.detalle})
        except Exception as error:  # un fallo nunca tumba la app
            registro.exception("Fallo en el trabajo %s", id_)
            detalle = "".join(traceback.format_exception_only(error)).strip()
            mensaje = t(MENSAJE_ERROR)
            self._actualizar(id_, estado="error", texto=mensaje,
                             error={"mensaje": mensaje, "detalle": detalle})
        else:
            self._actualizar(id_, estado="terminado", resultado=resultado, texto=t("trabajos.terminado"))
        finally:
            self._olvidar_viejos(id_)
