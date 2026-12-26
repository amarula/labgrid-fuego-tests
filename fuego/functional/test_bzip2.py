# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.bzip2 test."""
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

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_bzip2"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = tuple(f"test{index}" for index in range(1, 12))

_TEST_LINE_RE = re.compile(r"^TEST-(\d+) (.*)$", re.MULTILINE)
_MAKE_COMMAND = (
    'make CC="${CC:-${CROSS_COMPILE:?}gcc}" '
    'AR="${AR:-${CROSS_COMPILE:-}ar}" '
    'RANLIB="${RANLIB:-${CROSS_COMPILE:-}ranlib}" '
    'CFLAGS="${CFLAGS:-} -D_FILE_OFFSET_BITS=64" '
    'LDFLAGS="${LDFLAGS:-}" bzip2'
)


@dataclass(frozen=True)
class Bzip2Build:
    """Host build artifacts for the bzip2 test."""

    binary: Path
    source_dir: Path
    samples: tuple[Path, ...]


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_bzip2_results(output: str) -> dict[str, str]:
    """Parse ``TEST-N OK/FAILED`` lines into Fuego test-case statuses."""
    results: dict[str, str] = {}
    for match in _TEST_LINE_RE.finditer(output):
        case_name = f"test{match.group(1)}"
        status = "PASS" if match.group(2).strip() == "OK" else "FAIL"
        results[case_name] = status
    return results


def check_bzip2_output(
    output: str,
    criteria_document: dict[str, Any] | None = None,
) -> dict[str, str]:
    """Parse test-case results and evaluate the migrated Fuego criteria."""
    results = parse_bzip2_results(output)
    missing = [name for name in TEST_NAMES if name not in results]
    unexpected = sorted(set(results) - set(TEST_NAMES))
    if missing or unexpected:
        raise AssertionError(
            f"Unexpected bzip2 test cases: missing={missing}, unexpected={unexpected}"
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
            "bzip2 criteria failed: " + "; ".join(criteria_result.failures)
        )
    if failed:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.items()
            if status != "PASS"
        )
        raise AssertionError(f"bzip2 test cases failed: {details}")
    return results


def resolve_sample_files(package: PackageSpec, source_dir: Path) -> tuple[Path, ...]:
    """Resolve the upstream sample files declared by the package manifest."""
    names = package.metadata.get("sample_files")
    if not isinstance(names, (list, tuple)) or not all(
        isinstance(name, str) for name in names
    ):
        raise BuildError(
            f"Package {package.name!r}: metadata sample_files must be a list of strings"
        )
    samples = []
    for name in names:
        if Path(name).name != name:
            raise BuildError(
                f"Package {package.name!r}: invalid sample file name {name!r}"
            )
        path = source_dir / name
        if not path.is_file():
            raise BuildError(
                f"Package {package.name!r}: sample file not found: {path}"
            )
        samples.append(path)
    return tuple(samples)


def build_bzip2(context: BuildContext, package: PackageSpec) -> Bzip2Build:
    """Cross-compile bzip2 and return the staged binary and sample files."""
    source_dir = context.prepare(package)
    if not (source_dir / "Makefile").is_file():
        raise BuildError(f"bzip2 Makefile not found in {source_dir}")
    samples = resolve_sample_files(package, source_dir)
    context.run(_MAKE_COMMAND, cwd=source_dir)
    staged = context.stage_files(
        ["bzip2"],
        context.workdir / "stage",
        base_dir=source_dir,
    )
    return Bzip2Build(
        binary=staged[0],
        source_dir=source_dir,
        samples=samples,
    )


@pytest.fixture(scope="module")
def bzip2_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> Bzip2Build:
    package = fuego_manifest["bzip2"]
    context = fuego_build_factory("bzip2", toolchain=fuego_toolchain)
    return build_bzip2(context, package)


@pytest.fixture(scope="module")
def deployed_bzip2(
    bzip2_build: Bzip2Build,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.bzip2.{uuid.uuid4().hex}"
    remote_binary = f"{remote_dir}/bzip2"
    remote_script = f"{remote_dir}/bzip2-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(bzip2_build.binary, remote_binary)
        for sample in bzip2_build.samples:
            fuego_deployer.put_file(sample, f"{remote_dir}/{sample.name}")
        fuego_deployer.put_file(DATA_DIR / "bzip2-device.sh", remote_script)
        fuego_runner.run_check(
            f"chmod +x {shlex.quote(remote_binary)} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_bzip2(
    deployed_bzip2: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the bzip2 sample test suite against the cross-built binary."""
    result = fuego_runner.run(
        "sh ./bzip2-device.sh",
        cwd=deployed_bzip2,
        timeout=60.0,
    )
    assert result.ok, f"bzip2-device.sh failed: {result.output}"

    results = check_bzip2_output(result.output)
    passed = sum(1 for status in results.values() if status == "PASS")
    failed = len(results) - passed
    for name in TEST_NAMES:
        record_property(f"bzip2_{name}", results[name])
    record_property("bzip2_passed", passed)
    record_property("bzip2_failed", failed)
