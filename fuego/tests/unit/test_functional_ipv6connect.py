# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.ipv6connect logic."""
from __future__ import annotations

from pathlib import Path

from fuego.functional.test_ipv6connect import build_ipv6connect
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="ipv6connect",
        version="1",
        url="https://example.org/ipv6connect.tar.gz",
        sha256="c" * 64,
        build_system="make",
        category="functional",
        fuego_name="Functional.ipv6connect",
        metadata={"artifacts": ["ipv6connect"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "ipv6connect"
        return self.source_dir

    def make(self, args=(), *, cwd=None, jobs=None, timeout=None, **kwargs) -> None:
        self.make_calls.append((list(args), cwd))

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        destination = Path(destination)
        destination.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            target = destination / Path(name).name
            target.write_bytes(b"binary")
            staged.append(target)
        return staged


def test_ipv6connect_build_uses_make(tmp_path: Path) -> None:
    source = tmp_path / "src"
    source.mkdir()
    context = _FakeBuildContext(source, tmp_path / "work")

    build = build_ipv6connect(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "ipv6connect"
    assert context.make_calls == [([], source)]
