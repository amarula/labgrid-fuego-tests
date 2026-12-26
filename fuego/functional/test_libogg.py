# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.libogg test."""
from __future__ import annotations

import json
import shlex
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from fuego.functional.test_speex import (
    SpeexBuild,
    build_speex,
)
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.results import (
    check_status_results,
    record_status_properties,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_libogg"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = ("test1", "test2")


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def libogg_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> SpeexBuild:
    package = fuego_manifest["libogg"]
    context = fuego_build_factory("libogg", toolchain=fuego_toolchain)
    return build_speex(context, package)


@pytest.fixture(scope="module")
def deployed_libogg(
    libogg_build: SpeexBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.libogg.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/speex-device.sh"
    try:
        fuego_deployer.mkdir(remote_dir)
        for name, binary in libogg_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        fuego_deployer.put_file(DATA_DIR / "1.wav", f"{remote_dir}/1.wav")
        fuego_deployer.put_file(DATA_DIR / "speex-device.sh", remote_script)
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in libogg_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_libogg(
    deployed_libogg: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego libogg (Speex encode/decode) cases on the DUT."""
    result = fuego_runner.run(
        "sh ./speex-device.sh",
        cwd=deployed_libogg,
        timeout=60.0,
    )
    assert result.ok, f"speex-device.sh failed: {result.output}"
    status, _criteria = check_status_results(
        result.output,
        load_criteria(),
        expected_cases=TEST_NAMES,
    )
    record_status_properties(record_property, status, prefix="ogg")
