# SPDX-License-Identifier: Apache-2.0
"""Read-only SELinux status parsers and helpers."""
from __future__ import annotations

import re

_AVC_DENIED_RE = re.compile(r"\bavc:\s+denied\b")


def parse_selinux_enforce(text: str) -> str:
    """Parse ``/sys/fs/selinux/enforce`` into a mode name."""
    value = text.strip()
    if value == "1":
        return "enforcing"
    if value == "0":
        return "permissive"
    raise ValueError(f"invalid SELinux enforce value: {text!r}")


def parse_selinux_policyvers(text: str) -> int:
    """Parse ``/sys/fs/selinux/policyvers``."""
    try:
        version = int(text.strip())
    except ValueError as exc:
        raise ValueError(f"invalid SELinux policyvers: {text!r}") from exc
    if version < 0:
        raise ValueError(f"invalid SELinux policyvers: {text!r}")
    return version


def parse_selinux_context(text: str) -> str:
    """Parse and validate a SELinux context string."""
    context = text.replace("\x00", "").strip()
    fields = context.split(":")
    if len(fields) < 4 or not all(fields[:3]):
        raise ValueError(f"invalid SELinux context: {text!r}")
    return context


def is_unconfined_context(context: str) -> bool:
    """Return whether a context uses an unconfined domain type."""
    fields = context.split(":")
    if len(fields) < 3:
        return False
    return fields[2].startswith("unconfined_")


def parse_avc_denials(text: str) -> tuple[str, ...]:
    """Return kernel log lines containing SELinux AVC denials."""
    return tuple(
        line.strip()
        for line in text.splitlines()
        if _AVC_DENIED_RE.search(line)
    )
