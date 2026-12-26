"""Library to manage labgrid resources by acquiring and releasing them programmatically.

This module provides functions to construct and execute commands for interacting
with the labgrid-client. It includes utilities for acquiring, releasing, and parsing
resource locks, as well as a higher-level interface for resource management compatible
with Jenkins CI.

The core functionalities ensure seamless resource management while addressing potential
conflicts with other users through logging and error handling.
"""
from __future__ import annotations

import getpass
import logging
import os
import re
import subprocess
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Generator

logger = logging.getLogger("labgrid_acquire_release")

def build_labgrid_cmd(coordinator: str | None = None, action: str = "acquire", place: str | None = None) -> list[str]:
    """Build a command to interact with the labgrid-client, using specified or the default.

    If values are not provided, it uses defaults or environment variables.

    :param coordinator: The coordinator to use for the labgrid-client command.
        Optional, defaults to None.
    :param action: The action to perform with the labgrid-client command (e.g.,
        acquire, release). Defaults to "acquire".
    :param place: The resource place for the labgrid-client command. If not
        provided, defaults to the value of the environment variable `labgridPlace`,
        or "default" if the variable is not set. Optional.
    :return: A list of strings representing the constructed command for labgrid-client.
    """
    labgrid_place = "labgridPlace"
    lg_resource_place = place or os.environ.get(labgrid_place, "default").strip()
    msg = f"[labgrid] Running: labgrid-client -x {coordinator} -p {lg_resource_place} {action}"
    logger.info(msg)
    cmd = ["labgrid-client"]
    if coordinator:
        cmd += ["-x", coordinator]
    cmd += ["-p", lg_resource_place, action]
    return cmd


# pylint: disable=subprocess-run-check
def _safe_subprocess_run(cmd: list[str], **kwargs: object) -> subprocess.CompletedProcess:
    """Execute a subprocess command safely, ensuring that arguments do not contain potentially unsafe characters.

    This function validates each argument in the provided command list to ensure it
    is a string and does not include any characters that could allow command
    injection or other unsafe behaviors. If an invalid argument is detected, the
    function raises an appropriate error before executing the command.

    :param cmd: A list of strings representing the command and its arguments to be
        executed.
    :param kwargs: Additional keyword arguments passed to `subprocess.run`.
    :return: The result of the `subprocess.run` execution.
    :raises TypeError: If an argument is not a string or contains unsafe characters.
    """
    forbidden_chars = set(";|&$`><\n\r\\'\"*!?[]{}()#~")
    for arg in cmd:
        if not isinstance(arg, str):
            msg = f"Invalid argument type: {arg!r}"
            raise TypeError(msg)
        if any(c in arg for c in forbidden_chars):
            msg = f"Unsafe character in command argument: {arg!r}"
            raise TypeError(msg)
    return subprocess.run(cmd, **kwargs)


def try_labgrid_acquire(coordinator: str | None, place: str | None = None) -> subprocess.CompletedProcess:
    """Try to acquire a labgrid resource using the specified coordinator and place.

    The function constructs a labgrid command, executes it, and captures its output. If an error message is
    generated in the standard error stream, it logs the message for informational purposes. The subprocess
    result is returned.

    The cmd MUST be sanitized before calling subprocess for security reasons.

    :param coordinator: The coordinator string used to identify the labgrid environment. It can be None.
    :param place: The place name to be acquired. Defaults to None.
    :return: The CompletedProcess object produced by the subprocess execution.
    """
    cmd = build_labgrid_cmd(coordinator, "acquire", place)
    proc = _safe_subprocess_run(cmd, check=False, capture_output=True, text=True, shell=False)
    if proc.stderr.strip():
        msg_log = f"[labgrid][ACQUIRE][ERR] {proc.stderr.strip()}"
        logger.info(msg_log)
    return proc


def labgrid_release(coordinator: str | None, place: str | None = None) -> subprocess.CompletedProcess:
    """Release a resource in Labgrid.

    This function constructs a Labgrid command to release a resource based on
    the provided coordinator and place. It executes the generated command and
    logs any relevant information or errors. If the resource is already released
    or not acquired, it logs this status and continues without error.

    The cmd MUST be sanitized before calling subprocess for security reasons.

    :param coordinator: The coordinator controlling the resource. It can be
        a string value specifying the Labgrid coordinator or None.
    :param place: The specific place or resource to release. It can be a
        string value referring to the resource or None.
    :return: A CompletedProcess instance containing information about the executed process,
        including output, error messages, and return code.
    """
    cmd = build_labgrid_cmd(coordinator, "release", place)
    proc = _safe_subprocess_run(cmd, check=False, capture_output=True, text=True, shell=False)
    stderr = proc.stderr.strip()
    if stderr:
        msg_log = f"[labgrid][RELEASE][ERR] {stderr}"
        logger.info(msg_log)
    if "not acquired" in stderr:
        msg_log = "[labgrid][RELEASE] Resource was already released or not acquired; continuing without error."
        logger.info(msg_log)
    return proc


def parse_resource_lock(lock_stderr: str) -> tuple[str | Any, str | Any, str | Any] | None:
    """Parse the `lock_stderr` provided by the resource lock and extracts information.

    The method analyzes the string for specific patterns and returns a tuple with extracted data
    if a match is found, or `None` if the pattern does not match.

    :param lock_stderr: The stderr message from the resource lock.
    :return: A tuple containing the locked place, owner information (formatted as
             "host/user"), the allowed command, and the owner user, or `None` if the
             pattern does not match.
    """
    lock_text = lock_stderr.strip()
    old_format = re.search(
        r"place (\S+) is not idle \(acquired by ([^/]+)/([^)]+)\).*can execute (labgrid-client .*)",
        lock_text,
    )
    if old_format:
        prl_locked_place = old_format.group(1)
        prl_owner_user = old_format.group(3)
        prl_allow_cmd = old_format.group(4)
        return prl_locked_place, prl_allow_cmd, prl_owner_user

    new_format = re.search(
        r"Place (\S+) is already acquired by ([^/]+)/([^.\s]+)\..*"
        r"can execute '?(labgrid-client [^']*)'?(?:\s+on\s+\S+)?\.?$",
        lock_text,
    )
    if new_format:
        prl_locked_place = new_format.group(1)
        prl_owner_user = new_format.group(3)
        prl_allow_cmd = new_format.group(4)
        return prl_locked_place, prl_allow_cmd, prl_owner_user

    shared_format = re.search(
        r"place (\S+) is not acquired by your user, acquired by ([^.\s]+)\..*"
        r"can execute '?(labgrid-client [^']*)'?(?:\s+on\s+\S+)?\.?$",
        lock_text,
    )
    if shared_format:
        prl_locked_place = shared_format.group(1)
        prl_owner_user = shared_format.group(2)
        prl_allow_cmd = shared_format.group(3)
        return prl_locked_place, prl_allow_cmd, prl_owner_user

    return None


def _attempt_acquire(
    tries: list[tuple[str, str]],
    lg_resource_place: str,
    already_acquired_msg: str,
    *,
    is_jenkins: bool = False,
) -> tuple[bool, bool, str | None, str | None, list[str]]:
    """Attempt to acquire a resource by iterating through provided coordinators and checking their availability status.

    The function returns details about the acquisition. Logs relevant information and errors during the process.

    :param tries: List of tuples containing coordinator objects and their descriptions for attempting acquisition.
    :param lg_resource_place: Resource place to be acquired within the labgrid environment.
    :param already_acquired_msg: Message indicating the resource is already acquired by the current user.
    :param is_jenkins: Boolean flag indicating whether the execution environment is Jenkins.
    :return: Tuple containing:
        - acquired (bool): Whether the acquisition was successful.
        - should_release (bool): Whether the resource should be
          released after the test.
        - release_coordinator (Any | None): The coordinator responsible
          for the acquired resource, if available.
        - release_place (Any | None): The place associated with the
          acquired resource, if available.
        - errors (list[str]): List of errors encountered during the
          attempts.
    """
    errors = []
    should_release = False
    release_coordinator = None
    release_place = None
    acquired = False

    for try_coordinator, try_desc in tries:
        if not try_coordinator:
            continue
        msg = f"[labgrid] Attempting labgrid acquire with: {try_desc}"
        logger.info(msg)
        acquire_result_proc = try_labgrid_acquire(coordinator=try_coordinator, place=lg_resource_place)
        run_test = False
        should_release = False

        if acquire_result_proc.returncode == 0:
            should_release = True
            run_test = True
        else:
            lock_data = parse_resource_lock(acquire_result_proc.stderr)
            if lock_data:
                prl_locked_place, prl_allow_cmd, prl_owner_user = lock_data
                if prl_owner_user == getpass.getuser():
                    msg = f"[labgrid] '{prl_locked_place}' already acquired by {prl_owner_user}"
                    logger.info(msg)
                    run_test = True
                else:
                    msg = f"[labgrid] '{prl_locked_place}' already acquired by {prl_owner_user}; allow: {prl_allow_cmd}"
                    logger.error(msg)
                    raise RuntimeError(msg)
            elif (
                already_acquired_msg in acquire_result_proc.stderr
                or "You have already acquired place" in acquire_result_proc.stderr
                or "You have already acquired this place" in acquire_result_proc.stderr
            ):
                msg = "[labgrid] Resource already acquired by current user. Proceeding."
                logger.info(msg)
                run_test = True

        if run_test:
            acquired = True
            should_release = should_release and not is_jenkins
            release_coordinator = try_coordinator
            release_place = lg_resource_place
            break

        errors.append(f"{try_desc}: {acquire_result_proc.stderr.strip()}")

    return acquired, should_release, release_coordinator, release_place, errors


@contextmanager
def labgrid_acquire_release(resource_name: str) -> Generator[None, None, None]:
    """Acquire and release a labgrid resource.

    This function manages the lifecycle of a labgrid resource acquisition and
    ensures that the resource is released after use. It is primarily intended
    for scenarios involving labgrid's coordinator-hosted resources and integrates
    with environment configurations to determine resource and coordinator
    information. The function also handles specific conditions for Jenkins CI
    environments.

    :param resource_name: The name of the labgrid resource to acquire as a string.
    :return: Yields control back to the caller while the resource is acquired
        and performs cleanup upon exit.
    """
    already_acquired_msg = "You have already acquired"
    labgrid_place = "labgridPlace"
    labgrid_coordinator_host = "labgridCoordinatorHost"
    is_jenkins_ci = "isJenkinsCI"
    lg_coordinator = os.environ.get(labgrid_coordinator_host, "10.105.6.4").strip()
    lg_resource_place = os.environ.get(labgrid_place, resource_name).strip()
    tries = [
        (lg_coordinator, f"{labgrid_coordinator_host}={lg_coordinator if lg_coordinator else 'default 10.105.6.4'}"),
    ]
    is_jenkins = bool(os.environ.get(is_jenkins_ci))

    acquired, should_release, release_coordinator, release_place, errors = \
        _attempt_acquire(tries, lg_resource_place, already_acquired_msg, is_jenkins=is_jenkins)

    if not acquired:
        msg = "Could not acquire labgrid resource. Tried:\n" + "\n".join(errors)
        raise RuntimeError(msg)
    try:
        yield
    finally:
        if should_release and release_coordinator and release_place:
            labgrid_release(coordinator=release_coordinator, place=release_place)
