# SPDX-License-Identifier: Apache-2.0
"""Run commands on the DUT through a Labgrid CommandProtocol."""
from __future__ import annotations

import re
import shlex
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

_ENV_KEY_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


class CommandExecutionError(RuntimeError):
    """Raised when a remote command does not return the expected exit code."""

    def __init__(self, result: CommandResult) -> None:
        self.result = result
        super().__init__(
            f"Remote command failed with exit code {result.returncode}: {result.command}\n"
            f"stdout:\n{result.stdout_text}\nstderr:\n{result.stderr_text}"
        )


@dataclass(frozen=True)
class CommandResult:
    """Result of executing a command on the target."""

    command: str
    stdout: list[str]
    stderr: list[str]
    returncode: int

    @property
    def stdout_text(self) -> str:
        return "\n".join(self.stdout)

    @property
    def stderr_text(self) -> str:
        return "\n".join(self.stderr)

    @property
    def output(self) -> str:
        """Combined stdout and stderr text."""
        return "\n".join(part for part in (self.stdout_text, self.stderr_text) if part)

    @property
    def ok(self) -> bool:
        return self.returncode == 0


class RemoteRunner:
    """Execution helpers around a Labgrid CommandProtocol."""

    def __init__(self, command: Any, *, default_timeout: float = 30.0) -> None:
        self.command = command
        self.default_timeout = default_timeout

    def _build_command(
        self,
        command: str,
        *,
        cwd: str | None = None,
        env: Mapping[str, str] | None = None,
    ) -> str:
        parts: list[str] = []
        if env:
            for key, value in env.items():
                if not _ENV_KEY_RE.match(key):
                    raise ValueError(f"Invalid environment variable name: {key!r}")
                parts.append(f"export {key}={shlex.quote(str(value))}")
        if cwd:
            parts.append(f"cd {shlex.quote(str(cwd))}")
        if parts:
            return "; ".join(parts) + "; " + command
        return command

    def run(
        self,
        command: str,
        *,
        cwd: str | None = None,
        timeout: float | None = None,
        env: Mapping[str, str] | None = None,
        check: bool = False,
        expected_rc: int = 0,
    ) -> CommandResult:
        """Execute ``command`` on the DUT and return its output and exit code."""
        full_command = self._build_command(command, cwd=cwd, env=env)
        effective_timeout = self.default_timeout if timeout is None else timeout
        stdout, stderr, returncode = self.command.run(full_command, timeout=effective_timeout)
        result = CommandResult(
            command=full_command,
            stdout=list(stdout or []),
            stderr=list(stderr or []),
            returncode=int(returncode),
        )
        if check and result.returncode != expected_rc:
            raise CommandExecutionError(result)
        return result

    def run_check(
        self,
        command: str,
        *,
        cwd: str | None = None,
        timeout: float | None = None,
        env: Mapping[str, str] | None = None,
        expected_rc: int = 0,
    ) -> CommandResult:
        """Execute ``command`` and raise :class:`CommandExecutionError` on failure."""
        return self.run(
            command,
            cwd=cwd,
            timeout=timeout,
            env=env,
            check=True,
            expected_rc=expected_rc,
        )

    def script(self, script: str, *, cwd: str | None = None, timeout: float | None = None) -> CommandResult:
        """Execute a multi-line shell script through the target shell."""
        delimiter = "FUEGO_SCRIPT_EOF"
        while delimiter in script:
            delimiter += "_X"
        command = f"sh <<'{delimiter}'\n{script}\n{delimiter}"
        return self.run(command, cwd=cwd, timeout=timeout)

    def exists(self, remote_path: str) -> bool:
        """Return whether ``remote_path`` exists on the DUT."""
        result = self.run(f"test -e {shlex.quote(remote_path)}")
        return result.returncode == 0

    def mkdir(self, remote_path: str) -> None:
        """Create a remote directory (including parents)."""
        self.run_check(f"mkdir -p {shlex.quote(remote_path)}")

    def remove(self, remote_path: str) -> None:
        """Remove a remote file or directory if it exists."""
        self.run_check(f"rm -rf {shlex.quote(remote_path)}")

    def read_text(self, remote_path: str, *, timeout: float | None = None) -> str:
        """Read a text file from the DUT."""
        result = self.run_check(f"cat {shlex.quote(remote_path)}", timeout=timeout)
        return result.stdout_text
