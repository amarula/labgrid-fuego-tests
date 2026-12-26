# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.jpeg logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_jpeg import (
    DATA_DIR,
    TEST_NAMES,
    build_jpeg,
    check_jpeg_output,
    load_criteria,
    parse_jpeg_results,
    resolve_test_files,
)
from fuego.helpers.build import BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec

_TEST_FILES = (
    "testorig.jpg",
    "testimg.ppm",
    "testimg.bmp",
    "testimg.jpg",
    "testprog.jpg",
    "testimgp.jpg",
)

_PASSING_OUTPUT = "\n".join(f"TEST-{index} OK" for index in range(1, 13))


def _package(test_files: list[str] | None = None) -> PackageSpec:
    return PackageSpec(
        name="jpeg",
        version="10",
        url="https://example.org/jpegsrc.v10.tar.gz",
        sha256="f" * 64,
        build_system="autotools",
        category="functional",
        fuego_name="Functional.jpeg",
        metadata={"test_files": list(_TEST_FILES if test_files is None else test_files)},
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.configure_calls: list[tuple[Path | None, list[str]]] = []
        self.make_calls: list[tuple[Path | None, list[str]]] = []

    def prepare(self, package: PackageSpec) -> Path:
        assert package.name == "jpeg"
        return self.source_root

    def configure(
        self,
        args: list[str] | tuple[str, ...] = (),
        *,
        cwd: Path | None = None,
        **kwargs,
    ) -> None:
        self.configure_calls.append((cwd, list(args)))

    def make(
        self,
        args: list[str] | tuple[str, ...] = (),
        *,
        cwd: Path | None = None,
        **kwargs,
    ) -> None:
        self.make_calls.append((cwd, list(args)))

    def stage_files(
        self,
        files: list[str],
        destination: Path,
        *,
        base_dir: Path | None = None,
    ) -> list[Path]:
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / name
            target.write_bytes(b"")
            staged.append(target)
        return staged


def _populate_source(source_dir: Path) -> None:
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "configure").write_text("#!/bin/sh\n", encoding="utf-8")
    for name in _TEST_FILES:
        (source_dir / name).write_bytes(b"image")


def test_jpeg_parse_and_check_passing_results() -> None:
    results = parse_jpeg_results(_PASSING_OUTPUT + "\nignored line\n")
    assert results == {name: "PASS" for name in TEST_NAMES}
    assert check_jpeg_output(_PASSING_OUTPUT) == results


def test_jpeg_criteria_evaluation() -> None:
    criteria = load_criteria()
    assert criteria == json.loads((DATA_DIR / "criteria.json").read_text(encoding="utf-8"))
    evaluation = evaluate_criteria(
        criteria,
        counts={"default": {"pass": 12, "fail": 0}},
    )
    assert evaluation.passed
    assert evaluation.checked == 1


def test_jpeg_check_detects_failures() -> None:
    with pytest.raises(AssertionError, match="criteria failed"):
        check_jpeg_output(_PASSING_OUTPUT.replace("TEST-12 OK", "TEST-12 FAIL"))

    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 12))
    with pytest.raises(AssertionError, match="missing=\\['test12'\\]"):
        check_jpeg_output(missing)

    unexpected = _PASSING_OUTPUT + "\nTEST-13 OK"
    with pytest.raises(AssertionError, match="unexpected=\\['test13'\\]"):
        check_jpeg_output(unexpected)


def test_jpeg_build_uses_autotools_and_stages_artifacts(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_jpeg(context, _package())

    assert [build.cjpeg, build.djpeg, build.jpegtran] == [
        tmp_path / "work" / "stage" / "cjpeg",
        tmp_path / "work" / "stage" / "djpeg",
        tmp_path / "work" / "stage" / "jpegtran",
    ]
    assert build.source_dir == source_dir
    assert [path.name for path in build.test_files] == list(_TEST_FILES)
    assert context.configure_calls == [(source_dir, ["--disable-shared"])]
    assert context.make_calls == [(source_dir, [])]


def test_jpeg_build_rejects_missing_configure_and_test_files(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    (source_dir / "configure").unlink()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="configure script not found"):
        build_jpeg(context, _package())

    _populate_source(source_dir)
    (source_dir / "testorig.jpg").unlink()
    with pytest.raises(BuildError, match="test file not found"):
        resolve_test_files(_package(), source_dir)

    with pytest.raises(BuildError, match="invalid test file name"):
        resolve_test_files(_package(["../testorig.jpg"]), source_dir)
