# SPDX-License-Identifier: Apache-2.0
"""Unit tests for the Fuego test inventory tool."""
from __future__ import annotations

import json
from pathlib import Path

from fuego.tools.inventory import (
    main,
    render,
    scan_fuego_tests,
    summarize,
)

_DIGEST = "b" * 64


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _make_fuego_tree(tmp_path: Path) -> Path:
    root = tmp_path / "fuego-core" / "tests"

    in_target = root / "Functional.sample"
    _write(
        in_target / "test.yaml",
        """
name: Functional.sample
description: sample in-target test
license: MIT
author: Author
maintainer: Maintainer
version: 0.6
type: Functional
tags: [example, shell]
data_files:
  - sample.tar.gz
  - spec.json
""",
    )
    _write(
        in_target / "spec.json",
        json.dumps({
            "testName": "Functional.sample",
            "specs": {"default": {}, "variant": {"FLAG": "1"}},
            "fail_case": [{"fail_regexp": "Bug"}],
        }),
    )
    _write(
        in_target / "fuego_test.sh",
        """
tarball=sample.tar.gz

function test_pre_check {
    assert_has_program bc
}

function test_deploy {
    put script.sh $BOARD_TESTDIR/
}

function test_run {
    report "echo test"
}

function test_processing {
    log_compare "$TESTDIR" "1" "OK" "p"
}
""",
    )
    _write(in_target / "parser.py", "print('parser')\n")
    _write(in_target / "criteria.json", '{"criteria": []}\n')
    _write(in_target / "reference.json", '{"test_sets": []}\n')
    _write(in_target / "chart_config.json", "{}\n")
    _write(in_target / "fix.patch", "--- a/x\n+++ b/x\n")
    _write(in_target / "script.sh", "#!/bin/sh\necho OK\n")

    benchmark = root / "Benchmark.sample"
    _write(
        benchmark / "test.yaml",
        """
name: Benchmark.sample
version: 2.1
type: Benchmark
tags: [benchmark]
""",
    )
    _write(
        benchmark / "spec.json",
        json.dumps({"specs": {"default": {"LOOPS": "10000000"}}}),
    )
    _write(
        benchmark / "fuego_test.sh",
        """
tarball=sample-1.2.3.tar.gz

function test_build {
    ./configure
    make
}
function test_deploy {
    put program $BOARD_TESTDIR/
}
""",
    )
    _write(benchmark / "0001-fix.patch", "--- a/x\n+++ b/x\n")

    git_test = root / "Functional.gitdemo"
    _write(
        git_test / "fuego_test.sh",
        """
gitrepo="https://example.org/repo.git"
gitbranch=main
function test_build {
    make
}
""",
    )

    _write(root / "shared-source" / "README", "not a test directory\n")
    return root


def test_scan_fuego_tests(tmp_path: Path) -> None:
    root = _make_fuego_tree(tmp_path)
    inventory = scan_fuego_tests(root)

    tests = {entry.name: entry for entry in inventory.tests}
    assert set(tests) == {"Functional.sample", "Benchmark.sample", "Functional.gitdemo"}
    assert inventory.skipped_directories == ["shared-source"]

    sample = tests["Functional.sample"]
    assert sample.category == "Functional"
    assert sample.test_version == "0.6"
    assert sample.tags == ["example", "shell"]
    assert sample.specs == ["default", "variant"]
    assert sample.fail_cases == 1
    assert sample.tarballs == ["sample.tar.gz"]
    assert sample.build_system == "none"
    assert sample.toolchain_required is False
    assert sample.uses_deploy
    assert sample.phases == ["test_pre_check", "test_deploy", "test_run", "test_processing"]
    assert sample.required_programs == ["bc"]
    assert sample.has_parser
    assert sample.has_criteria
    assert sample.references == ["reference.json"]
    assert sample.has_chart
    assert sample.patches == ["fix.patch"]
    assert sample.migration_status == "ready"
    assert sample.migration_class == "in-target"

    benchmark = tests["Benchmark.sample"]
    assert benchmark.migration_status == "ready"
    assert benchmark.migration_class == "patched-build"
    assert benchmark.category == "Benchmark"
    assert benchmark.build_system == "autotools"
    assert benchmark.toolchain_required is True
    assert benchmark.source_version_hint == "1.2.3"
    assert benchmark.patches == ["0001-fix.patch"]
    assert benchmark.specs == ["default"]
    assert benchmark.migration_priority == 30

    gitdemo = tests["Functional.gitdemo"]
    assert gitdemo.git_repos == ["https://example.org/repo.git"]
    assert gitdemo.build_system == "make"
    assert gitdemo.toolchain_required is True
    assert gitdemo.migration_status == "ready"
    assert gitdemo.migration_class == "git-source"
    assert "git source" in gitdemo.migration_reasons[0]


def test_manifest_marks_migrated_tests(tmp_path: Path) -> None:
    root = _make_fuego_tree(tmp_path)
    manifest = tmp_path / "packages.yaml"
    _write(
        manifest,
        f"""
packages:
  sample:
    fuego_name: Functional.sample
    category: functional
    version: "1.0"
    build_system: none
  missing:
    fuego_name: Functional.not_present
    version: "1.0"
    url: https://example.org/x.tar.gz
    sha256: {_DIGEST}
""",
    )

    inventory = scan_fuego_tests(root, manifest_path=manifest)
    sample = next(entry for entry in inventory.tests if entry.name == "Functional.sample")

    assert sample.manifest_package == "sample"
    assert sample.manifest_version == "1.0"
    assert sample.migrated
    assert sample.migration_status == "migrated"
    assert sample.migration_class == "migrated"
    assert sample.migration_priority == 0


def test_summary_and_renderers(tmp_path: Path) -> None:
    root = _make_fuego_tree(tmp_path)
    inventory = scan_fuego_tests(root)
    summary = summarize(inventory)

    assert summary["total"] == 3
    assert summary["by_category"] == {"Benchmark": 1, "Functional": 2}
    assert summary["in_target"] == 1
    assert summary["toolchain_required"] == 2
    assert summary["with_parser"] == 1
    assert summary["with_criteria"] == 1
    assert summary["with_patches"] == 2
    assert summary["migrated"] == 0
    assert summary["ready"] == 3
    assert summary["needs_framework"] == 0
    assert summary["by_migration_status"] == {"ready": 3}
    assert summary["by_migration_class"] == {
        "git-source": 1,
        "in-target": 1,
        "patched-build": 1,
    }

    assert "Total Fuego tests: 3" in render(inventory, "summary")
    assert "Migration status:" in render(inventory, "summary")
    assert "Functional.sample" in render(inventory, "markdown")
    parsed_json = json.loads(render(inventory, "json"))
    assert parsed_json["summary"]["total"] == 3
    assert "tests:" in render(inventory, "yaml")
    backlog = render(inventory, "backlog")
    assert "## Ready (3)" in backlog
    assert "## Needs framework (0)" in backlog
    assert backlog.index("Functional.sample") < backlog.index("Benchmark.sample")


def _make_classification_tree(tmp_path: Path) -> Path:
    root = tmp_path / "classification" / "tests"

    def script_test(name: str, script: str, *, test_yaml: str | None = None) -> Path:
        path = root / name
        _write(path / "fuego_test.sh", script)
        if test_yaml is not None:
            _write(path / "test.yaml", test_yaml)
        return path

    script_test(
        "Functional.intarget",
        'function test_run { report "echo ok"; }\n',
    )
    script_test(
        "Functional.simple",
        "tarball=simple-1.0.tar.gz\n"
        "function test_build { make; }\n",
    )
    patched = script_test(
        "Functional.patched",
        "tarball=patched-1.0.tar.gz\n"
        "function test_build { make; }\n",
    )
    _write(patched / "fix.patch", "--- a/x\n+++ b/x\n")
    complex_build = script_test(
        "Functional.complex",
        "tarball=complex-1.0.tar.gz\n"
        "function test_build { make; }\n",
    )
    _write(complex_build / "a.patch", "--- a/x\n+++ b/x\n")
    _write(complex_build / "b.patch", "--- a/x\n+++ b/x\n")
    script_test(
        "Functional.fuego_demo",
        'function test_run { report "echo ok"; }\n',
    )
    script_test(
        "Functional.serial_tx",
        'function test_run { report "echo ok"; }\n',
    )
    script_test(
        "Functional.from_host",
        'function test_run { report "echo ok"; }\n',
    )
    script_test(
        "Functional.LTP",
        "tarball=ltp.tar.gz\n"
        "function test_build { ./configure; make; }\n",
    )
    script_test(
        "Functional.gitrepo",
        'gitrepo="https://example.org/repo.git"\n'
        "function test_build { make; }\n",
    )
    script_test(
        "Functional.nosource",
        "function test_build { make; }\n",
    )
    script_test(
        "Functional.broken",
        'function test_run { report "echo ok"; }\n',
        test_yaml="name: Functional.broken\nbad: [yaml\n",
    )
    script_test(
        "Functional.ospf6d",
        'function test_run { report "echo ok"; }\n',
        test_yaml="name: Functional.ospfd\n",
    )
    script_test(
        "Functional.incomplete",
        "FIXTHIS: no test definition!\n",
    )
    return root


def test_migration_classification(tmp_path: Path) -> None:
    root = _make_classification_tree(tmp_path)
    inventory = scan_fuego_tests(root)
    tests = {entry.name: entry for entry in inventory.tests}

    assert tests["Functional.intarget"].migration_class == "in-target"
    assert tests["Functional.simple"].migration_status == "ready"
    assert tests["Functional.simple"].migration_class == "simple-build"
    assert tests["Functional.patched"].migration_class == "patched-build"
    assert tests["Functional.complex"].migration_class == "complex-build"
    assert tests["Functional.fuego_demo"].migration_status == "deferred"
    assert tests["Functional.fuego_demo"].migration_class == "fuego-meta"
    assert tests["Functional.serial_tx"].migration_class == "hardware"
    assert tests["Functional.from_host"].migration_class == "network-peer"
    assert tests["Functional.LTP"].migration_class == "large-suite"
    assert tests["Functional.gitrepo"].migration_status == "ready"
    assert tests["Functional.gitrepo"].migration_class == "git-source"
    assert tests["Functional.nosource"].migration_status == "blocked"
    assert tests["Functional.nosource"].migration_class == "source-unavailable"
    assert tests["Functional.broken"].migration_status == "blocked"
    assert tests["Functional.broken"].migration_class == "malformed"
    assert "malformed metadata" in tests["Functional.broken"].migration_reasons[0]
    assert tests["Functional.incomplete"].migration_status == "blocked"
    assert tests["Functional.incomplete"].migration_class == "incomplete"
    assert "no test definition" in tests["Functional.incomplete"].migration_reasons[0]
    assert tests["Functional.ospf6d"].migration_status == "ready"

    summary = summarize(inventory)
    assert summary["ready"] == 6
    assert summary["needs_framework"] == 0
    assert summary["deferred"] == 4
    assert summary["blocked"] == 3
    backlog = render(inventory, "backlog")
    assert "## Ready (6)" in backlog
    assert "## Deferred (4)" in backlog
    assert "## Blocked (3)" in backlog
    assert "Functional.ospf6d" in backlog


def test_triage_hardware_shared_source_and_local_iperf3(tmp_path: Path) -> None:
    root = tmp_path / "triage" / "tests"

    def script_test(name: str, script: str) -> Path:
        path = root / name
        _write(path / "fuego_test.sh", script)
        return path

    for name in (
        "Benchmark.BF_power_test",
        "Functional.cmt",
        "Functional.scifab",
    ):
        script_test(name, 'function test_run { report "echo ok"; }\n')
    for name in ("Benchmark.OpenSSL", "Functional.OpenSSL"):
        script_test(
            name,
            "tarball=../OpenSSL/openssl-1.0.0t.tar.gz\n"
            "source $FUEGO_CORE/tests/OpenSSL/openssl.sh\n"
            "function test_run { report openssl; }\n",
        )
    script_test(
        "Functional.iperf3_server",
        'function test_run { report "echo ok"; }\n',
    )

    inventory = scan_fuego_tests(root)
    tests = {entry.name: entry for entry in inventory.tests}

    for name in (
        "Benchmark.BF_power_test",
        "Functional.cmt",
        "Functional.scifab",
    ):
        assert tests[name].migration_status == "deferred"
        assert tests[name].migration_class == "hardware"
    for name in ("Benchmark.OpenSSL", "Functional.OpenSSL"):
        assert tests[name].migration_status == "needs-framework"
        assert tests[name].migration_class == "shared-source"
        assert tests[name].shared_sources == ["OpenSSL/openssl.sh"]
        assert "OpenSSL/openssl.sh" in tests[name].migration_reasons[0]
    iperf3 = tests["Functional.iperf3_server"]
    assert iperf3.migration_status == "ready"
    assert iperf3.migration_class == "in-target"
    assert iperf3.shared_sources == []

    summary = summarize(inventory)
    assert summary["ready"] == 1
    assert summary["needs_framework"] == 2
    assert summary["deferred"] == 3
    assert summary["blocked"] == 0
    backlog = render(inventory, "backlog")
    assert "## Ready (1)" in backlog
    assert "## Needs framework (2)" in backlog
    assert "## Deferred (3)" in backlog


def test_build_triage_classification(tmp_path: Path) -> None:
    root = tmp_path / "build-triage" / "tests"

    def script_test(name: str) -> Path:
        path = root / name
        _write(
            path / "fuego_test.sh",
            "tarball=source-1.0.tar.gz\n"
            "function test_build { ./configure; make; }\n",
        )
        return path

    for name in (
        "Benchmark.GLMark",
        "Benchmark.gtkperf",
        "Functional.commonAPI_Dbus",
        "Functional.libwebsocket",
        "Functional.glibc",
        "Benchmark.backfire",
        "Benchmark.aim7",
    ):
        script_test(name)

    inventory = scan_fuego_tests(root)
    tests = {entry.name: entry for entry in inventory.tests}

    assert tests["Benchmark.GLMark"].migration_status == "deferred"
    assert tests["Benchmark.GLMark"].migration_class == "external-deps"
    assert "SDL" in tests["Benchmark.GLMark"].migration_reasons[0]
    assert tests["Benchmark.gtkperf"].migration_class == "external-deps"
    assert tests["Functional.commonAPI_Dbus"].migration_class == "external-deps"
    assert tests["Functional.libwebsocket"].migration_class == "external-deps"
    assert tests["Functional.glibc"].migration_status == "deferred"
    assert tests["Functional.glibc"].migration_class == "privileged"
    assert "nsswitch.conf" in tests["Functional.glibc"].migration_reasons[0]
    assert tests["Benchmark.backfire"].migration_status == "deferred"
    assert tests["Benchmark.backfire"].migration_class == "hardware"
    assert tests["Benchmark.aim7"].migration_status == "ready"
    assert tests["Benchmark.aim7"].migration_class == "simple-build"

    summary = summarize(inventory)
    assert summary["ready"] == 1
    assert summary["deferred"] == 6
    assert summary["needs_framework"] == 0


def test_cli_writes_output(tmp_path: Path, capsys) -> None:
    root = _make_fuego_tree(tmp_path)
    output = tmp_path / "out" / "inventory.json"

    rc = main([str(root), "--format", "json", "--output", str(output)])

    assert rc == 0
    data = json.loads(output.read_text(encoding="utf-8"))
    assert data["summary"]["total"] == 3
    assert capsys.readouterr().out == ""


def test_cli_missing_root(tmp_path: Path, capsys) -> None:
    rc = main([str(tmp_path / "missing")])
    assert rc == 2
    assert "not found" in capsys.readouterr().err
