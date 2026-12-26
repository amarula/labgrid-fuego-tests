# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.jpeg test."""
from __future__ import annotations

import json
import re
import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_jpeg"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = tuple(f"test{index}" for index in range(1, 13))
BINARIES = ("cjpeg", "djpeg", "jpegtran")

_TEST_LINE_RE = re.compile(r"^TEST-(\d+) (.*)$", re.MULTILINE)


@dataclass(frozen=True)
class JpegBuild:
    """Host build artifacts for the JPEG test."""

    cjpeg: Path
    djpeg: Path
    jpegtran: Path
    test_files: tuple[Path, ...]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_jpeg_results(output: str) -> dict[str, str]:
    """Parse ``TEST-N OK/FAIL`` lines into Fuego test-case statuses."""
    results: dict[str, str] = {}
    for match in _TEST_LINE_RE.finditer(output):
        case_name = f"test{match.group(1)}"
        status = "PASS" if match.group(2).strip() == "OK" else "FAIL"
        results[case_name] = status
    return results


def check_jpeg_output(
    output: str,
    criteria_document: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Parse test-case results and evaluate the migrated Fuego criteria."""
    results = parse_jpeg_results(output)
    missing = [name for name in TEST_NAMES if name not in results]
    unexpected = sorted(set(results) - set(TEST_NAMES))
    if missing or unexpected:
        raise AssertionError(
            f"Unexpected JPEG test cases: missing={missing}, unexpected={unexpected}"
        )
    passed = sum(1 for status in results.values() if status == "PASS")
    failed = len(results) - passed
    criteria = criteria_document if criteria_document is not None else load_criteria()
    criteria_result = evaluate_criteria(
        criteria,
        counts={"default": {"pass": passed, "fail": failed}},
    )
    if not criteria_result.passed:
        raise AssertionError(
            "JPEG criteria failed: " + "; ".join(criteria_result.failures)
        )
    if failed:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.items()
            if status != "PASS"
        )
        raise AssertionError(f"JPEG test cases failed: {details}")
    return results


def resolve_test_files(package: PackageSpec, source_dir: Path) -> tuple[Path, ...]:
    """Resolve the upstream JPEG test image files."""
    names = package.metadata.get("test_files")
    if not isinstance(names, (list, tuple)) or not all(
        isinstance(name, str) for name in names
    ):
        raise BuildError(
            f"Package {package.name!r}: metadata test_files must be a list of strings"
        )
    files = []
    for name in names:
        if Path(name).name != name:
            raise BuildError(
                f"Package {package.name!r}: invalid test file name {name!r}"
            )
        path = source_dir / name
        if not path.is_file():
            raise BuildError(
                f"Package {package.name!r}: test file not found: {path}"
            )
        files.append(path)
    return tuple(files)


def build_jpeg(context: BuildContext, package: PackageSpec) -> JpegBuild:
    """Cross-compile IJG JPEG and return the staged binaries and test images."""
    source_dir = context.prepare(package)
    if not (source_dir / "configure").is_file():
        raise BuildError(f"JPEG configure script not found in {source_dir}")
    test_files = resolve_test_files(package, source_dir)
    context.configure(cwd=source_dir, args=["--disable-shared"])
    context.make(cwd=source_dir)
    staged = context.stage_files(
        list(BINARIES),
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return JpegBuild(
        cjpeg=staged[0],
        djpeg=staged[1],
        jpegtran=staged[2],
        test_files=test_files,
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def jpeg_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> JpegBuild:
    package = fuego_manifest["jpeg"]
    context = fuego_build_factory("jpeg", toolchain=fuego_toolchain)
    return build_jpeg(context, package)


@pytest.fixture(scope="module")
def deployed_jpeg(
    jpeg_build: JpegBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.jpeg.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/jpeg-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in (
            ("cjpeg", jpeg_build.cjpeg),
            ("djpeg", jpeg_build.djpeg),
            ("jpegtran", jpeg_build.jpegtran),
        ):
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        for test_file in jpeg_build.test_files:
            fuego_deployer.put_file(test_file, f"{remote_dir}/{test_file.name}")
        fuego_deployer.put_file(DATA_DIR / "jpeg-device.sh", remote_script)
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}") for name in BINARIES
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_jpeg(
    deployed_jpeg: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego JPEG decode/encode/compare test suite on the DUT."""
    result = fuego_runner.run(
        "sh ./jpeg-device.sh",
        cwd=deployed_jpeg,
        timeout=60.0,
    )
    assert result.ok, f"jpeg-device.sh failed: {result.output}"

    results = check_jpeg_output(result.output)
    passed = sum(1 for status in results.values() if status == "PASS")
    failed = len(results) - passed
    for name in TEST_NAMES:
        record_property(f"jpeg_{name}", results[name])
    record_property("jpeg_passed", passed)
    record_property("jpeg_failed", failed)
