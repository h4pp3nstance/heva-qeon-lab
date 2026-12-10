"""Central path resolution for the lab (Fase 1 step 3 of the modular refactor).

One resolver replaces the per-file ``parents[N]`` derivations that meant
three different directories depending on which file asked. Dual-layout:
before the atomic top-level move the content root is ``qeon/`` (catalog,
fixtures and scenarios are siblings there); after the move it is ``data/``
at the repository root. ``resolve_paths`` probes both layouts so
intermediate commits stay runnable, and the legacy fallback is removed
in the final Fase 1 commit.

Environment overrides:
- ``HEVALAB_REPO``: repository root (else marker walk-up from this file).
- ``HEVALAB_DATA``: content root holding catalog/fixtures/scenarios.
- ``HEVALAB_VAR``: local-runtime root (defaults to <repo>/var when that
  directory exists, else the legacy <repo>/qeon/work).
- ``QEON_TABLES`` / ``QOEN_TABLES``: pinned client tables directory.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def find_repo_root(start: Path | None = None) -> Path:
    """Walk up from ``start`` (default: this file) to the repository root.

    The marker is a ``package.json`` beside a ``qeon/catalog``,
    ``data/catalog`` or ``server/hevalab`` directory, so depth changes
    from later moves cannot silently point at the wrong tree.
    """
    env = os.environ.get("HEVALAB_REPO")
    if env:
        return Path(env).expanduser().resolve()
    cur = (start or Path(__file__)).resolve()
    if cur.is_file():
        cur = cur.parent
    for cand in (cur, *cur.parents):
        if not (cand / "package.json").is_file():
            continue
        if ((cand / "qeon" / "catalog").is_dir()
                or (cand / "data" / "catalog").is_dir()
                or (cand / "server" / "hevalab").is_dir()):
            return cand
    raise FileNotFoundError(
        f"repository root not found walking up from {cur} "
        "(looked for package.json beside qeon/catalog, data/catalog, "
        "or server/hevalab; set HEVALAB_REPO to override)")


@dataclass(frozen=True)
class Paths:
    repo: Path
    data: Path        # content root: holds catalog/, fixtures/, scenarios/
    var: Path         # local runtime root (client, profile, artifacts)
    tables: Path      # pinned client .xtb directory
    catalog: Path
    fixtures: Path
    scenarios: Path
    artifacts: Path
    work: Path

    @property
    def is_post_move(self) -> bool:
        return (self.repo / "data" / "catalog").is_dir() and self.data == self.repo / "data"


def _resolve_tables(content: Path) -> Path:
    env = os.environ.get("QEON_TABLES") or os.environ.get("QOEN_TABLES")
    if env:
        return Path(env).expanduser()
    candidates = [
        content / "catalog" / "tables" / "data",   # legacy layout (pre-move)
        content / "tables" / "data",               # post-move, nesting kept
        content / "tables",                        # post-move, flattened
    ]
    for cand in candidates:
        if (cand / "skill_list.xtb").is_file() or (cand / "cash_store_id.xtb").is_file():
            return cand
    return candidates[0]


def resolve_paths(repo: Path | None = None,
                  start: Path | None = None) -> Paths:
    """Resolve every lab path once, probing the pre/post-move layouts."""
    repo_root = Path(repo).resolve() if repo else find_repo_root(start)
    env_data = os.environ.get("HEVALAB_DATA")
    if env_data:
        content = Path(env_data).expanduser().resolve()
    elif (repo_root / "data" / "catalog").is_dir():
        content = repo_root / "data"
    else:
        content = repo_root / "qeon"
    env_var = os.environ.get("HEVALAB_VAR")
    if env_var:
        var = Path(env_var).expanduser().resolve()
    elif (repo_root / "var").is_dir() and content == repo_root / "data":
        var = repo_root / "var"
    else:
        var = repo_root / "qeon" / "work"
    # Work/artifacts probe by existence, not layout flag: between the
    # atomic move and the later var/ move the runtime dirs still live
    # under qeon/ even though content already lives under data/.
    def _runtime(name: str) -> Path:
        moved = repo_root / "var" / name
        legacy = repo_root / "qeon" / name
        return moved if moved.is_dir() else legacy

    return Paths(
        repo=repo_root,
        data=content,
        var=var,
        tables=_resolve_tables(content),
        catalog=content / "catalog",
        fixtures=content / "fixtures",
        scenarios=content / "scenarios",
        artifacts=_runtime("artifacts"),
        work=_runtime("work"),
    )


def assert_required(paths: Paths | None = None) -> Paths:
    """Fail loud at server build when required content is missing.

    Names the resolved path that is absent instead of degrading
    silently (the old portal loader swallowed exactly this case).
    """
    paths = paths or resolve_paths()
    required = [
        paths.tables / "cash_store_id.xtb",
        paths.catalog / "portals.json",
        paths.fixtures,
    ]
    missing = [str(p) for p in required if not p.exists()]
    if missing:
        raise FileNotFoundError(
            "required lab content missing at resolved paths: "
            + ", ".join(missing)
            + f" (repo={paths.repo}, data={paths.data}, tables={paths.tables})")
    return paths
