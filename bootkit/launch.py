"""Build and run the minimal QEMU command that boots a QNX ``.ifs`` image.

This is deliberately *not* ``mkqnximage --run``: that path depends on
libvirt networking (``check-net``), which fails inside containerised
VMs. The direct-QEMU route needs nothing but ``qemu-system-x86_64``
and the image file, which is exactly the situation on a machine
without KVM.

Default command shape (TCG, no display, serial console to stdio)::

    qemu-system-x86_64 -cpu max -smp 1 -m 512 -display none \\
        -serial stdio -accel tcg,tb-size=256 -kernel <image.ifs>

No absolute paths are hard-coded here: the image path, the log path
and the QEMU binary are all supplied by the caller. ``taskset`` CPU
pinning is optional.
"""

from __future__ import annotations

import os
import subprocess
import time
from dataclasses import dataclass

__all__ = ["LaunchResult", "build_qemu_command", "run_qemu"]

DEFAULT_QEMU = "qemu-system-x86_64"
DEFAULT_MEMORY_MB = 512
DEFAULT_CPUS = 1
DEFAULT_TIMEOUT_SECONDS = 120


@dataclass
class LaunchResult:
    """Outcome of one QEMU run."""

    returncode: int | None
    timed_out: bool
    elapsed_seconds: float
    log_path: str
    command: list[str]

    @property
    def completed(self) -> bool:
        """True when QEMU exited on its own before the timeout."""
        return not self.timed_out and self.returncode == 0


def build_qemu_command(
    image: str,
    memory_mb: int = DEFAULT_MEMORY_MB,
    cpus: int = DEFAULT_CPUS,
    qemu: str = DEFAULT_QEMU,
    cpu_model: str = "max",
    taskset_cpu: int | None = None,
    extra_args: list[str] | None = None,
) -> list[str]:
    """Build the QEMU command line for a QNX ``.ifs`` image.

    Raises :class:`FileNotFoundError` when ``image`` does not exist,
    and :class:`ValueError` for out-of-range memory/CPU values.
    """
    if not os.path.isfile(image):
        raise FileNotFoundError(f"QNX image not found: {image}")
    if memory_mb < 128:
        raise ValueError(f"memory_mb must be >= 128, got {memory_mb}")
    if cpus < 1:
        raise ValueError(f"cpus must be >= 1, got {cpus}")

    cmd = [
        qemu,
        "-cpu", cpu_model,
        "-smp", str(cpus),
        "-m", str(memory_mb),
        "-display", "none",
        "-serial", "stdio",
        "-accel", "tcg,tb-size=256",
        "-kernel", image,
    ]
    if extra_args:
        cmd.extend(extra_args)
    if taskset_cpu is not None:
        cmd = ["taskset", "-c", str(taskset_cpu)] + cmd
    return cmd


def run_qemu(
    image: str,
    log_path: str,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
    memory_mb: int = DEFAULT_MEMORY_MB,
    cpus: int = DEFAULT_CPUS,
    qemu: str = DEFAULT_QEMU,
    taskset_cpu: int | None = None,
    extra_args: list[str] | None = None,
) -> LaunchResult:
    """Boot ``image`` under QEMU, writing the serial console to ``log_path``.

    The guest's serial output (``-serial stdio``) is captured to the
    log file. On timeout the QEMU process is killed and ``timed_out``
    is True — a timeout is *not* an error by itself, because a QNX
    guest that booted successfully keeps running until killed.
    """
    cmd = build_qemu_command(
        image, memory_mb=memory_mb, cpus=cpus, qemu=qemu,
        taskset_cpu=taskset_cpu, extra_args=extra_args,
    )
    log_dir = os.path.dirname(os.path.abspath(log_path))
    os.makedirs(log_dir, exist_ok=True)

    started = time.monotonic()
    timed_out = False
    returncode: int | None = None
    with open(log_path, "wb") as log_fh:
        proc = subprocess.Popen(
            cmd, stdout=log_fh, stderr=subprocess.STDOUT,
        )
        try:
            returncode = proc.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
            proc.kill()
            returncode = proc.wait()
    elapsed = time.monotonic() - started
    return LaunchResult(
        returncode=returncode,
        timed_out=timed_out,
        elapsed_seconds=elapsed,
        log_path=log_path,
        command=cmd,
    )
