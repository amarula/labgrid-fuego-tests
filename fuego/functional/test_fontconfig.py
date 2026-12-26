# SPDX-License-Identifier: Apache-2.0
"""Migrated Fuego Functional.fontconfig test."""
from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.run import RemoteRunner

pytestmark = [pytest.mark.fuego, pytest.mark.functional]

EXPECTED_ENV = "FUEGO_FONTCONFIG_EXPECTED"
DEFAULT_EXPECTED = "out.expected-no-long-family-names"
_REQUIRED_TEST_FILES = (
    "4x6.pcf",
    "8x16.pcf",
    "fonts.conf.in",
    "run-test.sh",
    "out.expected-no-long-family-names",
    "out.expected-long-family-names",
)
_FCLIST_LINE = (
    'FCLIST="$LOG_COMPILER $BUILDTESTDIR/../fc-list/fc-list$EXEEXT"'
)
_FCCACHE_LINE = (
    'FCCACHE="$LOG_COMPILER $BUILDTESTDIR/../fc-cache/fc-cache$EXEEXT"'
)


@dataclass(frozen=True)
class FontconfigAssets:
    """Prepared fontconfig test assets for deployment."""

    stage_dir: Path
    source_dir: Path


def prepare_fontconfig_assets(
    context: BuildContext,
    package: PackageSpec,
) -> FontconfigAssets:
    """Extract the upstream test assets and adapt them for DUT tools."""
    source_dir = context.prepare(package)
    test_dir = source_dir / "test"
    missing = [name for name in _REQUIRED_TEST_FILES if not (test_dir / name).is_file()]
    if missing:
        raise RuntimeError(
            "fontconfig source is missing test files: " + ", ".join(missing)
        )
    stage_dir = context.workdir / "stage"
    context.stage_files(
        [f"test/{name}" for name in _REQUIRED_TEST_FILES],
        stage_dir,
        base_dir=source_dir,
    )
    script_path = stage_dir / "run-test.sh"
    script = script_path.read_text(encoding="utf-8")
    if _FCLIST_LINE not in script or _FCCACHE_LINE not in script:
        raise RuntimeError("fontconfig run-test.sh tool paths changed")
    script = script.replace(_FCLIST_LINE, 'FCLIST="fc-list"')
    script = script.replace(_FCCACHE_LINE, 'FCCACHE="fc-cache"')
    script_path.write_text(script, encoding="utf-8")
    shutil.copy2(
        test_dir / DEFAULT_EXPECTED,
        stage_dir / "out.expected",
    )
    return FontconfigAssets(stage_dir=stage_dir, source_dir=source_dir)


@pytest.fixture(scope="module")
def fontconfig_assets(
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> FontconfigAssets:
    package = fuego_manifest["fontconfig"]
    context = fuego_build_factory("fontconfig")
    return prepare_fontconfig_assets(context, package)


@pytest.fixture(scope="module")
def deployed_fontconfig(
    fontconfig_assets: FontconfigAssets,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.fontconfig.{uuid.uuid4().hex}"
    try:
        fuego_deployer.mkdir(remote_dir)
        fuego_deployer.put_directory(
            fontconfig_assets.stage_dir,
            remote_dir,
        )
        fuego_runner.run_check(f"chmod +x {remote_dir}/run-test.sh")
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_fontconfig(
    deployed_fontconfig: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the upstream fontconfig test script against the DUT tools."""
    if not fuego_runner.run("command -v fc-list").ok:
        pytest.skip("fc-list is not installed on the DUT")
    if not fuego_runner.run("command -v fc-cache").ok:
        pytest.skip("fc-cache is not installed on the DUT")
    expected = os.environ.get(EXPECTED_ENV, DEFAULT_EXPECTED)
    result = fuego_runner.run(
        "bash run-test.sh",
        cwd=deployed_fontconfig,
        timeout=180.0,
        env={"EXPECTED": expected},
    )
    assert result.ok, f"fontconfig run-test.sh failed: {result.output}"
    record_property("fontconfig_expected", expected)
    record_property("fontconfig_result", "PASS")
