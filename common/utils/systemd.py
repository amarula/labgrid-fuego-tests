"""Wrappers for systemd commands."""

from __future__ import annotations

import shlex
from typing import TYPE_CHECKING

from common.com_helpers.command_helpers import Runner

if TYPE_CHECKING:
    from common.com_type.types_support import CommandProtocol

class Systemd:
    """Systemd class."""

    def __init__(self, command: CommandProtocol, default_timeout: float = 30.0) -> None:
        """Initialize the instance with a command that adheres to the CommandProtocol.

        :param command: The command instance conforming to the CommandProtocol to
        be used by the instance.
        """
        self.command = command
        self.runner = Runner(self.command)
        self.default_timeout = default_timeout


    def is_active(self, service_name: str, timeout: float | None = None) -> bool:
        """Check if a service is active.

        :param str service_name: The name of the service
        :param timeout: Maximum wait time in seconds. Default: 30.0
        :return bool: True if active, otherwise False
        """
        if timeout is None:
            timeout = self.default_timeout

        stdout, _, _ = self.command.run(
            f"systemctl is-active -- {shlex.quote(service_name)}", timeout=timeout,
        )
        return bool(stdout) and stdout[0].strip() == "active"
