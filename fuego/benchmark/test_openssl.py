# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.OpenSSL test."""
from __future__ import annotations

import re
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.openssl import OpenSslBuild, build_openssl
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_openssl"
REFERENCE_LOG = DATA_DIR / "reference.log"
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)
_ROW_RE = re.compile(
    r"^(aes-192[-_ ]cbc|md5|sha512)\s+(.+)$",
    re.IGNORECASE,
)
_ALGORITHM_MAP = {
    "md5": "md5",
    "sha512": "sha512",
    "aes-192-cbc": "aes-192_cbc",
    "aes-192_cbc": "aes-192_cbc",
    "aes-192 cbc": "aes-192_cbc",
}
_SIZES = (16, 64, 256, 1024, 8192)
_ALGORITHMS = ("md5", "sha512", "aes-192_cbc")


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego Benchmark.OpenSSL reference thresholds."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_openssl_speed_output(output: str) -> dict[str, float]:
    """Parse openssl speed throughput values for the Fuego metrics."""
    metrics: dict[str, float] = {}
    sizes: tuple[int, ...] = ()
    in_table = False
    for line in output.splitlines():
        if "The 'numbers' are in 1000s of bytes per second processed." in line:
            in_table = True
            continue
        if not in_table:
            continue
        if line.startswith("type"):
            sizes = tuple(
                int(value) for value in re.findall(r"(\d+)\s+bytes", line)
            )
            if not sizes:
                raise ValueError(f"OpenSSL speed header has no sizes: {line!r}")
            continue
        row = _ROW_RE.match(line)
        if row is None:
            continue
        name = _ALGORITHM_MAP[row.group(1).lower()]
        values = row.group(2).split()
        if len(values) < len(sizes):
            raise ValueError(
                f"OpenSSL speed row for {name} has {len(values)} values, "
                f"expected at least {len(sizes)}: {line!r}"
            )
        for size, token in zip(sizes, values):
            if size not in _SIZES:
                continue
            if token[-1:] in {"k", "K"}:
                token = token[:-1]
            metrics[f"{name}.{size}bytes"] = float(token)
    if not metrics:
        raise ValueError(
            f"OpenSSL speed results not found in output:\n{output}"
        )
    missing = [
        f"{name}.{size}bytes"
        for name in _ALGORITHMS
        for size in _SIZES
        if f"{name}.{size}bytes" not in metrics
    ]
    if missing:
        raise ValueError(
            "OpenSSL speed output missing metrics: "
            + ", ".join(missing)
            + f"\n{output}"
        )
    return metrics


def check_openssl_speed_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse OpenSSL speed metrics and evaluate the migrated Fuego criteria."""
    metrics = parse_openssl_speed_output(output)
    reference = (
        thresholds if thresholds is not None else load_reference_thresholds()
    )
    criteria = {
        "criteria": [
            {
                "tguid": name,
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
        ]
    }
    criteria_result = evaluate_criteria(criteria, metrics=metrics)
    if not criteria_result.passed:
        raise AssertionError(
            "OpenSSL criteria failed: "
            + "; ".join(criteria_result.failures)
        )
    return metrics


@pytest.fixture(scope="module")
def openssl_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> OpenSslBuild:
    package = fuego_manifest["openssl"]
    context = fuego_build_factory("openssl", toolchain=fuego_toolchain)
    return build_openssl(context, package)


@pytest.fixture
def deployed_openssl(
    openssl_build: OpenSslBuild,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Benchmark.OpenSSL.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(
            openssl_build.bin_dir,
            f"{remote_dir}/bin",
        )
        fuego_deployer.put_directory(
            openssl_build.lib_dir,
            f"{remote_dir}/lib",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_openssl(
    deployed_openssl: str,
    openssl_build: OpenSslBuild,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego OpenSSL speed benchmark on the DUT."""
    env = {
        "LD_LIBRARY_PATH": f"{deployed_openssl}/lib",
        "OPENSSL_CONF": "/dev/null",
        "OPENSSL_MODULES": f"{deployed_openssl}/lib/ossl-modules",
    }
    version = fuego_runner.run(
        "bin/openssl version",
        cwd=deployed_openssl,
        env=env,
        timeout=30.0,
    )
    assert version.ok, f"openssl version failed: {version.output}"
    assert f"OpenSSL {openssl_build.version}" in version.output, (
        f"unexpected OpenSSL version: {version.output}"
    )
    result = fuego_runner.run(
        "bin/openssl speed md5 aes-192-cbc sha512",
        cwd=deployed_openssl,
        env=env,
        timeout=300.0,
    )
    assert result.ok, f"openssl speed failed: {result.output}"
    try:
        metrics = check_openssl_speed_output(result.output)
    except (AssertionError, ValueError) as exc:
        raise AssertionError(
            f"{exc}\nopenssl speed output:\n{result.output}"
        ) from exc
    record_property("openssl_version", openssl_build.version)
    for name, value in metrics.items():
        record_property(f"openssl.{name}", value)
