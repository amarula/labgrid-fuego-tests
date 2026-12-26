# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.tiff logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_tiff import (
    DATA_DIR,
    TEST_IMAGES,
    TEST_NAMES,
    TOOLS,
    build_tiff,
    load_criteria,
)
from fuego.helpers.build import BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import check_status_results

_PASSING_OUTPUT = "\n".join(
    f"TEST-{index} OK" for index in range(1, 13)
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="tiff",
        version="4.7.1",
        url="https://example.org/tiff-4.7.1.tar.gz",
        sha256="6" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.tiff",
        metadata={"artifacts": [f"tools/{tool}" for tool in TOOLS]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "tiff"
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


def test_tiff_data_assets_and_criteria() -> None:
    assert load_criteria() == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    assert (DATA_DIR / "tiff-device.sh").is_file()
    for name in TEST_IMAGES:
        assert (DATA_DIR / name).is_file()
    status, result = check_status_results(
        _PASSING_OUTPUT,
        load_criteria(),
        expected_cases=TEST_NAMES,
        ok_token="OK",
    )
    assert status.passed == 12
    assert status.failed == 0
    assert result.passed
    assert evaluate_criteria(
        load_criteria(),
        counts={"default": {"pass": 12, "fail": 0}},
    ).passed


def test_tiff_check_detects_failure() -> None:
    failing = _PASSING_OUTPUT.replace("TEST-9 OK", "TEST-9 FAILED")
    with pytest.raises(AssertionError, match="Fuego criteria failed"):
        check_status_results(
            failing,
            load_criteria(),
            expected_cases=TEST_NAMES,
        )


def test_tiff_build_configures_and_makes_tools(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    (source_dir / "configure").write_text("#!/bin/sh\n", encoding="utf-8")
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_tiff(context, _package())

    assert set(build.binaries) == set(TOOLS)
    assert build.binaries["tiff2bw"] == tmp_path / "work" / "stage" / "tiff2bw"
    assert [path.name for path in build.test_images] == list(TEST_IMAGES)
    args, cwd = context.configure_calls[0]
    assert cwd == source_dir
    assert "--disable-shared" in args
    assert "--disable-jpeg" in args
    assert "--disable-docs" in args
    assert context.make_calls == [
        (["-C", "port"], source_dir),
        (["-C", "libtiff"], source_dir),
        (["-C", "tools", *TOOLS], source_dir),
    ]


def test_tiff_build_rejects_missing_configure(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="configure script not found"):
        build_tiff(context, _package())
