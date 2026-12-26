# SPDX-License-Identifier: Apache-2.0
"""Read-only OP-TEE security and optional xtest framework checks."""
from __future__ import annotations

import os
from typing import Any

import pytest

from fuego.helpers.optee import (
    OPTEE_DEVICE_NODES,
    find_process_names,
    parse_char_devices,
    read_optee_node_modes,
    read_process_names,
    xtest_arguments,
    xtest_command,
)
from fuego.helpers.run import RemoteRunner
from fuego.helpers.security import (
    mode_has_world_access,
    read_remote_text,
    record_and_expect,
)

pytestmark = pytest.mark.security


def _optee_devices(runner: RemoteRunner) -> dict[str, str]:
    probe = runner.run("command -v ls >/dev/null 2>&1", timeout=15.0)
    if not probe.ok:
        pytest.skip("ls is not available on the DUT")
    return read_optee_node_modes(runner)


def test_optee_devices(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Check OP-TEE device nodes and their permissions."""
    modes = _optee_devices(fuego_runner)
    present = [node for node in OPTEE_DEVICE_NODES if node in modes]
    record_property(
        "security.optee.device_nodes",
        ",".join(present) if present else "none",
    )
    for node in OPTEE_DEVICE_NODES:
        name = node.rsplit("/", 1)[-1]
        mode = modes.get(node)
        if mode is None:
            record_property(f"security.optee.{name}_mode", "absent")
            continue
        record_property(f"security.optee.{name}_mode", mode)
        assert not mode_has_world_access(mode), (
            f"{node} has world permissions: {mode}"
        )
    if not present:
        pytest.skip("OP-TEE device nodes are not present on the DUT")


def test_optee_driver(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Check the OP-TEE character-device registration and sysfs class."""
    text = read_remote_text(fuego_runner, "/proc/devices")
    if text is None:
        pytest.skip("/proc/devices is not available on the DUT")
    devices = parse_char_devices(text)
    major = devices.get("tee")
    sysfs_class = fuego_runner.exists("/sys/class/tee")
    sysfs_tee0 = fuego_runner.exists("/sys/class/tee/tee0")
    record_and_expect(
        record_property,
        "optee.char_major",
        major or "absent",
        env_var="FUEGO_SECURITY_EXPECT_OPTEE_CHAR_MAJOR",
    )
    record_property("security.optee.sysfs_class", "1" if sysfs_class else "0")
    record_property("security.optee.sysfs_tee0", "1" if sysfs_tee0 else "0")
    if major is None and not sysfs_class:
        pytest.skip("OP-TEE driver is not exposed on the DUT")
    if major is not None:
        assert major.isdigit()


def test_optee_supplicant(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Check whether tee-supplicant is running or installed."""
    modes = _optee_devices(fuego_runner)
    if not any(node in modes for node in OPTEE_DEVICE_NODES):
        pytest.skip("OP-TEE device nodes are not present on the DUT")
    processes = read_process_names(fuego_runner)
    matches = find_process_names(processes)
    binary = fuego_runner.run(
        "command -v tee-supplicant >/dev/null 2>&1",
        timeout=15.0,
    )
    record_property("security.optee.supplicant_processes", len(matches))
    record_property(
        "security.optee.supplicant_binary",
        "1" if binary.ok else "0",
    )
    record_property(
        "security.optee.supplicant_running",
        "1" if matches else "0",
    )
    record_and_expect(
        record_property,
        "optee.supplicant_available",
        "1" if (matches or binary.ok) else "0",
        env_var="FUEGO_SECURITY_EXPECT_OPTEE_SUPPLICANT",
    )
    assert matches or binary.ok, (
        "OP-TEE devices are present but tee-supplicant is neither "
        "running nor installed"
    )


def test_optee_xtest_availability(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Check for xtest and record its version or help status."""
    probe = fuego_runner.run(
        "command -v xtest >/dev/null 2>&1",
        timeout=15.0,
    )
    if not probe.ok:
        pytest.skip("xtest is not installed on the DUT")
    version = fuego_runner.run("xtest --version", timeout=30.0)
    if version.ok and version.output.strip():
        record_property(
            "security.optee.xtest_version",
            version.stdout_text.strip().splitlines()[0],
        )
    else:
        help_result = fuego_runner.run("xtest -h", timeout=30.0)
        if (
            not help_result.ok
            and "Usage: xtest" not in help_result.output
        ):
            raise AssertionError(
                "xtest is installed but version and help probes failed: "
                f"{help_result.output}"
            )
        record_property("security.optee.xtest_version", "unknown")
        record_property(
            "security.optee.xtest_help_lines",
            len(help_result.output.splitlines()),
        )
    record_property("security.optee.xtest_available", "1")


def test_optee_xtest_suite(
    fuego_runner: RemoteRunner,
    record_property: Any,
) -> None:
    """Optionally run xtest suites when explicitly enabled."""
    if os.environ.get("FUEGO_OPTEE_XTEST", "").strip().lower() not in {
        "1",
        "true",
        "yes",
        "on",
    }:
        pytest.skip("set FUEGO_OPTEE_XTEST=1 to run xtest suites")
    probe = fuego_runner.run(
        "command -v xtest >/dev/null 2>&1",
        timeout=15.0,
    )
    if not probe.ok:
        pytest.skip("xtest is not installed on the DUT")
    args = xtest_arguments(os.environ.get("FUEGO_OPTEE_XTEST_ARGS", ""))
    timeout = float(os.environ.get("FUEGO_OPTEE_XTEST_TIMEOUT", "600"))
    command = xtest_command(args)
    result = fuego_runner.run(command, timeout=timeout)
    record_property("security.optee.xtest_command", command)
    record_property("security.optee.xtest_returncode", result.returncode)
    record_property(
        "security.optee.xtest_output_lines",
        len(result.output.splitlines()),
    )
    assert result.ok, f"xtest failed with exit code {result.returncode}:\n{result.output}"
