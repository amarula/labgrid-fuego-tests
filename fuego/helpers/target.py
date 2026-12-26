# SPDX-License-Identifier: Apache-2.0
"""DUT path and environment discovery helpers."""
from __future__ import annotations

import os
import re
import shlex

from fuego.helpers.run import RemoteRunner

TARGET_DATA_DIR_ENV = "FUEGO_TARGET_DATA_DIR"
BASELINE_DIR_NAME = "fuego-baselines"

_PSEUDO_FILESYSTEMS = frozenset(
    {
        "autofs",
        "bpf",
        "cgroup",
        "cgroup2",
        "configfs",
        "debugfs",
        "devpts",
        "devtmpfs",
        "fusectl",
        "hugetlbfs",
        "mqueue",
        "nsfs",
        "proc",
        "pstore",
        "ramfs",
        "rpc_pipefs",
        "securityfs",
        "sysfs",
        "tracefs",
    }
)
_FALLBACK_DIRS = ("/var/tmp", "/tmp")
_OCTAL_ESCAPE_RE = re.compile(r"\\([0-7]{3})")


def _decode_mount_path(path: str) -> str:
    return _OCTAL_ESCAPE_RE.sub(
        lambda match: chr(int(match.group(1), 8)),
        path,
    )


def _mount_preference(mountpoint: str) -> tuple[int, str]:
    for prefix in ("/data", "/mnt/", "/media/", "/srv", "/home"):
        if mountpoint == prefix.rstrip("/") or mountpoint.startswith(prefix):
            return (0, mountpoint)
    return (1, mountpoint)


def _is_writable_dir(runner: RemoteRunner, path: str) -> bool:
    quoted = shlex.quote(path)
    return runner.run(f"test -d {quoted} && test -w {quoted}").ok


def _discover_mount_candidates(runner: RemoteRunner) -> list[str]:
    result = runner.run("cat /proc/mounts")
    if not result.ok:
        return []
    candidates: list[str] = []
    for line in result.stdout_text.splitlines():
        fields = line.split()
        if len(fields) < 4:
            continue
        mountpoint = _decode_mount_path(fields[1])
        fstype = fields[2]
        options = fields[3].split(",")
        if "rw" not in options:
            continue
        if fstype in _PSEUDO_FILESYSTEMS:
            continue
        if mountpoint == "/":
            continue
        if mountpoint not in candidates:
            candidates.append(mountpoint)
    candidates.sort(key=_mount_preference)
    return candidates


def resolve_target_data_dir(
    runner: RemoteRunner,
    *,
    env_var: str = TARGET_DATA_DIR_ENV,
) -> str:
    """Resolve the DUT directory for disk-backed test data.

    ``FUEGO_TARGET_DATA_DIR`` overrides automatic discovery and must point to
    an existing writable directory on the DUT. Otherwise writable non-pseudo
    filesystem mount points are preferred (``/data``, ``/mnt``, ``/media``
    first), followed by ``/var/tmp`` and ``/tmp``.
    """
    configured = os.environ.get(env_var)
    if configured:
        if not _is_writable_dir(runner, configured):
            raise RuntimeError(
                f"{env_var} is not a writable directory on the DUT: "
                f"{configured}"
            )
        return configured
    candidates = _discover_mount_candidates(runner)
    candidates.extend(_FALLBACK_DIRS)
    for candidate in candidates:
        if _is_writable_dir(runner, candidate):
            return candidate
    return "/tmp"


def resolve_baseline_dir(runner: RemoteRunner) -> str:
    """Return the persistent DUT directory used for baseline snapshots."""
    data_dir = resolve_target_data_dir(runner)
    return f"{data_dir.rstrip('/')}/{BASELINE_DIR_NAME}"
