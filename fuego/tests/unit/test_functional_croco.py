# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.croco logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_croco import (
    DATA_DIR,
    TEST_NAMES,
    build_croco,
    load_criteria,
)
from fuego.helpers.build import BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import check_status_results

_PASSING_OUTPUT = "\n".join(
    f"TEST-{index} OK" for index in range(1, 11)
)


def _package() -> PackageSpec:
    return PackageSpec(
        name="croco",
        version="0.6.13",
        url="https://example.org/libcroco-0.6.13.tar.xz",
        sha256="3" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.croco",
        metadata={"artifacts": ["tests/.libs/test0", "csslint/.libs/csslint-0.6"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "croco"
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


def _populate_source(source_dir: Path) -> None:
    css_dir = source_dir / "tests" / "test-inputs"
    css_dir.mkdir(parents=True, exist_ok=True)
    for name in ("test0.1.css", "test1.css", "test5.1.css"):
        (css_dir / name).write_text("body {}\n", encoding="utf-8")


def test_croco_parse_and_criteria() -> None:
    criteria = load_criteria()
    assert criteria == json.loads(
        (DATA_DIR / "criteria.json").read_text(encoding="utf-8")
    )
    status, result = check_status_results(
        _PASSING_OUTPUT,
        criteria,
        expected_cases=TEST_NAMES,
    )
    assert status.passed == 10
    assert status.failed == 0
    assert result.passed
    assert evaluate_criteria(
        criteria,
        counts={"default": {"pass": 10, "fail": 0}},
    ).passed


def test_croco_check_detects_failure() -> None:
    failing = _PASSING_OUTPUT.replace("TEST-7 OK", "TEST-7 FAIL")
    with pytest.raises(AssertionError, match="Fuego criteria failed"):
        check_status_results(
            failing,
            load_criteria(),
            expected_cases=TEST_NAMES,
        )


def test_croco_build_stages_artifacts_and_css(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_croco(context, _package())

    assert set(build.binaries) == {"test0", "csslint-0.6"}
    assert build.binaries["test0"] == tmp_path / "work" / "stage" / "test0"
    assert [path.name for path in build.css_files] == [
        "test0.1.css",
        "test1.css",
        "test5.1.css",
    ]
    assert context.configure_calls == [
        (
            ["--enable-Bsymbolic=auto", "--disable-static"],
            source_dir,
        )
    ]
    assert context.make_calls == [([], source_dir)]


def test_croco_build_rejects_missing_css(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="CSS test inputs not found"):
        build_croco(context, _package())
