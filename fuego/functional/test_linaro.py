# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.linaro test."""
from __future__ import annotations

import importlib.util
import json
import shlex
import shutil
import uuid
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import (
    StatusResults,
    record_status_properties,
    validate_expected_cases,
)
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DEFAULT_YAML = "automated/linux/smoke/smoke.yaml"
PYTHON_MODULES = ("pexpect", "ptyprocess", "yaml")
TARGET_TOOLS = ("python3", "git", "sed", "awk", "egrep")
SPECS = {
    "default": {
        "yaml": DEFAULT_YAML,
        "params": (),
        "skip_install": False,
        "expected_cases": (
            "pwd",
            "lsb_release",
            "uname",
            "ip",
            "lscpu",
            "vmstat",
            "lsblk",
        ),
    },
    "smoke": {
        "yaml": DEFAULT_YAML,
        "params": ("TESTS=pwd",),
        "skip_install": False,
        "expected_cases": ("pwd",),
    },
}


@dataclass(frozen=True)
class LinaroBuild:
    """Pinned Linaro test-definitions checkout and host Python modules."""

    source_dir: Path
    runner_script: Path
    python_lib: Path


@dataclass(frozen=True)
class LinaroDeployment:
    """Linaro test files staged on the DUT."""

    remote_dir: str
    repo_dir: str
    pylib_dir: str


def collect_python_packages(
    destination: Path,
    *,
    modules: Sequence[str] = PYTHON_MODULES,
) -> Path:
    """Copy pure-Python host runner dependencies into ``destination``."""
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    for module in modules:
        spec = importlib.util.find_spec(module)
        if spec is None or spec.origin is None:
            raise RuntimeError(
                f"Required host Python module not found: {module}"
            )
        source = Path(spec.origin).parent
        target = destination / module
        if target.exists():
            shutil.rmtree(target)
        shutil.copytree(
            source,
            target,
            ignore=shutil.ignore_patterns(
                "__pycache__",
                "*.pyc",
                "*.pyo",
                "*.so",
            ),
        )
    return destination


def prepare_linaro(
    context: BuildContext,
    package: PackageSpec,
    *,
    python_lib: Path | None = None,
) -> LinaroBuild:
    """Fetch the pinned Linaro test-definitions repository."""
    source_dir = context.prepare(package)
    runner_script = source_dir / "automated" / "bin" / "test-runner"
    if not runner_script.is_file():
        raise BuildError(
            f"Linaro test-runner was not found in {source_dir}"
        )
    if python_lib is None:
        python_lib = collect_python_packages(context.workdir / "pylib")
    return LinaroBuild(
        source_dir=source_dir,
        runner_script=runner_script,
        python_lib=python_lib,
    )


def parse_linaro_results(json_text: str) -> StatusResults:
    """Parse the primary test definition entry from Linaro result.json."""
    try:
        data = json.loads(json_text)
    except json.JSONDecodeError as exc:
        raise AssertionError(f"Invalid Linaro result.json: {exc}") from exc
    if not isinstance(data, list) or not data or not isinstance(data[0], dict):
        raise AssertionError("Linaro result.json does not contain a test entry")
    metrics = data[0].get("metrics")
    if not isinstance(metrics, list) or not metrics:
        raise AssertionError("Linaro result.json contains no metrics")
    cases: dict[str, str] = {}
    for metric in metrics:
        if not isinstance(metric, dict):
            raise TypeError(f"Invalid Linaro metric entry: {metric!r}")
        test_case_id = metric.get("test_case_id")
        result = metric.get("result")
        if (
            not isinstance(test_case_id, str)
            or not test_case_id
            or not isinstance(result, str)
        ):
            raise AssertionError(f"Invalid Linaro metric entry: {metric!r}")
        cases[test_case_id] = result.upper()
    return StatusResults(cases=cases)


def check_linaro_results(
    json_text: str,
    expected_cases: Sequence[str],
) -> StatusResults:
    """Validate Linaro result statuses against the Fuego smoke criteria."""
    results = parse_linaro_results(json_text)
    validate_expected_cases(results, expected_cases)
    if results.failing_cases:
        details = ", ".join(
            f"{name}={status}"
            for name, status in results.failing_cases.items()
        )
        raise AssertionError(f"Linaro test cases failed: {details}")
    return results


def linaro_command(
    runner_script: str | Path,
    output_dir: str | Path,
    yaml_path: str | Path,
    *,
    params: Sequence[str] = (),
    skip_install: bool = False,
    python: str = "python3",
) -> list[str]:
    """Build the upstream test-runner command line for local execution."""
    command = [
        python,
        str(runner_script),
        "-o",
        str(output_dir),
        "-d",
        str(yaml_path),
    ]
    if params:
        command.extend(["-r", *params])
    if skip_install:
        command.append("-s")
    command.append("-e")
    return command


@pytest.fixture(scope="module")
def linaro_build(
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> LinaroBuild:
    missing = [
        module
        for module in PYTHON_MODULES
        if importlib.util.find_spec(module) is None
    ]
    if missing:
        pytest.skip(
            "Functional.linaro requires host Python modules: "
            + ", ".join(missing)
        )
    package = fuego_manifest["functional_linaro"]
    context = fuego_build_factory("functional_linaro")
    return prepare_linaro(context, package)


@pytest.fixture(scope="module")
def deployed_linaro(
    linaro_build: LinaroBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[LinaroDeployment]:
    missing = [
        program
        for program in TARGET_TOOLS
        if not fuego_runner.run(f"command -v {program}").ok
    ]
    if missing:
        pytest.skip(
            "Functional.linaro requires DUT programs: "
            + ", ".join(missing)
        )
    user = fuego_runner.run("id -u")
    if not user.ok or user.stdout_text.strip() != "0":
        pytest.skip("Functional.linaro requires root on the DUT")
    remote_dir = f"/tmp/fuego.Functional.linaro.{uuid.uuid4().hex}"
    repo_dir = f"{remote_dir}/repo"
    pylib_dir = f"{remote_dir}/pylib"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(linaro_build.source_dir, repo_dir)
        fuego_deployer.put_directory(linaro_build.python_lib, pylib_dir)
        yield LinaroDeployment(
            remote_dir=remote_dir,
            repo_dir=repo_dir,
            pylib_dir=pylib_dir,
        )
    finally:
        fuego_deployer.cleanup(remote_dir)


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_functional_linaro(
    spec_name: str,
    spec: dict[str, Any],
    deployed_linaro: LinaroDeployment,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run a Linaro test-definition smoke spec in local mode on the DUT."""
    remote_output = f"{deployed_linaro.remote_dir}/out-{spec_name}"
    command = linaro_command(
        "automated/bin/test-runner",
        remote_output,
        spec["yaml"],
        params=spec["params"],
        skip_install=spec["skip_install"],
    )
    result = fuego_runner.run(
        shlex.join(command),
        cwd=deployed_linaro.repo_dir,
        env={
            "REPO_PATH": deployed_linaro.repo_dir,
            "PYTHONPATH": deployed_linaro.pylib_dir,
        },
        timeout=180.0,
    )
    details = result.output
    if not result.ok:
        raise AssertionError(
            f"Linaro test-runner exited with {result.returncode}\n{details}"
        )
    result_file = f"{remote_output}/result.json"
    result_read = fuego_runner.run(
        f"cat {shlex.quote(result_file)}",
        timeout=30.0,
    )
    if not result_read.ok:
        raise AssertionError(f"Linaro result.json not found\n{details}")
    results = check_linaro_results(
        result_read.stdout_text,
        spec["expected_cases"],
    )
    record_property("linaro_spec", spec_name)
    record_property("linaro_yaml", spec["yaml"])
    record_status_properties(record_property, results, prefix="linaro")
