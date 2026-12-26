# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.aiostress logic."""
from __future__ import annotations

from pathlib import Path

from fuego.functional.test_aiostress import (
    SPECS,
    aiostress_command,
    build_aiostress,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="aiostress",
        version="0.21",
        url="https://example.org/aiostress.tar.gz",
        sha256="a" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.aiostress",
        metadata={"artifacts": ["aiostress"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = None
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "aiostress"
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


def test_aiostress_spec_and_command() -> None:
    assert SPECS == {"default": {"SIZE": "20M"}}
    assert aiostress_command(SPECS["default"]) == (
        "./aiostress -s 20M ./testfile"
    )


def test_aiostress_build_compiles_with_libaio(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_aiostress(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "aiostress"
    assert build.runtime_libraries == {}
    command, cwd = context.commands[0]
    assert cwd == source
    assert "aiostress.c" in command
    assert "-lpthread" in command
    assert "-laio" in command
