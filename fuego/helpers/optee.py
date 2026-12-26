# SPDX-License-Identifier: Apache-2.0
"""Read-only OP-TEE device checks and optional xtest execution helpers."""
from __future__ import annotations

import re
import shlex

from fuego.helpers.run import RemoteRunner
from fuego.helpers.security import parse_ls_mode

OPTEE_DEVICE_NODES = ("/dev/tee0", "/dev/teepriv0")
_XTEST_ARGS_RE = re.compile(r"[\x00]")


def parse_char_devices(text: str) -> dict[str, str]:
    """Parse ``/proc/devices`` character-device entries as name -> major."""
    in_char_devices = False
    devices: dict[str, str] = {}
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if stripped.startswith("Character devices:"):
            in_char_devices = True
            continue
        if stripped.startswith("Block devices:"):
            in_char_devices = False
            continue
        if not in_char_devices:
            continue
        match = re.match(r"^\s*(\d+)\s+(\S+)\s*$", raw_line)
        if match:
            devices[match.group(2)] = match.group(1)
    return devices


def parse_process_names(text: str) -> tuple[str, ...]:
    """Parse process names collected from ``/proc/<pid>/comm``."""
    return tuple(
        line.strip()
        for line in text.splitlines()
        if line.strip()
    )


def find_process_names(
    names: tuple[str, ...],
    needle: str = "tee-supplicant",
) -> tuple[str, ...]:
    """Return process names containing ``needle``."""
    lowered = needle.lower()
    return tuple(name for name in names if lowered in name.lower())


def parse_node_modes(text: str) -> dict[str, str]:
    """Parse ``ls -ld`` output for device nodes as path -> mode."""
    modes: dict[str, str] = {}
    for line in text.splitlines():
        mode = parse_ls_mode(line)
        if mode is None:
            continue
        parts = line.split()
        if parts:
            modes[parts[-1]] = mode
    return modes


def xtest_arguments(raw: str) -> tuple[str, ...]:
    """Split optional xtest arguments safely."""
    if _XTEST_ARGS_RE.search(raw):
        raise ValueError("xtest arguments contain NUL byte")
    return tuple(shlex.split(raw))


def xtest_command(args: tuple[str, ...]) -> str:
    """Build the shell command for xtest with quoted arguments."""
    return " ".join(shlex.quote(part) for part in ("xtest", *args))


def read_optee_node_modes(runner: RemoteRunner) -> dict[str, str]:
    """Read device-node modes for the OP-TEE character devices."""
    nodes = " ".join(OPTEE_DEVICE_NODES)
    result = runner.run(
        f"ls -ld {nodes} 2>/dev/null || true",
        timeout=30.0,
    )
    return parse_node_modes(result.stdout_text)


def read_process_names(runner: RemoteRunner) -> tuple[str, ...]:
    """Read process names from target ``/proc`` entries."""
    result = runner.run(
        "for p in /proc/[0-9]*; do "
        '[ -r "$p/comm" ] && cat "$p/comm"; done 2>/dev/null || true',
        timeout=30.0,
    )
    return parse_process_names(result.stdout_text)
