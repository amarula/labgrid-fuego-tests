# SPDX-License-Identifier: Apache-2.0
"""Unit tests for toolchain environment loading."""
from __future__ import annotations

import os
from pathlib import Path

import pytest

from fuego.helpers.toolchain import (
    ToolchainEnvironment,
    ToolchainError,
    _parse_nul_environment,
)


def _write_executable(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    path.chmod(0o755)
    return path


def _make_fake_sdk(tmp_path: Path, machine: str = "aarch64-buildroot-linux-gnu") -> Path:
    bin_dir = tmp_path / "sdk" / "bin"
    bin_dir.mkdir(parents=True)
    compiler = _write_executable(
        bin_dir / "fake-aarch64-gcc",
        "#!/bin/sh\n"
        'if [ "$1" = "-dumpmachine" ]; then\n'
        f"    echo {machine}\n"
        "else\n"
        '    echo "fake cross gcc 1.0"\n'
        "fi\n",
    )
    script = tmp_path / "sdk" / "environment-setup"
    script.write_text(
        f'export PATH="{bin_dir}:$PATH"\n'
        f'export CC="{compiler}"\n'
        'export CFLAGS="-O2 -DFUEGO_TEST"\n'
        'export ARCH=arm64\n'
        'echo "sdk environment loaded"\n',
        encoding="utf-8",
    )
    return script


def test_from_script_sources_environment(tmp_path: Path) -> None:
    script = _make_fake_sdk(tmp_path)
    toolchain = ToolchainEnvironment.from_script(
        script,
        provider="buildroot",
        expected_arch="aarch64",
    )

    assert toolchain.provider == "buildroot"
    assert toolchain["CFLAGS"] == "-O2 -DFUEGO_TEST"
    assert toolchain["ARCH"] == "arm64"
    assert toolchain.dump_machine() == "aarch64-buildroot-linux-gnu"
    assert toolchain.require("CC").endswith("fake-aarch64-gcc")


def test_from_script_does_not_leak_host_variables(tmp_path: Path) -> None:
    script = _make_fake_sdk(tmp_path)
    base_env = {
        "PATH": os.environ["PATH"],
        "HOME": str(tmp_path),
        "CFLAGS": "-DHOST_SHOULD_NOT_LEAK",
    }
    toolchain = ToolchainEnvironment.from_script(
        script,
        base_environment=base_env,
        validate=False,
    )

    assert toolchain["CFLAGS"] == "-O2 -DFUEGO_TEST"


def test_run_uses_captured_environment(tmp_path: Path) -> None:
    script = _make_fake_sdk(tmp_path)
    toolchain = ToolchainEnvironment.from_script(script, expected_arch="aarch64")

    result = toolchain.run('printf "%s|%s" "$CC" "$CFLAGS"')

    assert result.returncode == 0
    assert result.stdout.strip().endswith("|-O2 -DFUEGO_TEST")


def test_run_failure_raises(tmp_path: Path) -> None:
    script = _make_fake_sdk(tmp_path)
    toolchain = ToolchainEnvironment.from_script(script, expected_arch="aarch64")

    with pytest.raises(ToolchainError, match="exit code 7"):
        toolchain.run("exit 7")


def test_missing_script_raises(tmp_path: Path) -> None:
    with pytest.raises(ToolchainError, match="not found"):
        ToolchainEnvironment.from_script(tmp_path / "missing")


def test_missing_compiler_raises(tmp_path: Path) -> None:
    script = tmp_path / "environment-setup"
    script.write_text("export FOO=bar\n", encoding="utf-8")

    with pytest.raises(ToolchainError, match="CC or CROSS_COMPILE"):
        ToolchainEnvironment.from_script(script)


def test_wrong_architecture_raises(tmp_path: Path) -> None:
    script = _make_fake_sdk(tmp_path, machine="x86_64-pc-linux-gnu")

    with pytest.raises(ToolchainError, match="expected 'aarch64'"):
        ToolchainEnvironment.from_script(script, expected_arch="aarch64")


def test_from_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    script = _make_fake_sdk(tmp_path)
    monkeypatch.setenv("FUEGO_TOOLCHAIN_ENV", str(script))
    monkeypatch.setenv("FUEGO_TOOLCHAIN_PROVIDER", "yocto")
    monkeypatch.setenv("FUEGO_TARGET_ARCH", "aarch64")

    toolchain = ToolchainEnvironment.from_environment()

    assert toolchain.provider == "yocto"
    assert toolchain.dump_machine() == "aarch64-buildroot-linux-gnu"


def test_from_environment_missing_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("FUEGO_TOOLCHAIN_ENV", raising=False)
    with pytest.raises(ToolchainError, match="FUEGO_TOOLCHAIN_ENV"):
        ToolchainEnvironment.from_environment()


def test_parse_nul_environment_handles_values_with_equals() -> None:
    parsed = _parse_nul_environment(b"CC=cc\x00KEY=A=B=C\x00PATH=/bin\x00")
    assert parsed == {"CC": "cc", "KEY": "A=B=C", "PATH": "/bin"}
