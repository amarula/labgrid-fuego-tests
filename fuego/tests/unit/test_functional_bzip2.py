# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.bzip2 logic."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from fuego.functional.test_bzip2 import (
    DATA_DIR,
    TEST_NAMES,
    build_bzip2,
    check_bzip2_output,
    load_criteria,
    parse_bzip2_results,
    resolve_sample_files,
)
from fuego.helpers.build import BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.manifest import PackageSpec

_SAMPLE_FILES = (
    "sample1.ref",
    "sample2.ref",
    "sample3.ref",
    "sample1.bz2",
    "sample2.bz2",
    "sample3.bz2",
)

_PASSING_OUTPUT = "\n".join(
    f"TEST-{index} OK" for index in range(1, 12)
)


def _package(sample_files: list[str] | None = None) -> PackageSpec:
    return PackageSpec(
        name="bzip2",
        version="1.0.8",
        url="https://example.org/bzip2-1.0.8.tar.gz",
        sha256="b" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.bzip2",
        metadata={"sample_files": list(_SAMPLE_FILES if sample_files is None else sample_files)},
    )


class _FakeBuildContext:
    def __init__(self, source_root: Path, workdir: Path) -> None:
        self.source_root = source_root
        self.workdir = workdir
        self.commands: list[tuple[str, Path | None]] = []

    def prepare(self, package: PackageSpec) -> Path:
        assert package.name == "bzip2"
        return self.source_root

    def run(self, command: str, *, cwd: Path | None = None, **kwargs) -> None:
        self.commands.append((command, cwd))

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
    (source_dir / "Makefile").write_text("# test Makefile\n", encoding="utf-8")
    for name in _SAMPLE_FILES:
        (source_dir / name).write_bytes(b"sample")


def test_bzip2_parse_passing_results() -> None:
    results = parse_bzip2_results(_PASSING_OUTPUT + "\nignored line\n")
    assert results == {name: "PASS" for name in TEST_NAMES}
    assert len(results) == 11


def test_bzip2_check_output_passes() -> None:
    results = check_bzip2_output(_PASSING_OUTPUT)
    assert all(status == "PASS" for status in results.values())

    criteria = load_criteria()
    assert criteria == json.loads((DATA_DIR / "criteria.json").read_text(encoding="utf-8"))
    evaluation = evaluate_criteria(
        criteria,
        counts={"default": {"pass": 11, "fail": 0}},
    )
    assert evaluation.passed
    assert evaluation.checked == 1


def test_bzip2_check_output_detects_failed_case() -> None:
    output = _PASSING_OUTPUT.replace("TEST-6 OK", "TEST-6 FAILED")
    with pytest.raises(AssertionError, match="criteria failed"):
        check_bzip2_output(output)

    output = _PASSING_OUTPUT.replace("TEST-11 OK", "TEST-11 FAILED")
    with pytest.raises(AssertionError, match="criteria failed"):
        check_bzip2_output(output)


def test_bzip2_check_output_detects_missing_and_unexpected_cases() -> None:
    missing = "\n".join(f"TEST-{index} OK" for index in range(1, 11))
    with pytest.raises(AssertionError, match="missing=\\['test11'\\]"):
        check_bzip2_output(missing)

    unexpected = _PASSING_OUTPUT + "\nTEST-12 OK"
    with pytest.raises(AssertionError, match="unexpected=\\['test12'\\]"):
        check_bzip2_output(unexpected)


def test_bzip2_build_uses_sdk_make_recipe(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    context = _FakeBuildContext(source_dir, tmp_path / "work")

    build = build_bzip2(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "bzip2"
    assert build.source_dir == source_dir
    assert [sample.name for sample in build.samples] == list(_SAMPLE_FILES)
    assert len(context.commands) == 1
    command, cwd = context.commands[0]
    assert cwd == source_dir
    assert command.startswith("make ")
    assert command.endswith(" bzip2")
    assert "CC=" in command
    assert "CFLAGS=" in command
    assert "LDFLAGS=" in command
    assert "-D_FILE_OFFSET_BITS=64" in command


def test_bzip2_build_rejects_missing_makefile(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    source_dir.mkdir()
    context = _FakeBuildContext(source_dir, tmp_path / "work")
    with pytest.raises(BuildError, match="Makefile not found"):
        build_bzip2(context, _package())


def test_bzip2_resolve_sample_files_rejects_missing_and_unsafe_names(tmp_path: Path) -> None:
    source_dir = tmp_path / "src"
    _populate_source(source_dir)
    (source_dir / "sample3.bz2").unlink()
    with pytest.raises(BuildError, match="sample file not found"):
        resolve_sample_files(_package(), source_dir)

    with pytest.raises(BuildError, match="invalid sample file name"):
        resolve_sample_files(_package(["../sample1.ref"]), source_dir)
