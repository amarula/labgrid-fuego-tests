# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Benchmark.dd test."""
from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.criteria import evaluate_criteria
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.benchmark]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "benchmark_dd"
REFERENCE_LOG = DATA_DIR / "reference.log"
DD_BLOCK_SIZE = "1000000"
DD_COUNT = "1024"

_TIME_RE = re.compile(r"^real[\t ]*(.*)m(.*)s", re.MULTILINE)
_REFERENCE_RE = re.compile(
    r"^\[([^\]]+)\|(gt|ge|lt|le|eq|ne)\]\s*\n\s*([0-9]+(?:\.[0-9]+)?)\s*$",
    re.MULTILINE,
)


def load_reference_thresholds(
    path: str | Path = REFERENCE_LOG,
) -> dict[str, tuple[str, float]]:
    """Parse Fuego reference thresholds for the dd benchmark."""
    text = Path(path).read_text(encoding="utf-8")
    thresholds = {
        match.group(1): (match.group(2), float(match.group(3)))
        for match in _REFERENCE_RE.finditer(text)
    }
    if not thresholds:
        raise ValueError(f"No reference thresholds found in {path}")
    return thresholds


def parse_dd_output(output: str) -> dict[str, float]:
    """Extract the elapsed ``real`` time from a ``time dd`` run."""
    match = _TIME_RE.search(output)
    if match is None:
        raise ValueError(f"dd timing not found in output:\n{output}")
    minutes = float(match.group(1))
    seconds = float(match.group(2))
    return {"dd_1G.time": minutes * 60 + seconds}


def check_dd_output(
    output: str,
    *,
    thresholds: dict[str, tuple[str, float]] | None = None,
) -> dict[str, float]:
    """Parse the dd elapsed time and evaluate the migrated Fuego criteria."""
    metrics = parse_dd_output(output)
    reference = (
        thresholds if thresholds is not None else load_reference_thresholds()
    )
    criteria = {
        "criteria": [
            {
                "tguid": f"default.{name}",
                "reference": {"value": value, "operator": operator},
            }
            for name, (operator, value) in reference.items()
        ]
    }
    criteria_result = evaluate_criteria(
        criteria,
        metrics={
            f"default.{name}": value for name, value in metrics.items()
        },
    )
    if not criteria_result.passed:
        raise AssertionError(
            "dd criteria failed: " + "; ".join(criteria_result.failures)
        )
    return metrics


def root_block_device(runner: RemoteRunner) -> str:
    """Return the block device backing the root filesystem."""
    result = runner.run("mount | grep ' on / '")
    assert result.ok and result.stdout_text.strip(), (
        f"unable to determine root mount: {result.output}"
    )
    line = result.stdout_text.splitlines()[0]
    fields = line.split()
    if not fields:
        raise AssertionError(f"unexpected root mount line: {line!r}")
    return fields[0]


def test_dd(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego dd 1 GB read benchmark on the DUT."""
    if not fuego_runner.run("command -v dd").ok:
        pytest.skip("dd is not installed on the DUT")
    device = root_block_device(fuego_runner)
    result = fuego_runner.run(
        f"time dd if={shlex.quote(device)} of=/dev/null "
        f"bs={DD_BLOCK_SIZE} count={DD_COUNT}",
        timeout=120.0,
    )
    assert result.ok, f"dd failed: {result.output}"
    metrics = check_dd_output(result.output)
    record_property("dd_block_device", device)
    for name, value in metrics.items():
        record_property(f"dd_{name}", value)
