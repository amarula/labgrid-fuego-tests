# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.expat test."""
from __future__ import annotations

import re
import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_expat"
SUITE_ARCHIVE = DATA_DIR / "xmlts20080827.tar.gz"
MIN_PASSED = 1768
MAX_FAILED = 41
REQUIRED_PROGRAMS = ("tar", "gzip", "tr", "sed", "diff")
_PASS_RE = re.compile(r"^.*\.xml passed\.$", re.MULTILINE)
_FAIL_RE = re.compile(r"^.*\.xml failed\.$", re.MULTILINE)


@dataclass(frozen=True)
class ExpatBuild:
    """Host build artifacts for the Expat XML test."""

    runtestspp: Path
    xmlwf: Path
    xmltest_sh: Path
    source_dir: Path


def check_expat_output(
    output: str,
    *,
    min_passed: int = MIN_PASSED,
    max_failed: int = MAX_FAILED,
) -> tuple[int, int]:
    """Evaluate the migrated Fuego Expat XML suite criteria."""
    passed = len(_PASS_RE.findall(output))
    failed = len(_FAIL_RE.findall(output))
    failures = []
    if passed < min_passed:
        failures.append(f"passed {passed} < {min_passed}")
    if failed > max_failed:
        failures.append(f"failed {failed} > {max_failed}")
    if failures:
        raise AssertionError("expat criteria failed: " + "; ".join(failures))
    return passed, failed


def build_expat(context: BuildContext, package: PackageSpec) -> ExpatBuild:
    """Cross-compile Expat, xmlwf, and the C++ test runner."""
    source_dir = context.prepare(package, patch_root=DATA_DIR)
    for name in ("config.sub", "config.guess"):
        candidate = Path("/usr/share/misc") / name
        if candidate.is_file():
            shutil.copy2(candidate, source_dir / "conftools" / name)
    context.configure(
        ["--disable-shared", "--enable-static"],
        cwd=source_dir,
    )
    context.make([], cwd=source_dir)
    context.make(
        ["CXXFLAGS=-I. -I./lib -g -O2", "tests/runtestspp"],
        cwd=source_dir,
    )
    stage_dir = context.workdir / "stage"
    staged = context.stage_files(
        ["xmlwf/xmlwf", "tests/runtestspp", "tests/xmltest.sh"],
        stage_dir,
        base_dir=source_dir,
    )
    by_name = {path.name: path for path in staged}
    return ExpatBuild(
        runtestspp=by_name["runtestspp"],
        xmlwf=by_name["xmlwf"],
        xmltest_sh=by_name["xmltest.sh"],
        source_dir=source_dir,
    )


@pytest.fixture(scope="module")
def expat_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> ExpatBuild:
    package = fuego_manifest["expat"]
    context = fuego_build_factory("expat", toolchain=fuego_toolchain)
    return build_expat(context, package)


@pytest.fixture
def expat_runner(fuego_runner: RemoteRunner) -> RemoteRunner:
    require_programs(fuego_runner, REQUIRED_PROGRAMS)
    return fuego_runner


@pytest.fixture
def deployed_expat(
    expat_build: ExpatBuild,
    expat_runner: RemoteRunner,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.expat.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_file(
            expat_build.runtestspp,
            f"{remote_dir}/runtestspp",
        )
        fuego_deployer.put_file(
            expat_build.xmlwf,
            f"{remote_dir}/xmlwf/xmlwf",
        )
        fuego_deployer.put_file(
            expat_build.xmltest_sh,
            f"{remote_dir}/xmltest.sh",
        )
        fuego_deployer.put_file(
            SUITE_ARCHIVE,
            f"{remote_dir}/xmlts20080827.tar.gz",
        )
        expat_runner.run_check(
            "chmod +x runtestspp xmlwf/xmlwf",
            cwd=remote_dir,
        )
        expat_runner.run_check(
            "mkdir -p XML-Test-Suite && "
            "tar xzf xmlts20080827.tar.gz -C XML-Test-Suite",
            cwd=remote_dir,
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_expat(
    deployed_expat: str,
    expat_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego Expat C++ and XML conformance tests on the DUT."""
    runtests = expat_runner.run(
        "./runtestspp 2>&1 | tr ',' '\\n' | sed 's/^ //'",
        cwd=deployed_expat,
        timeout=300.0,
    )
    xmltest = expat_runner.run(
        "sh xmltest.sh",
        cwd=deployed_expat,
        timeout=600.0,
    )
    output = runtests.output + "\n" + xmltest.output
    assert xmltest.ok, f"xmltest.sh failed: {output}"
    passed, failed = check_expat_output(output)
    record_property("expat_passed", passed)
    record_property("expat_failed", failed)
