"""Defaults for configurable Labgrid environment variables.

Labgrid resolves ``!template`` entries in environment YAML files from
``LG_*`` environment variables. This module provides the default values used
when the corresponding variables are not set by the user.
"""
from __future__ import annotations

import os

LG_LABGRID_EXPORTER_ADDRESS = "LG_LABGRID_EXPORTER_ADDRESS"
LG_LABGRID_EXPORTER_USER = "LG_LABGRID_EXPORTER_USER"

DEFAULTS: dict[str, str] = {
    LG_LABGRID_EXPORTER_ADDRESS: "192.168.1.52",
    LG_LABGRID_EXPORTER_USER: "maratona",
}


def set_labgrid_defaults() -> None:
    """Populate default ``LG_*`` variables for Labgrid environment templates."""
    for key, value in DEFAULTS.items():
        os.environ.setdefault(key, value)
