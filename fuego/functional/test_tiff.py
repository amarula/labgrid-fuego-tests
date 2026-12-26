# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.tiff test."""
from __future__ import annotations

import json
import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import stage_artifacts
from fuego.helpers.results import (
    check_status_results,
    record_status_properties,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_tiff"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = tuple(f"test{index}" for index in range(1, 13))
TOOLS = (
    "tiff2bw",
    "tiff2pdf",
    "tiff2ps",
    "tiff2rgba",
    "tiffcmp",
    "tiffdither",
    "tiffdump",
    "tiffinfo",
    "tiffset",
    "tiffsplit",
    "tiffcp",
    "tiffcrop",
)
TEST_IMAGES = ("1.tif", "11.tif", "111.tif", "jello.tif")


@dataclass(frozen=True)
class TiffBuild:
    """Host build artifacts and test images for the tiff test."""

    binaries: dict[str, Path]
    test_images: tuple[Path, ...]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def resolve_test_images() -> tuple[Path, ...]:
    """Return the migrated Fuego TIFF input images."""
    images = []
    for name in TEST_IMAGES:
        image = DATA_DIR / name
        if not image.is_file():
            raise BuildError(f"TIFF test image not found: {image}")
        images.append(image)
    return tuple(images)


def build_tiff(context: BuildContext, package: PackageSpec) -> TiffBuild:
    """Build libtiff and the required command-line tools."""
    source_dir = context.prepare(package)
    if not (source_dir / "configure").is_file():
        raise BuildError(f"libtiff configure script not found in {source_dir}")
    context.configure(
        cwd=source_dir,
        args=(
            "--disable-shared",
            "--enable-static",
            "--disable-jpeg",
            "--disable-jbig",
            "--disable-webp",
            "--disable-zstd",
            "--disable-libdeflate",
            "--disable-docs",
            "--disable-tests",
        ),
    )
    context.make(["-C", "port"], cwd=source_dir)
    context.make(["-C", "libtiff"], cwd=source_dir)
    context.make(["-C", "tools", *TOOLS], cwd=source_dir)
    artifacts = stage_artifacts(context, package, source_dir)
    binaries = {path.name: path for path in artifacts}
    return TiffBuild(
        binaries=binaries,
        test_images=resolve_test_images(),
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def tiff_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> TiffBuild:
    package = fuego_manifest["tiff"]
    context = fuego_build_factory("tiff", toolchain=fuego_toolchain)
    return build_tiff(context, package)


@pytest.fixture(scope="module")
def deployed_tiff(
    tiff_build: TiffBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.tiff.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/tiff-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in tiff_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        for image in tiff_build.test_images:
            fuego_deployer.put_file(image, f"{remote_dir}/{image.name}")
        fuego_deployer.put_file(DATA_DIR / "tiff-device.sh", remote_script)
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in tiff_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_tiff(
    deployed_tiff: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego TIFF tool test cases on the DUT."""
    result = fuego_runner.run(
        "sh ./tiff-device.sh",
        cwd=deployed_tiff,
        timeout=120.0,
    )
    assert result.ok, f"tiff-device.sh failed: {result.output}"
    status, _criteria = check_status_results(
        result.output,
        load_criteria(),
        expected_cases=TEST_NAMES,
    )
    record_status_properties(record_property, status, prefix="tiff")
