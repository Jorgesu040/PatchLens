#!/usr/bin/env bash
# Arranca el backend (uvicorn, :8000) y el frontend (vite, :5173). Ctrl+C para ambos.
set -uo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$ROOT"

[ -x .venv/bin/uvicorn ] || { echo "Falta .venv: ejecuta primero ./install.sh" >&2; exit 1; }
[ -d frontend/node_modules ] || { echo "Falta frontend/node_modules: ejecuta primero ./install.sh" >&2; exit 1; }
# Se comprueba node (no npm): en WSL el PATH de Windows puede exponer un script npm ajeno.
if ! command -v node >/dev/null 2>&1 && [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
    # shellcheck disable=SC1091
    . "${NVM_DIR:-$HOME/.nvm}/nvm.sh" >/dev/null
fi

GRACE=${PATCHLENS_STOP_GRACE:-8}
pids=()

# Cada servicio es líder de su grupo (setsid), así la señal llega también a sus hijos
# (npm -> vite, workers de uvicorn).
signal_all() {
    local sig=$1 pid alive=1
    for pid in "${pids[@]}"; do
        kill "-$sig" -- "-$pid" 2>/dev/null && alive=0
    done
    return $alive
}

stop() {
    trap - INT TERM
    echo
    echo "Parando PatchLens..."
    signal_all TERM
    for _ in $(seq "$GRACE"); do
        signal_all 0 || exit 0
        sleep 1
    done
    echo "No han parado en ${GRACE}s; forzando (SIGKILL)."
    signal_all KILL
    exit 1
}
trap stop INT TERM

# setsid: cada servicio en su propio grupo de procesos para que el Ctrl+C del terminal
# no les llegue directamente y la parada sea ordenada desde stop().
setsid .venv/bin/uvicorn backend.app:app --host 127.0.0.1 --port 8000 &
pids+=($!)
(cd frontend && exec setsid npm run dev -- --host 127.0.0.1) &
pids+=($!)

echo "PatchLens: interfaz en http://localhost:5173 · API en http://127.0.0.1:8000/docs"
echo "Aviso: Ctrl+C detiene ambos servicios e interrumpe cualquier análisis en curso."

# Si uno de los dos termina por su cuenta, se para también el otro.
wait -n "${pids[@]}"
stop
