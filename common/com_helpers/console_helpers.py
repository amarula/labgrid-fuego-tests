"""Helper functions for console.

- Added stress ng-success function that returns a boolean value (true if pass).
"""
from __future__ import annotations

from contextlib import suppress
from typing import TYPE_CHECKING

from labgrid.binding import BindingError
from pexpect.exceptions import EOF, TIMEOUT

if TYPE_CHECKING:
    from labgrid import Target
    from labgrid.driver.consoleexpectmixin import ConsoleExpectMixin

    from common.com_type.types_support import CommandProtocol


class ConsoleHelpers:
    """Common console helper methods."""

    def __init__(self,
                 cmd_shell: CommandProtocol | None = None,
                 console: ConsoleExpectMixin | None = None,
                 target: Target | None = None,
 ) -> None:
        """Initialize a ConsoleHelpers object."""
        self.cmd_shell = cmd_shell
        self.console = console
        self.target = target

    def reboot(self,
               login_prompt: str | None = None,
               timeout: int | None = 120,
   ) -> None:
        """Reboot a given device.

        The reboot is issued on the console and the console output is then
        watched for the shutdown messages and for the login prompt of the
        freshly booted system. Only afterwards is the shell driver re-activated,
        so that it logs in on the new boot. Activating it any earlier races the
        reboot: the driver can match the prompt of the still running session
        and then time out while waiting for the prompt of the new boot.

        :param login_prompt: The expected login prompt of which to check.
            Defaults to the login prompt configured on the shell driver.
        :param timeout: Max time in seconds to wait for the shutdown and for
            the login prompt of the new boot.
        """
        # Shutdown messages which prove that the old session is gone.
        reboot_cues = (r"(The system is going down NOW!"
                       r"|Requesting system reboot"
                       r"|reboot: Restarting system)")

        # We don't care if the target is already deactivated.
        with suppress(BindingError):
            self.target.deactivate(self.cmd_shell)

        self.console.sendline("reboot")

        if login_prompt is None:
            login_prompt = getattr(self.cmd_shell, "login_prompt", None) or r"login:"

        try:
            self.console.expect(reboot_cues, timeout=timeout)
            self.console.expect(login_prompt, timeout=timeout)
            self.target.activate(self.cmd_shell)
        except BindingError as err:
            raise BindingError(err) from err
        except EOF as eof_err:
            raise EOF(str(eof_err)) from eof_err
        except TypeError as type_err:
            raise TypeError(type_err) from type_err
        except TIMEOUT as timeout_err:
            msg = f"Console prompt not seen within timeout: {timeout_err}"
            raise TimeoutError(msg) from timeout_err
