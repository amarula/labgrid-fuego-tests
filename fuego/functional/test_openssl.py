# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.OpenSSL test.

The Fuego 1.0.0 suite included standalone programs that OpenSSL removed
upstream (dummytest, ecdhtest, enginetest, fips_dssvs, fips_test_suite,
md2test, md4test, md5test, randtest, rmdtest, sha1test, sha256t, sha512t,
shatest, and ssltest). This migration runs the remaining original binaries
with the modern sha_test, mdc2test, rand_status_test, and evp_test
replacements and keeps the original passed/ok count criterion.
"""
from __future__ import annotations

import re
import shlex
import uuid
from collections.abc import Iterator
from typing import Any

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.openssl import (
    EVP_TEST_DATA_NAME,
    OPENSSL_TEST_PROGRAMS,
    OpenSslBuild,
    build_openssl,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

MINIMUM_PASS_MARKERS = 169
_PASS_RE = re.compile(r"passed|ok")
_NOT_OK_RE = re.compile(r"^\s*not ok\b", re.MULTILINE)


def openssl_test_commands() -> tuple[tuple[str, ...], ...]:
    """Return the modern OpenSSL test binary invocations."""
    commands: list[tuple[str, ...]] = []
    for program in OPENSSL_TEST_PROGRAMS:
        if program == "evp_test":
            commands.append(
                (f"bin/{program}", f"data/{EVP_TEST_DATA_NAME}")
            )
        else:
            commands.append((f"bin/{program}",))
    return tuple(commands)


def check_functional_openssl_output(
    output: str,
    *,
    minimum_passes: int = MINIMUM_PASS_MARKERS,
) -> int:
    """Apply the migrated Fuego ``passed|ok`` count criterion."""
    failures = _NOT_OK_RE.findall(output)
    if failures:
        raise AssertionError(
            f"OpenSSL tests reported {len(failures)} TAP failures"
        )
    count = sum(
        1 for line in output.splitlines() if _PASS_RE.search(line)
    )
    if count < minimum_passes:
        raise AssertionError(
            f"OpenSSL tests produced {count} passed/ok lines, "
            f"expected at least {minimum_passes}"
        )
    return count


@pytest.fixture(scope="module")
def functional_openssl_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> OpenSslBuild:
    package = fuego_manifest["functional_openssl"]
    context = fuego_build_factory(
        "functional_openssl",
        toolchain=fuego_toolchain,
    )
    return build_openssl(context, package, with_tests=True)


@pytest.fixture
def deployed_functional_openssl(
    functional_openssl_build: OpenSslBuild,
    fuego_deployer: Deployer,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.OpenSSL.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(
            functional_openssl_build.bin_dir,
            f"{remote_dir}/bin",
        )
        fuego_deployer.put_directory(
            functional_openssl_build.lib_dir,
            f"{remote_dir}/lib",
        )
        fuego_deployer.put_directory(
            functional_openssl_build.data_dir,
            f"{remote_dir}/data",
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_functional_openssl(
    deployed_functional_openssl: str,
    functional_openssl_build: OpenSslBuild,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the migrated OpenSSL functional test programs on the DUT."""
    env = {
        "LD_LIBRARY_PATH": f"{deployed_functional_openssl}/lib",
        "OPENSSL_CONF": "/dev/null",
        "OPENSSL_MODULES": f"{deployed_functional_openssl}/lib/ossl-modules",
        "HOME": deployed_functional_openssl,
        "TMPDIR": deployed_functional_openssl,
    }
    version = fuego_runner.run(
        "bin/openssl version -a",
        cwd=deployed_functional_openssl,
        env=env,
        timeout=30.0,
    )
    assert version.ok, f"openssl version failed: {version.output}"
    assert f"OpenSSL {functional_openssl_build.version}" in version.output, (
        f"unexpected OpenSSL version: {version.output}"
    )
    outputs = [f"=== openssl version -a ===\n{version.output}"]
    failures: list[str] = []
    for command in openssl_test_commands():
        rendered = " ".join(shlex.quote(part) for part in command)
        result = fuego_runner.run(
            rendered,
            cwd=deployed_functional_openssl,
            env=env,
            timeout=180.0,
        )
        outputs.append(f"=== {rendered} ===\n{result.output}")
        if not result.ok:
            failures.append(f"{rendered} exited with {result.returncode}")
    output = "\n".join(outputs)
    if failures:
        raise AssertionError(
            "OpenSSL test commands failed: "
            + "; ".join(failures)
            + f"\n{output}"
        )
    try:
        count = check_functional_openssl_output(output)
    except AssertionError as exc:
        raise AssertionError(f"{exc}\n{output}") from exc
    record_property("openssl_version", functional_openssl_build.version)
    record_property("openssl_passed_markers", count)
