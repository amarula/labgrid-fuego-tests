# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.scrashme logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_scrashme import (
    DATA_DIR,
    SPECS,
    build_scrashme,
    check_scrashme_output,
    scrashme_command,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="scrashme",
        version="1.0",
        url="https://example.org/scrashme.tar.bz2",
        sha256="7" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.scrashme",
        metadata={"artifacts": ["scrashme"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "scrashme"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.commands.append((command, cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_scrashme_spec_and_command() -> None:
    assert SPECS == {"default": {"NUM": "100", "MODE": "random"}}
    assert scrashme_command(SPECS["default"]) == (
        "./scrashme --mode=random -N100"
    )


def test_scrashme_check_output() -> None:
    check_scrashme_output(
        "scrashme mode: random\n1: write(0x0, ...) = -1\n",
        SPECS["default"],
    )
    with pytest.raises(AssertionError, match="scrashme mode"):
        check_scrashme_output("scrashme mode: rotate\n", SPECS["default"])


def test_scrashme_build_applies_arm64_patch(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_scrashme(context, _package())

    assert (DATA_DIR / "scrashme-testfix-arm64.patch").is_file()
    assert build.binary == tmp_path / "work" / "stage" / "scrashme"
    assert context.prepare_calls == [DATA_DIR]
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source
    assert command.startswith("make ")
    assert "CFLAGS=" in command
    assert "CC=" in command
