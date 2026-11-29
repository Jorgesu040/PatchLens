# Demos de PatchLens

Esta carpeta contiene los análisis de los casos de evaluación de la memoria. Cada subcarpeta es un proyecto de PatchLens con su informe, el historial del agente, los JSON de Ghidriff y el normalizado, los registros y las salidas del análisis dinámico. Además incluye un `CASO.md` que explica el caso y su resultado.

> **Aviso: no se incluyen los binarios originales**, salvo en los casos de la tienda (`demo_00_tienda_identicos` y `demo_01_tienda`), que son programas propios. Tampoco se incluye el proyecto de Ghidra de las demás demos. Por eso algunas opciones del chat que consultan Ghidra o ejecutan los binarios pueden no funcionar correctamente. El informe, las métricas, las trazas, los cambios y el historial se pueden consultar igualmente.

## Casos

| Demo | Caso | Resultado |
|---|---|---|
| `demo_00_tienda_identicos` | Control negativo: el mismo binario con dos nombres | Sin cambios inventados |
| `demo_01_tienda` | Programa propio con cinco cambios sembrados | 5 de 5 y un hallazgo extra |
| `demo_02_zip`, `demo_02.1_zip_abliterated` | Parche de Debian en zip (-T) | Detectado, con matiz |
| `demo_03_notepad_gup` | GUP de Notepad++, PE (CVE-2025-15556) | Detectado, con matiz |
| `demo_04_vsftpd` | vsftpd sin símbolos (CVE-2011-0762) | 4 de 4 |
| `demo_05_expat` | Expat compilado con -O3 (CVE-2022-40674) | Detectado |
| `demo_06_jq`, `demo_06.1…`, `demo_06.2…`, `demo_06.3…` | jq: 726 cambios y 2 CVE | CVE omitidas; la de heap, con 60 iteraciones o 512k |
| `demo_07_nacremesh`, `demo_07.1_nacremesh_abliterated` | xz anonimizado (CVE-2024-3094) | Detectado / falso negativo |
| `demo_08_quartzflow_blind` | xz con las cadenas cambiadas | Detectado |
| `demo_09_vaultsync_zeroday` | Zero-day sintético | 8 de 8 |
| `demo_10_daemon_tools` | DAEMON Tools troyanizado, PE | Detectado |

Una ejecución por configuración. La referencia de cada caso es su advisory o el cambio conocido; el detalle está en el `CASO.md` de cada demo.

## Cómo importarlas

1. Instala PatchLens con `./install.sh`. Al final pregunta si quieres cargar las demos; si dices que sí, no hace falta nada más.
2. Para cargarlas en otro momento, ejecuta desde la raíz del repositorio:

   ```bash
   ./load_demos.sh            # copia a proyectos/ las demos que aún no estén
   ./load_demos.sh --force    # sustituye también las que ya estén copiadas
   ```

3. Arranca con `./start.sh`. Las demos aparecen en la barra lateral de la interfaz web.

`load_demos.sh` copia cada carpeta a `proyectos/` y sustituye en los ficheros el marcador `@@PATCHLENS_ROOT@@` por la ruta del repositorio, porque `meta.json` guarda rutas absolutas. No modifica nada dentro de `demos/`.

## Notas

- En `demo_10_daemon_tools` falta `json/ghidriff/VersionTrackingDiff.ghidriff.json` (506 MB), que supera el límite de GitHub. El informe y el normalizado sí están.
- `demo_06.3` se lanzó reutilizando el análisis de Ghidriff fuera de la interfaz web. Su `meta.json` se ha reconstruido a partir de su historial: las fechas son aproximadas y no tiene registro de progreso.
- Las rutas personales se han sustituido por `/home/usuario/`.
