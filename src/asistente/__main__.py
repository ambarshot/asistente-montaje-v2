"""Entrada de la app: abre la ventana, o `--comprobar <archivo.json>` sin ventana."""

import os
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    # En la app sin consola no hay stdout/stderr: se mandan a "ninguna parte".
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")

    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ["--comprobar"]:
        from asistente.comprobar import comprobar

        destino = Path(args[1]) if len(args) > 1 else Path("comprobacion.json")
        return 0 if comprobar(destino) else 1

    from asistente.ventana import main as abrir_ventana

    abrir_ventana()
    return 0


if __name__ == "__main__":
    sys.exit(main())
