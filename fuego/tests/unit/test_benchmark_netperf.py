# SPDX-License-Identifier: Apache-2.0
"""Host-side tests for the migrated Benchmark.netperf logic."""
from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from fuego.benchmark import test_netperf as netperf_module
from fuego.benchmark.test_netperf import (
    DATA_DIR,
    SCRIPT_NAME,
    build_netperf,
    check_netperf_output,
    load_reference_thresholds,
    parse_netperf_output,
)
from fuego.helpers.manifest import PackageSpec

_SAMPLE_OUTPUT = """\
MIGRATED TCP STREAM TEST from 0.0.0.0 (0.0.0.0) port 0 AF_INET to 10.0.0.1 () port 0 AF_INET
Recv   Send    Send                          Utilization       Service Demand
Socket Socket  Message  Elapsed              Send     Recv     Send    Recv
Size   Size    Size     Time     Throughput  local    remote   local   remote
bytes  bytes   bytes    secs.    10^6bits/sec  %F       %F       us/KB   us/KB

131072 16384  16384    15.00    900.00   10.00   20.00   0.100   0.200

MIGRATED TCP MAERTS TEST from 0.0.0.0 (0.0.0.0) port 0 AF_INET to 10.0.0.1 () port 0 AF_INET
Recv   Send    Send                          Utilization       Service Demand
Socket Socket  Message  Elapsed              Recv     Send     Recv    Send
Size   Size    Size     Time     Throughput  local    remote   local   remote
bytes  bytes   bytes    secs.    10^6bits/sec  %F       %F       us/KB   us/KB

131072 16384  16384    15.00    850.00   11.00   21.00   0.110   0.210
"""


def _package() -> PackageSpec:
    return PackageSpec(
        name="netperf",
        version="2.7.0",
        url="https://example.org/netperf-2.7.0.tar.gz",
        sha256="4" * 64,
        build_system="custom",
        category="benchmark",
        fuego_name="Benchmark.netperf",
        metadata={"artifacts": ["src/netperf"]},
    )


class _FakeToolchain:
    def dump_machine(self) -> str:
        return "aarch64-voyager-linux"


class _FakeBuildContext:
    def __init__(self, source_dir: Path, workdir: Path) -> None:
        self.source_dir = source_dir
        self.workdir = workdir
        self.toolchain = _FakeToolchain()
        self.prepare_calls: list[Path | None] = []
        self.configure_calls: list[tuple[list[str], Path | None, str | None]] = []
        self.make_calls: list[tuple[list[str], Path | None]] = []

    def prepare(self, package: PackageSpec, *, patch_root=None) -> Path:
        assert package.name == "netperf"
        self.prepare_calls.append(patch_root)
        return self.source_dir

    def configure(self, args=(), *, cwd=None, host=None, timeout=None, **kwargs) -> None:
        self.configure_calls.append((list(args), cwd, host))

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


def test_netperf_parse_and_check_output() -> None:
    metrics = parse_netperf_output(_SAMPLE_OUTPUT)
    assert metrics == {
        "MIGRATED_TCP_STREAM.net": 900.0,
        "MIGRATED_TCP_STREAM.cpu": 10.0,
        "MIGRATED_TCP_MAERTS.net": 850.0,
        "MIGRATED_TCP_MAERTS.cpu": 11.0,
    }
    assert check_netperf_output(_SAMPLE_OUTPUT) == metrics
    assert load_reference_thresholds()["MIGRATED_TCP_STREAM.net"] == (
        "ge",
        0.0,
    )


def test_netperf_check_rejects_missing_and_failures() -> None:
    with pytest.raises(ValueError, match="netperf results not found"):
        parse_netperf_output("netperf failed")
    with pytest.raises(AssertionError, match="netperf criteria failed"):
        check_netperf_output(
            _SAMPLE_OUTPUT,
            thresholds={"MIGRATED_TCP_STREAM.cpu": ("le", 1.0)},
        )
    assert (DATA_DIR / SCRIPT_NAME).is_file()
    assert (DATA_DIR / "reference.log").is_file()


def test_netperf_build_targets_and_host(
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
        (out / "netserver").write_bytes(b"host-binary")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(
        netperf_module,
        "run_host_command",
        fake_host_command,
    )

    build = build_netperf(context, _package())

    assert build.binary == tmp_path / "work" / "stage" / "netperf"
    assert build.host_binary == (
        tmp_path / "work" / "host-src" / "src" / "netserver"
    )
    assert context.prepare_calls == [None]
    assert context.configure_calls == [
        (
            ["CFLAGS=-O2 -std=gnu89 -fcommon"],
            source,
            "aarch64-unknown-linux-gnu",
        )
    ]
    assert context.make_calls == [([], source)]
    assert host_calls == [
        (
            ["./configure", "CFLAGS=-O2 -std=gnu89 -fcommon"],
            tmp_path / "work" / "host-src",
        ),
        (["make"], tmp_path / "work" / "host-src"),
    ]
