# Imagen de análisis dinámico

Esta carpeta contiene lo necesario para ejecutar cada binario en una VM Debian
desechable. `dynamic/dynamic_controller.py` usa estos archivos desde el anfitrión.

| Archivo | Dónde se usa | Función |
|---|---|---|
| `base.qcow2` | Anfitrión (no versionado) | Imagen Debian apagada que sirve de base de solo lectura para cada ejecución. |
| `patchlens_capture.py` | Invitado: `/usr/local/libexec/` | Monta la entrada, ejecuta la preparación y el binario bajo `strace` y devuelve los resultados. |
| `patchlens-capture.service` | Invitado: `/etc/systemd/system/` | Lanza el capturador al arrancar si hay una ISO `PLINPUT` y apaga la VM al terminar. |

## Funcionamiento de una ejecución

1. El anfitrión crea una capa `disk.qcow2` cuya base es `base.qcow2`. La base no se modifica.
2. Genera `input.iso` con etiqueta `PLINPUT`, que contiene `target.elf` y `scenario.json`
   (`args`, `prepare`, `timeout`).
3. Arranca QEMU sin pantalla y, salvo que se permita, sin red. Expone cuatro puertos
   virtio-serial: `patchlens.trace`, `patchlens.stdout`, `patchlens.stderr` y `patchlens.result`.
4. En el invitado, `patchlens-capture.service` espera a udev. Si existe
   `/dev/disk/by-label/PLINPUT`, ejecuta el capturador y después `systemctl poweroff`.
   Sin la ISO, la VM arranca con normalidad y se puede usar para mantenimiento.
5. El capturador monta la ISO con `ro,nodev,nosuid,noexec` y copia la entrada a
   `/home/patchlens/jobs`. Ejecuta la preparación y el binario como `patchlens`, un
   usuario sin privilegios y sin shell, con un entorno mínimo y el timeout del escenario.
6. El anfitrión lee los ficheros de los puertos virtio y borra la capa, salvo que se
   haya marcado *Conservar discos*.

## Imagen publicada

`./install.sh` descarga `base.qcow2` de la release
[`vm-base-1`](https://github.com/Jorgesu040/PatchLens/releases/tag/vm-base-1) y comprueba
su SHA-256 (`d59327531daeff51d8dd3112ce337f33d0a5a1a42d1aec22600b52577f480c0a`).
Es la misma imagen preparada con los pasos de abajo, con la cuenta interactiva de la
instalación eliminada, los historiales vacíos y los bloques libres puestos a cero.
Sus únicas cuentas con contraseña o capaces de iniciar sesión son:

- `patchlens` (UID 1001): sin contraseña ni shell; la usa el capturador para ejecutar el binario.
- `root`: tiene una contraseña de mantenimiento pensada para que se conozca, de modo que
  cualquiera pueda modificar la imagen arrancándola sin la ISO `PLINPUT`.
  **Si usas la VM fuera de PatchLens, cámbiala** (`passwd` como root) antes de darle red.

La VM no tiene servidor SSH y arranca sin red salvo que se marque
*Permitir acceso a Internet en la VM*.

## Preparar la imagen base

Se hace una sola vez en el anfitrión Linux. La guía detallada está en las notas del
proyecto; estos son los pasos mínimos.

```bash
cd patchlens-vm
qemu-img create -f qcow2 base.qcow2 12G
# Instalación de Debian 13 desde la ISO netinst de https://www.debian.org/distrib/netinst
# (sin entorno gráfico). La ISO no se versiona y puede borrarse después.
qemu-system-x86_64 -accel kvm -m 2048 -smp 2 \
  -drive file=base.qcow2,if=virtio,format=qcow2 \
  -cdrom debian-netinst.iso -boot order=d -nic user,model=virtio-net-pci
```

Después de instalar, arranca desde el disco (`-boot order=c`) y, como root dentro de Debian:

```bash
apt install strace python3
useradd --create-home --shell /usr/sbin/nologin patchlens
install -d -o patchlens -g patchlens -m 0700 /home/patchlens/jobs
chmod 0700 /home/patchlens
# Copia patchlens_capture.py y patchlens-capture.service al invitado (ver abajo)
install -o root -g root -m 0755 patchlens_capture.py /usr/local/libexec/patchlens_capture.py
install -o root -g root -m 0644 patchlens-capture.service /etc/systemd/system/
systemctl daemon-reload && systemctl enable patchlens-capture.service
poweroff
```

Para copiar o actualizar archivos dentro de la base sin red, crea una ISO auxiliar
con otra etiqueta, por ejemplo `xorriso -as mkisofs -V PLUPDATE -o update.iso dir/`.
Conéctala con `-cdrom`, móntala en el invitado y copia los archivos. Usa una etiqueta
distinta de `PLINPUT` para que el servicio no se dispare.

Comprobaciones con la base apagada:

```bash
qemu-img info --backing-chain base.qcow2   # una sola imagen, 12 GiB virtuales
sha256sum patchlens_capture.py             # debe coincidir con el instalado en la base
```

Si cambias `patchlens_capture.py` o el servicio en el repositorio, vuelve a instalarlos
en la base y apágala antes de lanzar análisis.

## Aislamiento y limitaciones

- Cada ejecución parte de la misma base limpia y descarta su capa. Sin red por defecto.
- El binario no se ejecuta como root ni puede escribir en `/usr/local/libexec` ni en el servicio.
- **El entorno no se oculta al binario analizado.** El usuario se llama `patchlens`, el
  capturador y el servicio se pueden leer y los puertos virtio tienen nombres
  reconocibles. Además, `strace` es visible mediante ptrace (`TracerPid`) y QEMU se
  identifica por DMI y CPUID. Un programa que detecte entornos de análisis podría cambiar
  su comportamiento. PatchLens está pensado para comparar versiones de software propio
  o legítimo, no para analizar malware evasivo.
- `trace.log` se escribe con el mismo usuario que el binario, así que un programa
  malicioso podría alterarlo.
