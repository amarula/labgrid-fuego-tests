"""Provide an interface for running commands with specific parameters on a device.

Under Test (DUT). The module offers a protocol class that ensures conformity of
the run method implementation for various classes.

Defines the CommandProtocol class that must be implemented by any entity
relying on this standardized interface.
"""
from __future__ import annotations

from collections.abc import Generator
from typing import Final, Protocol, TypeVar, runtime_checkable

T = TypeVar("T")

YieldFixture = Generator[T, None, None]
# Default timeout for run and run_check methods.
# This value aligns with ShellDriver internal default.
# To verify LabGrid driver implementations:
# Run: grep -r "def run(" $(python -c "import labgrid; print(labgrid.__path__[0])")
# Run: grep -r "def run_check(" $(python -c "import labgrid; print(labgrid.__path__[0])")
TIMEOUT_DEFAULT: Final = 30


@runtime_checkable
class CommandProtocol(Protocol):
    """Define the interface for a command execution protocol.

    This protocol is used to define the contract that any command execution
    implementation must follow. It ensures the implementation of a method to
    execute commands, handle their outputs, and provide their results in a
    standardized format.

    """

    def run(
            self,
            cmd: str,
            timeout: float | None = 30.0,
            codec: str | None = "utf-8",
            decodeerrors: str | None = "strict",
    ) -> tuple[list[str], list[str], int]:
        """Run a command with control over timeout, output decoding, and errors.

        The function runs the command with the
        specified timeout and decodes the standard output and error streams using the
        provided codec and error handling strategy.

        :param cmd: The shell command to execute as a string.
        :param timeout: The maximum time allowed for the command to execute in seconds.
            Defaults to 30.0 seconds. Pass None for no timeout.
        :param codec: The codec to use for decoding the command's output and error
            streams. Defaults to "utf-8". Pass None to disable decoding.
        :param decodeerrors: The error handling strategy for decoding issues,
            e.g., "strict", "ignore". Defaults to "strict".
        :return: A tuple containing:
            - A list of strings from the standard output stream
            - A list of strings from the standard error stream
            - The command's exit code as an integer
        """
        ...

    def run_check(self, cmd: str, timeout: int | None = TIMEOUT_DEFAULT) -> list[str]:
        """Execute a command on the DUT.

        Returns:
            stdout_lines

        Raises:
            Runtime Error exception if the command fails.

        """
        ...

    def poll_until_success(
            self,
            cmd: str,
            *,
            expected: int = 0,
            tries: int | None = None,
            timeout: float = 30.0,
            sleepduration: float = 1.0,
    ) -> None:
        """Poll the command until it succeeds (exit code 0), or timeout is reached.

        Raises:
            ExecError if the command does not succeed within the timeout.

        """
        ...
