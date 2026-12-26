# SPDX-License-Identifier: Apache-2.0
"""Generic build recipes for migrated Fuego packages."""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.manifest import PackageSpec


@dataclass(frozen=True)
class RecipeBuild:
    """Result of running a generic build recipe."""

    source_dir: Path
    artifacts: tuple[Path, ...]


def _resolve_artifact_names(
    package: PackageSpec,
    artifacts: Sequence[str] | None,
) -> tuple[str, ...]:
    raw = artifacts if artifacts is not None else package.metadata.get("artifacts")
    if (
        not isinstance(raw, (list, tuple))
        or not raw
        or not all(isinstance(item, str) and item for item in raw)
    ):
        raise BuildError(
            f"Package {package.name!r}: artifacts must be a non-empty list of strings"
        )
    names = tuple(raw)
    for name in names:
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise BuildError(
                f"Package {package.name!r}: invalid artifact path {name!r}"
            )
    return names


def stage_artifacts(
    context: BuildContext,
    package: PackageSpec,
    source_dir: str | Path,
    *,
    artifacts: Sequence[str] | None = None,
    destination: str | Path | None = None,
    base_dir: str | Path | None = None,
) -> tuple[Path, ...]:
    """Stage declared artifacts from ``source_dir`` into the build staging area."""
    names = _resolve_artifact_names(package, artifacts)
    stage_dir = (
        Path(destination)
        if destination is not None
        else context.workdir / "stage"
    )
    staged = context.stage_files(
        names,
        stage_dir,
        base_dir=base_dir if base_dir is not None else source_dir,
    )
    return tuple(staged)


def _run_pre_commands(
    context: BuildContext,
    source_dir: Path,
    commands: Sequence[str],
    timeout: float | None,
) -> None:
    for command in commands:
        context.run(command, cwd=source_dir, timeout=timeout)


def build_make(
    context: BuildContext,
    package: PackageSpec,
    *,
    patch_root: str | Path | None = None,
    artifacts: Sequence[str] | None = None,
    pre_commands: Sequence[str] = (),
    make_targets: Sequence[str] = (),
    jobs: int | None = None,
    timeout: float | None = None,
) -> RecipeBuild:
    """Prepare source, run make, and stage declared artifacts."""
    source_dir = context.prepare(package, patch_root=patch_root)
    _run_pre_commands(context, source_dir, pre_commands, timeout)
    context.make(
        list(make_targets),
        cwd=source_dir,
        jobs=jobs,
        timeout=timeout,
    )
    artifacts_staged = stage_artifacts(
        context,
        package,
        source_dir,
        artifacts=artifacts,
    )
    return RecipeBuild(source_dir=source_dir, artifacts=artifacts_staged)


def build_autotools(
    context: BuildContext,
    package: PackageSpec,
    *,
    patch_root: str | Path | None = None,
    artifacts: Sequence[str] | None = None,
    pre_commands: Sequence[str] = (),
    configure_args: Sequence[str] = (),
    host: str | None = None,
    make_targets: Sequence[str] = (),
    jobs: int | None = None,
    timeout: float | None = None,
    configure: bool = True,
) -> RecipeBuild:
    """Prepare source, optionally configure, run make, and stage artifacts."""
    source_dir = context.prepare(package, patch_root=patch_root)
    _run_pre_commands(context, source_dir, pre_commands, timeout)
    if configure:
        context.configure(
            list(configure_args),
            cwd=source_dir,
            host=host,
            timeout=timeout,
        )
    context.make(
        list(make_targets),
        cwd=source_dir,
        jobs=jobs,
        timeout=timeout,
    )
    artifacts_staged = stage_artifacts(
        context,
        package,
        source_dir,
        artifacts=artifacts,
    )
    return RecipeBuild(source_dir=source_dir, artifacts=artifacts_staged)


def build_cmake(
    context: BuildContext,
    package: PackageSpec,
    *,
    patch_root: str | Path | None = None,
    artifacts: Sequence[str] | None = None,
    configure_args: Sequence[str] = (),
    build_args: Sequence[str] = (),
    jobs: int | None = None,
    toolchain_file: str | None = None,
    timeout: float | None = None,
) -> RecipeBuild:
    """Prepare source, run CMake, and stage artifacts from the build directory."""
    source_dir = context.prepare(package, patch_root=patch_root)
    build_dir = context.workdir / "build"
    context.cmake(
        source_dir=source_dir,
        build_dir=build_dir,
        configure_args=configure_args,
        build_args=build_args,
        jobs=jobs,
        toolchain_file=toolchain_file,
        timeout=timeout,
    )
    artifacts_staged = stage_artifacts(
        context,
        package,
        source_dir,
        artifacts=artifacts,
        base_dir=build_dir,
    )
    return RecipeBuild(source_dir=source_dir, artifacts=artifacts_staged)


def build_custom(
    context: BuildContext,
    package: PackageSpec,
    *,
    command: str,
    artifacts: Sequence[str] | None = None,
    patch_root: str | Path | None = None,
    timeout: float | None = None,
) -> RecipeBuild:
    """Prepare source, run a custom build command, and stage artifacts."""
    source_dir = context.prepare(package, patch_root=patch_root)
    context.run(command, cwd=source_dir, timeout=timeout)
    artifacts_staged = stage_artifacts(
        context,
        package,
        source_dir,
        artifacts=artifacts,
    )
    return RecipeBuild(source_dir=source_dir, artifacts=artifacts_staged)
