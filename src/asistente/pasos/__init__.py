"""Motor de pasos de Preparar: cada paso es un módulo pequeño con la misma forma.

Los pasos corren en el orden de `PASOS`. Un paso que falla entero se anota y los demás siguen;
cancelar y los errores para el usuario (p. ej. disco lleno) paran todo. Cuando un paso sustituye
un clip (el convertido en lugar del original), los pasos siguientes ya ven el sustituto, en la
misma carpeta (bin) que el original.
"""

import logging

from asistente.pasos.base import Entorno, Paso, ResultadoPaso
from asistente.pasos.analizar import PASO_ANALIZAR
from asistente.pasos.beats import PASO_BEATS
from asistente.pasos.cfr import PASO_CFR
from asistente.pasos.proxies import PASO_PROXIES
from asistente.pasos.sincronizar import PASO_SINCRONIZAR
from asistente.pasos.transcribir import PASO_TRANSCRIBIR
from asistente.pasos.xml import PASO_XML
from asistente.trabajos import Cancelado, ErrorParaUsuario

__all__ = ["Entorno", "Paso", "ResultadoPaso", "PASOS", "ejecutar_pasos"]

registro = logging.getLogger(__name__)

PASOS: list[Paso] = [PASO_CFR, PASO_PROXIES, PASO_SINCRONIZAR, PASO_BEATS, PASO_TRANSCRIBIR, PASO_ANALIZAR, PASO_XML]


def _sustituir(entorno: Entorno, sustituciones: dict) -> None:
    for original, nueva in sustituciones.items():
        entorno.fichas = [nueva if f.ruta == original else f for f in entorno.fichas]
        entorno.carpetas[nueva.ruta] = entorno.carpetas.get(original, ())
        entorno.sustituciones[original] = nueva


def ejecutar_pasos(ctx, entorno: Entorno, pasos: dict[str, dict]) -> dict[str, ResultadoPaso]:
    """`pasos`: id → ajustes (con `activo`). Publica el estado de cada paso con `ctx.detalle(pasos=…)`."""
    lista = list(PASOS)
    activo = {p.id: bool(pasos.get(p.id, {}).get("activo")) for p in lista}
    estado = [{"id": p.id, "nombre": p.nombre, "estado": "esperando" if activo[p.id] else "apagado",
               "hecho": 0, "total": None} for p in lista]

    def publicar():
        ctx.detalle(pasos=[dict(e) for e in estado])

    resultados: dict[str, ResultadoPaso] = {}
    publicar()
    for paso, fila in zip(lista, estado):
        if not activo[paso.id]:
            continue
        ctx.comprobar_cancelado()
        apagadas = [d for d in paso.depende_de if not activo.get(d)]
        if apagadas:
            nombres = ", ".join(f"«{p.nombre}»" for p in lista if p.id in apagadas)
            ctx.incidencia(f"«{paso.nombre}» no se ha hecho: necesita {nombres}, que está apagado.")
            fila["estado"] = "apagado"
            publicar()
            continue
        fila["estado"] = "en_marcha"

        def avance(hecho, total, fila=fila):
            fila["hecho"], fila["total"] = hecho, total
            publicar()

        entorno.avance = avance
        publicar()
        try:
            resultado = paso.ejecutar(ctx, entorno, pasos[paso.id])
        except (Cancelado, ErrorParaUsuario):
            fila["estado"] = "parado"
            publicar()
            raise
        except Exception as error:  # un paso roto no para los demás
            registro.exception("Fallo en el paso %s", paso.id)
            texto = f"«{paso.nombre}» ha fallado y no se ha terminado ({error}). Los demás pasos siguen."
            ctx.incidencia(texto)
            resultados[paso.id] = ResultadoPaso(errores=[texto], datos={"fallidos": [{
                "archivo": None, "paso": paso.nombre, "motivo": str(error),
                "consejo": "Vuelve a pulsar Empezar: lo ya hecho no se repite. Si se repite el fallo, "
                           "guarda el informe y pásaselo a quien te dio la app."}]})
            fila["estado"] = "error"
            publicar()
            continue
        _sustituir(entorno, resultado.sustituciones)
        resultados[paso.id] = resultado
        fila["estado"] = "hecho"
        publicar()
    return resultados

