# SPDX-License-Identifier: Apache-2.0
"""Unit tests for DUT deployment helpers."""
from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from fuego.helpers.deploy import Deployer
from fuego.helpers.run import CommandExecutionError


class LocalShellCommand:
    """Minimal CommandProtocol implementation running commands on the host."""

    def run(self, cmd: str, timeout: float | None = 30.0, codec: str | None = "utf-8",
            decodeerrors: str | None = "strict"):
        completed = subprocess.run(
            ["bash", "-c", cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
        return completed.stdout.splitlines(), completed.stderr.splitlines(), completed.returncode


class FailingShellCommand(LocalShellCommand):
    """Local command protocol that fails on a selected command occurrence."""

    def __init__(self, needle: str, occurrence: int = 1) -> None:
        self.needle = needle
        self.occurrence = occurrence
        self.matches = 0

    def run(
        self,
        cmd: str,
        timeout: float | None = 30.0,
        codec: str | None = "utf-8",
        decodeerrors: str | None = "strict",
    ):
        if self.needle in cmd:
            self.matches += 1
            if self.matches == self.occurrence:
                return [], [f"injected failure: {self.needle}"], 1
        return super().run(cmd, timeout, codec, decodeerrors)


class RecordingTransfer:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def put(self, local_path: str, remote_path: str) -> None:
        self.calls.append((local_path, remote_path))
        destination = Path(remote_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(local_path, destination)


class FailingTransfer(RecordingTransfer):
    """Transfer that leaves a partial remote file before failing."""

    def put(self, local_path: str, remote_path: str) -> None:
        super().put(local_path, remote_path)
        raise RuntimeError("injected transfer failure")


def test_put_file_and_cleanup(tmp_path: Path) -> None:
    local = tmp_path / "binary"
    local.write_bytes(b"0123456789abcdef" * 8)
    local.chmod(0o755)
    remote = tmp_path / "remote" / "bin" / "binary"

    deployer = Deployer(LocalShellCommand(), chunk_size=8)
    deployer.put_file(local, remote)

    assert remote.read_bytes() == local.read_bytes()
    assert os.access(remote, os.X_OK)
    assert deployer.exists(remote)
    deployer.cleanup(remote)
    assert not remote.exists()


def test_put_directory(tmp_path: Path) -> None:
    local_dir = tmp_path / "tree"
    (local_dir / "sub").mkdir(parents=True)
    (local_dir / "file.txt").write_text("hello", encoding="utf-8")
    (local_dir / "sub" / "run.sh").write_text("#!/bin/sh\n", encoding="utf-8")
    (local_dir / "sub" / "run.sh").chmod(0o755)
    remote_dir = tmp_path / "remote" / "fuego.test"

    deployer = Deployer(LocalShellCommand())
    deployer.put(local_dir, remote_dir)

    assert (remote_dir / "file.txt").read_text() == "hello"
    assert os.access(remote_dir / "sub" / "run.sh", os.X_OK)
    deployer.cleanup(remote_dir)
    assert not remote_dir.exists()


def test_put_uses_file_transfer_when_available(tmp_path: Path) -> None:
    local = tmp_path / "artifact"
    local.write_text("payload\n", encoding="utf-8")
    remote = tmp_path / "remote" / "artifact"
    transfer = RecordingTransfer()

    deployer = Deployer(LocalShellCommand(), file_transfer=transfer)
    deployer.put_file(local, remote)

    assert transfer.calls
    assert remote.read_text() == "payload\n"
    assert transfer.calls[0][1] == str(remote)


def test_deploy_files_mapping(tmp_path: Path) -> None:
    one = tmp_path / "one"
    two = tmp_path / "two"
    one.write_text("1", encoding="utf-8")
    two.write_text("2", encoding="utf-8")
    remote_one = tmp_path / "remote" / "one"
    remote_two = tmp_path / "remote" / "two"

    deployer = Deployer(LocalShellCommand())
    deployed = deployer.deploy_files({one: remote_one, two: remote_two})

    assert deployed == [str(remote_one), str(remote_two)]
    assert remote_one.read_text() == "1"
    assert remote_two.read_text() == "2"


def test_put_file_chunk_failure_removes_partial_upload(tmp_path: Path) -> None:
    local = tmp_path / "binary"
    local.write_bytes(b"0123456789abcdef" * 4)
    remote = tmp_path / "remote" / "binary"
    command = FailingShellCommand("base64 -d", occurrence=2)

    deployer = Deployer(command, chunk_size=8)
    with pytest.raises(CommandExecutionError):
        deployer.put_file(local, remote)

    assert not remote.exists()
    assert not Path(f"{remote}.fuego-upload").exists()


def test_put_file_chmod_failure_removes_remote_file(tmp_path: Path) -> None:
    local = tmp_path / "binary"
    local.write_text("payload", encoding="utf-8")
    remote = tmp_path / "remote" / "binary"

    deployer = Deployer(FailingShellCommand("chmod "))
    with pytest.raises(CommandExecutionError):
        deployer.put_file(local, remote)

    assert not remote.exists()


def test_put_file_transfer_failure_removes_remote_file(tmp_path: Path) -> None:
    local = tmp_path / "artifact"
    local.write_text("payload", encoding="utf-8")
    remote = tmp_path / "remote" / "artifact"

    deployer = Deployer(LocalShellCommand(), file_transfer=FailingTransfer())
    with pytest.raises(RuntimeError, match="injected transfer failure"):
        deployer.put_file(local, remote)

    assert not remote.exists()


def test_put_directory_failure_removes_archive(tmp_path: Path) -> None:
    local_dir = tmp_path / "tree"
    local_dir.mkdir()
    (local_dir / "file.txt").write_text("hello", encoding="utf-8")
    remote_dir = tmp_path / "remote" / "fuego.test"
    archive = Path(f"{remote_dir}.fuego-upload.tar.gz")

    deployer = Deployer(FailingShellCommand("tar -xzf"))
    with pytest.raises(CommandExecutionError):
        deployer.put_directory(local_dir, remote_dir)

    assert not archive.exists()
