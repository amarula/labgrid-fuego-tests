# SPDX-License-Identifier: Apache-2.0
"""Inventory and classify tests from a fuego-core tests directory."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import yaml

from fuego.helpers.manifest import ManifestError, load_manifest

_ARCHIVE_SUFFIXES = (
    ".tar.gz",
    ".tar.bz2",
    ".tar.xz",
    ".tgz",
    ".tbz2",
    ".txz",
    ".tar",
    ".zip",
)
_METADATA_FILES = ("fuego_test.sh", "spec.json", "test.yaml")
_PATCH_SUFFIXES = (".patch", ".diff")
_REFERENCE_FILES = ("reference.json", "reference.log")
_NO_TEST_DEFINITION_RE = re.compile(
    r"^\s*FIXTHIS:\s*no test definition\s*!?\s*$",
    re.MULTILINE | re.IGNORECASE,
)

_MIGRATION_STATUSES = ("migrated", "ready", "needs-framework", "deferred", "blocked")
_MIGRATION_PRIORITIES = {
    "migrated": 0,
    "in-target": 10,
    "simple-build": 20,
    "patched-build": 30,
    "complex-build": 40,
    "git-source": 90,
    "shared-source": 90,
    "fuego-meta": 100,
    "hardware": 100,
    "network-peer": 100,
    "large-suite": 100,
    "source-unavailable": 110,
    "external-deps": 110,
    "privileged": 110,
    "malformed": 120,
    "incomplete": 120,
}
_FUEGO_META_PREFIXES = (
    "Functional.fuego_",
    "Functional.batch",
    "Benchmark.fuego_",
)
_HARDWARE_NAME_PATTERNS = (
    "serial",
    "nuttx",
    "raspi",
    "pi_tests",
    "reboot",
    "sync_time",
)
_HARDWARE_NAMES = {
    "Functional.audio_playback_test",
    "Functional.arch_timer",
    "Functional.BF_serial_tx",
    "Functional.sdhi_0",
    "Functional.hciattach",
    "Functional.ipmi",
    "Benchmark.BF_power_test",
    "Functional.cmt",
    "Functional.scifab",
    "Benchmark.backfire",
}
_EXTERNAL_DEPENDENCY_TESTS = {
    "Benchmark.GLMark": "requires SDL, GLEW, and a GL display",
    "Benchmark.gtkperf": "requires GTK2 and a display",
    "Benchmark.x11perf": "requires an X11 display and timing configuration",
    "Benchmark.blobsallad": "requires SDL and an X11 display",
    "Functional.commonAPI_C++": "requires CommonAPI C++ libraries and headers",
    "Functional.commonAPI_Dbus": "requires CommonAPI D-Bus libraries and headers",
    "Functional.commonAPI_SomeIp": "requires CommonAPI SomeIP libraries and headers",
    "Functional.vsomeip": "requires vsomeip libraries and headers",
    "Functional.thrift": "requires target thrift compiler and build libraries",
    "Functional.neon": "requires target libneon and libproxy libraries",
    "Functional.libwebsocket": "legacy libwebsockets requires OpenSSL 1.x API",
    "Functional.pppd": "requires target pppd/chat and virtual serial support",
    "Functional.librsvg": "legacy librsvg 2.40 test stack; SDK provides librsvg 2.57",
    "Functional.glib2": "legacy glib 2.46 test stack; SDK provides glib 2.78",
    "Functional.glib": "legacy glib 2.22/2.46/2.48 test stack; SDK provides glib 2.78",
}
_PRIVILEGED_TESTS = {
    "Functional.glibc": (
        "modifies /etc/nsswitch.conf and creates users; "
        "requires a writable root filesystem"
    ),
}
_NETWORK_NAME_PATTERNS = ("from_host",)
_NETWORK_NAMES = {
    "Benchmark.iperf",
    "Benchmark.iperf3",
    "Benchmark.netperf",
    "Functional.netperf",
}
_LARGE_SUITE_NAMES = {
    "Functional.LTP",
    "Functional.LTP_one_test",
    "Functional.kselftest",
    "Functional.kselftest_compile_install",
    "Benchmark.kselftest_size",
    "Functional.kernel_build",
    "Functional.ptest",
    "Functional.autopkgtest",
}


@dataclass
class InventoryEntry:
    """Inventory data for one Fuego test directory."""

    name: str
    path: str
    category: str
    fuego_type: str | None = None
    license: str | None = None
    author: str | None = None
    maintainer: str | None = None
    test_version: str | None = None
    tags: list[str] = field(default_factory=list)
    specs: list[str] = field(default_factory=list)
    fail_cases: int = 0
    tarballs: list[str] = field(default_factory=list)
    git_repos: list[str] = field(default_factory=list)
    shared_sources: list[str] = field(default_factory=list)
    source_urls: list[str] = field(default_factory=list)
    source_version_hint: str | None = None
    build_system: str = "none"
    toolchain_required: bool = False
    uses_deploy: bool = False
    phases: list[str] = field(default_factory=list)
    required_programs: list[str] = field(default_factory=list)
    has_parser: bool = False
    has_criteria: bool = False
    references: list[str] = field(default_factory=list)
    has_chart: bool = False
    patches: list[str] = field(default_factory=list)
    data_files: list[str] = field(default_factory=list)
    manifest_package: str | None = None
    manifest_version: str | None = None
    migrated: bool = False
    incomplete: bool = False
    migration_status: str = "ready"
    migration_class: str = "unknown"
    migration_reasons: list[str] = field(default_factory=list)
    migration_priority: int = 50
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Convert to a plain dictionary for serialization."""
        return asdict(self)


@dataclass
class Inventory:
    """Complete inventory result."""

    root: str
    tests: list[InventoryEntry]
    skipped_directories: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "root": self.root,
            "summary": summarize(self),
            "tests": [entry.to_dict() for entry in self.tests],
            "skipped_directories": self.skipped_directories,
        }


def _is_test_directory(path: Path) -> bool:
    return any((path / name).is_file() for name in _METADATA_FILES)


def _load_yaml_mapping(path: Path, errors: list[str]) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        errors.append(f"Failed to read {path.name}: {exc}")
        return {}
    if isinstance(data, dict):
        return data
    if data is not None:
        errors.append(f"{path.name} does not contain a mapping")
    return {}


def _load_json_mapping(path: Path, errors: list[str]) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"Failed to read {path.name}: {exc}")
        return {}
    if isinstance(data, dict):
        return data
    errors.append(f"{path.name} does not contain an object")
    return {}


def _extract_assignment(script: str, variable: str) -> list[str]:
    pattern = re.compile(
        rf"^\s*{re.escape(variable)}\s*=\s*(?:\"([^\"]+)\"|'([^']+)'|([^\s#]+))",
        re.MULTILINE,
    )
    values = []
    for match in pattern.finditer(script):
        value = next(group for group in match.groups() if group is not None)
        if value and value not in values:
            values.append(value)
    return values


def _extract_urls_from_tarball_src(value: Any) -> list[str]:
    urls: list[str] = []

    def visit(item: Any) -> None:
        if isinstance(item, str):
            if item.startswith(("http://", "https://", "git://", "file://")):
                urls.append(item)
        elif isinstance(item, dict):
            for key, entry in item.items():
                if isinstance(entry, str) and entry.startswith(("http://", "https://", "git://", "file://")):
                    urls.append(entry)
                elif isinstance(key, str) and key.startswith(("http://", "https://", "git://", "file://")):
                    urls.append(key)
                else:
                    visit(entry)
        elif isinstance(item, (list, tuple)):
            for entry in item:
                visit(entry)

    visit(value)
    return list(dict.fromkeys(urls))


def _extract_functions(script: str) -> list[str]:
    patterns = [
        r"^\s*function\s+(test_\w+)\s*(?:\(\))?\s*\{",
        r"^\s*(test_\w+)\s*\(\)\s*\{",
    ]
    names: list[str] = []
    for pattern in patterns:
        for match in re.finditer(pattern, script, re.MULTILINE):
            name = match.group(1)
            if name not in names:
                names.append(name)
    return names


def _clean_shell_for_detection(script: str) -> str:
    lines = []
    for line in script.splitlines():
        stripped = line.lstrip()
        if stripped.startswith("#"):
            continue
        lines.append(line)
    return "\n".join(lines)


def _detect_build_system(script: str) -> tuple[str, bool]:
    cleaned = _clean_shell_for_detection(script)
    if re.search(r"\bcmake\b", cleaned):
        return "cmake", True
    if re.search(r"(^|[\s;])(?:\./)?configure(?:\s|$|;)", cleaned, re.MULTILINE):
        return "autotools", True
    if re.search(
        r"\bmake\b|\$\{?CC\}?|\$\{?CXX\}?|\bgcc\b|\bg\+\+\b|\bclang\b",
        cleaned,
    ):
        return "make", True
    return "none", False


def _extract_shared_sources(script: str) -> list[str]:
    paths: list[str] = []
    pattern = re.compile(r"\$FUEGO_CORE/tests/([A-Za-z0-9_./+-]+)")
    for match in pattern.finditer(_clean_shell_for_detection(script)):
        path = match.group(1)
        if path not in paths:
            paths.append(path)
    return paths


def _extract_required_programs(script: str) -> list[str]:
    programs = []
    for pattern in (
        r"assert_has_program\s+([A-Za-z0-9_.+-]+)",
        r"is_on_target_path\s+([A-Za-z0-9_.+-]+)",
    ):
        for match in re.finditer(pattern, script):
            program = match.group(1)
            if program not in programs:
                programs.append(program)
    return programs


def _version_hint(tarballs: Iterable[str]) -> str | None:
    for tarball in tarballs:
        basename = Path(tarball).name
        for suffix in _ARCHIVE_SUFFIXES:
            if basename.lower().endswith(suffix):
                basename = basename[: -len(suffix)]
                break
        match = re.search(r"(?:^|[-_])(v?\d[\w.]*)$", basename)
        if match:
            return match.group(1).lstrip("v")
    return None


def _matches_any(values: set[str], names: set[str], patterns: tuple[str, ...] = ()) -> bool:
    for name in names:
        if name in values:
            return True
        lowered = name.lower()
        if any(pattern in lowered for pattern in patterns):
            return True
    return False


def classify_entry(entry: InventoryEntry) -> None:
    """Assign migration status, class, reasons, and priority to an entry."""
    names = {entry.name, Path(entry.path).name}
    entry.migration_reasons = []

    def set_state(status: str, migration_class: str, *reasons: str) -> None:
        entry.migration_status = status
        entry.migration_class = migration_class
        entry.migration_priority = _MIGRATION_PRIORITIES[migration_class]
        entry.migration_reasons = list(reasons)

    if entry.migrated:
        set_state("migrated", "migrated")
        return
    if entry.errors:
        reason = entry.errors[0].splitlines()[0]
        set_state("blocked", "malformed", f"malformed metadata: {reason}")
        return
    if entry.incomplete:
        set_state(
            "blocked",
            "incomplete",
            "fuego_test.sh contains no test definition (FIXTHIS placeholder)",
        )
        return
    if entry.shared_sources:
        set_state(
            "needs-framework",
            "shared-source",
            "uses shared Fuego source: " + ", ".join(entry.shared_sources),
        )
        return
    for name in names:
        if name in _EXTERNAL_DEPENDENCY_TESTS:
            set_state(
                "deferred",
                "external-deps",
                _EXTERNAL_DEPENDENCY_TESTS[name],
            )
            return
        if name in _PRIVILEGED_TESTS:
            set_state(
                "deferred",
                "privileged",
                _PRIVILEGED_TESTS[name],
            )
            return
    if any(
        name.startswith(prefix)
        for name in names
        for prefix in _FUEGO_META_PREFIXES
    ):
        set_state("deferred", "fuego-meta", "Fuego meta or batch test")
        return
    if _matches_any(_HARDWARE_NAMES, names, _HARDWARE_NAME_PATTERNS):
        set_state(
            "deferred",
            "hardware",
            "requires board or hardware-specific support",
        )
        return
    if _matches_any(_NETWORK_NAMES, names, _NETWORK_NAME_PATTERNS):
        set_state(
            "deferred",
            "network-peer",
            "requires a host peer or network service",
        )
        return
    if _matches_any(_LARGE_SUITE_NAMES, names):
        set_state("deferred", "large-suite", "large or external test suite")
        return
    if entry.git_repos:
        set_state(
            "ready",
            "git-source",
            "requires pinned git source checkout in manifest",
        )
        return
    if entry.toolchain_required and not (entry.tarballs or entry.source_urls):
        set_state(
            "blocked",
            "source-unavailable",
            "no source archive or repository declared",
        )
        return
    if entry.build_system == "none" or not entry.toolchain_required:
        set_state("ready", "in-target")
        return
    if len(entry.patches) >= 2 or len(entry.data_files) >= 5:
        set_state("ready", "complex-build")
        return
    if entry.patches:
        set_state("ready", "patched-build")
        return
    set_state("ready", "simple-build")


def scan_entry(path: Path, manifest: dict[str, Any]) -> InventoryEntry:
    """Scan one Fuego test directory."""
    test_name = path.name
    errors: list[str] = []
    metadata = _load_yaml_mapping(path / "test.yaml", errors)
    spec = _load_json_mapping(path / "spec.json", errors)
    script = ""
    script_path = path / "fuego_test.sh"
    if script_path.is_file():
        try:
            script = script_path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            errors.append(f"Failed to read fuego_test.sh: {exc}")

    tarballs = _extract_assignment(script, "tarball") + _extract_assignment(script, "tarfile")
    tarballs = list(dict.fromkeys(tarballs))
    git_repos = _extract_assignment(script, "gitrepo")
    shared_sources = _extract_shared_sources(script)
    source_urls = _extract_urls_from_tarball_src(metadata.get("tarball_src"))
    build_system, toolchain_required = _detect_build_system(script)
    specs = spec.get("specs") if isinstance(spec.get("specs"), dict) else {}
    fail_cases = spec.get("fail_case") if isinstance(spec.get("fail_case"), list) else []

    local_files = sorted(item.name for item in path.iterdir() if item.is_file())
    patches = [name for name in local_files if name.lower().endswith(_PATCH_SUFFIXES)]
    references = [name for name in local_files if name in _REFERENCE_FILES]
    data_files_raw = metadata.get("data_files", [])
    data_files = []
    if isinstance(data_files_raw, list):
        data_files = [str(item) for item in data_files_raw if isinstance(item, (str, int, float))]
    tags_raw = metadata.get("tags", [])
    tags = [str(tag) for tag in tags_raw] if isinstance(tags_raw, list) else []
    for archive in local_files:
        if archive.lower().endswith(_ARCHIVE_SUFFIXES) and archive not in data_files:
            data_files.append(archive)

    category = str(spec.get("testName") or metadata.get("type") or test_name.split(".")[0])
    if "." in category and category.split(".")[0] in {"Functional", "Benchmark"}:
        category = category.split(".")[0]

    entry = InventoryEntry(
        name=test_name,
        path=str(path),
        category=category,
        fuego_type=metadata.get("type"),
        license=metadata.get("license"),
        author=metadata.get("author"),
        maintainer=metadata.get("maintainer"),
        test_version=str(metadata.get("version")) if metadata.get("version") is not None else None,
        tags=tags,
        specs=sorted(str(name) for name in specs),
        fail_cases=len(fail_cases),
        tarballs=tarballs,
        git_repos=git_repos,
        shared_sources=shared_sources,
        source_urls=source_urls,
        source_version_hint=_version_hint(tarballs) or _version_hint(data_files),
        build_system=build_system,
        toolchain_required=toolchain_required,
        uses_deploy=bool(re.search(r"^\s*put\b|\bput\s+-r\b", script, re.MULTILINE)),
        phases=_extract_functions(script),
        required_programs=_extract_required_programs(script),
        has_parser=(path / "parser.py").is_file(),
        has_criteria=(path / "criteria.json").is_file(),
        references=references,
        has_chart=(path / "chart_config.json").is_file(),
        patches=patches,
        data_files=data_files,
        incomplete=bool(_NO_TEST_DEFINITION_RE.search(script)),
        errors=errors,
    )

    for package_name, package in manifest.items():
        if package.fuego_name == entry.name:
            entry.manifest_package = package_name
            entry.manifest_version = package.version
            entry.migrated = True
            break
    classify_entry(entry)
    return entry


def scan_fuego_tests(
    root: str | Path,
    *,
    manifest_path: str | Path | None = None,
) -> Inventory:
    """Scan ``root`` for Fuego test directories and classify them."""
    root_path = Path(root).expanduser().resolve()
    if not root_path.is_dir():
        raise FileNotFoundError(f"Fuego tests directory not found: {root_path}")
    manifest: dict[str, Any] = {}
    if manifest_path is not None:
        try:
            manifest = load_manifest(manifest_path)
        except ManifestError as exc:
            # Keep the inventory usable even if the manifest is still being edited.
            manifest = {}
            manifest_error = str(exc)
        else:
            manifest_error = None
    else:
        manifest_error = None

    entries: list[InventoryEntry] = []
    skipped: list[str] = []
    for child in sorted(root_path.iterdir(), key=lambda item: item.name):
        if not child.is_dir():
            continue
        if not _is_test_directory(child):
            skipped.append(child.name)
            continue
        entries.append(scan_entry(child, manifest))
    if manifest_error and entries:
        entries[0].errors.append(f"Manifest error: {manifest_error}")
    return Inventory(root=str(root_path), tests=entries, skipped_directories=skipped)


def summarize(inventory: Inventory) -> dict[str, Any]:
    """Return aggregate counts for an inventory."""
    entries = inventory.tests
    by_category = Counter(entry.category for entry in entries)
    by_build_system = Counter(entry.build_system for entry in entries)
    by_status = Counter(entry.migration_status for entry in entries)
    by_class = Counter(entry.migration_class for entry in entries)
    return {
        "total": len(entries),
        "by_category": dict(sorted(by_category.items())),
        "by_build_system": dict(sorted(by_build_system.items())),
        "by_migration_status": dict(sorted(by_status.items())),
        "by_migration_class": dict(sorted(by_class.items())),
        "toolchain_required": sum(1 for entry in entries if entry.toolchain_required),
        "in_target": sum(1 for entry in entries if entry.build_system == "none"),
        "uses_deploy": sum(1 for entry in entries if entry.uses_deploy),
        "with_specs": sum(1 for entry in entries if entry.specs),
        "with_parser": sum(1 for entry in entries if entry.has_parser),
        "with_criteria": sum(1 for entry in entries if entry.has_criteria),
        "with_patches": sum(1 for entry in entries if entry.patches),
        "migrated": sum(1 for entry in entries if entry.migrated),
        "ready": sum(1 for entry in entries if entry.migration_status == "ready"),
        "needs_framework": sum(
            1 for entry in entries if entry.migration_status == "needs-framework"
        ),
        "deferred": sum(1 for entry in entries if entry.migration_status == "deferred"),
        "blocked": sum(1 for entry in entries if entry.migration_status == "blocked"),
        "with_errors": sum(1 for entry in entries if entry.errors),
        "skipped_directories": len(inventory.skipped_directories),
    }


def render_summary(inventory: Inventory) -> str:
    """Render a human-readable migration summary."""
    summary = summarize(inventory)
    lines = [
        f"Root: {inventory.root}",
        f"Total Fuego tests: {summary['total']}",
        f"Categories: {', '.join(f'{k}={v}' for k, v in summary['by_category'].items())}",
        "Build systems: " + ", ".join(f"{k}={v}" for k, v in summary["by_build_system"].items()),
        f"In-target (no toolchain): {summary['in_target']}",
        f"Toolchain required: {summary['toolchain_required']}",
        f"Uses deploy: {summary['uses_deploy']}",
        f"With specs: {summary['with_specs']}",
        f"With parser: {summary['with_parser']}",
        f"With criteria: {summary['with_criteria']}",
        f"With patches: {summary['with_patches']}",
        "Migration status: "
        + ", ".join(f"{k}={v}" for k, v in summary["by_migration_status"].items()),
        "Migration classes: "
        + ", ".join(f"{k}={v}" for k, v in summary["by_migration_class"].items()),
        f"Migrated: {summary['migrated']}",
        f"Ready: {summary['ready']}",
        f"Needs framework: {summary['needs_framework']}",
        f"Deferred: {summary['deferred']}",
        f"Blocked: {summary['blocked']}",
        f"With scan errors: {summary['with_errors']}",
        f"Skipped non-test directories: {summary['skipped_directories']}",
    ]
    return "\n".join(lines)


def render_yaml(inventory: Inventory) -> str:
    return yaml.safe_dump(inventory.to_dict(), sort_keys=False)


def render_json(inventory: Inventory) -> str:
    return json.dumps(inventory.to_dict(), indent=2) + "\n"


def render_markdown(inventory: Inventory) -> str:
    summary = summarize(inventory)
    lines = [
        "# Fuego migration inventory",
        "",
        f"- Root: `{inventory.root}`",
        f"- Total tests: {summary['total']}",
        f"- In-target: {summary['in_target']}",
        f"- Toolchain required: {summary['toolchain_required']}",
        f"- Migrated: {summary['migrated']}",
        f"- Ready: {summary['ready']}",
        f"- Deferred: {summary['deferred']}",
        f"- Blocked: {summary['blocked']}",
        "",
        "| Test | Category | Build system | Status | Class | Reasons | Toolchain | Specs | Parser | Criteria | Patches | Migrated |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for entry in inventory.tests:
        reasons = "; ".join(entry.migration_reasons)
        lines.append(
            f"| {entry.name} | {entry.category} | {entry.build_system} | "
            f"{entry.migration_status} | {entry.migration_class} | {reasons} | "
            f"{'yes' if entry.toolchain_required else 'no'} | {len(entry.specs)} | "
            f"{'yes' if entry.has_parser else 'no'} | {'yes' if entry.has_criteria else 'no'} | "
            f"{len(entry.patches)} | {'yes' if entry.migrated else 'no'} |"
        )
    return "\n".join(lines) + "\n"


def render_backlog(inventory: Inventory) -> str:
    """Render a migration backlog ordered by priority."""
    lines = ["# Fuego migration backlog", ""]
    sections = (
        ("ready", "Ready"),
        ("needs-framework", "Needs framework"),
        ("deferred", "Deferred"),
        ("blocked", "Blocked"),
        ("migrated", "Migrated"),
    )
    for status, title in sections:
        entries = sorted(
            (entry for entry in inventory.tests if entry.migration_status == status),
            key=lambda entry: (entry.migration_priority, entry.name),
        )
        lines.append(f"## {title} ({len(entries)})")
        lines.append("")
        for entry in entries:
            reason = ""
            if entry.migration_reasons:
                reason = " — " + "; ".join(entry.migration_reasons)
            lines.append(
                f"- {entry.name} [{entry.migration_class}, priority "
                f"{entry.migration_priority}]{reason}"
            )
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render(inventory: Inventory, fmt: str) -> str:
    """Render inventory in the requested format."""
    renderers = {
        "summary": render_summary,
        "yaml": render_yaml,
        "json": render_json,
        "markdown": render_markdown,
        "backlog": render_backlog,
    }
    try:
        renderer = renderers[fmt]
    except KeyError as exc:
        raise ValueError(f"Unsupported output format: {fmt}") from exc
    return renderer(inventory)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Inventory Fuego tests for migration to pytest/Labgrid")
    parser.add_argument(
        "root",
        nargs="?",
        default="~/work/michael/fuego-core/tests",
        help="fuego-core tests directory (default: %(default)s)",
    )
    parser.add_argument(
        "--manifest",
        default=None,
        help="optional packages.yaml manifest used to mark migrated tests",
    )
    parser.add_argument(
        "--format",
        choices=("summary", "yaml", "json", "markdown", "backlog"),
        default="summary",
        help="output format (default: %(default)s)",
    )
    parser.add_argument("-o", "--output", default=None, help="write report to a file instead of stdout")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    manifest_path = Path(args.manifest).expanduser() if args.manifest else None
    try:
        inventory = scan_fuego_tests(args.root, manifest_path=manifest_path)
    except (FileNotFoundError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 2
    output = render(inventory, args.format)
    if args.output:
        output_path = Path(args.output).expanduser()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
