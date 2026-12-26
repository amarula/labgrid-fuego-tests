# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Functional.fontconfig logic."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from fuego.functional.test_fontconfig import (
    DEFAULT_EXPECTED,
    prepare_fontconfig_assets,
)
from fuego.helpers.manifest import PackageSpec


def _package() -> PackageSpec:
    return PackageSpec(
        name="fontconfig",
        version="2.16.0",
        url="https://example.org/fontconfig-2.16.0.tar.xz",
        sha256="a" * 64,
        build_system="custom",
        category="functional",
        fuego_name="Functional.fontconfig",
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.staged: list[list[str]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "fontconfig"
        return self.source_dir

    def stage_files(self, files, destination, *, base_dir=None) -> list[Path]:
        self.staged.append(list(files))
        base = Path(base_dir) if base_dir is not None else self.source_dir
        dest = Path(destination)
        dest.mkdir(parents=True, exist_ok=True)
        staged = []
        for name in files:
            source = base / name
            target = dest / Path(name).name
            shutil.copy2(source, target)
            staged.append(target)
        return staged


def _create_source(tmp_path: Path) -> Path:
    source = tmp_path / "src"
    test_dir = source / "test"
    test_dir.mkdir(parents=True)
    (test_dir / "4x6.pcf").write_bytes(b"font1")
    (test_dir / "8x16.pcf").write_bytes(b"font2")
    (test_dir / "fonts.conf.in").write_text("<fontconfig/>", encoding="utf-8")
    (test_dir / "run-test.sh").write_text(
        '#!/bin/bash\n'
        'FCLIST="$LOG_COMPILER $BUILDTESTDIR/../fc-list/fc-list$EXEEXT"\n'
        'FCCACHE="$LOG_COMPILER $BUILDTESTDIR/../fc-cache/fc-cache$EXEEXT"\n'
        'echo "$FCLIST $FCCACHE"\n',
        encoding="utf-8",
    )
    (test_dir / "out.expected-no-long-family-names").write_text(
        "Fixed:pixelsize=6\n",
        encoding="utf-8",
    )
    (test_dir / "out.expected-long-family-names").write_text(
        "Misc Fixed:pixelsize=6\n",
        encoding="utf-8",
    )
    return source


def test_fontconfig_prepares_assets_and_adapts_script(
    tmp_path: Path,
) -> None:
    source = _create_source(tmp_path)
    context = _FakeBuildContext(source, tmp_path / "work")

    assets = prepare_fontconfig_assets(context, _package())

    assert assets.stage_dir == tmp_path / "work" / "stage"
    script = (assets.stage_dir / "run-test.sh").read_text(encoding="utf-8")
    assert 'FCLIST="fc-list"' in script
    assert 'FCCACHE="fc-cache"' in script
    assert "fc-list/fc-list" not in script
    assert (assets.stage_dir / DEFAULT_EXPECTED).is_file()
    assert (assets.stage_dir / "out.expected").read_text(
        encoding="utf-8"
    ) == (source / "test" / DEFAULT_EXPECTED).read_text(encoding="utf-8")
    assert len(context.staged) == 1


def test_fontconfig_rejects_changed_script(tmp_path: Path) -> None:
    source = _create_source(tmp_path)
    script = source / "test" / "run-test.sh"
    script.write_text("#!/bin/bash\necho changed\n", encoding="utf-8")
    context = _FakeBuildContext(source, tmp_path / "work")

    with pytest.raises(RuntimeError, match="tool paths changed"):
        prepare_fontconfig_assets(context, _package())
