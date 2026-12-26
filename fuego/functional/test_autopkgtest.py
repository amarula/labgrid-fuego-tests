# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.autopkgtest test."""
from __future__ import annotations

import os
import re
import shlex
import uuid
from typing import Any

import pytest

from fuego.helpers.fuego_suite import require_programs
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

_PACKAGE_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9+_.:-]*\Z")


def test_autopkgtest(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run autopkgtest for the configured Debian source packages."""
    raw = os.environ.get("FUNCTIONAL_AUTOPKGTEST_PACKAGES", "").strip()
    if not raw:
        pytest.skip("FUNCTIONAL_AUTOPKGTEST_PACKAGES is not defined")
    packages = raw.split()
    invalid = [pkg for pkg in packages if not _PACKAGE_RE.fullmatch(pkg)]
    if invalid:
        raise AssertionError(f"invalid package names: {invalid}")
    require_programs(fuego_runner, ("autopkgtest", "apt-get"))
    remote_dir = f"/tmp/fuego.Functional.autopkgtest.{uuid.uuid4().hex}"
    try:
        fuego_runner.run_check(f"mkdir -p {remote_dir}")
        for package in packages:
            quoted = shlex.quote(package)
            command = (
                f"mkdir -p {quoted} && cd {quoted} && "
                f"apt-get source {quoted} && cd {quoted}-* && "
                f"autopkgtest --output-dir ./output-dir-{package} "
                "-B . -- null"
            )
            result = fuego_runner.run(
                command,
                cwd=remote_dir,
                timeout=1200.0,
            )
            assert result.ok, (
                f"autopkgtest for {package} failed: {result.output}"
            )
            record_property(f"autopkgtest.{package}", "passed")
    finally:
        fuego_runner.remove(remote_dir)
