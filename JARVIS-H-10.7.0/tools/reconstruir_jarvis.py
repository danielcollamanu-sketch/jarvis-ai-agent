"""Reconstruye el arbol de archivos de JARVIS-H desde el documento de texto
completo (JARVIS-H-10.7.0-v22-completo.txt y posteriores).

Pieza aportada por el usuario (generada con otra IA) y revisada antes de
integrarse: valida cada ruta (sin .., sin nombres reservados de Windows,
sin duplicados por capitalizacion), se niega a escribir en una carpeta
existente y escribe cada archivo en modo exclusivo ("x").

Uso:
    python reconstruir_jarvis.py JARVIS-H-10.7.0-v22-completo.txt
    python reconstruir_jarvis.py mi_documento.txt --salida MI_CARPETA
"""
import argparse
import re
import sys
from pathlib import Path, PurePosixPath

# Consola en Windows (cp1252 por defecto): fuerza UTF-8 al imprimir
# rutas y mensajes en español (evita UnicodeEncodeError/mojibake).
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, OSError, ValueError):
        pass

HEADER = re.compile(
    r"^===== ARCHIVO: JARVIS-H-10\.7\.0/([^\r\n]+?) =====[ \t]*\r?\n",
    re.MULTILINE,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("txt", type=Path)
    parser.add_argument("--salida", type=Path, default=Path("JARVIS-H-reconstruido"))
    parser.add_argument("--check", action="store_true",
                        help="solo valida el documento y resume; no escribe nada")
    args = parser.parse_args()

    text = args.txt.read_text(encoding="utf-8-sig")
    markers = list(HEADER.finditer(text))
    if not markers:
        parser.error("No se encontraron los separadores de JARVIS-H 10.7.0.")

    entries = {}
    seen = set()
    directories = set()
    for i, marker in enumerate(markers):
        raw = marker.group(1)
        parts = raw.split("/")
        if any(
            part in ("", ".", "..")
            or part.endswith((".", " "))
            or any(c in '\\:<>"|?*' or ord(c) < 32 for c in part)
            or part.split(".")[0].upper() in {
                "CON", "PRN", "AUX", "NUL",
                *(f"COM{n}" for n in range(1, 10)),
                *(f"LPT{n}" for n in range(1, 10)),
            }
            for part in parts
        ):
            parser.error(f"Ruta no admitida: {raw!r}")

        path = PurePosixPath(*parts)
        key = str(path).casefold()
        parents = {str(parent).casefold() for parent in path.parents}
        if key in seen or key in directories or seen.intersection(parents):
            parser.error(f"Ruta duplicada o en conflicto: {raw!r}")
        seen.add(key)
        directories.update(parents)
        end = markers[i + 1].start() if i + 1 < len(markers) else len(text)
        body = text[marker.end():end]
        # El documento antepone un salto de linea al separador siguiente;
        # se recorta solo ese salto para que el contenido quede intacto.
        if i + 1 < len(markers) and body.endswith("\n"):
            body = body[:-1]
        entries[path] = body

    if args.check:
        total = sum(len(body.encode("utf-8")) for body in entries.values())
        print(f"Documento válido: {len(entries)} archivos, {total} bytes de contenido (sin escribir nada).")
        for path in entries:
            print(f"  {path}")
        return

    try:
        args.salida.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        parser.error(f"La carpeta ya existe: {args.salida}")

    for path, body in entries.items():
        target = args.salida.joinpath(*path.parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("x", encoding="utf-8", newline="\n") as file:
            file.write(body)
    print(f"{len(entries)} archivos de texto escritos en {args.salida}")


if __name__ == "__main__":
    main()
