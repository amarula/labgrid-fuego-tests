# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for architecture detection and target mappings."""
from __future__ import annotations

import pytest

from fuego.helpers.architecture import (
    canonical_arch_from_string,
    iozone_target,
    openssl_target,
    openssl_target_from_machine,
    pixman_cpu_family,
    target_arch,
    target_cpu,
    target_endian,
)


class _FakeToolchain:
    def __init__(self, machine: str, arch: str | None = None) -> None:
        self.machine = machine
        self.arch = arch

    def get(self, key: str, default: str | None = None) -> str | None:
        if key == "ARCH":
            return self.arch
        return default

    def dump_machine(self) -> str:
        return self.machine


def test_canonical_arch_from_string() -> None:
    assert canonical_arch_from_string("aarch64-voyager-linux") == "aarch64"
    assert canonical_arch_from_string("arm64") == "aarch64"
    assert canonical_arch_from_string("armv7-linux-gnueabihf") == "arm"
    assert canonical_arch_from_string("x86_64-linux-gnu") == "x86_64"
    assert canonical_arch_from_string("i686-linux-gnu") == "i686"
    assert canonical_arch_from_string("riscv64-linux-gnu") == "riscv64"
    assert canonical_arch_from_string("") == ""


def test_openssl_targets_cover_arm_and_x86() -> None:
    assert openssl_target(_FakeToolchain("aarch64-linux-gnu")) == "linux-aarch64"
    assert openssl_target(_FakeToolchain("armv7-linux-gnueabihf")) == "linux-armv4"
    assert openssl_target(_FakeToolchain("x86_64-linux-gnu")) == "linux-x86_64"
    assert openssl_target(_FakeToolchain("i686-linux-gnu")) == "linux-elf"
    assert openssl_target_from_machine("armv7-linux-gnueabihf") == "linux-armv4"
    with pytest.raises(ValueError, match="Unsupported OpenSSL architecture"):
        openssl_target(_FakeToolchain("riscv64-linux-gnu"))


def test_iozone_and_pixman_targets_cover_arm_and_x86() -> None:
    assert iozone_target(_FakeToolchain("aarch64-linux-gnu")) == "linux-aarch64"
    assert iozone_target(_FakeToolchain("armv7-linux-gnueabihf")) == "linux-arm"
    assert iozone_target(_FakeToolchain("x86_64-linux-gnu")) == "linux-AMD64"
    assert iozone_target(_FakeToolchain("i686-linux-gnu")) == "linux"
    assert pixman_cpu_family(_FakeToolchain("aarch64-linux-gnu")) == "aarch64"
    assert pixman_cpu_family(_FakeToolchain("armv7-linux-gnueabihf")) == "arm"
    assert pixman_cpu_family(_FakeToolchain("i686-linux-gnu")) == "x86"
    assert target_arch(_FakeToolchain("aarch64-linux-gnu", arch="arm64")) == "aarch64"
    assert target_cpu(_FakeToolchain("armv7-linux-gnueabihf")) == "armv7"
    assert target_endian(_FakeToolchain("armv7-linux-gnueabihf")) == "little"
