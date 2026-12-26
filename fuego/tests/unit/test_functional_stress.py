# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.stress logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.functional.test_stress import (
    SPECS,
    build_stress,
    check_stress_output,
)
from fuego.helpers.manifest import PackageSpec

_PASSING_OUTPUT = (
    "stress: info: [1] dispatching hogs: 2 cpu, 2 io, 2 hdd, 2 vm\n"
    "stress: info: [1] successful run completed in 60s\n"
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="stress",
        version="1.0.4",
        url="https://example.org/stress-1.0.4.tar.gz",
        sha256="9" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.stress",
        metadata={"artifacts": ["src/stress"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "stress"
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append((list(args), cwd))

    def make(self, args=(), *, cwd=None, jobs=None, timeout=None, **kwargs) -> None:
        self.make_calls.append((list(args), cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_stress_spec_and_output_check() -> None:
    assert SPECS["default"] == {
        "SYNC": "2",
        "SQRT": "2",
        "HDD": "2",
        "HDD_BYTES": "100M",
        "VM": "2",
        "VM_BYTES": "128M",
        "TIMEOUT": "60",
    }
    assert check_stress_output(_PASSING_OUTPUT) == 1
    with pytest.raises(AssertionError, match="missing 'successful run"):
        check_stress_output("stress: info: failed")


def test_stress_build_uses_autotools(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_stress(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "stress"
    assert context.configure_calls == [([], source)]
    assert context.make_calls == [([], source)]
