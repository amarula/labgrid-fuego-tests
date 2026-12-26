# SPDX-License-Identifier: Apache-2.0
"""Read-only helpers and parsers for device security checks."""
from __future__ import annotations

import os
import re
import shlex
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from fuego.helpers.run import RemoteRunner

TAINT_LABELS = {
    0: "proprietary_module",
    1: "forced_module",
    2: "forced_rw",
    3: "smp_unsafe",
    4: "forced_module_unload",
    5: "machine_check",
    6: "bad_page",
    7: "read_write_page",
    8: "userspace_test",
    9: "staging_driver",
    10: "out_of_tree_module",
    11: "unsigned_module",
    12: "soft_lockup",
    13: "live_patch",
    14: "aux_taint",
    15: "struct_page",
}


@dataclass(frozen=True)
class MountEntry:
    """One parsed entry from ``/proc/mounts``."""

    device: str
    mountpoint: str
    fstype: str
    options: frozenset[str]


def _unescape_mount_field(value: str) -> str:
    return re.sub(
        r"\\([0-7]{3})",
        lambda match: chr(int(match.group(1), 8)),
        value,
    )


def parse_cmdline(text: str) -> dict[str, str]:
    """Parse ``/proc/cmdline`` into parameter names and values."""
    result: dict[str, str] = {}
    for token in shlex.split(text):
        if "=" in token:
            key, value = token.split("=", 1)
        else:
            key, value = token, ""
        result[key] = value
    return result


def parse_mounts(text: str) -> tuple[MountEntry, ...]:
    """Parse ``/proc/mounts`` entries."""
    entries: list[MountEntry] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if len(fields) < 4:
            continue
        device, mountpoint, fstype, options = fields[:4]
        entries.append(
            MountEntry(
                device=_unescape_mount_field(device),
                mountpoint=_unescape_mount_field(mountpoint),
                fstype=fstype,
                options=frozenset(options.split(",")),
            )
        )
    return tuple(entries)


def find_mount(mounts: tuple[MountEntry, ...], mountpoint: str) -> MountEntry | None:
    """Return the mount entry for an exact mount point, if present."""
    for entry in reversed(mounts):
        if entry.mountpoint == mountpoint:
            return entry
    return None


def parse_lsm(text: str) -> tuple[str, ...]:
    """Parse ``/sys/kernel/security/lsm``."""
    return tuple(item.strip() for item in text.strip().split(",") if item.strip())


def parse_lockdown(text: str) -> tuple[str | None, frozenset[str]]:
    """Parse ``/sys/kernel/security/lockdown`` active and available modes."""
    active: str | None = None
    modes: set[str] = set()
    for token in text.split():
        token = token.strip()
        if token.startswith("[") and token.endswith("]"):
            active = token[1:-1]
            modes.add(active)
        elif token:
            modes.add(token)
    return active, frozenset(modes)


def parse_kernel_config(text: str) -> dict[str, str]:
    """Parse a Linux kernel ``.config``/``config.gz`` text."""
    config: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            option = line[len("# "):-len(" is not set")]
            config[option] = "n"
            continue
        if line.startswith("#") or "=" not in line:
            continue
        option, value = line.split("=", 1)
        if option.startswith("CONFIG_"):
            config[option] = value
    return config


def parse_tainted(text: str) -> tuple[int, tuple[str, ...]]:
    """Parse ``/proc/sys/kernel/tainted`` into flags and bit names."""
    try:
        value = int(text.strip())
    except ValueError as exc:
        raise ValueError(f"invalid kernel taint value: {text!r}") from exc
    flags = tuple(
        label
        for bit, label in sorted(TAINT_LABELS.items())
        if value & (1 << bit)
    )
    return value, flags


def parse_ls_mode(line: str) -> str | None:
    """Return the permission field from an ``ls -l`` line."""
    parts = line.split()
    if len(parts) < 9:
        return None
    mode = parts[0]
    if len(mode) != 10 or mode[0] not in "-bcdlps":
        return None
    return mode


def mode_has_world_access(mode: str) -> bool:
    """Return whether a mode string grants any world (other) permissions."""
    if len(mode) != 10:
        raise ValueError(f"invalid ls mode: {mode!r}")
    return any(char != "-" for char in mode[7:10])


def record_and_expect(
    record_property: Callable[[str, Any], None],
    name: str,
    value: Any,
    *,
    env_var: str | None = None,
) -> None:
    """Record a security property and optionally assert an env expectation."""
    record_property(f"security.{name}", value)
    if env_var is not None:
        expected = os.environ.get(env_var)
        if expected is not None and str(value) != expected:
            raise AssertionError(
                f"security check {name}: observed {value!r}, "
                f"expected {expected!r} from {env_var}"
            )


def read_remote_text(
    runner: RemoteRunner,
    path: str,
    *,
    timeout: float = 30.0,
) -> str | None:
    """Read a remote text file, returning ``None`` when unavailable."""
    result = runner.run(f"cat {shlex.quote(path)}", timeout=timeout)
    if not result.ok:
        return None
    return result.stdout_text


def read_uname(runner: RemoteRunner) -> tuple[str, str, str] | None:
    """Read ``uname -s -r -m`` values from the target."""
    result = runner.run(
        "uname -s && uname -r && uname -m",
        timeout=15.0,
    )
    if not result.ok:
        return None
    lines = [
        line.strip()
        for line in result.stdout_text.splitlines()
        if line.strip()
    ]
    if len(lines) < 3:
        return None
    return lines[0], lines[1], lines[2]


def read_kernel_config(runner: RemoteRunner) -> dict[str, str] | None:
    """Read and parse the target kernel config when exposed."""
    if runner.exists("/proc/config.gz"):
        for command in (
            "gzip -dc /proc/config.gz",
            "zcat /proc/config.gz",
        ):
            result = runner.run(command, timeout=30.0)
            if result.ok and result.stdout_text.strip():
                config = parse_kernel_config(result.stdout_text)
                if config:
                    return config
    release_result = runner.run("uname -r", timeout=15.0)
    if release_result.ok:
        release = release_result.stdout_text.strip()
        path = f"/boot/config-{release}"
        if release and runner.exists(path):
            text = read_remote_text(runner, path)
            if text:
                config = parse_kernel_config(text)
                if config:
                    return config
    return None
