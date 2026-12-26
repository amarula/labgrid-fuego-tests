# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.bc test."""
from __future__ import annotations

import shlex
import uuid
from pathlib import Path
from typing import Any

import pytest

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_bc"

SPECS = {
    "default": {"expr": "3+3", "result": "6", "script": "bc-device.sh"},
    "bc-add": {"expr": "3+3", "result": "6", "script": "bc-device.sh"},
    "bc-mult": {"expr": "2*2", "result": "4", "script": "bc-device.sh"},
    "bc-by2": {"expr": "3+3", "result": "12", "script": "bc-by2.sh"},
}


@pytest.fixture
def bc_runner(fuego_runner):
    result = fuego_runner.run("command -v bc")
    if not result.ok:
        pytest.skip("bc is not installed on the DUT")
    return fuego_runner


@pytest.fixture
def remote_test_dir(bc_runner, fuego_deployer):
    remote_dir = f"/tmp/fuego.Functional.bc.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def run_bc_spec(
    *,
    spec_name: str,
    spec: dict[str, str],
    runner: Any,
    deployer: Any,
    remote_dir: str,
    record_property: Any,
) -> None:
    """Execute one Functional.bc spec and validate its Fuego result."""
    remote_script = f"{remote_dir}/bc-device.sh"
    deployer.put_file(DATA_DIR / spec["script"], remote_script)
    runner.run_check(f"chmod +x {shlex.quote(remote_script)}")

    result = runner.run(
        f"./bc-device.sh {shlex.quote(spec['expr'])} {shlex.quote(spec['result'])}",
        cwd=remote_dir,
        timeout=30.0,
    )

    output = result.output
    assert result.ok, f"bc-device.sh failed: {output}"
    assert "OK" in result.stdout, f"Expected OK for spec {spec_name}, got: {output}"
    assert "FAIL" not in output, f"Unexpected FAIL for spec {spec_name}: {output}"
    record_property("bc_spec", spec_name)
    record_property("bc_expr", spec["expr"])
    record_property("bc_result", spec["result"])


@pytest.mark.parametrize(
    ("spec_name", "spec"),
    list(SPECS.items()),
    ids=list(SPECS),
)
def test_bc(
    spec_name: str,
    spec: dict[str, str],
    bc_runner,
    fuego_deployer,
    remote_test_dir: str,
    record_property,
) -> None:
    """Run the selected Fuego bc spec on the DUT."""
    run_bc_spec(
        spec_name=spec_name,
        spec=spec,
        runner=bc_runner,
        deployer=fuego_deployer,
        remote_dir=remote_test_dir,
        record_property=record_property,
    )
