"""Typed lab configuration (Fase 2 Gate B, AzerothCore severity policy).

Inventory of environment variables the lab actually reads. Severity
mirrors AzerothCore ConfigMgr as corrected by review: unknown keys
are not fatal (the environment is an open namespace), bad non-critical
values keep their current fallbacks, and only critical missing content
(the pinned tables and portal catalog the server cannot boot without)
is fatal, via paths.assert_required.

CLI flags in app.py remain the primary configuration surface; this
module only centralises the env-derived paths the composition root
needs, so factories stop freezing path defaults at import time.
"""

from __future__ import annotations

import os
from dataclasses import dataclass

from .paths import Paths, assert_required, resolve_paths

# Every env var the lab reads today, grouped by owner. Adding a new
# env read anywhere in labserver requires an entry here.
ENV_INVENTORY = {
    # paths.py / play.py
    "HEVALAB_REPO": "repository root override (paths.find_repo_root)",
    "HEVALAB_DATA": "content root override (paths.resolve_paths)",
    "HEVALAB_VAR": "runtime root override (paths.resolve_paths)",
    "QEON_TABLES": "pinned client tables directory (paths._resolve_tables)",
    "QOEN_TABLES": "historical misspelled alias of QEON_TABLES",
    "QEON_WINE": "Wine binary path (apps/play.py, labserver/app.py)",
    # labserver runtime probes / toggles
    "QEON_ISOLATED": "bwrap isolation guard (lab_startup policy)",
    "HEVA_NO_CONSOLE": "disable the HEVA> terminal console (app.py)",
    "QC_BUFF_PROBE": "buff probe mode (combat.buff_probe_mode)",
    "QC_BUFF_SYNC_HP": "buff sync HP override (combat.buff_sync_hp)",
    "QC_BUFF_SYNC_MP": "buff sync MP override (combat.buff_sync_mp)",
    "QC_ZONE_ROAM_OFF": "kill switch for zone roaming stream (combat)",
    "QEON_IMAGE": "client image dump path (image_query tooling)",
    "HEVALAB_PROFILE_BACKEND": "sqlite (default) | json (rollback hatch)",
    # legacy TS server (read in legacy/ts-server, out of labserver scope)
    "AUTH_ACCOUNTS_PATH": "legacy auth accounts file (default var/legacy/accounts.json via launch env)",
}


@dataclass(frozen=True)
class LabConfig:
    paths: Paths
    wine: str | None = None

    def assert_critical(self) -> "LabConfig":
        """Fatal only for critical missing content (see module docstring)."""
        assert_required(self.paths)
        return self


def load_config() -> LabConfig:
    return LabConfig(paths=resolve_paths(), wine=os.environ.get("QEON_WINE"))
