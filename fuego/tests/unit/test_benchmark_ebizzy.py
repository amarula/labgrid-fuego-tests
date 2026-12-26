# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.ebizzy logic."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.benchmark.test_ebizzy import (
    SPECS,
    build_ebizzy,
    check_ebizzy_output,
    load_reference_thresholds,
    parse_ebizzy_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """
Running with -m -n 1000 -P -R -s 51200 -S 100 -t 100
2569 records/s
real 10.00 s
user  2.74 s
sys   7.24 s
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="ebizzy",
        version="0.3",
        url="https://example.org/ebizzy-0.3.tar.gz",
        sha256="8" * 64,
        build_system="make",
        category="benchmark",
        fuego_name="Benchmark.ebizzy",
        metadata={"artifacts": ["ebizzy"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "ebizzy"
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


def test_ebizzy_specs_match_fuego() -> None:
    assert SPECS == {
        "default": {
            "CHUNKS": "1000",
            "CHUNK_SIZE": "51200",
            "TIME": "100",
            "THREADS": "100",
        },
    }


def test_ebizzy_parse_and_check_output() -> None:
    metrics = parse_ebizzy_output(_SAMPLE_OUTPUT)
    assert metrics == {"ebizzy": 2569.0}
    assert check_ebizzy_output(_SAMPLE_OUTPUT) == metrics
    thresholds = load_reference_thresholds()
    assert thresholds == {"ebizzy": ("ge", 1.0)}


def test_ebizzy_check_rejects_missing_and_zero_rate() -> None:
    with pytest.raises(ValueError, match="rate not found"):
        parse_ebizzy_output("ebizzy failed")
    with pytest.raises(AssertionError, match="Ebizzy criteria failed"):
        check_ebizzy_output("0 records/s\n")


def test_ebizzy_build_uses_sdk_compiler(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_ebizzy(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "ebizzy"
    command, cwd = context.commands[0]
    assert cwd == source
    assert "ebizzy.c" in command
    assert "-lpthread" in command
    assert "-o ebizzy" in command
