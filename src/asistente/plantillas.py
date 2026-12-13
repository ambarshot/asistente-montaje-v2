"""Plantillas de carpetas del proyecto: dónde va cada clase de archivo.

Las de serie viven en `plantillas_serie/` (no se tocan nunca); las del usuario, en
`carpeta_datos()/plantillas/*.json`. Editar una de serie guarda una copia propia.
"""

import json
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from asistente.idiomas import idioma_actual, t_en
from asistente.nombres import nombre_seguro
from asistente.rutas import carpeta_datos, ruta_recurso

registro = logging.getLogger(__name__)

CLASES_PLANTILLA = ("video", "audio", "foto", "documento", "revisar")
MARCADORES = ("{dia}", "{camara}", "{tarjeta}")
RESERVADAS = ("xml", "informes", "reports", "_asistente")  # las pone la app, no la plantilla
PLANTILLA_POR_DEFECTO = "dia_camara"
# La que se propone al elegir el tipo de trabajo (se puede cambiar).
PLANTILLA_POR_TIPO = {"cortometraje": "ficcion", "reel": "reel", "videoclip": "videoclip",
                      "evento": "evento", "entrevista": "entrevista"}
_VACIOS = {"{dia}": "plantillas.sin-fecha", "{camara}": "plantillas.sin-camara", "{tarjeta}": "plantillas.sin-tarjeta"}


class PlantillaNoValida(Exception):
    def __init__(self, errores: list[str]):
        super().__init__("; ".join(errores))
        self.errores = errores


@dataclass
class Plantilla:
    id: str
    nombre: str
    descripcion: str
    destinos: dict[str, str]
    carpetas: list[str] = field(default_factory=list)
    de_serie: bool = False
    idioma: str = "es"

    def carpeta_para(self, clase: str, dia: str, camara: str, tarjeta: str) -> PurePosixPath:
        patron = self.destinos.get(clase) or self.destinos.get("revisar") or t_en(self.idioma, "plantillas.revisar")
        valores = {"{dia}": dia, "{camara}": camara, "{tarjeta}": tarjeta}
        partes = []
        for parte in PurePosixPath(patron).parts:
            for marcador, valor in valores.items():
                if marcador in parte:
                    parte = parte.replace(marcador, valor or t_en(self.idioma, _VACIOS[marcador]))
            partes.append(nombre_seguro(parte))
        return PurePosixPath(*partes)

    def bins_fijos(self) -> list[tuple[str, ...]]:
        """Carpetas de la plantilla que siempre son bins en el XML (aunque estén vacías): la parte fija
        de cada destino de material y documentos, y las carpetas que se crean siempre. «Revisar» no."""
        bins: list[tuple[str, ...]] = []
        for ruta in [self.destinos[c] for c in ("video", "audio", "foto", "documento")] + list(self.carpetas):
            partes = []
            for parte in PurePosixPath(ruta).parts:
                if "{" in parte:
                    break
                partes.append(nombre_seguro(parte))
            if partes and tuple(partes) not in bins:
                bins.append(tuple(partes))
        return bins

    def carpetas_a_crear(self) -> list[str]:
        """Carpetas fijas + la parte fija de cada destino. «Revisar» solo se crea si algo va dentro."""
        crear = set(self.carpetas)
        for clase in CLASES_PLANTILLA:
            if clase == "revisar":
                continue
            fijas = []
            for parte in PurePosixPath(self.destinos.get(clase, "")).parts:
                if any(m in parte for m in MARCADORES):
                    break
                fijas.append(parte)
            if fijas:
                crear.add(PurePosixPath(*fijas).as_posix())
        return sorted(crear)

    def a_dict(self) -> dict:
        return {"id": self.id, "nombre": self.nombre, "descripcion": self.descripcion,
                "destinos": dict(self.destinos), "carpetas": list(self.carpetas)}


def _errores_de_ruta(ruta: str, que: str, marcadores: bool) -> list[str]:
    errores = []
    texto = ruta.replace("\\", "/")
    if texto.startswith("/") or re.match(r"^[A-Za-z]:", texto):
        errores.append(f"{que}: tiene que ser una ruta dentro del proyecto, no una ruta absoluta.")
    partes = [p for p in texto.split("/") if p]
    if ".." in partes:
        errores.append(f"{que}: no puede usar «..» para salir del proyecto.")
    if partes and partes[0].lower() in RESERVADAS:
        errores.append(f"{que}: «{partes[0]}» la gestiona la app; usa otro nombre.")
    for desconocido in re.findall(r"\{[^}]*\}", texto):
        if not marcadores or desconocido not in MARCADORES:
            errores.append(f"{que}: no conozco el marcador {desconocido}. "
                           + ("Usa {dia}, {camara} o {tarjeta}." if marcadores else "Aquí no se usan marcadores."))
    return errores


def validar(datos: dict) -> list[str]:
    """Errores en español sencillo; lista vacía si la plantilla vale."""
    errores = []
    if not str(datos.get("nombre", "")).strip():
        errores.append("La plantilla necesita un nombre.")
    for clase, ruta in (datos.get("destinos") or {}).items():
        if clase not in CLASES_PLANTILLA:
            errores.append(f"No conozco la clase de archivo «{clase}».")
        elif ruta:
            errores += _errores_de_ruta(str(ruta), f"Carpeta para {clase}", marcadores=True)
    for ruta in datos.get("carpetas") or []:
        errores += _errores_de_ruta(str(ruta), f"Carpeta fija «{ruta}»", marcadores=False)
    return errores


def plantilla_desde_dict(datos: dict, de_serie: bool, idioma: str = "es") -> Plantilla:
    return Plantilla(id=datos["id"], nombre=datos["nombre"].strip(), descripcion=datos.get("descripcion", ""),
                     destinos=dict(datos["destinos"]), carpetas=list(datos.get("carpetas", [])),
                     de_serie=de_serie, idioma=idioma)


def _carpeta_usuario() -> Path:
    return carpeta_datos() / "plantillas"


def _leer(carpeta: Path, de_serie: bool) -> dict[str, Plantilla]:
    resultado = {}
    idioma = idioma_actual()
    for ruta in sorted(carpeta.glob("*.json")) if carpeta.is_dir() else []:
        try:
            datos = json.loads(ruta.read_text(encoding="utf-8"))
            if de_serie:
                datos.update(datos.get("traducciones", {}).get(idioma, {}))
            if validar(datos) or set(datos["destinos"]) != set(CLASES_PLANTILLA):
                raise ValueError(validar(datos) or "faltan clases")
            p = plantilla_desde_dict(datos, de_serie, idioma)
            resultado[p.id] = p
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            registro.warning("Plantilla %s saltada: %s", ruta, error)  # una mal escrita no rompe la app
    return resultado


def _de_serie() -> dict[str, Plantilla]:
    return _leer(ruta_recurso("plantillas_serie"), True)


def cargar_plantillas() -> dict[str, Plantilla]:
    plantillas = _de_serie()
    for id_, p in _leer(_carpeta_usuario(), False).items():
        if id_.lower() not in {k.lower() for k in plantillas}:
            plantillas[id_] = p
    return plantillas


def guardar_plantilla(datos: dict) -> Plantilla:
    """Valida y guarda una plantilla propia. Las de serie nunca se sobrescriben."""
    serie = _de_serie()
    defecto = serie[PLANTILLA_POR_DEFECTO].destinos
    datos = {"nombre": str(datos.get("nombre", "")).strip(), "descripcion": datos.get("descripcion", ""),
             "id": datos.get("id", ""), "carpetas": [c for c in datos.get("carpetas") or [] if str(c).strip()],
             "destinos": {c: (datos.get("destinos") or {}).get(c) or defecto[c] for c in CLASES_PLANTILLA}}
    errores = validar(datos)
    if errores:
        raise PlantillaNoValida(errores)
    carpeta = _carpeta_usuario()
    propias = {p.lower() for p in _leer(carpeta, False)}
    id_ = datos["id"]
    if not id_ or id_.lower() not in propias:  # nueva, o copia de una de serie
        if datos["nombre"] in {p.nombre for p in serie.values()}:
            datos["nombre"] += " (mía)"
        base = id_ = nombre_seguro(datos["nombre"])
        ocupados = propias | {k.lower() for k in serie}
        numero = 2
        while id_.lower() in ocupados:
            id_, numero = f"{base} {numero}", numero + 1
    datos["id"] = id_
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / f"{id_}.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return plantilla_desde_dict(datos, False)


def borrar_plantilla(id_: str) -> None:
    if id_.lower() in {k.lower() for k in _de_serie()}:
        raise PlantillaNoValida(["Las plantillas que vienen con la app no se pueden borrar."])
    ruta = _carpeta_usuario() / f"{nombre_seguro(id_)}.json"
    ruta.unlink(missing_ok=True)
