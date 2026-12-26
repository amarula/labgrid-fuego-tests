# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.bc logic using local bc."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from fuego.functional.test_bc import SPECS, run_bc_spec
from fuego.helpers.deploy import Deployer
from fuego.helpers.run import RemoteRunner


class LocalShellCommand:
    """CommandProtocol-compatible runner for local host checks."""

    def run(self, cmd: str, timeout: float | None = 30.0, codec=None, decodeerrors=None):
        completed = subprocess.run(
            ["bash", "-c", cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return completed.stdout.splitlines(), completed.stderr.splitlines(), completed.returncode


@pytest.mark.parametrize(("spec_name", "spec"), list(SPECS.items()), ids=list(SPECS))
def test_bc_spec_local_host(tmp_path: Path, spec_name: str, spec: dict[str, str]) -> None:
    if subprocess.run(["bash", "-c", "command -v bc"], check=False).returncode != 0:
        pytest.skip("bc is not installed on the host")
    properties: list[tuple[str, object]] = []
    remote_dir = tmp_path / "remote"
    command = LocalShellCommand()
    deployer = Deployer(command)
    deployer.mkdir(str(remote_dir))

    run_bc_spec(
        spec_name=spec_name,
        spec=spec,
        runner=RemoteRunner(command),
        deployer=deployer,
        remote_dir=str(remote_dir),
        record_property=lambda key, value: properties.append((key, value)),
    )

    assert ("bc_spec", spec_name) in properties
    assert ("bc_expr", spec["expr"]) in properties
    assert ("bc_result", spec["result"]) in properties
