#!/usr/bin/env python3
"""Invocar como root dentro de Debian. El anfitrión controla el arranque.

La ISO PLINPUT contiene target.elf y scenario.json:
{"args": ["input.txt"], "prepare": "echo Hola > input.txt", "timeout": 15}
ttyS0 es consola. Los resultados salen por /dev/virtio-ports/patchlens.{trace,stdout,stderr,result}.
"""
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import signal
import subprocess

INPUT = Path("/mnt/plinput")
WORK = Path("/home/patchlens/jobs")
LOGS = Path("/var/log/patchlens-capture")
VIRTIO_PORTS = Path("/dev/virtio-ports")
RESULT_PORT = VIRTIO_PORTS / "patchlens.result"
USER = "patchlens"


def run(command, user, stdout, stderr, timeout):
    """Ejecutar sin privilegios y recoger los hijos, también ante timeout."""
    process = subprocess.Popen(
        command, cwd=WORK, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
        user=user.pw_uid, group=user.pw_gid, extra_groups=(),
        env={"PATH": "/usr/bin:/bin", "HOME": user.pw_dir, "LANG": "C.UTF-8"},
        start_new_session=True,
    )
    try:
        return process.wait(timeout=timeout)
    finally:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        process.wait()


def send_log(source, port):
    """Enviar el archivo en bruto por un puerto virtio-serial."""
    with open(port, "wb", buffering=0) as output, source.open("rb") as incoming:
        shutil.copyfileobj(incoming, output)


def capture():
    user = pwd.getpwnam(USER)
    INPUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    LOGS.mkdir(parents=True, exist_ok=True)
    trace = LOGS / "trace.log"
    for name in ("trace", "stdout", "stderr"):
        (LOGS / f"{name}.log").write_bytes(b"")
    os.chown(trace, user.pw_uid, user.pw_gid)
    subprocess.run(
        ["mount", "-o", "ro,nodev,nosuid,noexec", "/dev/disk/by-label/PLINPUT", str(INPUT)],
        check=True, timeout=10,
    )
    result = {"status": "error", "exit_code": None, "capture_complete": False}
    try:
        scenario = json.loads((INPUT / "scenario.json").read_text())
        shutil.copytree(INPUT, WORK, dirs_exist_ok=True)
        for item in [WORK, *WORK.rglob("*")]:
            os.chown(item, user.pw_uid, user.pw_gid)
        # copytree hereda los permisos solo-lectura (0o555) de la ISO sobre WORK
        WORK.chmod(0o700)
        target = WORK / "target.elf"
        target.chmod(0o700)
        timeout = scenario.get("timeout", 60)
        with (LOGS / "stdout.log").open("wb") as stdout, (LOGS / "stderr.log").open("wb") as stderr:
            prepare = scenario.get("prepare", "")
            if prepare:
                code = run(["/bin/sh", "-c", prepare], user, stdout, stderr, timeout)
                if code:
                    raise RuntimeError(f"La preparación terminó con código {code}.")
            code = run(
                ["/usr/bin/strace", "--decode-fds=all", "-fCr", "-s", "1024", "-o", str(trace),
                 "--", str(target), *scenario.get("args", [])],
                user, stdout, stderr, timeout,
            )
        # Buscar en la traza el execve de nuestro binario y confirmar que tuvo éxito.
        # El patrón busca un ")" literal, espacios y "= 0" al final de la línea.
        # Un código de salida no cero también puede proceder del propio programa.
        launched = False
        for line in trace.read_text(errors="replace").splitlines():
            is_target = f"execve({json.dumps(str(target))}," in line
            succeeded = re.search(r"\)\s+= 0$", line)
            if is_target and succeeded:
                launched = True
                break
        if not launched:
            raise RuntimeError("No se confirmó el arranque del binario. Consulta stderr.")
        result.update(status="completed", exit_code=code, capture_complete=True)
    except subprocess.TimeoutExpired:
        result.update(status="timeout", error="Se agotó el tiempo de preparación o ejecución.")
    except (OSError, ValueError, TypeError, RuntimeError) as error:
        result["error"] = str(error)
    finally:
        subprocess.run(["umount", str(INPUT)], check=True, timeout=10)
    for name in ("trace", "stdout", "stderr"):
        path = LOGS / f"{name}.log"
        if not path.exists():
            path.touch()
        send_log(path, VIRTIO_PORTS / f"patchlens.{name}")
    return result


if __name__ == "__main__":
    try:
        result = capture()
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
        result = {"status": "error", "capture_complete": False, "error": str(error)}
    payload = json.dumps(result, indent=2)
    if RESULT_PORT.exists():
        with RESULT_PORT.open("wb", buffering=0) as output:
            output.write(payload.encode("utf-8"))
    print("PATCHLENS_RESULT " + json.dumps(result), flush=True)
    raise SystemExit(0 if result["capture_complete"] else 1)
