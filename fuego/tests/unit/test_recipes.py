# SPDX-License-Identifier: Apache-2.0
"""Unit tests for generic package build recipes."""
from __future__ import annotations

from pathlib import Path

import pytest

from fuego.helpers.build import BuildError
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import (
    build_autotools,
    build_cmake,
    build_custom,
    build_make,
    stage_artifacts,
)


def _package(artifacts: list[str] | None = None) -> PackageSpec:
    metadata = {"artifacts": artifacts if artifacts is not None else ["hello"]}
    return PackageSpec(
        name="demo",
        version="1.0",
        url="https://example.org/demo.tar.gz",
        sha256="a" * 64,
        build_system="make",
        metadata=metadata,
    )


class _FakeRecipeContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.run_calls: list[tuple[str, Path | None, float | None]] = []
        self.configure_calls: list[dict] = []
        self.make_calls: list[dict] = []
        self.cmake_calls: list[dict] = []
        self.stage_calls: list[dict] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "demo"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def run(self, command: str, *, cwd=None, timeout=None, **kwargs) -> None:
        self.run_calls.append((command, cwd, timeout))

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append({
            "args": list(args),
            "cwd": cwd,
            "host": host,
            "timeout": timeout,
        })

    def make(self, args=(), *, cwd=None, jobs=None, timeout=None, **kwargs) -> None:
        self.make_calls.append({
            "args": list(args),
            "cwd": cwd,
            "jobs": jobs,
            "timeout": timeout,
        })

    def cmake(self, **kwargs) -> None:
        self.cmake_calls.append(kwargs)

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        self.stage_calls.append({
            "files": list(files),
            "destination": destination,
            "base_dir": base_dir,
        })
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"artifact")
            staged.append(target)
        return staged


def test_build_make_runs_pre_commands_and_stages_metadata_artifacts(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeRecipeContext(source, tmp_path / "work")

    build = build_make(
        context,
        _package(["hello", "data/file.txt"]),
        pre_commands=("echo prepare",),
        make_targets=("all", "extra"),
        jobs=2,
        timeout=30.0,
    )

    assert build.source_dir == source
    assert [path.name for path in build.artifacts] == ["hello", "file.txt"]
    assert context.prepare_calls == [None]
    assert context.run_calls == [("echo prepare", source, 30.0)]
    assert context.make_calls == [{
        "args": ["all", "extra"],
        "cwd": source,
        "jobs": 2,
        "timeout": 30.0,
    }]
    assert context.stage_calls == [{
        "files": ["hello", "data/file.txt"],
        "destination": tmp_path / "work" / "stage",
        "base_dir": source,
    }]


def test_build_autotools_configure_make_and_patch_root(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeRecipeContext(source, tmp_path / "work")

    build = build_autotools(
        context,
        _package(["example"]),
        patch_root=tmp_path / "patches",
        pre_commands=("autoreconf --force --install",),
        configure_args=("--disable-shared",),
        host="aarch64-linux-gnu",
        make_targets=("example",),
        jobs=4,
        timeout=60.0,
    )

    assert build.artifacts[0] == tmp_path / "work" / "stage" / "example"
    assert context.prepare_calls == [tmp_path / "patches"]
    assert context.run_calls == [
        ("autoreconf --force --install", source, 60.0),
    ]
    assert context.configure_calls == [{
        "args": ["--disable-shared"],
        "cwd": source,
        "host": "aarch64-linux-gnu",
        "timeout": 60.0,
    }]
    assert context.make_calls[0]["args"] == ["example"]
    assert context.make_calls[0]["jobs"] == 4

    context.configure_calls.clear()
    context.make_calls.clear()
    build_autotools(
        context,
        _package(["example"]),
        artifacts=["example"],
        configure=False,
    )
    assert context.configure_calls == []
    assert len(context.make_calls) == 1


def test_build_cmake_stages_from_build_directory(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeRecipeContext(source, tmp_path / "work")

    build = build_cmake(
        context,
        _package(["demo"]),
        configure_args=("-DFOO=ON",),
        build_args=("--target", "demo"),
        jobs=3,
        toolchain_file="/tmp/toolchain.cmake",
        timeout=90.0,
    )

    build_dir = tmp_path / "work" / "build"
    assert build.artifacts[0] == tmp_path / "work" / "stage" / "demo"
    assert context.cmake_calls == [{
        "source_dir": source,
        "build_dir": build_dir,
        "configure_args": ("-DFOO=ON",),
        "build_args": ("--target", "demo"),
        "jobs": 3,
        "toolchain_file": "/tmp/toolchain.cmake",
        "timeout": 90.0,
    }]
    assert context.stage_calls[0]["base_dir"] == build_dir


def test_build_custom_runs_command_and_stages_artifacts(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeRecipeContext(source, tmp_path / "work")

    build = build_custom(
        context,
        _package(),
        command="$CC -O hello.c -o hello",
        artifacts=["hello"],
        timeout=45.0,
    )

    assert build.artifacts[0] == tmp_path / "work" / "stage" / "hello"
    assert context.run_calls == [("$CC -O hello.c -o hello", source, 45.0)]


def test_stage_artifacts_validation(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeRecipeContext(source, tmp_path / "work")

    with pytest.raises(BuildError, match="non-empty list"):
        stage_artifacts(context, _package([]), source)

    with pytest.raises(BuildError, match="invalid artifact path"):
        stage_artifacts(context, _package(["../escape"]), source)

    with pytest.raises(BuildError, match="invalid artifact path"):
        stage_artifacts(context, _package(["/abs/path"]), source)
