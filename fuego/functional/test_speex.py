"""Migrated Fuego Functional.libspeex test."""
from __future__ import annotations

import json
import shlex
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from fuego.helpers.build import BuildContext, BuildError
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec
from fuego.helpers.recipes import build_autotools
from fuego.helpers.results import (
    check_status_results,
    record_status_properties,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

pytestmark = [pytest.mark.fuego, pytest.mark.functional, pytest.mark.toolchain, pytest.mark.build]

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "functional_speex"
CRITERIA_PATH = DATA_DIR / "criteria.json"
TEST_NAMES = ("test1", "test2")
RUNTIME_LIBRARIES = ("libspeexdsp.so.1", "libogg.so.0")


@dataclass(frozen=True)
class SpeexBuild:
    """Host build artifacts for the speex test."""

    binaries: dict[str, Path]
    source_dir: Path


def load_criteria(path: str | Path = CRITERIA_PATH) -> dict[str, Any]:
    """Load the migrated Fuego criteria document."""
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _stage_runtime_libraries(
    context: BuildContext,
    names: tuple[str, ...] = RUNTIME_LIBRARIES,
) -> dict[str, Path]:
    toolchain = context.toolchain
    if toolchain is None:
        raise BuildError("Speex runtime libraries require a toolchain sysroot")
    sysroot = (
        toolchain.get("OECORE_TARGET_SYSROOT")
        or toolchain.get("SDKTARGETSYSROOT")
        or toolchain.get("STAGING_DIR")
    )
    if not sysroot:
        raise BuildError("Toolchain does not define a target sysroot")
    sysroot_path = Path(sysroot)
    staged: dict[str, Path] = {}
    for name in names:
        for subdir in ("usr/lib", "lib"):
            relative = f"{subdir}/{name}"
            candidate = sysroot_path / relative
            if candidate.exists():
                paths = context.stage_files(
                    [relative],
                    context.workdir / "runtime",
                    base_dir=sysroot_path,
                )
                staged[name] = paths[0]
                break
        else:
            raise BuildError(f"Runtime library {name} not found in {sysroot}")
    return staged


def build_speex(context: BuildContext, package: PackageSpec) -> SpeexBuild:
    """Build Speex command-line encoder and decoder."""
    build = build_autotools(
        context,
        package,
        configure_args=("--disable-shared", "--enable-static"),
    )
    binaries = {path.name: path for path in build.artifacts}
    binaries.update(_stage_runtime_libraries(context))
    return SpeexBuild(binaries=binaries, source_dir=build.source_dir)


@pytest.fixture(scope="module")
def speex_build(
    fuego_toolchain: ToolchainEnvironment,
    fuego_manifest: dict[str, PackageSpec],
    fuego_build_factory,
) -> SpeexBuild:
    package = fuego_manifest["speex"]
    context = fuego_build_factory("speex", toolchain=fuego_toolchain)
    return build_speex(context, package)


@pytest.fixture(scope="module")
def deployed_speex(
    speex_build: SpeexBuild,
    fuego_deployer: Deployer,
    fuego_runner: RemoteRunner,
) -> Iterator[str]:
    remote_dir = f"/tmp/fuego.Functional.libspeex.{uuid.uuid4().hex}"
    remote_script = f"{remote_dir}/speex-device.sh"
    fuego_deployer.mkdir(remote_dir)
    try:
        for name, binary in speex_build.binaries.items():
            fuego_deployer.put_file(binary, f"{remote_dir}/{name}")
        fuego_deployer.put_file(DATA_DIR / "1.wav", f"{remote_dir}/1.wav")
        fuego_deployer.put_file(DATA_DIR / "speex-device.sh", remote_script)
        remote_binaries = " ".join(
            shlex.quote(f"{remote_dir}/{name}")
            for name in speex_build.binaries
        )
        fuego_runner.run_check(
            f"chmod +x {remote_binaries} {shlex.quote(remote_script)}"
        )
        yield remote_dir
    finally:
        fuego_deployer.cleanup(remote_dir)


def test_speex(
    deployed_speex: str,
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Run the Fuego Speex encode/decode cases on the DUT."""
    result = fuego_runner.run(
        "sh ./speex-device.sh",
        cwd=deployed_speex,
        timeout=60.0,
    )
    assert result.ok, f"speex-device.sh failed: {result.output}"
    status, _criteria = check_status_results(
        result.output,
        load_criteria(),
        expected_cases=TEST_NAMES,
        ok_token="OK",
    )
    record_status_properties(record_property, status, prefix="speex")
