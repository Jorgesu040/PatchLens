# PatchLens

Analizador semántico de cambios entre dos versiones binarias de una aplicación.
PatchLens compara los ejecutables con varios motores de Ghidriff, normaliza sus
propuestas y entrega el resultado a un agente de IA. Ese agente consulta Ghidra,
y opcionalmente ejecuta ambas versiones en una VM aislada, para explicar qué ha
cambiado, cómo se relacionan los cambios y qué consecuencias funcionales y de
seguridad tienen.

![Informe de PatchLens sobre el caso tienda](assets/readme/02-informe.png)

> Las conclusiones son ayudas para el análisis y requieren revisión. PatchLens no
> certifica la seguridad de un binario ni garantiza detectar todas las diferencias.

## Funcionalidades

- **Comparación multimotor**: `VersionTrackingDiff`, `SimpleDiff` y
  `StructualGraphDiff` (nombre original de Ghidriff). Se conservan las propuestas,
  correspondencias y conflictos de cada motor con su procedencia.
- **JSON normalizado (esquema 3.0)** con identidad de los binarios, análisis
  estático, análisis dinámico y ejecuciones posteriores del agente.
- **Agente investigador** con 22 herramientas de consulta de solo lectura sobre
  ambas versiones: funciones, pseudocódigo, desensamblado, llamadas, referencias,
  cadenas, imports, exports, memoria, datos y segmentos, además de cálculo de
  expresiones y consulta de trazas dinámicas. Si se activa el análisis dinámico,
  dispone además de `run_dynamic_analysis`, que ejecuta los binarios en la VM.
- **Informe en dos niveles**: valoración general con métricas por dimensión
  (0–100) y después el análisis detallado de cada cambio y sus evidencias.
- **Chat posterior** con el mismo agente, que conserva el contexto del análisis
  y puede volver a usar las herramientas.
- **Análisis dinámico opcional** (ELF Linux x86-64): cada versión se ejecuta en
  una VM QEMU desechable con `strace`, sin red y con los discos descartados por defecto.
- **Interfaz web** (React + FastAPI) para lanzar análisis, seguir el progreso,
  explorar el JSON, revisar trazas y conversar. También se puede usar desde la terminal.
- **Control de contexto**: reducción progresiva de la entrada y compactación
  cuando se supera el umbral de tokens configurado.

## Cómo funciona

```mermaid
flowchart LR
    A[Binario antiguo<br/>Binario nuevo] --> B[Ghidriff<br/>3 motores]
    B --> C[Normalizador<br/>JSON 3.0]
    A -. opcional .-> D[VM QEMU efímera<br/>strace]
    D --> C
    C --> E[Agente IA]
    E <-->|consultas| F[Ghidra / PyGhidra]
    E <-->|ejecuciones| D
    E --> G[Informe + métricas]
    G --> H[Chat posterior]
```

| Componente | Responsabilidad |
|---|---|
| `Main.py` | Orquesta el pipeline (`run_pipeline`) y expone la CLI. |
| `GhidriffParser.py`, `parser/` | Adapta los informes de cada motor y los correlaciona. |
| `AI.py`, `AIAdapters.py`, `prompts/` | Bucle del agente, proveedores, control de contexto e instrucciones del informe. |
| `ChatGPTAuth.py` | Sesión OAuth (PKCE) para el proveedor `chatgpt`. |
| `model_tools/` | Herramientas del agente: sesión de Ghidra, consultas y herramientas dinámicas. |
| `dynamic/`, `patchlens-vm/` | Controlador QEMU y capturador que se ejecuta dentro de la VM. |
| `backend/` | API FastAPI con estructura rutas → controladores → modelos. |
| `frontend/` | Interfaz React/Vite. |
| `patches/ghidriff/` | Parche de las correcciones locales sobre un commit fijado de Ghidriff. |

## Capturas

| Nuevo análisis | Exploración del JSON |
|---|---|
| ![Formulario de nuevo análisis](assets/readme/01-nuevo-analisis.png) | ![Explorador del JSON normalizado](assets/readme/03-investigar.png) |
| **Análisis dinámico** | **Trazas de ejecución** |
| ![Resultado de las ejecuciones en QEMU](assets/readme/04-dinamico.png) | ![Configuración y mensajes del programa](assets/readme/05-trazas.png) |

![Chat posterior con el agente](assets/readme/06-chat.png)

## Requisitos

Entorno de referencia: Ubuntu 24.04 (también en WSL 2), Linux x86-64 y Python 3.12.

- **Ghidra 12.0.4** desde sus [releases oficiales](https://github.com/NationalSecurityAgency/ghidra/releases) y **JDK 21**.
- Git, `patch` y, para recompilar el ejemplo, GCC.
- **Node.js `^20.19` o `>=22.12`** para la interfaz web (lo exige Vite 7).
- Solo para análisis dinámico: **QEMU** (`qemu-system-x86_64`, `qemu-img`),
  preferiblemente con acceso a `/dev/kvm`, y una imagen base preparada (ver abajo).

```bash
sudo apt update
sudo apt install python3.12 python3.12-venv openjdk-21-jdk git patch build-essential unzip
# Opcional, análisis dinámico:
sudo apt install qemu-system-x86 qemu-utils
```

## Instalación

```bash
git clone https://github.com/Jorgesu040/PatchLens.git
cd PatchLens

/usr/bin/python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt   # incluye IA, web y análisis dinámico

export GHIDRA_INSTALL_DIR="/ruta/absoluta/ghidra_12.0.4_PUBLIC"
python patches/ghidriff/apply.py          # aplica las correcciones locales a Ghidriff
python patches/ghidriff/apply.py --check
python -m pip check

cd frontend && npm install && cd ..
```

Ghidriff se instala desde el commit `4f5d895fcbb1eacd65efd81145922c15bb7e741d` y
el script aplica cuatro correcciones después de comprobar los hashes. Si ya están
aplicadas, solo las verifica. Detalles en [patches/ghidriff/README.md](patches/ghidriff/README.md).

## Credenciales del modelo

Hay dos proveedores:

- **`chatgpt`**: sesión OAuth de ChatGPT. Desde la interfaz, en *Credenciales y API*,
  o desde la terminal con `python AI.py login` (`--no-browser` en WSL).
- **`api-key`**: variable `OPENAI_API_KEY` y, opcionalmente, `OPENAI_BASE_URL`
  para un endpoint compatible. También se puede introducir desde la interfaz; si la
  clave es válida, se guarda con el endpoint en `.env` (fuera de Git, permisos 600),
  que leen tanto el backend al arrancar como `Main.py` y `AI.py`.

La sesión se guarda en `.patchlens-auth/`, que Git ignora. No escribas claves en
scripts ni en el repositorio.

## Uso

### Interfaz web

En dos terminales, desde la raíz del repositorio y con el entorno activado:

```bash
uvicorn backend.app:app --port 8000          # API; documentación en http://127.0.0.1:8000/docs
```

```bash
cd frontend && npm run dev                   # http://localhost:5173 (redirige /api al puerto 8000)
```

1. En **Nuevo análisis**, carga la versión anterior y la nueva.
2. Elige motores, opciones de Ghidriff, proveedor, modelo y límites. Sin modelo,
   solo se ejecutan los motores y la normalización.
3. Opcionalmente, activa **análisis dinámico** e indica una preparación (por
   ejemplo, crear un archivo de entrada) y los argumentos del programa.
4. Sigue el progreso. Al terminar se abren el informe, el explorador del JSON,
   las ejecuciones dinámicas, las trazas y el chat.

Solo se ejecuta un análisis o consulta del agente a la vez. Los análisis se
guardan en `proyectos/<nombre>/` y aparecen en la barra lateral.

### Terminal

```bash
python -u Main.py example/bin/tienda-v1 example/bin/tienda-v2 \
  --project-name mi_comparacion \
  --engines VersionTrackingDiff SimpleDiff StructualGraphDiff \
  --provider chatgpt --model <modelo> --max-iterations 20
```

`python Main.py --help` muestra todas las opciones: tiempo de descompilación,
BSim, `--force-diff`, longitud mínima de función, dirección base, símbolos y
umbral de contexto. `python AI.py models --provider chatgpt` lista los modelos
disponibles para la cuenta.

### Salidas

```text
proyectos/<nombre>/
├── meta.json              # configuración y estado
├── binaries/{old,new}/    # copias de los binarios analizados
├── ghidra/                # proyecto Ghidra que consulta el agente
├── json/ghidriff/         # informes originales de cada motor
├── json/patchlens/        # JSON normalizado (esquema 3.0)
├── logs/                  # registro de cada motor
├── dynamic/               # ISO, trazas, stdout/stderr y resultado de cada VM
└── agent/                 # report.md e historial del agente y del chat
```

## Análisis dinámico

Cada ejecución crea una capa *copy-on-write* sobre `patchlens-vm/base.qcow2`, y
una ISO `PLINPUT` con `target.elf` y `scenario.json` (`args`, `prepare`, `timeout`).
Después arranca QEMU sin pantalla. Dentro de Debian, el capturador
[`patchlens_capture.py`](patchlens-vm/patchlens_capture.py) monta la ISO en modo
solo lectura, ejecuta la preparación y el binario con un usuario sin privilegios
bajo `strace`, y devuelve traza, stdout, stderr y estado por puertos virtio-serial.

- Red desactivada salvo que se marque *Permitir acceso a Internet en la VM*.
- La capa de disco se borra al terminar salvo que se marque *Conservar discos*.
- El agente puede pedir nuevas ejecuciones con otros argumentos (`run_dynamic_analysis`).

La imagen base (Debian 13 con `strace`, Python 3, el usuario `patchlens` y el
capturador en `/usr/local/libexec/`) no se incluye en el repositorio por su
tamaño. Se prepara una vez con QEMU y se guarda apagada en `patchlens-vm/base.qcow2`.
Sin esa imagen, el análisis estático funciona igual.

## Pruebas

```bash
python -B -m unittest discover -s tests -v   # backend, parser, agente y herramientas (104 pruebas)
cd frontend && npm test && npm run lint       # utilidades y cliente de la API (8 pruebas)
```

Las pruebas usan respuestas simuladas del modelo y no necesitan Ghidra ni red;
no miden la calidad semántica de los informes. `tests/test_backend_api.py` cubre las
rutas principales de la API, la validación de entradas, los errores 404/409 y el
estado de las credenciales.

El directorio [example/](example/README.md) conserva un caso completo (fuentes,
binarios, resultados y comandos) que se puede revisar sin Ghidra ni nuevas
llamadas al modelo.

## Limitaciones

- El análisis dinámico solo admite ELF Linux x86-64 y requiere preparar la imagen base.
- No se distribuye una imagen Docker. QEMU/KVM y Ghidra hacen que el despliegue
  en contenedores necesite privilegios adicionales.
- La calidad del informe depende del modelo, del límite de iteraciones y de que
  las correspondencias de los motores sean correctas.
- Las métricas 0–100 son valoraciones del agente con evidencia, no mediciones calibradas.

## Licencia

MIT, ver [LICENSE](LICENSE). Ghidriff conserva su licencia original
([patches/ghidriff/LICENSE.upstream](patches/ghidriff/LICENSE.upstream)).
