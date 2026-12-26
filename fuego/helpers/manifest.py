# SPDX-License-Identifier: Apache-2.0
"""Load and validate Fuego package manifests."""
from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

_SHA256_RE = re.compile(r"^[0-9a-fA-F]{64}$")
_GIT_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{40}$")
_KNOWN_FIELDS = {
    "category",
    "fuego_name",
    "upstream",
    "version",
    "url",
    "sha256",
    "source_type",
    "git_ref",
    "git_commit",
    "build_system",
    "patches",
    "toolchain_required",
    "expected_arch",
    "tags",
    "metadata",
}


class ManifestError(RuntimeError):
    """Raised when a package manifest is malformed."""


@dataclass(frozen=True)
class PatchSpec:
    """Description of one patch applied to an unpacked source tree."""

    path: str
    strip: int = 1

    def resolve(self, root: Path) -> Path:
        patch_path = Path(self.path)
        if patch_path.is_absolute():
            return patch_path
        return root / patch_path


@dataclass(frozen=True)
class PackageSpec:
    """Pinned package metadata for a migrated Fuego test."""

    name: str
    version: str
    url: str | None = None
    sha256: str | None = None
    source_type: str = "archive"
    git_ref: str | None = None
    git_commit: str | None = None
    category: str = "functional"
    fuego_name: str | None = None
    upstream: str | None = None
    build_system: str = "make"
    patches: tuple[PatchSpec, ...] = ()
    toolchain_required: bool = True
    expected_arch: str | None = None
    tags: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def resolve_patches(self, root: Path) -> list[tuple[Path, int]]:
        """Resolve package patch paths and strip levels against ``root``."""
        return [(patch.resolve(root), patch.strip) for patch in self.patches]


def _parse_patches(name: str, raw: Any) -> tuple[PatchSpec, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list):
        raise ManifestError(f"Package {name!r}: patches must be a list")
    patches = []
    for entry in raw:
        if isinstance(entry, str):
            patches.append(PatchSpec(path=entry))
        elif isinstance(entry, Mapping):
            path = entry.get("path") or entry.get("file")
            if not isinstance(path, str) or not path:
                raise ManifestError(f"Package {name!r}: patch entry requires 'path'")
            strip = entry.get("strip", 1)
            if not isinstance(strip, int) or strip < 0:
                raise ManifestError(f"Package {name!r}: patch strip must be a non-negative integer")
            patches.append(PatchSpec(path=path, strip=strip))
        else:
            raise ManifestError(f"Package {name!r}: invalid patch entry {entry!r}")
    return tuple(patches)


def _parse_package(name: str, data: Any) -> PackageSpec:
    if not isinstance(data, Mapping):
        raise ManifestError(f"Package {name!r}: specification must be a mapping")
    version = data.get("version")
    if not isinstance(version, str) or not version.strip():
        raise ManifestError(f"Package {name!r}: version is required")
    build_system = str(data.get("build_system", "make"))
    source_type = str(data.get("source_type", "archive"))
    if source_type not in {"archive", "file", "git"}:
        raise ManifestError(
            f"Package {name!r}: source_type must be 'archive', 'file', or 'git'"
        )
    url = data.get("url")
    sha256 = data.get("sha256")
    git_ref = data.get("git_ref")
    git_commit = data.get("git_commit")
    if git_commit is not None and (
        not isinstance(git_commit, str) or not _GIT_COMMIT_RE.match(git_commit)
    ):
        raise ManifestError(
            f"Package {name!r}: git_commit must be a 40-character hex digest"
        )
    if git_ref is not None and (
        not isinstance(git_ref, str)
        or not git_ref.strip()
        or git_ref.startswith("-")
        or any(char.isspace() for char in git_ref)
    ):
        raise ManifestError(
            f"Package {name!r}: git_ref must be a ref without whitespace"
        )
    if build_system != "none":
        if not isinstance(url, str) or not url.strip():
            raise ManifestError(f"Package {name!r}: url is required for build_system {build_system!r}")
        if source_type == "git":
            if git_commit is None:
                raise ManifestError(
                    f"Package {name!r}: git source requires git_commit"
                )
        elif not isinstance(sha256, str) or not _SHA256_RE.match(sha256):
            raise ManifestError(f"Package {name!r}: sha256 must be a 64-character hex digest")
    elif source_type == "git" and git_commit is None:
        raise ManifestError(f"Package {name!r}: git source requires git_commit")
    elif sha256 is not None and (not isinstance(sha256, str) or not _SHA256_RE.match(sha256)):
        raise ManifestError(f"Package {name!r}: sha256 must be a 64-character hex digest")
    if source_type == "git" and sha256 is not None and (
        not isinstance(sha256, str) or not _SHA256_RE.match(sha256)
    ):
        raise ManifestError(f"Package {name!r}: sha256 must be a 64-character hex digest")

    tags = data.get("tags", ())
    if not isinstance(tags, (list, tuple)) or not all(isinstance(tag, str) for tag in tags):
        raise ManifestError(f"Package {name!r}: tags must be a list of strings")

    toolchain_required = data.get("toolchain_required", build_system != "none")
    if not isinstance(toolchain_required, bool):
        raise ManifestError(f"Package {name!r}: toolchain_required must be a boolean")

    known = {key: value for key, value in data.items() if key in _KNOWN_FIELDS}
    extra = {key: value for key, value in data.items() if key not in _KNOWN_FIELDS}
    metadata = dict(known.get("metadata") or {})
    metadata.update(extra)

    return PackageSpec(
        name=name,
        version=version,
        url=url,
        sha256=sha256,
        source_type=source_type,
        git_ref=git_ref,
        git_commit=git_commit.lower() if isinstance(git_commit, str) else None,
        category=str(data.get("category", "functional")),
        fuego_name=data.get("fuego_name"),
        upstream=data.get("upstream"),
        build_system=build_system,
        patches=_parse_patches(name, data.get("patches")),
        toolchain_required=toolchain_required,
        expected_arch=data.get("expected_arch"),
        tags=tuple(tags),
        metadata=metadata,
    )


def load_manifest(path: str | Path = "fuego/manifests/packages.yaml") -> dict[str, PackageSpec]:
    """Load a package manifest from ``path``.

    The file may contain a ``packages`` mapping or a direct mapping of package
    names to package specifications.
    """
    manifest_path = Path(path)
    try:
        data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ManifestError(f"Unable to read manifest {manifest_path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ManifestError(f"Invalid YAML in manifest {manifest_path}: {exc}") from exc

    if data is None:
        return {}
    if not isinstance(data, Mapping):
        raise ManifestError(f"Manifest {manifest_path} must be a mapping")
    packages = data.get("packages", data)
    if not isinstance(packages, Mapping):
        raise ManifestError(f"Manifest {manifest_path}: 'packages' must be a mapping")

    result: dict[str, PackageSpec] = {}
    for name, spec in packages.items():
        if not isinstance(name, str) or not name:
            raise ManifestError(f"Manifest {manifest_path}: package name must be a non-empty string")
        result[name] = _parse_package(name, spec)
    return result
