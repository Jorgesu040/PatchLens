#!/usr/bin/env bash
# Copia las demos de demos/ a proyectos/ para abrirlas desde la interfaz web.
# Uso: ./load_demos.sh [--force]   (--force sustituye las demos que ya estén en proyectos/)
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
DEMOS="$ROOT/demos"
DEST="$ROOT/proyectos"
FORCE=0
[ "${1:-}" = "--force" ] && FORCE=1

[ -d "$DEMOS" ] || { echo "No se encuentra $DEMOS" >&2; exit 1; }
mkdir -p "$DEST"

# meta.json guarda rutas absolutas: se sustituye el marcador por la ruta de este repositorio.
root_escaped=$(printf '%s' "$ROOT" | sed 's/[&|\\]/\\&/g')

loaded=0
for demo in "$DEMOS"/*/; do
    name=$(basename "$demo")
    [ -f "$demo/meta.json" ] || continue
    if [ -e "$DEST/$name" ]; then
        if [ "$FORCE" -eq 0 ]; then
            echo "Omitida (ya existe en proyectos/): $name"
            continue
        fi
        rm -rf -- "${DEST:?}/$name"
    fi
    cp -r -- "$demo" "$DEST/$name"
    find "$DEST/$name" -type f \( -name '*.json' -o -name '*.md' -o -name '*.log' -o -name '*.txt' \) \
        -exec sed -i "s|@@PATCHLENS_ROOT@@|$root_escaped|g" {} +
    echo "Cargada: $name"
    loaded=$((loaded + 1))
done

echo
echo "$loaded demo(s) copiadas a proyectos/. Aparecerán en la barra lateral al abrir ./start.sh."
echo "Aviso: salvo las de la tienda (demo_00 y demo_01), las demos no incluyen los binarios originales"
echo "ni el proyecto de Ghidra, por lo que algunas opciones del chat pueden no funcionar correctamente."
