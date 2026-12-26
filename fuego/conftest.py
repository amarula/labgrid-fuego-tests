# SPDX-License-Identifier: Apache-2.0
"""Pytest fixtures shared by migrated Fuego tests."""
from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from fuego.helpers.build import BuildContext, SourceCache
from fuego.helpers.deploy import Deployer
from fuego.helpers.manifest import PackageSpec, load_manifest
from fuego.helpers.run import RemoteRunner
from fuego.helpers.toolchain import ToolchainEnvironment

if TYPE_CHECKING:
    from labgrid import Target

    from common.com_type.types_support import CommandProtocol


DEFAULT_MANIFEST = Path(__file__).parent / "manifests" / "packages.yaml"


@pytest.fixture(scope="session")
def fuego_place() -> str:
    """Return the Labgrid place used for Fuego tests."""
    place = os.environ.get("FUEGO_PLACE") or os.environ.get("labgridPlace")
    if not place:
        pytest.skip("Set FUEGO_PLACE or labgridPlace to run Fuego tests against a DUT")
    return place


@pytest.fixture(scope="session")
def fuego_resource_lock(fuego_place: str):
    """Acquire and release the configured Labgrid place for the session."""
    from common.com_helpers.manager_resource_helpers import labgrid_acquire_release

    coordinator = os.environ.get("labgridCoordinatorHost") or os.environ.get("LG_COORDINATOR")
    if coordinator:
        os.environ.setdefault("labgridCoordinatorHost", coordinator)
    os.environ.setdefault("labgridPlace", fuego_place)
    with labgrid_acquire_release(fuego_place):
        yield


@pytest.fixture(scope="session")
def fuego_command(fuego_resource_lock: None, target: Target) -> CommandProtocol:
    """Return a CommandProtocol for the DUT.

    The Labgrid driver can be overridden with ``FUEGO_COMMAND_DRIVER`` (default:
    ``ShellDriver``). ``FUEGO_COMMAND_DRIVER_NAME`` selects a named driver and
    ``FUEGO_COMMAND_PROTOCOL_NAME`` selects a named CommandProtocol driver.
    """
    from common.com_helpers.driver_helpers import get_command_protocol

    driver_name = os.environ.get("FUEGO_COMMAND_DRIVER", "ShellDriver")
    driver_filter = os.environ.get("FUEGO_COMMAND_DRIVER_NAME")
    protocol_name = os.environ.get("FUEGO_COMMAND_PROTOCOL_NAME")
    if not driver_filter:
        return get_command_protocol(target, driver_name, protocol_name=protocol_name)

    driver = target.get_driver(driver_name, name=driver_filter)
    target.activate(driver)
    protocol_name = protocol_name or driver_filter
    command = target.get_driver("CommandProtocol", name=protocol_name)
    if not hasattr(command, "run"):
        msg = f"{driver_name} CommandProtocol does not provide 'run'"
        raise RuntimeError(msg)
    return command


@pytest.fixture(scope="session")
def fuego_runner(fuego_command: CommandProtocol) -> RemoteRunner:
    """Return a RemoteRunner bound to the DUT command protocol."""
    return RemoteRunner(fuego_command)


@pytest.fixture(scope="session")
def fuego_file_transfer(target: Target) -> Any | None:
    """Optionally return a FileTransferProtocol driver selected by environment."""
    driver_name = os.environ.get("FUEGO_FILE_TRANSFER_DRIVER")
    if not driver_name:
        return None
    driver_filter = os.environ.get("FUEGO_FILE_TRANSFER_DRIVER_NAME")
    if driver_filter:
        driver = target.get_driver(driver_name, name=driver_filter)
    else:
        driver = target.get_driver(driver_name)
    if driver is None:
        pytest.fail(f"Configured Fuego file-transfer driver not found: {driver_name}")
    target.activate(driver)
    return driver


@pytest.fixture(scope="session")
def fuego_deployer(
    fuego_command: CommandProtocol,
    fuego_file_transfer: Any | None,
) -> Deployer:
    """Return a Deployer bound to the DUT."""
    return Deployer(fuego_command, file_transfer=fuego_file_transfer)


@pytest.fixture(scope="session")
def fuego_toolchain() -> ToolchainEnvironment:
    """Load the SDK environment script from ``FUEGO_TOOLCHAIN_ENV``."""
    script = os.environ.get("FUEGO_TOOLCHAIN_ENV")
    if not script:
        pytest.skip("FUEGO_TOOLCHAIN_ENV is not set; skipping build test")
    return ToolchainEnvironment.from_environment()


@pytest.fixture(scope="session")
def fuego_manifest() -> dict[str, PackageSpec]:
    """Load the pinned package manifest."""
    manifest = os.environ.get("FUEGO_MANIFEST", str(DEFAULT_MANIFEST))
    return load_manifest(manifest)


@pytest.fixture(scope="session")
def fuego_source_cache() -> SourceCache:
    """Return the default source archive cache."""
    return SourceCache()


@pytest.fixture(scope="session")
def fuego_workdir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Return a session-scoped host build workspace."""
    return tmp_path_factory.mktemp("fuego")


@pytest.fixture(scope="session")
def fuego_build_factory(
    fuego_workdir: Path,
    fuego_source_cache: SourceCache,
):
    """Return a factory creating isolated BuildContext instances."""

    def factory(
        name: str,
        *,
        toolchain: ToolchainEnvironment | None = None,
        timeout: float = 3600.0,
    ) -> BuildContext:
        return BuildContext(
            workdir=fuego_workdir / name,
            toolchain=toolchain,
            source_cache=fuego_source_cache,
            timeout=timeout,
        )

    return factory
