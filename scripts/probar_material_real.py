"""Pasa cada caso de una carpeta de material real por la app, igual que lo haría el montador.

    .venv\\Scripts\\python scripts\\probar_material_real.py <carpeta con un caso por subcarpeta> <destino>

Para cada subcarpeta crea un proyecto en <destino> con «usar el material donde está» (no se copia ni
se toca nada del original), lo importa y pasa Preparar con los pasos del tipo de trabajo (sin proxies,
para ir rápido). Imprime solo números y nombres de archivo: nunca abre el material. Comprueba al final
que el original no ha cambiado (tamaño y fecha de cada archivo).
"""

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from asistente import bd  # noqa: E402
from asistente.importar import importar
from asistente.plan_importacion import analizar
from asistente.plantillas import PLANTILLA_POR_TIPO, cargar_plantillas
from asistente.preparar import preparar
from asistente.proyecto import crear_proyecto
from asistente.trabajos import ErrorParaUsuario

TIPO_POR_PREFIJO = {"1": "videoclip", "2": "evento", "3": "entrevista", "4": "evento", "5": "reel",
                    "6": "reel", "7": "cortometraje"}


class Ctx:
    def __init__(self):
        self.incidencias: list[str] = []

    def progreso(self, hecho, total, texto):
        pass

    def detalle(self, **campos):
        pass

    def incidencia(self, texto):
        self.incidencias.append(texto)

    def comprobar_cancelado(self):
        pass


def _foto(carpeta: Path) -> dict:
    return {str(r): (r.stat().st_size, r.stat().st_mtime_ns) for r in carpeta.rglob("*") if r.is_file()}


def probar_caso(caso: Path, destino: Path, pasos: dict) -> dict:
    tipo = TIPO_POR_PREFIJO.get(caso.name[:1], "evento")
    plantilla = cargar_plantillas()[PLANTILLA_POR_TIPO[tipo]]
    proyecto = crear_proyecto(destino, f"Prueba {caso.name}", tipo, plantilla)
    ctx = Ctx()
    salida: dict = {"caso": caso.name, "tipo": tipo, "proyecto": str(proyecto)}
    inicio = time.monotonic()
    try:
        con = bd.abrir_bd(proyecto)
        hecha = con.execute("SELECT COUNT(*) FROM importaciones WHERE estado = 'terminada'").fetchone()[0]
        con.close()
        if not hecha:
            plan = analizar(ctx, proyecto, [caso], "donde_esta", None)
            importar(ctx, proyecto, plan["importacion"])
        r = preparar(ctx, proyecto, pasos)
        salida.update({k: r.get(k) for k in ("sincronizar", "beats", "pasos", "xml", "informe_html", "fallidos")})
    except ErrorParaUsuario as error:
        salida["error"] = error.mensaje
    salida["incidencias"] = ctx.incidencias
    salida["segundos"] = round(time.monotonic() - inicio)
    return salida


def main() -> None:
    raiz, destino = Path(sys.argv[1]), Path(sys.argv[2])
    solo = sys.argv[3:]
    destino.mkdir(parents=True, exist_ok=True)
    antes = _foto(raiz)
    pasos = {"proxies": {"activo": False}, **json.loads(os.environ.get("PASOS_JSON", "{}"))}
    resultados = []
    for caso in sorted(p for p in raiz.iterdir() if p.is_dir()):
        if solo and caso.name not in solo:
            continue
        print(f"== {caso.name}", flush=True)
        resultados.append(probar_caso(caso, destino, pasos))
        print(json.dumps(resultados[-1], ensure_ascii=False, indent=1, default=str), flush=True)
    nombre = "resultados.json" if not solo else f"resultados-{'-'.join(c[:1] for c in solo)}.json"
    (destino / nombre).write_text(json.dumps(resultados, ensure_ascii=False, indent=1, default=str),
                                             encoding="utf-8")
    print("ORIGINAL INTACTO" if _foto(raiz) == antes else "¡¡EL ORIGINAL HA CAMBIADO!!")


if __name__ == "__main__":
    main()
