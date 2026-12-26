# SPDX-License-Identifier: Apache-2.0
"""Source fetching, patching, and cross-compilation helpers for Fuego packages."""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import urllib.parse
import urllib.request
import zipfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fuego.helpers.manifest import PackageSpec
from fuego.helpers.toolchain import ToolchainEnvironment

_CHUNK_SIZE = 1024 * 1024
_GIT_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{40}$")


class BuildError(RuntimeError):
    """Raised when source fetching, extraction, patching, or building fails."""


@dataclass(frozen=True)
class BuildResult:
    """Result of a host build command."""

    command: str
    stdout: str
    stderr: str
    returncode: int

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def sha256_file(path: Path, *, chunk_size: int = _CHUNK_SIZE) -> str:
    """Calculate the SHA-256 digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(chunk_size):
            digest.update(chunk)
    return digest.hexdigest()


class SourceCache:
    """Download and cache pinned source archives."""

    def __init__(self, cache_dir: str | Path | None = None, *, timeout: float = 60.0) -> None:
        if cache_dir is None:
            env_dir = os.environ.get("FUEGO_SRC_CACHE")
            cache_dir = Path(env_dir) if env_dir else Path.home() / ".cache" / "fuego-src"
        self.cache_dir = Path(cache_dir)
        self.timeout = timeout

    def fetch(self, url: str, sha256: str, *, filename: str | None = None) -> Path:
        """Fetch ``url`` into the cache and verify ``sha256``."""
        expected = sha256.lower()
        if len(expected) != 64 or any(ch not in "0123456789abcdef" for ch in expected):
            raise BuildError(f"Invalid SHA-256 digest for {url}: {sha256!r}")
        name = filename or _filename_from_url(url)
        if not name or "/" in name or name in {".", ".."}:
            raise BuildError(f"Invalid source filename {name!r} for URL {url}")
        destination = self.cache_dir / name
        if destination.is_file():
            actual = sha256_file(destination)
            if actual == expected:
                return destination
            raise BuildError(
                f"Cached source {destination} has SHA-256 {actual}, expected {expected}"
            )

        self.cache_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.cache_dir, prefix=f".{name}.", delete=False) as tmp:
            temp_path = Path(tmp.name)
        try:
            digest = hashlib.sha256()
            with _open_source(url, self.timeout) as source, temp_path.open("wb") as target:
                while chunk := source.read(_CHUNK_SIZE):
                    target.write(chunk)
                    digest.update(chunk)
            actual = digest.hexdigest()
            if actual != expected:
                raise BuildError(
                    f"Downloaded source {url} has SHA-256 {actual}, expected {expected}"
                )
            os.replace(temp_path, destination)
        except BuildError:
            temp_path.unlink(missing_ok=True)
            raise
        except OSError as exc:
            temp_path.unlink(missing_ok=True)
            raise BuildError(f"Failed to fetch source from {url}: {exc}") from exc
        return destination

    def fetch_git(
        self,
        url: str,
        commit: str,
        *,
        ref: str | None = None,
    ) -> Path:
        """Clone, verify, and cache a pinned git commit."""
        if not isinstance(commit, str) or not _GIT_COMMIT_RE.match(commit):
            raise BuildError(f"Invalid git commit digest for {url}: {commit!r}")
        if not isinstance(url, str) or not url.strip() or url.startswith("-"):
            raise BuildError(f"Invalid git repository URL: {url!r}")
        if ref is not None and (
            not isinstance(ref, str)
            or not ref.strip()
            or ref.startswith("-")
            or any(char.isspace() for char in ref)
        ):
            raise BuildError(f"Invalid git ref {ref!r} for {url}")
        expected = commit.lower()
        parent = self.cache_dir / "git"
        cache_name = _git_cache_name(url, expected)
        destination = parent / cache_name
        if destination.exists():
            head = _git_rev_parse(destination, "HEAD^{commit}")
            if head != expected:
                raise BuildError(
                    f"Cached git source {destination} is at {head}, expected {expected}"
                )
            return destination

        parent.mkdir(parents=True, exist_ok=True)
        temp_root = Path(
            tempfile.mkdtemp(prefix=f".{cache_name}.", dir=parent)
        )
        checkout = temp_root / cache_name
        try:
            if ref is not None:
                _run_git(
                    [
                        "git",
                        "clone",
                        "--quiet",
                        "--depth",
                        "1",
                        "--branch",
                        ref,
                        "--no-checkout",
                        "--",
                        url,
                        str(checkout),
                    ],
                    timeout=self.timeout,
                )
                resolved = _git_rev_parse(checkout, "HEAD^{commit}")
                if resolved != expected:
                    raise BuildError(
                        f"Git ref {ref!r} for {url} resolves to {resolved}, "
                        f"expected {expected}"
                    )
            else:
                _run_git(
                    ["git", "init", "--quiet", str(checkout)],
                    timeout=self.timeout,
                )
                _run_git(
                    ["git", "-C", str(checkout), "remote", "add", "origin", url],
                    timeout=self.timeout,
                )
                _run_git(
                    [
                        "git",
                        "-C",
                        str(checkout),
                        "fetch",
                        "--quiet",
                        "--depth",
                        "1",
                        "origin",
                        expected,
                    ],
                    timeout=self.timeout,
                )
                resolved = _git_rev_parse(checkout, "FETCH_HEAD^{commit}")
                if resolved != expected:
                    raise BuildError(
                        f"Git repository {url} resolved to {resolved}, "
                        f"expected {expected}"
                    )
            _run_git(
                [
                    "git",
                    "-C",
                    str(checkout),
                    "checkout",
                    "--quiet",
                    "--detach",
                    expected,
                ],
                timeout=self.timeout,
            )
            head = _git_rev_parse(checkout, "HEAD^{commit}")
            if head != expected:
                raise BuildError(
                    f"Git checkout {checkout} is at {head}, expected {expected}"
                )
            _validate_git_checkout(checkout)
            try:
                checkout.rename(destination)
            except FileExistsError:
                head = _git_rev_parse(destination, "HEAD^{commit}")
                if head != expected:
                    raise BuildError(
                        f"Cached git source {destination} is at {head}, "
                        f"expected {expected}"
                    ) from None
            return destination
        except OSError as exc:
            raise BuildError(f"Failed to fetch git source {url}: {exc}") from exc
        finally:
            if temp_root.exists():
                shutil.rmtree(temp_root)


def _git_cache_name(url: str, commit: str) -> str:
    base = (_filename_from_url(url) or "repo").removesuffix(".git")
    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "repo"
    url_hash = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
    return f"{sanitized}-{url_hash}-{commit}"


def _run_git(args: Sequence[str], *, timeout: float) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    try:
        completed = subprocess.run(
            [str(arg) for arg in args],
            capture_output=True,
            text=True,
            timeout=max(timeout, 300.0),
            env=env,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BuildError(f"Git command failed to run: {' '.join(args)}: {exc}") from exc
    if completed.returncode != 0:
        raise BuildError(
            f"Git command failed with exit code {completed.returncode}: "
            f"{' '.join(args)}\nstdout:\n{completed.stdout}\nstderr:\n{completed.stderr}"
        )
    return completed


def _git_rev_parse(repository: Path, revision: str) -> str:
    try:
        completed = _run_git(
            ["git", "-C", str(repository), "rev-parse", revision],
            timeout=60.0,
        )
    except BuildError as exc:
        raise BuildError(
            f"Git repository {repository} is invalid or missing revision {revision!r}"
        ) from exc
    return completed.stdout.strip()


def _validate_git_checkout(checkout: Path) -> None:
    root = checkout.resolve()
    for directory, dirnames, filenames in os.walk(checkout, followlinks=False):
        if ".git" in dirnames:
            dirnames.remove(".git")
        for name in (*dirnames, *filenames):
            entry = Path(directory) / name
            if not entry.is_symlink():
                continue
            target = entry.resolve()
            if not _is_within(target, root):
                relative = entry.relative_to(checkout)
                raise BuildError(
                    f"Git checkout symlink escapes destination: {relative!r}"
                )


def _filename_from_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    return Path(parsed.path).name


def _open_source(url: str, timeout: float) -> Any:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme == "file":
        local_path = Path(urllib.parse.unquote(parsed.path))
        if not local_path.is_file():
            raise BuildError(f"Local source does not exist: {url}")
        return local_path.open("rb")
    if parsed.scheme in ("", "path") and Path(url).is_file():
        return Path(url).open("rb")
    return urllib.request.urlopen(url, timeout=timeout)


def extract_archive(archive: str | Path, destination: str | Path, *, strip_root: bool = False) -> Path:
    """Safely extract a tar or zip archive into ``destination``."""
    archive_path = Path(archive)
    dest = Path(destination)
    if not archive_path.is_file():
        raise BuildError(f"Archive does not exist: {archive_path}")
    dest.mkdir(parents=True, exist_ok=True)
    lower_name = archive_path.name.lower()
    try:
        if lower_name.endswith((".zip",)):
            _extract_zip(archive_path, dest)
        else:
            _extract_tar(archive_path, dest)
    except (tarfile.TarError, zipfile.BadZipFile, OSError) as exc:
        raise BuildError(f"Failed to extract archive {archive_path}: {exc}") from exc
    if strip_root:
        return find_source_root(dest)
    return dest


def find_source_root(directory: str | Path) -> Path:
    """Return the only top-level directory if an archive had one."""
    root = Path(directory)
    entries = list(root.iterdir())
    if len(entries) == 1 and entries[0].is_dir():
        return entries[0]
    return root


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _check_archive_member(name: str, destination: Path, root: Path) -> Path:
    if not name or Path(name).is_absolute():
        raise BuildError(f"Unsafe archive member path: {name!r}")
    target = (destination / name).resolve()
    if not _is_within(target, root):
        raise BuildError(f"Archive member escapes destination: {name!r}")
    return target


def _extract_tar(archive: Path, destination: Path) -> None:
    root = destination.resolve()
    with tarfile.open(archive, mode="r:*") as tar:
        for member in tar.getmembers():
            member_path = _check_archive_member(member.name, destination, root)
            if member.issym():
                link_parent = member_path.parent
                link_target = (link_parent / member.linkname).resolve()
                if not _is_within(link_target, root):
                    raise BuildError(f"Archive symlink escapes destination: {member.name!r}")
            elif member.islnk():
                link_target = (destination / member.linkname).resolve()
                if not _is_within(link_target, root):
                    raise BuildError(f"Archive hardlink escapes destination: {member.name!r}")
        if hasattr(tarfile, "data_filter"):
            tar.extractall(destination, filter="data")
        else:
            tar.extractall(destination)


def _extract_zip(archive: Path, destination: Path) -> None:
    root = destination.resolve()
    with zipfile.ZipFile(archive) as zf:
        for info in zf.infolist():
            _check_archive_member(info.filename, destination, root)
        zf.extractall(destination)


def apply_patch(source_dir: str | Path, patch_path: str | Path, *, strip: int = 1) -> BuildResult:
    """Apply a unified diff patch to ``source_dir``."""
    source = Path(source_dir)
    patch = Path(patch_path)
    if not source.is_dir():
        raise BuildError(f"Source directory does not exist: {source}")
    if not patch.is_file():
        raise BuildError(f"Patch file does not exist: {patch}")
    command = ["patch", f"-p{strip}", "--batch", "--forward", "-i", str(patch.resolve())]
    completed = subprocess.run(
        command,
        cwd=source,
        capture_output=True,
        text=True,
        check=False,
    )
    result = BuildResult(
        command=" ".join(command),
        stdout=completed.stdout,
        stderr=completed.stderr,
        returncode=completed.returncode,
    )
    if completed.returncode != 0:
        raise BuildError(
            f"Failed to apply patch {patch} (strip={strip}) in {source}:\n"
            f"{completed.stdout}\n{completed.stderr}"
        )
    return result


@dataclass
class BuildContext:
    """Host-side build workspace for a single package."""

    workdir: Path
    toolchain: ToolchainEnvironment | None = None
    source_cache: SourceCache | None = None
    timeout: float = 3600.0
    source_dir: Path | None = None
    results: list[BuildResult] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.workdir = Path(self.workdir)
        self.workdir.mkdir(parents=True, exist_ok=True)
        if self.source_cache is None:
            self.source_cache = SourceCache()

    def prepare(
        self,
        package: PackageSpec,
        *,
        patch_root: str | Path | None = None,
        source_dir: str | Path | None = None,
    ) -> Path:
        """Fetch, extract, and patch source for ``package``."""
        if package.build_system == "none" or not package.url:
            raise BuildError(
                f"Package {package.name!r} (build_system={package.build_system!r}) has no source"
            )
        target_root = Path(source_dir) if source_dir is not None else self.workdir / "src"
        if target_root.exists():
            shutil.rmtree(target_root)
        if package.source_type == "git":
            if not package.git_commit:
                raise BuildError(
                    f"Package {package.name!r}: git source requires git_commit"
                )
            repository = self.source_cache.fetch_git(
                package.url,
                package.git_commit,
                ref=package.git_ref,
            )
            shutil.copytree(repository, target_root, symlinks=True)
            source_root = target_root
        else:
            if not package.sha256:
                raise BuildError(
                    f"Package {package.name!r} (build_system={package.build_system!r}) has no source"
                )
            archive = self.source_cache.fetch(package.url, package.sha256)
            target_root.mkdir(parents=True, exist_ok=True)
            if package.source_type == "file":
                source_root = target_root
                source_name = str(package.metadata.get("source_filename", archive.name))
                if Path(source_name).name != source_name or source_name in {"", ".", ".."}:
                    raise BuildError(
                        f"Package {package.name!r}: invalid source_filename {source_name!r}"
                    )
                shutil.copy2(archive, source_root / source_name)
            else:
                source_root = extract_archive(archive, target_root, strip_root=True)
        if package.patches:
            if patch_root is None:
                root = None
            else:
                root = Path(patch_root)
            for patch in package.patches:
                patch_path = patch.resolve(root) if root is not None else Path(patch.path)
                if not patch_path.is_absolute():
                    raise BuildError(
                        f"Package {package.name!r}: relative patch {patch.path!r} requires patch_root"
                    )
                self.results.append(apply_patch(source_root, patch_path, strip=patch.strip))
        self.source_dir = source_root
        return source_root

    def _environment(self, extra_env: Mapping[str, str] | None = None) -> dict[str, str]:
        if self.toolchain is not None:
            env = self.toolchain.environment.copy()
        else:
            env = os.environ.copy()
        if extra_env:
            env.update({str(key): str(value) for key, value in extra_env.items()})
        return env

    def run(
        self,
        command: str | Sequence[str],
        *,
        cwd: str | Path | None = None,
        timeout: float | None = None,
        check: bool = True,
        env: Mapping[str, str] | None = None,
    ) -> BuildResult:
        """Run a host build command inside the toolchain environment."""
        working_dir = Path(cwd) if cwd is not None else (self.source_dir or self.workdir)
        if isinstance(command, str):
            command_text = command
            args = ["bash", "--noprofile", "--norc", "-c", command]
        else:
            args = [str(part) for part in command]
            command_text = " ".join(args)
        effective_timeout = self.timeout if timeout is None else timeout
        try:
            completed = subprocess.run(
                args,
                cwd=working_dir,
                env=self._environment(env),
                capture_output=True,
                text=True,
                timeout=effective_timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise BuildError(f"Build command failed to run: {command_text}: {exc}") from exc
        result = BuildResult(
            command=command_text,
            stdout=completed.stdout,
            stderr=completed.stderr,
            returncode=completed.returncode,
        )
        self.results.append(result)
        if check and result.returncode != 0:
            raise BuildError(
                f"Build command failed with exit code {result.returncode}: {command_text}\n"
                f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
            )
        return result

    def configure(
        self,
        args: Sequence[str] = (),
        *,
        cwd: str | Path | None = None,
        host: str | None = None,
        timeout: float | None = None,
    ) -> BuildResult:
        """Run ``./configure`` with an optional cross host triple."""
        working_dir = Path(cwd) if cwd is not None else (self.source_dir or self.workdir)
        if not (working_dir / "configure").is_file():
            raise BuildError(f"No configure script found in {working_dir}")
        command = ["./configure"]
        if host is None and self.toolchain is not None:
            host = self.toolchain.dump_machine()
        if host:
            command.extend(["--host", host])
        command.extend(str(arg) for arg in args)
        return self.run(command, cwd=working_dir, timeout=timeout)

    def make(
        self,
        args: Sequence[str] = (),
        *,
        jobs: int | None = None,
        cwd: str | Path | None = None,
        timeout: float | None = None,
    ) -> BuildResult:
        """Run GNU make in the source directory."""
        working_dir = Path(cwd) if cwd is not None else (self.source_dir or self.workdir)
        if jobs is None:
            jobs_env = os.environ.get("FUEGO_BUILD_JOBS")
            jobs = int(jobs_env) if jobs_env else (os.cpu_count() or 1)
        command: list[str] = ["make"]
        if jobs > 0:
            command.append(f"-j{jobs}")
        command.extend(str(arg) for arg in args)
        return self.run(command, cwd=working_dir, timeout=timeout)

    def cmake(
        self,
        *,
        source_dir: str | Path | None = None,
        build_dir: str | Path | None = None,
        configure_args: Sequence[str] = (),
        build_args: Sequence[str] = (),
        jobs: int | None = None,
        toolchain_file: str | None = None,
        timeout: float | None = None,
    ) -> BuildResult:
        """Configure and build a CMake project."""
        source = Path(source_dir) if source_dir is not None else (self.source_dir or self.workdir)
        build = Path(build_dir) if build_dir is not None else self.workdir / "build"
        build.mkdir(parents=True, exist_ok=True)
        configure_cmd = ["cmake", "-S", str(source), "-B", str(build)]
        if toolchain_file is None and self.toolchain is not None:
            toolchain_file = self.toolchain.get("CMAKE_TOOLCHAIN_FILE")
        if toolchain_file:
            configure_cmd.append(f"-DCMAKE_TOOLCHAIN_FILE={toolchain_file}")
        if self.toolchain is not None and not any(
            str(arg).startswith("-DCMAKE_SYSROOT") for arg in configure_args
        ):
            sysroot = (
                self.toolchain.get("OECORE_TARGET_SYSROOT")
                or self.toolchain.get("SDKTARGETSYSROOT")
                or self.toolchain.get("STAGING_DIR")
            )
            if sysroot:
                configure_cmd.append(f"-DCMAKE_SYSROOT={sysroot}")
        configure_cmd.extend(str(arg) for arg in configure_args)
        self.run(configure_cmd, cwd=build, timeout=timeout)
        if jobs is None:
            jobs_env = os.environ.get("FUEGO_BUILD_JOBS")
            jobs = int(jobs_env) if jobs_env else (os.cpu_count() or 1)
        build_cmd = ["cmake", "--build", str(build)]
        if jobs > 0:
            build_cmd.extend(["--parallel", str(jobs)])
        if build_args:
            build_cmd.append("--")
            build_cmd.extend(str(arg) for arg in build_args)
        return self.run(build_cmd, cwd=build, timeout=timeout)

    def stage_files(
        self,
        files: Iterable[str | Path],
        destination: str | Path,
        *,
        base_dir: str | Path | None = None,
    ) -> list[Path]:
        """Copy build artifacts into a staging directory, preserving permissions."""
        base = Path(base_dir) if base_dir is not None else (self.source_dir or self.workdir)
        dest = Path(destination)
        dest.mkdir(parents=True, exist_ok=True)
        staged: list[Path] = []
        for item in files:
            source = Path(item)
            if not source.is_absolute():
                source = base / source
            if not source.exists():
                raise BuildError(f"Build artifact does not exist: {source}")
            target = dest / source.name
            if source.is_dir():
                if target.exists():
                    shutil.rmtree(target)
                shutil.copytree(source, target, symlinks=True)
            else:
                shutil.copy2(source, target)
            staged.append(target)
        return staged
