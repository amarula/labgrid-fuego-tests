# SPDX-License-Identifier: Apache-2.0
"""Architecture detection and target mapping helpers."""
from __future__ import annotations

import re
from pathlib import Path

from fuego.helpers.toolchain import ToolchainEnvironment, ToolchainError

_ARCH_ALIASES = {
    "aarch64": "aarch64",
    "arm64": "aarch64",
    "x86_64": "x86_64",
    "amd64": "x86_64",
    "i386": "i686",
    "i486": "i686",
    "i586": "i686",
    "i686": "i686",
    "x86": "i686",
    "riscv32": "riscv32",
    "riscv64": "riscv64",
}
_OPENSSL_TARGETS = {
    "aarch64": "linux-aarch64",
    "arm": "linux-armv4",
    "x86_64": "linux-x86_64",
    "i686": "linux-elf",
}
_IOZONE_TARGETS = {
    "aarch64": "linux-aarch64",
    "arm": "linux-arm",
    "x86_64": "linux-AMD64",
    "i686": "linux",
}
_PIXMAN_CPU_FAMILIES = {
    "aarch64": "aarch64",
    "arm": "arm",
    "x86_64": "x86_64",
    "i686": "x86",
    "riscv64": "riscv64",
    "riscv32": "riscv32",
}


def canonical_arch_from_string(value: str) -> str:
    """Return a canonical architecture name from a machine or ARCH value."""
    raw = value.strip().lower()
    if not raw:
        return ""
    first = raw.split("-", 1)[0]
    if raw.startswith(("aarch64", "arm64")) or first in {"aarch64", "arm64"}:
        return "aarch64"
    if first.startswith("arm"):
        return "arm"
    if first in _ARCH_ALIASES:
        return _ARCH_ALIASES[first]
    if raw.startswith("riscv64"):
        return "riscv64"
    if raw.startswith("riscv32"):
        return "riscv32"
    return first


def target_raw_arch(toolchain: ToolchainEnvironment) -> str:
    """Return the best available raw architecture description for a toolchain."""
    arch = toolchain.get("ARCH")
    if arch:
        return arch
    return toolchain.dump_machine()


def target_arch(toolchain: ToolchainEnvironment) -> str:
    """Return the canonical target architecture for a toolchain."""
    return canonical_arch_from_string(target_raw_arch(toolchain))


def target_machine(toolchain: ToolchainEnvironment) -> str:
    """Return the compiler machine triple when available."""
    return toolchain.dump_machine()


def target_cpu(toolchain: ToolchainEnvironment) -> str:
    """Return the CPU component from the target machine triple."""
    return target_machine(toolchain).split("-", 1)[0].lower()


def target_endian(toolchain: ToolchainEnvironment) -> str:
    """Return ``little`` or ``big`` endianness for the target toolchain."""
    for key in ("TARGET_ENDIAN", "ENDIAN", "FUEGO_TARGET_ENDIAN"):
        value = toolchain.get(key)
        if value:
            normalized = value.strip().lower()
            if normalized.startswith(("big", "be")):
                return "big"
            if normalized.startswith(("little", "le")):
                return "little"
    script = getattr(toolchain, "script", None)
    if script is not None and Path(script).is_file():
        try:
            cc = toolchain.get("CC") or f"{toolchain.require('CROSS_COMPILE')}gcc"
            result = toolchain.run(f"{cc} -dM -E - </dev/null", timeout=30)
            output = result.stdout or ""
            if re.search(r"__BYTE_ORDER__\s+__ORDER_BIG_ENDIAN__", output):
                return "big"
        except (ToolchainError, OSError):
            return "little"
    return "little"


def openssl_target(toolchain: ToolchainEnvironment) -> str:
    """Return the OpenSSL Configure target name for the SDK architecture."""
    arch = target_arch(toolchain)
    target = _OPENSSL_TARGETS.get(arch)
    if target is None:
        raise ValueError(
            f"Unsupported OpenSSL architecture: {target_raw_arch(toolchain)!r}"
        )
    return target


def openssl_target_from_machine(machine: str) -> str:
    """Return the OpenSSL Configure target name from a machine string."""
    arch = canonical_arch_from_string(machine)
    target = _OPENSSL_TARGETS.get(arch)
    if target is None:
        raise ValueError(f"Unsupported OpenSSL architecture: {machine!r}")
    return target


def iozone_target(toolchain: ToolchainEnvironment) -> str:
    """Return the IOzone makefile target for the SDK architecture."""
    arch = target_arch(toolchain)
    target = _IOZONE_TARGETS.get(arch)
    if target is None:
        raise ValueError(
            f"Unsupported IOzone architecture: {target_raw_arch(toolchain)!r}"
        )
    return target


def pixman_cpu_family(toolchain: ToolchainEnvironment) -> str:
    """Return the Meson cpu_family name for the SDK architecture."""
    arch = target_arch(toolchain)
    return _PIXMAN_CPU_FAMILIES.get(arch, arch)
