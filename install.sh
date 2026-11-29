#!/usr/bin/env bash
# Instalación de PatchLens en Linux/WSL (x86-64). Se puede repetir sin efectos acumulados.
# No modifica ficheros versionados: crea .venv/, descarga a tools/ y patchlens-vm/base.qcow2
# (ignorados por Git), guarda GHIDRA_INSTALL_DIR en .env y, si se pide, copia las demos a proyectos/.
set -euo pipefail

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd "$ROOT"

GHIDRA_VERSION=12.0.4
GHIDRA_ZIP=ghidra_12.0.4_PUBLIC_20260303.zip
GHIDRA_URL="https://github.com/NationalSecurityAgency/ghidra/releases/download/Ghidra_${GHIDRA_VERSION}_build/${GHIDRA_ZIP}"
GHIDRA_SHA256=c3b458661d69e26e203d739c0c82d143cc8a4a29d9e571f099c2cf4bda62a120
GHIDRA_DIR="$ROOT/tools/ghidra_${GHIDRA_VERSION}_PUBLIC"

VM_RELEASE_URL="https://github.com/Jorgesu040/PatchLens/releases/download/vm-base-1"
VM_IMAGE="$ROOT/patchlens-vm/base.qcow2"
VM_SHA256=d59327531daeff51d8dd3112ce337f33d0a5a1a42d1aec22600b52577f480c0a

PYTHON=${PYTHON:-python3}

info() { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[aviso]\033[0m %s\n' "$*" >&2; }
die()  { printf '\033[1;31m[error]\033[0m %s\n' "$*" >&2; exit 1; }

sha_ok() { [ "$(sha256sum "$1" | cut -d' ' -f1)" = "$2" ]; }

# Escribe o sustituye CLAVE=valor en .env conservando el resto de líneas (permisos 600).
set_env() {
    local key=$1 value=$2 tmp
    tmp=$(mktemp "$ROOT/.env.XXXXXX")
    if [ -f .env ]; then grep -v -E "^(export )?${key}=" .env >"$tmp" || true; fi
    printf '%s=%s\n' "$key" "$value" >>"$tmp"
    chmod 600 "$tmp"
    mv "$tmp" .env
}

load_nvm() {
    if ! command -v node >/dev/null 2>&1 && [ -s "${NVM_DIR:-$HOME/.nvm}/nvm.sh" ]; then
        # shellcheck disable=SC1091
        . "${NVM_DIR:-$HOME/.nvm}/nvm.sh" >/dev/null
    fi
}

# --- 1. Requisitos del sistema ---------------------------------------------------------
info "Comprobando requisitos"
[ "$(uname -s)" = Linux ] || die "PatchLens se instala en Linux o WSL 2."
[ "$(uname -m)" = x86_64 ] || warn "Entorno de referencia x86-64; la arquitectura $(uname -m) no está probada."

command -v "$PYTHON" >/dev/null || die "No se encuentra $PYTHON. Instala Python 3.12: sudo apt install python3.12 python3.12-venv"
"$PYTHON" -c 'import sys; sys.exit(sys.version_info < (3, 10))' \
    || die "Se necesita Python >= 3.10 (referencia: 3.12). Usa PYTHON=/ruta/python3.12 ./install.sh"
"$PYTHON" -c 'import venv, ensurepip' 2>/dev/null \
    || die "Falta el módulo venv: sudo apt install python3-venv (o python3.12-venv)"

command -v git >/dev/null || die "Falta git: sudo apt install git"
command -v unzip >/dev/null || die "Falta unzip: sudo apt install unzip"
command -v curl >/dev/null || die "Falta curl: sudo apt install curl"

# Ghidra 12.0.x necesita un JDK 21 (javac incluido, no solo el JRE).
command -v java >/dev/null && command -v javac >/dev/null \
    || die "Ghidra $GHIDRA_VERSION necesita JDK 21: sudo apt install openjdk-21-jdk"
java_major=$(javac -version 2>&1 | sed -E 's/^javac ([0-9]+).*/\1/')
[ "${java_major:-0}" -ge 21 ] 2>/dev/null || die "JDK $java_major detectado; Ghidra $GHIDRA_VERSION necesita JDK 21 o superior."

load_nvm
command -v node >/dev/null && command -v npm >/dev/null \
    || die "Falta Node.js (^20.19 o >=22.12, exigido por Vite 7). Recomendado: nvm install --lts"
node -e 'const [a,b]=process.versions.node.split(".").map(Number); process.exit((a===20&&b>=19)||(a===22&&b>=12)||a>22?0:1)' \
    || die "Node $(node -v) no es compatible con Vite 7: se necesita ^20.19 o >=22.12."
info "Python $("$PYTHON" -V | cut -d' ' -f2), JDK $java_major, Node $(node -v)"

# --- 2. Entorno virtual y dependencias de Python -----------------------------------------
if [ ! -x .venv/bin/python ]; then
    info "Creando .venv"
    "$PYTHON" -m venv .venv
fi
info "Instalando dependencias de Python (incluye el fork de Ghidriff)"
.venv/bin/python -m pip install --quiet --upgrade pip
.venv/bin/python -m pip install --quiet -r requirements.txt
.venv/bin/python -m pip check

# --- 3. Ghidra ----------------------------------------------------------------------------
if [ -f "$GHIDRA_DIR/ghidraRun" ]; then
    info "Ghidra $GHIDRA_VERSION ya está en tools/"
else
    mkdir -p tools
    if [ ! -f "tools/$GHIDRA_ZIP" ] || ! sha_ok "tools/$GHIDRA_ZIP" "$GHIDRA_SHA256"; then
        info "Descargando Ghidra $GHIDRA_VERSION (~450 MB) desde la release oficial de NSA"
        curl -fL --retry 3 -o "tools/$GHIDRA_ZIP.part" "$GHIDRA_URL"
        mv "tools/$GHIDRA_ZIP.part" "tools/$GHIDRA_ZIP"
    fi
    sha_ok "tools/$GHIDRA_ZIP" "$GHIDRA_SHA256" || { rm -f "tools/$GHIDRA_ZIP"; die "SHA-256 de Ghidra incorrecto; descarga borrada."; }
    info "SHA-256 de Ghidra verificado; descomprimiendo"
    rm -rf "$GHIDRA_DIR.tmp" && mkdir -p "$GHIDRA_DIR.tmp"
    unzip -q "tools/$GHIDRA_ZIP" -d "$GHIDRA_DIR.tmp"
    mv "$GHIDRA_DIR.tmp/ghidra_${GHIDRA_VERSION}_PUBLIC" "$GHIDRA_DIR"
    rmdir "$GHIDRA_DIR.tmp"
    rm -f "tools/$GHIDRA_ZIP"
fi
set_env GHIDRA_INSTALL_DIR "$GHIDRA_DIR"
info "GHIDRA_INSTALL_DIR guardado en .env"

# --- 4. Frontend --------------------------------------------------------------------------
info "Instalando el frontend (npm ci)"
(cd frontend && npm ci --no-audit --no-fund --loglevel=error)

# --- 5. Análisis dinámico (opcional) -----------------------------------------------------
answer=${PATCHLENS_DYNAMIC:-}
if [ -z "$answer" ]; then
    if [ -t 0 ]; then
        read -r -p "¿Instalar el análisis dinámico (QEMU/KVM y una imagen de ~480 MB)? [s/N] " answer
    else
        answer=n
    fi
fi
case "$answer" in
    [sSyY]*)
        info "Instalando QEMU (requiere sudo)"
        sudo apt-get update -qq
        sudo apt-get install -y qemu-system-x86 qemu-utils
        if getent group kvm >/dev/null && ! id -nG "$USER" | grep -qw kvm; then
            sudo usermod -aG kvm "$USER"
            warn "Añadido $USER al grupo kvm: cierra sesión (en WSL: wsl --shutdown) para que surta efecto."
        fi
        [ -e /dev/kvm ] || warn "No existe /dev/kvm: QEMU funcionará sin aceleración y mucho más lento."

        if [ -f "$VM_IMAGE" ]; then
            if sha_ok "$VM_IMAGE" "$VM_SHA256"; then
                info "La imagen base ya está descargada y verificada"
            else
                warn "patchlens-vm/base.qcow2 existe con otro hash (¿imagen propia?); no se sustituye."
            fi
        else
            info "Descargando la imagen base de la release vm-base-1"
            curl -fL --retry 3 -o "$VM_IMAGE.part" "$VM_RELEASE_URL/base.qcow2"
            curl -fsSL -o "$VM_IMAGE.sha256" "$VM_RELEASE_URL/base.qcow2.sha256"
            published=$(cut -d' ' -f1 "$VM_IMAGE.sha256")
            rm -f "$VM_IMAGE.sha256"
            [ "$published" = "$VM_SHA256" ] || warn "El .sha256 publicado no coincide con el fijado en install.sh."
            sha_ok "$VM_IMAGE.part" "$VM_SHA256" || { rm -f "$VM_IMAGE.part"; die "SHA-256 de la imagen incorrecto; descarga borrada."; }
            mv "$VM_IMAGE.part" "$VM_IMAGE"
            chmod 444 "$VM_IMAGE"
            info "Imagen base verificada en patchlens-vm/base.qcow2"
        fi
        ;;
    *) info "Análisis dinámico omitido (el estático funciona igual). Puedes repetir ./install.sh más tarde." ;;
esac

# --- 6. Demos (opcional) ------------------------------------------------------------------
answer=${PATCHLENS_DEMOS:-}
if [ -z "$answer" ]; then
    if [ -t 0 ]; then
        read -r -p "¿Cargar en proyectos/ las demos de la evaluación (demos/)? [s/N] " answer
    else
        answer=n
    fi
fi
case "$answer" in
    [sSyY]*) "$ROOT/load_demos.sh" ;;
    *) info "Demos omitidas. Puedes cargarlas más tarde con ./load_demos.sh" ;;
esac

info "Instalación completa. Arranca con ./start.sh"
