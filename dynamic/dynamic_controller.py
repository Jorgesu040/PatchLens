import io
import json
from pathlib import Path
import shutil
import subprocess
from typing import Any, Literal

import pycdlib


PATCHLENS_VM_DIR = Path(__file__).resolve().parent.parent / "patchlens-vm"


def _setup_run_dir(run_dir: Path) -> None:
    """
    Sets up a clean run directory (e.g. proyectos/<project_name>/dynamic/old).

    Args:
        run_dir (Path): The path to the run directory to reset and create.
    """
    if run_dir.exists():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)


def _build_input_iso(bin_path: Path, scenario: dict[str, Any], iso_path: Path) -> None:
    """
    Creates the PLINPUT ISO image directly from the ELF binary and scenario dict,
    without writing intermediate copies to disk.

    Args:
        bin_path (Path): Path to the ELF binary to include as target.elf.
        scenario (dict[str, Any]): Execution scenario (args, prepare, timeout).
        iso_path (Path): Destination path for the generated ISO file.
    """
    if not bin_path.exists():
        raise FileNotFoundError(f"El binario {bin_path} no se ha encontrado.")

    iso_path.parent.mkdir(parents=True, exist_ok=True)
    scenario_bytes = json.dumps(scenario, indent=2).encode("utf-8")

    iso = pycdlib.PyCdlib()
    try:
        iso.new(
            vol_ident="PLINPUT",
            interchange_level=3,
            rock_ridge="1.09",  # Necesario para que Linux vea nombres exactos en minúsculas
        )
        iso.add_file(
            str(bin_path),
            iso_path="/TARGET.ELF;1",
            rr_name="target.elf",
        )
        iso.add_fp(
            io.BytesIO(scenario_bytes),
            len(scenario_bytes),
            iso_path="/SCENARIO.JSON;1",
            rr_name="scenario.json",
        )
        iso.write(str(iso_path))
    finally:
        iso.close()



def _create_overlay_disk(overlay_disk_path: Path, base_iso_path: Path = PATCHLENS_VM_DIR / "base.qcow2") -> None:
    """
    Creates a writable overlay disk image (PLDISK) from the base ISO.

    Args:
        base_iso_path (Path): Path to the base ISO file.
        overlay_disk_path (Path): Destination path for the writable overlay disk image.
    """
    if not base_iso_path.exists():
        raise FileNotFoundError(f"El ISO base {base_iso_path} no se ha encontrado.")

    overlay_disk_path.parent.mkdir(parents=True, exist_ok=True)

    # Use qemu-img to create a writable overlay disk image
    subprocess.run(
        [
            "qemu-img",
            "create",
            "-f",
            "qcow2",
            "-F",
            "qcow2",
            "-b",
            str(base_iso_path),
            str(overlay_disk_path),
        ],
        check=True,
    )


def _build_qemu_command(
    disk_path: Path,
    iso_path: Path,
    trace_log: Path,
    stdout_log: Path,
    stderr_log: Path,
    result_json: Path,
    *,
    memory_mb: int = 2048,
    vcpus: int = 2,
    allow_internet_access: bool = False,
    use_kvm: bool = True,
) -> list[str]:
    """
    Construye el comando de QEMU con consola en ttyS0 y 4 puertos virtio-serial
    para trace.log, stdout.log, stderr.log y run_result.json.
    """
    cmd = [
        "qemu-system-x86_64",
        "-m", str(memory_mb),
        "-smp", str(vcpus),
        "-display", "none",
        "-monitor", "none",
        "-nic", "none" if not allow_internet_access else "user,model=virtio-net-pci",
        "-no-reboot",
        "-drive", f"file={disk_path},format=qcow2,if=virtio",
        "-cdrom", str(iso_path),
        "-serial", "stdio",
        "-device", "virtio-serial",
    ]

    virtio_outputs = (
        ("trace", trace_log),
        ("stdout", stdout_log),
        ("stderr", stderr_log),
        ("result", result_json),
    )
    for port_id, output_path in virtio_outputs:
        cmd.extend([
            "-chardev", f"file,id={port_id},path={output_path}",
            "-device", f"virtserialport,chardev={port_id},name=patchlens.{port_id}",
        ])

    if use_kvm:
        cmd.insert(1, "-enable-kvm")

    return cmd


def _read_log_file(path: Path) -> str:
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8", errors="replace")


def _read_result_json(result_json: Path) -> dict[str, Any]:
    """
    Lee el JSON escrito por la VM a través del puerto virtio-serial.
    """
    if not result_json.exists():
        return {
            "status": "error",
            "exit_code": None,
            "capture_complete": False,
            "error": f"No se generó {result_json.name} desde la VM.",
        }

    raw = result_json.read_text(encoding="utf-8", errors="replace").strip()
    if not raw:
        return {
            "status": "error",
            "exit_code": None,
            "capture_complete": False,
            "error": f"{result_json.name} está vacío (la VM no escribió el resultado).",
        }

    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError as exc:
        return {
            "status": "error",
            "exit_code": None,
            "capture_complete": False,
            "error": f"JSON inválido en {result_json.name}: {exc}",
        }

    return {
        "status": "error",
        "exit_code": None,
        "capture_complete": False,
        "error": f"Formato inesperado en {result_json.name}.",
    }


def _run_single_vm(
    variant: Literal["old", "new"],
    bin_path: Path,
    run_dir: Path,
    scenario: dict[str, Any],
    *,
    keep_disk: bool = False,
    memory_mb: int = 2048,
    vcpus: int = 2,
    allow_internet_access: bool = False,
    use_kvm: bool = True,
    boot_timeout_margin: int = 45,
) -> dict[str, Any]:
    """
    Orquesta una ejecución completa en QEMU para un binario ('old' o 'new')
    trabajando directamente sobre `run_dir` (p. ej. proyectos/<project_name>/dynamic/<variant>).
    """
    if variant not in ("old", "new"):
        raise ValueError(f"Variante no válida: {variant!r}. Usa 'old' o 'new'.")

    iso_path = run_dir / "input.iso"
    disk_path = run_dir / "disk.qcow2"
    trace_log = run_dir / "trace.log"
    stdout_log = run_dir / "stdout.log"
    stderr_log = run_dir / "stderr.log"
    result_json = run_dir / "run_result.json"

    scenario_payload = {
        "args": list(scenario.get("args", [])),
        "prepare": str(scenario.get("prepare", "")),
        "timeout": int(scenario.get("timeout", 60)),
    }

    _setup_run_dir(run_dir)
    _build_input_iso(bin_path, scenario_payload, iso_path)
    _create_overlay_disk(disk_path)

    cmd = _build_qemu_command(
        disk_path=disk_path,
        iso_path=iso_path,
        trace_log=trace_log,
        stdout_log=stdout_log,
        stderr_log=stderr_log,
        result_json=result_json,
        memory_mb=memory_mb,
        vcpus=vcpus,
        allow_internet_access=allow_internet_access,
        use_kvm=use_kvm,
    )

    # Margen para arranque/apagado de Debian + timeout de prepare (si aplica) + timeout de strace
    timeout = scenario_payload["timeout"]
    vm_timeout = timeout * (2 if scenario_payload["prepare"] else 1) + boot_timeout_margin

    process: subprocess.Popen[str] | None = None
    qemu_stderr = ""
    timed_out = False

    try:
        process = subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            errors="replace",
        )
        try:
            _, qemu_stderr = process.communicate(timeout=vm_timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            process.kill()
            _, qemu_stderr = process.communicate()
    finally:
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        if not keep_disk:
            disk_path.unlink(missing_ok=True)

    if timed_out:
        parsed: dict[str, Any] = {
            "status": "timeout",
            "exit_code": None,
            "capture_complete": False,
            "error": f"La VM excedió el tiempo máximo de ejecución ({vm_timeout}s).",
        }
    else:
        parsed = _read_result_json(result_json)
        if not parsed.get("capture_complete") and process is not None and process.returncode not in (0, None):
            extra = qemu_stderr.strip()
            if extra:
                base_error = parsed.get("error") or "QEMU terminó con error."
                parsed["error"] = f"{base_error} (QEMU rc={process.returncode}: {extra})"

    return {
        "variant": variant,
        "status": str(parsed.get("status", "error")),
        "exit_code": parsed.get("exit_code"),
        "capture_complete": bool(parsed.get("capture_complete", False)),
        "error": parsed.get("error"),
        "result_path": str(result_json),
        "trace_path": str(trace_log),
        "stdout_path": str(stdout_log),
        "stderr_path": str(stderr_log),
        "disk_path": str(disk_path) if keep_disk else None,
        "trace": _read_log_file(trace_log),
        "stdout": _read_log_file(stdout_log),
        "stderr": _read_log_file(stderr_log),
    }


def _next_run_dir(runs_dir: Path) -> Path:
    nums = [int(p.name[4:]) for p in runs_dir.glob("run-*") if p.is_dir() and p.name[4:].isdigit()] if runs_dir.exists() else []
    return runs_dir / f"run-{max(nums, default=0) + 1}"


def run_dynamic_analysis(
    old_bin: Path | str,
    new_bin: Path | str,
    project_name: str,
    scenario: dict[str, Any] | None = None,
    *,
    output_dir: Path | str | None = None,
    keep_disk: bool = False,
    memory_mb: int = 2048,
    vcpus: int = 2,
    allow_internet_access: bool = False,
    use_kvm: bool = True,
    boot_timeout_margin: int = 45,
) -> dict[str, dict[str, Any]]:
    """
    Punto de entrada público: ejecuta el análisis dinámico para los binarios old y new.
    Si no se indica `output_dir`, usa el siguiente `proyectos/<project_name>/dynamic/runs/run-<n>`.
    """
    dynamic_dir = (
        Path(output_dir).resolve()
        if output_dir is not None
        else _next_run_dir((Path("proyectos") / project_name / "dynamic" / "runs").resolve())
    )
    scenario_dict = scenario or {}
    vm_opts = {
        "keep_disk": keep_disk,
        "memory_mb": memory_mb,
        "vcpus": vcpus,
        "allow_internet_access": allow_internet_access,
        "use_kvm": use_kvm,
        "boot_timeout_margin": boot_timeout_margin,
    }

    return {
        "old": _run_single_vm("old", Path(old_bin), dynamic_dir / "old", scenario_dict, **vm_opts),
        "new": _run_single_vm("new", Path(new_bin), dynamic_dir / "new", scenario_dict, **vm_opts),
    }
