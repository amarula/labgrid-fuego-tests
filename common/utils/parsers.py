"""Contains methods for parsing common files or directories on a linux system."""
from __future__ import annotations

import errno
import shlex
from typing import TYPE_CHECKING, Any

from common.com_helpers.command_helpers import Runner

if TYPE_CHECKING:
    from common.com_type.types_support import CommandProtocol


class Parsers:
    """Parser class."""

    def __init__(self, command: CommandProtocol, default_timeout: float = 30.0) -> None:
        """Initialize the instance with a command that adheres to the CommandProtocol.

        :param command: The command instance conforming to the CommandProtocol to
        be used by the instance.
        """
        self.command = command
        self.runner = Runner(self.command)
        self.default_timeout = default_timeout

    @staticmethod
    def __is_comment(line: str, comment_deliminators: list[str]) -> bool:
        """Small helper method to check if a line starts with a given comment in a set of deliminators.

        :param str line: The line of which to check
        :param comment_deliminators: A list of deliminators
        :return: True if a line starts with a comment, otherwise False
        """
        return any(line.lstrip().startswith(delim) for delim in comment_deliminators)

    def __parse_list_by_deliminator(self,
        string_list: list[str],
        deliminator: str = "=",
        comment_deliminators: list[str] | None = None,
    ) -> dict[Any, Any]:
        """Parse a list of strings by deliminator.

        :param str string_list: The list of strings to parse.
        :param str deliminator: A single character of which to parse the file by.
        :param comment_deliminators: An optional list of deliminators that signify a line is a comment.
        :return: retdict
        """
        retdict = {}
        for line in string_list:
            if deliminator in line:
                if comment_deliminators is not None and self.__is_comment(
                    line, comment_deliminators,
                ):
                    continue
                key, value = line.split(deliminator, 1)
                retdict[key] = value.strip('"')

        return retdict

    def __parse_file_by_deliminator(
        self,
        file: str,
        deliminator: str = "=",
        *,
        timeout: float | None = None,
        comment_deliminators: list[str] | None = None,
    ) -> tuple[int, list[str], dict[Any, Any]]:
        """Parse a file by deliminator.

        :param str file: The file of which to parse.
        :param str deliminator: A single character of which to parse the file by.
        :param timeout: Maximum wait time in seconds. Default: 30.0
        :param list[str] comment_deliminators: An optional list of deliminators that signify a line is a comment.
        :return: (return code, stderr lines, retdict)
        """
        retdict = {}
        if timeout is None:
            timeout = self.default_timeout

        r_code, _, _ = self.runner.shell_script(f"[[ -f {shlex.quote(file)} ]]")
        if r_code != 0:
            return errno.ENOENT, [""], retdict

        stdout, stderr, rc = self.command.run(f"cat -- {shlex.quote(file)}", timeout=timeout)
        retdict = self.__parse_list_by_deliminator(stdout, deliminator, comment_deliminators)
        return rc, stderr, retdict

    def get_mount_info(self, path: str, output_type: str = "TARGET") -> tuple[int, list[str], list[str]]:
        """Get the mount info of a given path.

        :param str path: The path of which to get the mount info from.
        :param str output_type: The output type of which to check. Can be either SOURCE or TARGET.
        :return: (return code, stderr lines, retdict)
        """
        return self.runner.shell_script(f"findmnt -n -o {shlex.quote(output_type)} -- {shlex.quote(path)}")

    def os_release(self, timeout: float | None = None) -> tuple[int, list[str], dict[Any, Any]]:
        """Parse /etc/os-release into a key/value pair.

        :param timeout: Maximum wait time in seconds. Default: 30.0
        :return: (return code, stderr lines, retdict)
        """
        return self.__parse_file_by_deliminator("/etc/os-release", timeout=timeout)

    def root_partition(self) -> tuple[int, str, list[str]]:
        """Get the root partition of the DUT."""
        ret, out, err = self.get_mount_info("/", "SOURCE")
        if ret == 0:
            return ret, out, err

        r_code, out, err = self.runner.shell_script(
            "grep -o 'root=[^ ]*' /proc/cmdline |awk -F'=' '{print $2}'",
        )
        partition = out[0].strip() if out else ""
        return r_code, partition, err

    def timedatectl_show(self, timeout: float | None = None) -> tuple[int, list[str], dict[Any, Any]]:
        """Parse the timedatectl show command into a key/value pair."""
        retdict = {}
        if timeout is None:
            timeout = self.default_timeout

        rc, stdout, stderr = self.runner.timedatectl("show", timeout=timeout)
        for line in stdout:
            if "=" in line:
                key, value = line.split("=", 1)
                retdict[key] = value
        return rc, stderr, retdict

    def selinux_config(
        self, timeout: float | None = None) -> tuple[int, list[str], dict[Any, Any]]:
        """Parse /etc/selinux/config into a key/value pair.

        :param timeout: Maximum wait time in seconds. Default: 30.0
        :return: (return code, stderr lines, retdict)
        """
        return self.__parse_file_by_deliminator(
            "/etc/selinux/config", timeout=timeout, comment_deliminators=["#"],
        )

    def sestatus(self, timeout: float | None = None,
    ) -> tuple[int, list[str], list[str], dict[Any, Any]]:
        """Parse the output of the sestatus command.

        :param timeout: Maximum wait time in seconds. Default: 30.0
        :return: (return code, stdout, stderr lines, retdict)
        """
        retdict = {}
        if timeout is None:
            timeout = self.default_timeout
        rc, stdout, stderr = self.runner.shell_script("sestatus", timeout)

        if rc != 0:
            return rc, stdout, stderr, retdict

        return rc, stdout, stderr, self.__parse_list_by_deliminator(stdout, ":")

    def audit_log_denials(self) -> tuple[int, list[str], dict[Any, Any]]:
        """Parse /var/log/audit/audit.log for any denials.

        :return: (return code, stderr lines, retdict)
        """
        return self.__parse_file_by_deliminator("/var/log/audit/audit.log", "denied")
