# SPDX-License-Identifier: Apache-2.0
"""Load a cross-toolchain environment from a sourced setup script."""
from __future__ import annotations

import os
import platform
import shlex
import subprocess
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_BASE_ENV_KEYS = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "SHELL",
    "TERM",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TMPDIR",
    "XDG_RUNTIME_DIR",
)

_ARCH_ALIASES: dict[str, tuple[str, ...]] = {
    "aarch64": ("aarch64", "arm64"),
    "arm": ("arm", "armv7", "armhf", "armel"),
    "x86_64": ("x86_64", "amd64"),
    "i686": ("i386", "i486", "i586", "i686", "x86"),
    "riscv64": ("riscv64",),
    "riscv32": ("riscv32",),
}


class ToolchainError(RuntimeError):
    """Raised when a toolchain environment cannot be loaded or validated."""


@dataclass
class ToolchainEnvironment:
    """Environment produced by sourcing a Buildroot or Yocto SDK setup script."""

    script: Path
    provider: str | None
    environment: dict[str, str] = field(repr=False)
    shell: str = "bash"
    target_triple: str | None = None

    @classmethod
    def from_script(
        cls,
        script: str | Path,
        *,
        provider: str | None = None,
        expected_arch: str | None = None,
        base_environment: Mapping[str, str] | None = None,
        shell: str = "bash",
        timeout: float = 60.0,
        validate: bool = True,
    ) -> ToolchainEnvironment:
        """Source ``script`` in a clean shell and capture the exported environment."""
        path = Path(script).expanduser()
        if not path.is_file():
            raise ToolchainError(f"Toolchain environment script not found: {path}")

        base_env = _build_base_environment(base_environment)
        command = [
            shell,
            "--noprofile",
            "--norc",
            "-c",
            'set -e; . "$1" >&2; printf "\\000"; env -0',
            "_",
            str(path.resolve()),
        ]
        try:
            completed = subprocess.run(
                command,
                env=base_env,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise ToolchainError(f"Failed to source toolchain environment {path}: {exc}") from exc

        if completed.returncode != 0:
            stderr = completed.stderr.decode("utf-8", errors="replace").strip()
            raise ToolchainError(
                f"Failed to source toolchain environment {path} "
                f"(exit code {completed.returncode}): {stderr}"
            )

        marker = b"\x00"
        marker_index = completed.stdout.find(marker)
        if marker_index < 0:
            raise ToolchainError(f"Toolchain environment script produced no environment: {path}")

        environment = _parse_nul_environment(completed.stdout[marker_index + len(marker):])
        instance = cls(
            script=path.resolve(),
            provider=provider,
            environment=environment,
            shell=shell,
        )
        if validate:
            instance.validate(expected_arch=expected_arch)
        return instance

    @classmethod
    def from_environment(cls, *, validate: bool = True) -> ToolchainEnvironment:
        """Create a toolchain environment from ``FUEGO_TOOLCHAIN_ENV``."""
        script = os.environ.get("FUEGO_TOOLCHAIN_ENV")
        if not script:
            raise ToolchainError("FUEGO_TOOLCHAIN_ENV is not set")
        return cls.from_script(
            script,
            provider=os.environ.get("FUEGO_TOOLCHAIN_PROVIDER"),
            expected_arch=os.environ.get("FUEGO_TARGET_ARCH"),
            validate=validate,
        )

    def get(self, key: str, default: str | None = None) -> str | None:
        """Get an environment variable from the loaded toolchain."""
        return self.environment.get(key, default)

    def __getitem__(self, key: str) -> str:
        return self.environment[key]

    def require(self, key: str) -> str:
        """Return a required environment variable or raise :class:`ToolchainError`."""
        value = self.environment.get(key)
        if not value:
            raise ToolchainError(
                f"Toolchain environment {self.script} does not define required variable {key!r}"
            )
        return value

    def validate(self, expected_arch: str | None = None) -> None:
        """Validate that the environment provides a usable compiler."""
        if not (self.environment.get("CC") or self.environment.get("CROSS_COMPILE")):
            raise ToolchainError(
                f"Toolchain environment {self.script} does not define CC or CROSS_COMPILE"
            )
        if expected_arch:
            self.check_architecture(expected_arch)

    def run(
        self,
        command: str | Sequence[str],
        *,
        cwd: str | Path | None = None,
        timeout: float | None = None,
        check: bool = True,
        capture_output: bool = True,
        text: bool = True,
        env: Mapping[str, str] | None = None,
    ) -> subprocess.CompletedProcess[Any]:
        """Run a command with the toolchain environment exported."""
        shell_command = command if isinstance(command, str) else shlex.join(str(arg) for arg in command)
        process_env = self.environment.copy()
        if env:
            process_env.update({str(key): str(value) for key, value in env.items()})
        completed = subprocess.run(
            [self.shell, "--noprofile", "--norc", "-c", shell_command],
            cwd=str(cwd) if cwd is not None else None,
            env=process_env,
            capture_output=capture_output,
            text=text,
            timeout=timeout,
            check=False,
        )
        if check and completed.returncode != 0:
            stderr = completed.stderr if text else completed.stderr.decode("utf-8", errors="replace")
            stdout = completed.stdout if text else completed.stdout.decode("utf-8", errors="replace")
            raise ToolchainError(
                f"Toolchain command failed with exit code {completed.returncode}: "
                f"{shell_command}\nstdout:\n{stdout}\nstderr:\n{stderr}"
            )
        return completed

    def dump_machine(self) -> str:
        """Return the compiler target triple (e.g. ``aarch64-buildroot-linux-gnu``)."""
        if self.target_triple is None:
            cc = self.environment.get("CC")
            compiler = "${CC:?}" if cc else "${CROSS_COMPILE:?}gcc"
            completed = self.run(f"{compiler} -dumpmachine", check=True)
            output = (completed.stdout or "").strip().splitlines()
            if not output:
                raise ToolchainError(
                    f"Could not determine target triple from {compiler} in {self.script}"
                )
            self.target_triple = output[0].strip()
        return self.target_triple

    def check_architecture(self, expected_arch: str) -> None:
        """Validate that the cross compiler targets ``expected_arch``."""
        machine = self.dump_machine().lower()
        wanted = expected_arch.lower()
        aliases = _ARCH_ALIASES.get(wanted, (wanted,))
        if not any(alias in machine for alias in aliases):
            host = platform.machine()
            raise ToolchainError(
                f"Toolchain {self.script} targets {machine!r}, expected {expected_arch!r} "
                f"(host is {host!r})"
            )

    def as_dict(self) -> dict[str, str]:
        """Return a copy of the captured environment."""
        return self.environment.copy()


def _build_base_environment(base_environment: Mapping[str, str] | None) -> dict[str, str]:
    if base_environment is not None:
        return {str(key): str(value) for key, value in base_environment.items()}
    result = {key: os.environ[key] for key in DEFAULT_BASE_ENV_KEYS if key in os.environ}
    result.setdefault("PATH", os.defpath)
    return result


def _parse_nul_environment(data: bytes) -> dict[str, str]:
    environment: dict[str, str] = {}
    for entry in data.split(b"\x00"):
        if not entry:
            continue
        text = entry.decode("utf-8", errors="surrogateescape")
        key, separator, value = text.partition("=")
        if separator:
            environment[key] = value
    return environment
