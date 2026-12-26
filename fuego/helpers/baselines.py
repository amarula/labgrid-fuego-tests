# SPDX-License-Identifier: Apache-2.0
"""Persistent baseline snapshot helpers for stateful DUT tests."""
from __future__ import annotations

import difflib
import shlex
from pathlib import PurePosixPath

from fuego.helpers.run import RemoteRunner


def write_baseline(runner: RemoteRunner, path: str, content: str) -> None:
    """Write baseline snapshot content to a file on the DUT."""
    directory = str(PurePosixPath(path).parent)
    runner.run_check(
        f"mkdir -p {shlex.quote(directory)} && "
        f"printf '%s' {shlex.quote(content)} > {shlex.quote(path)}"
    )


def read_baseline(runner: RemoteRunner, path: str) -> str | None:
    """Read a baseline snapshot from the DUT, or ``None`` if missing."""
    if not runner.run(f"test -f {shlex.quote(path)}").ok:
        return None
    return runner.read_text(path)


def format_diff(
    baseline: str,
    current: str,
    baseline_name: str,
    current_name: str = "current",
) -> str:
    """Return a unified diff between two baseline snapshots."""
    return "".join(
        difflib.unified_diff(
            baseline.splitlines(keepends=True),
            current.splitlines(keepends=True),
            fromfile=baseline_name,
            tofile=current_name,
        )
    )


def check_ok_output(output: str, *, test_name: str) -> None:
    """Validate Fuego's ``log_compare ... "^ok " "p"`` processing check."""
    ok_lines = [
        line
        for line in output.splitlines()
        if line.startswith("ok ")
    ]
    if len(ok_lines) != 1:
        raise AssertionError(
            f"expected one 'ok ' line in {test_name} output:\n{output}"
        )
