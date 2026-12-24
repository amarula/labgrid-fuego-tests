"""Deploy host build artifacts and test data to the DUT."""
from __future__ import annotations

import base64
import io
import shlex
import stat
import tarfile
import tempfile
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

from fuego.helpers.run import RemoteRunner


class DeployError(RuntimeError):
    """Raised when a deployment operation fails."""


class Deployer:
    """Copy files and directories to the DUT through CommandProtocol and/or FileTransferProtocol."""

    def __init__(
        self,
        command: Any,
        file_transfer: Any | None = None,
        *,
        timeout: float = 120.0,
        chunk_size: int = 1024,
    ) -> None:
        self.runner = RemoteRunner(command, default_timeout=timeout)
        self.file_transfer = file_transfer
        self.chunk_size = chunk_size

    def mkdir(self, remote_dir: str | Path) -> None:
        self.runner.mkdir(str(remote_dir))

    def remove(self, remote_path: str | Path) -> None:
        self.runner.remove(str(remote_path))

    def exists(self, remote_path: str | Path) -> bool:
        return self.runner.exists(str(remote_path))

    def _upload_bytes(self, data: bytes, remote_path: str) -> None:
        if self.file_transfer is not None:
            parent = str(PurePosixPath(remote_path).parent)
            if parent not in ("", "."):
                self.runner.mkdir(parent)
            with tempfile.NamedTemporaryFile(delete=False) as handle:
                handle.write(data)
                temp_path = Path(handle.name)
            try:
                self.file_transfer.put(str(temp_path), remote_path)
            finally:
                temp_path.unlink(missing_ok=True)
            return

        if not data:
            self.runner.run_check(f": > {shlex.quote(remote_path)}")
            return

        parent = str(PurePosixPath(remote_path).parent)
        if parent not in ("", "."):
            self.runner.mkdir(parent)
        temp_path = f"{remote_path}.fuego-upload"
        self.runner.run_check(f": > {shlex.quote(temp_path)}")
        for offset in range(0, len(data), self.chunk_size):
            chunk = base64.b64encode(data[offset:offset + self.chunk_size]).decode("ascii")
            self.runner.run_check(
                f"printf '%s' {shlex.quote(chunk)} | base64 -d >> {shlex.quote(temp_path)}",
                timeout=60.0,
            )
        self.runner.run_check(f"mv {shlex.quote(temp_path)} {shlex.quote(remote_path)}")

    def put_file(self, local_path: str | Path, remote_path: str | Path) -> Path:
        """Copy one host file to ``remote_path`` on the DUT."""
        local = Path(local_path)
        if not local.is_file():
            raise DeployError(f"Local file does not exist: {local}")
        remote = str(remote_path)
        self._upload_bytes(local.read_bytes(), remote)
        if self.file_transfer is None:
            mode = stat.S_IMODE(local.stat().st_mode)
            self.runner.run_check(f"chmod {mode:o} {shlex.quote(remote)}")
        return local

    def put_directory(self, local_dir: str | Path, remote_dir: str | Path) -> Path:
        """Copy the contents of ``local_dir`` into ``remote_dir`` on the DUT."""
        local = Path(local_dir)
        if not local.is_dir():
            raise DeployError(f"Local directory does not exist: {local}")
        remote = str(remote_dir)
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as archive:
            for entry in sorted(local.iterdir()):
                archive.add(entry, arcname=entry.name)
        archive_path = f"{remote.rstrip('/')}.fuego-upload.tar.gz"
        self._upload_bytes(buffer.getvalue(), archive_path)
        self.runner.mkdir(remote)
        self.runner.run_check(
            f"tar -xzf {shlex.quote(archive_path)} -C {shlex.quote(remote)} && "
            f"rm -f {shlex.quote(archive_path)}",
            timeout=120.0,
        )
        return local

    def put(self, local_path: str | Path, remote_path: str | Path) -> Path:
        """Copy a file or directory to the DUT."""
        local = Path(local_path)
        if local.is_dir():
            return self.put_directory(local, remote_path)
        return self.put_file(local, remote_path)

    def deploy_files(self, files: Mapping[str | Path, str | Path]) -> list[str]:
        """Copy a mapping of ``local path -> remote path`` entries to the DUT."""
        deployed = []
        for local_path, remote_path in files.items():
            self.put(local_path, remote_path)
            deployed.append(str(remote_path))
        return deployed

    def cleanup(self, remote_path: str | Path) -> None:
        """Remove a file or directory deployed on the DUT."""
        self.remove(remote_path)
