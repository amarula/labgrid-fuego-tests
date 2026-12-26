# SPDX-License-Identifier: Apache-2.0
"""Unit tests for source fetching, extraction, patching, and building."""
from __future__ import annotations

import hashlib
import io
import os
import subprocess
import tarfile
import zipfile
from pathlib import Path

import pytest

from fuego.helpers.build import (
    BuildContext,
    BuildError,
    SourceCache,
    apply_patch,
    extract_archive,
    sha256_file,
)
from fuego.helpers.manifest import PackageSpec, PatchSpec
from fuego.helpers.toolchain import ToolchainEnvironment


def _create_tar(path: Path, files: dict[str, bytes], *, name: str = "demo-1.0") -> Path:
    with tarfile.open(path, "w:gz") as archive:
        for relative, content in files.items():
            data = tarfile.TarInfo(f"{name}/{relative}")
            data.size = len(content)
            data.mode = 0o755
            archive.addfile(data, io.BytesIO(content))
    return path


def _create_bad_tar(path: Path) -> Path:
    with tarfile.open(path, "w:gz") as archive:
        data = tarfile.TarInfo("../escape.txt")
        content = b"bad"
        data.size = len(content)
        archive.addfile(data, io.BytesIO(content))
    return path


def _run_git(cwd: Path, *args: str) -> str:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Fuego Test",
            "GIT_AUTHOR_EMAIL": "fuego@example.org",
            "GIT_COMMITTER_NAME": "Fuego Test",
            "GIT_COMMITTER_EMAIL": "fuego@example.org",
        }
    )
    completed = subprocess.run(
        ["git", *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    return completed.stdout.strip()


def _create_git_repo(tmp_path: Path, *, symlink_escape: bool = False) -> tuple[Path, str]:
    repo = tmp_path / "upstream"
    repo.mkdir()
    _run_git(repo, "init", "--quiet")
    (repo / "hello.txt").write_text("old\n", encoding="utf-8")
    script = repo / "run.sh"
    script.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    script.chmod(0o755)
    if symlink_escape:
        (repo / "escape").symlink_to("/etc/passwd")
    _run_git(repo, "add", ".")
    _run_git(repo, "commit", "--quiet", "-m", "initial")
    commit = _run_git(repo, "rev-parse", "HEAD")
    _run_git(repo, "tag", "-a", "v1.0", "-m", "release 1.0")
    return repo, commit


def _fake_toolchain(tmp_path: Path) -> ToolchainEnvironment:
    bin_dir = tmp_path / "sdk-bin"
    bin_dir.mkdir()
    compiler = bin_dir / "fake-gcc"
    compiler.write_text(
        "#!/bin/sh\n"
        'if [ "$1" = "-dumpmachine" ]; then echo aarch64-linux-gnu; '
        'else echo "fake gcc"; fi\n',
        encoding="utf-8",
    )
    compiler.chmod(0o755)
    script = tmp_path / "environment-setup"
    script.write_text(
        f'export PATH="{bin_dir}:$PATH"\n'
        f'export CC="{compiler}"\n'
        'export CFLAGS="-DFUEGO_TEST"\n',
        encoding="utf-8",
    )
    return ToolchainEnvironment.from_script(script, expected_arch="aarch64")


def test_fetch_local_archive_and_verify_digest(tmp_path: Path) -> None:
    archive = _create_tar(tmp_path / "demo.tar.gz", {"file.txt": b"content"})
    digest = sha256_file(archive)
    cache = SourceCache(tmp_path / "cache")

    fetched = cache.fetch(f"file://{archive}", digest)
    assert fetched == tmp_path / "cache" / "demo.tar.gz"
    assert fetched.read_bytes() == archive.read_bytes()


def test_fetch_digest_mismatch(tmp_path: Path) -> None:
    archive = _create_tar(tmp_path / "demo.tar.gz", {"file.txt": b"content"})
    cache = SourceCache(tmp_path / "cache")
    with pytest.raises(BuildError, match="SHA-256"):
        cache.fetch(f"file://{archive}", "0" * 64)


def test_fetch_cache_digest_mismatch(tmp_path: Path) -> None:
    archive = _create_tar(tmp_path / "demo.tar.gz", {"file.txt": b"content"})
    cache = SourceCache(tmp_path / "cache")
    cache.cache_dir.mkdir()
    (cache.cache_dir / "demo.tar.gz").write_bytes(b"wrong")
    with pytest.raises(BuildError, match="Cached source"):
        cache.fetch(f"file://{archive}", "a" * 64)


def test_extract_tar_strips_root(tmp_path: Path) -> None:
    archive = _create_tar(tmp_path / "demo.tar.gz", {"hello.txt": b"hello"})
    dest = tmp_path / "extract"
    root = extract_archive(archive, dest, strip_root=True)
    assert root.name == "demo-1.0"
    assert (root / "hello.txt").read_text() == "hello"


def test_extract_zip(tmp_path: Path) -> None:
    archive = tmp_path / "demo.zip"
    with zipfile.ZipFile(archive, "w") as zf:
        zf.writestr("demo-1.0/hello.txt", "hello")
    root = extract_archive(archive, tmp_path / "out", strip_root=True)
    assert (root / "hello.txt").read_text() == "hello"


def test_extract_rejects_path_traversal(tmp_path: Path) -> None:
    archive = _create_bad_tar(tmp_path / "bad.tar.gz")
    with pytest.raises(BuildError, match="escapes destination"):
        extract_archive(archive, tmp_path / "out")


def test_apply_patch_and_failure(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "hello.txt").write_text("old\n", encoding="utf-8")
    patch = tmp_path / "fix.patch"
    patch.write_text(
        "--- a/hello.txt\n"
        "+++ b/hello.txt\n"
        "@@ -1 +1 @@\n"
        "-old\n"
        "+new\n",
        encoding="utf-8",
    )

    apply_patch(source, patch, strip=1)
    assert (source / "hello.txt").read_text() == "new\n"

    with pytest.raises(BuildError, match="Failed to apply patch"):
        apply_patch(source, patch, strip=1)

    missing = tmp_path / "missing.patch"
    with pytest.raises(BuildError, match="Patch file does not exist"):
        apply_patch(source, missing)


def test_build_context_prepare_and_build(tmp_path: Path) -> None:
    archive = tmp_path / "demo.tar.gz"
    with tarfile.open(archive, "w:gz") as tar:
        for name, content, mode in [
            ("demo-1.0/hello.txt", b"old\n", 0o644),
            ("demo-1.0/Makefile",
             b"all:\n\t@printf '%s|%s' \"$(CC)\" \"$(CFLAGS)\" > build.out\n", 0o644),
            ("demo-1.0/configure", b"#!/bin/sh\nprintf '%s\\n' \"$@\" > configure.args\n", 0o755),
        ]:
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = mode
            tar.addfile(info, io.BytesIO(content))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    patch = tmp_path / "fix.patch"
    patch.write_text(
        "--- a/hello.txt\n+++ b/hello.txt\n@@ -1 +1 @@\n-old\n+new\n",
        encoding="utf-8",
    )
    spec = PackageSpec(
        name="demo",
        version="1.0",
        url=f"file://{archive}",
        sha256=digest,
        build_system="autotools",
        patches=(PatchSpec("fix.patch", 1),),
    )
    toolchain = _fake_toolchain(tmp_path)
    context = BuildContext(
        workdir=tmp_path / "work",
        toolchain=toolchain,
        source_cache=SourceCache(tmp_path / "cache"),
    )

    source = context.prepare(spec, patch_root=tmp_path)
    assert (source / "hello.txt").read_text() == "new\n"

    context.configure()
    args = (source / "configure.args").read_text().splitlines()
    assert "--host" in args
    assert args[args.index("--host") + 1] == "aarch64-linux-gnu"

    context.make(jobs=1)
    assert (source / "build.out").read_text().startswith(toolchain.require("CC"))

    staged = context.stage_files(["build.out"], tmp_path / "stage")
    assert staged[0].read_text().startswith(toolchain.require("CC"))


def test_build_context_prepare_single_file_source(tmp_path: Path) -> None:
    source_file = tmp_path / "whetstone.c"
    source_file.write_text("int main(void) { return 0; }\n", encoding="utf-8")
    digest = hashlib.sha256(source_file.read_bytes()).hexdigest()
    spec = PackageSpec(
        name="whetstone",
        version="1.2",
        url=f"file://{source_file}",
        sha256=digest,
        source_type="file",
        build_system="custom",
    )
    context = BuildContext(
        workdir=tmp_path / "work",
        source_cache=SourceCache(tmp_path / "cache"),
    )

    source = context.prepare(spec)

    assert source == tmp_path / "work" / "src"
    assert (source / "whetstone.c").read_text() == source_file.read_text()


def test_build_context_prepare_single_file_with_source_filename(tmp_path: Path) -> None:
    source_file = tmp_path / "upstream-source"
    source_file.write_text("int main(void) { return 0; }\n", encoding="utf-8")
    digest = hashlib.sha256(source_file.read_bytes()).hexdigest()
    spec = PackageSpec(
        name="linpack",
        version="2009-08-27",
        url=f"file://{source_file}",
        sha256=digest,
        source_type="file",
        build_system="custom",
        metadata={"source_filename": "linpack.c"},
    )
    context = BuildContext(
        workdir=tmp_path / "work",
        source_cache=SourceCache(tmp_path / "cache"),
    )

    source = context.prepare(spec)

    assert (source / "linpack.c").is_file()
    assert not (source / "upstream-source").exists()


def test_build_context_run_failure_and_missing_artifact(tmp_path: Path) -> None:
    context = BuildContext(workdir=tmp_path / "work")
    with pytest.raises(BuildError, match="exit code 3"):
        context.run("exit 3")
    with pytest.raises(BuildError, match="does not exist"):
        context.stage_files(["missing.bin"], tmp_path / "stage")


def test_prepare_requires_source_for_unknown_build(tmp_path: Path) -> None:
    context = BuildContext(workdir=tmp_path / "work")
    spec = PackageSpec(name="busybox", version="1", build_system="none")
    with pytest.raises(BuildError, match="has no source"):
        context.prepare(spec)


def test_source_cache_fetch_git_tag_and_prepare(tmp_path: Path) -> None:
    repo, commit = _create_git_repo(tmp_path)
    url = str(repo)
    cache = SourceCache(tmp_path / "cache")
    checkout = cache.fetch_git(url, commit, ref="v1.0")

    assert (checkout / ".git").is_dir()
    assert _run_git(checkout, "rev-parse", "HEAD^{commit}") == commit
    assert (checkout / "hello.txt").read_text() == "old\n"
    assert os.access(checkout / "run.sh", os.X_OK)

    moved = tmp_path / "upstream-moved"
    repo.rename(moved)
    assert cache.fetch_git(url, commit, ref="v1.0") == checkout

    patch = tmp_path / "fix.patch"
    patch.write_text(
        "--- a/hello.txt\n+++ b/hello.txt\n@@ -1 +1 @@\n-old\n+new\n",
        encoding="utf-8",
    )
    spec = PackageSpec(
        name="demo",
        version="1.0",
        url=url,
        source_type="git",
        git_commit=commit,
        git_ref="v1.0",
        build_system="custom",
        patches=(PatchSpec("fix.patch", 1),),
    )
    context = BuildContext(
        workdir=tmp_path / "work",
        source_cache=cache,
    )

    source = context.prepare(spec, patch_root=tmp_path)

    assert source == tmp_path / "work" / "src"
    assert (source / ".git").is_dir()
    assert (source / "hello.txt").read_text() == "new\n"


def test_source_cache_fetch_git_commit_without_ref(tmp_path: Path) -> None:
    repo, commit = _create_git_repo(tmp_path)
    cache = SourceCache(tmp_path / "cache")

    checkout = cache.fetch_git(f"file://{repo}", commit)

    assert _run_git(checkout, "rev-parse", "HEAD^{commit}") == commit


def test_source_cache_fetch_git_rejects_ref_mismatch(tmp_path: Path) -> None:
    repo, _commit = _create_git_repo(tmp_path)
    cache = SourceCache(tmp_path / "cache")

    with pytest.raises(BuildError, match="resolves to"):
        cache.fetch_git(str(repo), "0" * 40, ref="v1.0")


def test_source_cache_fetch_git_rejects_invalid_commit(tmp_path: Path) -> None:
    cache = SourceCache(tmp_path / "cache")
    with pytest.raises(BuildError, match="Invalid git commit"):
        cache.fetch_git("https://example.org/demo.git", "short")


def test_source_cache_fetch_git_rejects_symlink_escape(tmp_path: Path) -> None:
    repo, commit = _create_git_repo(tmp_path, symlink_escape=True)
    cache = SourceCache(tmp_path / "cache")

    with pytest.raises(BuildError, match="escapes destination"):
        cache.fetch_git(str(repo), commit, ref="v1.0")
    assert not any((cache.cache_dir / "git").iterdir())
