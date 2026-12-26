# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.iperf logic."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from fuego.benchmark import test_iperf as iperf_module
from fuego.benchmark.test_iperf import (
    DATA_DIR,
    build_iperf,
    check_iperf_output,
    load_reference_thresholds,
    parse_iperf_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """\
[  3]  0.0-15.0 sec   117 MBytes  65.4 Mbits/sec
[  5]  0.0-15.0 sec   100 MBytes  55.7 Mbits/sec
[  4]  0.0-15.0 sec    50 MBytes  28.0 Mbits/sec
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="iperf",
        version="2.2.2",
        url="https://example.org/iperf-2.2.2.tar.gz",
        sha256="3" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.iperf",
        metadata={"artifacts": ["src/iperf"]},
    )


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.prepare_calls: list[Path | None] = []
        self.configure_calls: list[tuple[list[str], Path | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "iperf"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append((list(args), cwd))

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


def test_iperf_parse_and_check_output() -> None:
    metrics = parse_iperf_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "tcp.tx": 65.4,
        "tcp.bi_tx": 55.7,
        "tcp.bi_rx": 28.0,
    }
    assert check_iperf_output(_SAMPLE_OUTPUT) == metrics
    assert load_reference_thresholds()["tcp.tx"] == ("ge", 1.0)


def test_iperf_check_rejects_missing_and_low_throughput() -> None:
    with pytest.raises(ValueError, match="expected 3 iperf Mbits/sec rows"):
        parse_iperf_output("iperf failed")
    with pytest.raises(AssertionError, match="iperf criteria failed"):
        check_iperf_output(
            _SAMPLE_OUTPUT,
            thresholds={"tcp.tx": ("ge", 1000.0)},
        )
    assert (DATA_DIR / "reference.log").is_file()


def test_iperf_build_targets_and_host(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = tmp_path / "src"
    source.mkdir()
    (source / "configure").write_text("#!/bin/sh\n")
    context = _FakeBuildContext(source, tmp_path / "work")
    host_calls: list[tuple[list[str], Path | None]] = []

    def fake_host_command(command, *, cwd=None, timeout=300.0):
        host_calls.append((list(command), Path(cwd) if cwd else None))
        out = Path(cwd) / "src"
        out.mkdir(parents=True, exist_ok=True)
        (out / "iperf").write_bytes(b"host-binary")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(
        iperf_module,
        "run_host_command",
        fake_host_command,
    )

    build = build_iperf(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "iperf"
    assert build.host_binary == tmp_path / "work" / "host-src" / "src" / "iperf"
    assert context.prepare_calls == [None]
    assert context.configure_calls == [(["--disable-shared"], source)]
    assert context.make_calls == [([], source)]
    assert host_calls == [
        (["./configure", "--disable-shared"], tmp_path / "work" / "host-src"),
        (["make"], tmp_path / "work" / "host-src"),
    ]
