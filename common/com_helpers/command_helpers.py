"""Provides utilities to execute commands via both the system shell and Android Debug Bridge (ADB).

This module includes a `run_soft` function for safely executing commands
using a protocol object, supporting both ordinary shell protocols (e.g. SSH, local shell)
and ADB-backed shell access (adb shell ...). It also contains the `Runner` class, which abstracts
common shell command executions and provides utility methods for specific operations.

Constants:
- DEFAULT_TIMEOUT: Default timeout value in seconds for the command execution.
- CMD_OUTPUT_TUPLE_LEN: The expected length of the tuple returned from a
  command's output, representing (stdout, stderr, return code).

Dependencies:
- Requires a `CommandProtocol` implementation that defines a `run` method for
  executing commands. Compatible with shell and ADB-Shell drivers.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from common.com_type.types_support import CommandProtocol

# Define a global timeout constant
DEFAULT_TIMEOUT: float = 30.0
# Number of values expected in the command output tuple: (stdout, stderr, rc)
CMD_OUTPUT_TUPLE_LEN = 3
# POSIX convention: 255 = "unknown/ambiguous"
RC_UNKNOWN = 255


def _process_adb_output(
        cmd: str,
        stdout: list[str],
        stderr: list[str],
        rc: int,
        logger: logging.Logger,
) -> tuple[int, list[str], list[str]]:
    """Proces ADB command output to extract the real return code from the marker.

    :param cmd: The original command that was executed.
    :param stdout: Standard output lines from the command.
    :param stderr: Standard error lines from the command.
    :param rc: Return code from the host ADB shell execution.
    :param logger: Logger instance for logging messages.
    :return: A tuple containing the real return code, processed stdout, and stderr.
    """
    # Verify on the host if the command ran successfully
    if rc != 0:
        msg_log = f"ADB shell failed to run '{cmd}', rc_host={rc}"
        logger.info(msg_log)
        return rc, [], []

    # Extract real return code from the marker, if present;
    rc_real = (
        int(stdout.pop().split("=", 1)[1])
        if stdout[-1].startswith("__MARKER_RC__=")
        else RC_UNKNOWN
    )
    msg_log = (f"Command: '{cmd}', rc_real={rc_real}, stdout={stdout}, stderr={stderr}"
    )

    # Because adb shell command will join stderr
    # and stdout in stdout then redirect in case.
    if rc_real != 0:
        stderr = stdout

    logger.info(msg_log)
    return rc_real, stdout, stderr


def run_soft(
        command: CommandProtocol,
        cmd: str,
        timeout: float = DEFAULT_TIMEOUT,
) -> tuple[int, list[str], list[str]]:
    """Execute a command using the provided command protocol and process its output.

    This function executes a command with a specified timeout and returns its result, which
    includes the return code, standard output, and standard error. It supports handling
    special cases for specific command types (e.g., ADB shell commands) by wrapping the command
    with additional logic for processing return codes embedded in command output.

    :param command: The command protocol used to execute the command. It must have a `run` method that takes
        a command string and a timeout value, returning a tuple in the format (stdout, stderr, return_code).
    :param cmd: The command to execute as a string.
    :param timeout: Time in seconds to wait for the command to complete. If not specified, a default timeout
        is used.
    :return: A tuple containing the return code as an integer, the processed standard output as a list of
        strings, and the processed standard error as a list of strings.
    """
    logger = logging.getLogger("run_soft")

    command_name = getattr(command, "name", "")
    is_adb = command_name and command_name.lower() == "adb-shell"

    # Wrap ADB commands with RC marker
    cmd_to_run = f"{cmd}; echo __MARKER_RC__=$?" if is_adb else cmd
    stdout, stderr, rc = command.run(cmd_to_run, timeout=timeout)

    # Process ADB command output if applicable
    if is_adb:
        return _process_adb_output(cmd, stdout, stderr, rc, logger)

    # Return shell command result as-is
    msg_log = f"Command completed: rc={rc}, stdout={stdout}, stderr={stderr}"
    logger.info(msg_log)
    return rc, stdout, stderr


class Runner:
    """Represents a Runner that encapsulates command execution functionality.

    The Runner class provides an interface for executing commands in a consistent
    and reusable manner. It abstracts the complexity of working with shell
    commands, enabling seamless interaction with subprocesses.
    It provides utility methods for specific command operations like `cat`.

    :ivar command: The command execution the protocol used to interact with the system.
    :type command: CommandProtocol
    """

    def __init__(self, command: CommandProtocol) -> None:
        """Initialize the instance with a command that adheres to the CommandProtocol.

        :param command: The command instance conforming to the CommandProtocol to
            be used by the instance.
        """
        self.command = command

    def run_soft(self, cmd: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run a shell command, returning (rc, stdout, stderr).

        :param cmd: Shell command to execute.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return run_soft(self.command, cmd, timeout=timeout)

    def call(self, name: str, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Build and run a shell command from name and arguments.

        :param name: Base command name.
        :param args: Arguments for the command.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        cmd = " ".join([name] + [str(a) for a in args if a is not None])
        return self.run_soft(cmd, timeout=timeout)

    def cat(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'cat' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'cat'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("cat", *args, timeout=timeout)

    def find(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'find' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'find'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("find", *args, timeout=timeout)

    def uname(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'uname' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'uname'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("uname", *args, timeout=timeout)

    def shell_script(self, script: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Execute a multi-line shell script using the remote shell (sh or busybox)."""
        # This uses a here-document to pass the script to sh safely
        shell_cmd = f"sh <<'EOF'\n{script}\nEOF"
        return self.run_soft(shell_cmd, timeout=timeout)

    def ls(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'ls' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'ls'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("ls", *args, timeout=timeout)

    def fw_printenv(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'fw_printenv' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'fw_printenv'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("fw_printenv", *args, timeout=timeout)

    def sh(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run 'sh' with a command or script file argument (argument must not be empty or only whitespace).

        :param args: Arguments to pass to 'sh' (command or script file).
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        :raises ValueError: If no non-empty argument is provided.
        """
        filtered = [a for a in args if a and str(a).strip()]
        if not filtered:
            msg = (
                "runner.sh() requires a non-empty argument: pass a command string or script file, "
                "otherwise shell will hang waiting for input.",
            )
            raise ValueError(msg)
        return self.call("sh", *filtered, timeout=timeout)

    def swu_comp_check(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the swu-comp-check helper script to validate or inspect .swu update packages.

        :param args: Arguments to pass to swu-comp-check.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("swu-comp-check", *args, timeout=timeout)

    def fw_setenv(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'fw_setenv' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'fw_setenv'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("fw_setenv", *args, timeout=timeout)

    def df(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'df' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'df'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("df", *args, timeout=timeout)

    def echo(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'echo' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'echo'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("echo", *args, timeout=timeout)

    def fbset(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'fbset' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'fbset'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("fbset", *args, timeout=timeout)

    def lscpu(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'lscpu' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'lscpu'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("lscpu", *args, timeout=timeout)

    def aplay(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'aplay' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'aplay'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("aplay", *args, timeout=timeout)

    def lsusb(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'lsusb' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'lsusb'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("lsusb", *args, timeout=timeout)

    def rm(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'rm' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'rm'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("rm", *args, timeout=timeout)

    def dd(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'dd' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'dd'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("dd", *args, timeout=timeout)

    def touch(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'touch' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'touch'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("touch", *args, timeout=timeout)

    def cp(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'cp' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'cp'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("cp", *args, timeout=timeout)

    def mv(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'mv' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'mv'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("mv", *args, timeout=timeout)

    def chmod(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'chmod' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'chmod'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("chmod", *args, timeout=timeout)

    def chown(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'chown' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'chown'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("chown", *args, timeout=timeout)

    def mkdir(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'mkdir' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'mkdir'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("mkdir", *args, timeout=timeout)

    def rmdir(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'rmdir' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'rmdir'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("rmdir", *args, timeout=timeout)

    def mount(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'mount' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'mount'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("mount", *args, timeout=timeout)

    def umount(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'umount' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'umount'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("umount", *args, timeout=timeout)

    def du(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'du' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'du'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("du", *args, timeout=timeout)

    def date(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'date' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'date'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        # The date command always returns 0, even on error.
        rc, stdout, stderr = self.call("date", *args, timeout=timeout)
        if "Invalid argument" in (stdout, stderr):
            rc = -1
        return rc, stdout, stderr

    def uptime(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'uptime' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'uptime'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("uptime", *args, timeout=timeout)

    def hostname(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'hostname' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'hostname'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("hostname", *args, timeout=timeout)

    def sed(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'sed' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'sed'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("sed", *args, timeout=timeout)

    def awk(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'awk' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'awk'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("awk", *args, timeout=timeout)

    def kill(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'kill' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'kill'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("kill", *args, timeout=timeout)

    def ping(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'ping' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'ping'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("ping", *args, timeout=timeout)

    def ifconfig(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'ifconfig' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'ifconfig'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("ifconfig", *args, timeout=timeout)

    def stat(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'stat' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'stat'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("stat", *args, timeout=timeout)

    def top(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'top' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'top'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("top", *args, timeout=timeout)

    def free(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'free' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'free'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("free", *args, timeout=timeout)

    def dmesg(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'dmesg' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'dmesg'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call( "dmesg", *args, timeout=timeout)

    def sleep(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'sleep' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'sleep'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("sleep", *args, timeout=timeout)

    def grep(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'grep' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'grep'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("dmesg", *args, timeout=timeout)

    def test(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'test' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'test'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("test", *args, timeout=timeout)

    def run_command_pipe(self, *commands: tuple[str, ...], timeout: float = DEFAULT_TIMEOUT) -> tuple[
        int, list[str], list[str]]:
        """Build and execute a shell pipeline from runner command tuples.

        Each command should be a tuple, e.g. ("cat", "/etc/passwd"), ("grep", "pattern"), etc.

        Example:
            runner.run_command_pipe(
                ("cat", "/etc/passwd"),
                ("grep", "root"),
                ("awk", "-F:", "{print $1}")
            )
        Will execute: cat /etc/passwd | grep root | awk -F: '{print $1}'

        :param commands: Each tuple is (cmd_name, *args)
        :param timeout: Command timeout
        :return: (rc, stdout, stderr)

        """
        cmd_parts = []
        for cmd_tuple in commands:
            if not cmd_tuple:
                continue
            # Combine command and arguments
            cmd_str = " ".join([str(x) for x in cmd_tuple])
            cmd_parts.append(cmd_str)
        pipeline = " | ".join(cmd_parts)
        return self.shell_script(pipeline, timeout=timeout)

    def amixer(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'amixer' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'amixer'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("amixer", *args, timeout=timeout)

    def arp_scan(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'arp_scan' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'arp_scan'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("arp-scan", *args, timeout=timeout)

    def fdisk(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'fdisk' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'fdisk'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("fdisk", *args, timeout=timeout)

    def iptables(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'iptables' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'iptables'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("iptables", *args, timeout=timeout)

    def lsblk(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'lsblk' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'lsblk'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("lsblk", *args, timeout=timeout)

    def nc(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'nc' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'nc'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("nc", *args, timeout=timeout)

    def partx(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'partx' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'partx'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("partx", *args, timeout=timeout)

    def sqlite3(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'sqlite3' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'sqlite3'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("sqlite3", *args, timeout=timeout)

    def ssh(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'ssh' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'ssh'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("ssh", *args, timeout=timeout)

    def swupdate(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'swupdate' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'swupdate'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("swupdate", *args, timeout=timeout)

    def wpa_supplicant(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'wpa_supplicant' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'wpa_supplicant'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("wpa_supplicant", *args, timeout=timeout)

    def systemctl(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'systemctl' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'systemctl'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("systemctl", *args, timeout=timeout)

    def lspci(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'lspci' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'lspci'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("lspci", *args, timeout=timeout)

    def hwclock(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'hwclock' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'hwclock'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("hwclock", *args, timeout=timeout)

    def timedatectl(self, *args: str, timeout: float = DEFAULT_TIMEOUT) -> tuple[int, list[str], list[str]]:
        """Run the shell command 'timedatectl' with given arguments and return (rc, stdout, stderr).

        :param args: Arguments to pass to 'timedatectl'.
        :param timeout: Maximum wait time in seconds.
        :return: (return code, stdout lines, stderr lines)
        """
        return self.call("timedatectl", *args, timeout=timeout)
