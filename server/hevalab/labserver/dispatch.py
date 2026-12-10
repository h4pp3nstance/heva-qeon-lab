"""Ordered driver dispatch for decoded frames (Fase 2 Gate B).

One routing implementation shared by the live session peer
(``peer.PurchasePeer``) and the golden Responder, replacing the two
hand-copied fan-out loops. Semantics are deliberately identical to
the historical fan-out in ``peer.feed``:

- Drivers answer in a fixed order: persistence, shop, warps, tutorial,
  combat, quest, gm. Every attached driver *observes* every frame
  (position reports are sampled by several drivers at once, and the
  0x52 select frame feeds both SkillResponder selection and quest
  accept), so specs are taps by default. A spec may carry a ``when``
  predicate over the per-connection ``FrameContext`` for role/attach
  gating; no spec terminates dispatch early.
- Return shapes are normalised here: shop/warps answer a single
  ``(step, bytes)`` tuple or None, the rest answer lists. Peer replies
  keep driver-returned steps; the golden grouped view discards them
  per driver name, exactly as Responder.answers always did.
- Transcript ownership stays a separate predicate from frame
  answering: ``owns_transcript`` (persistence drops the recorded
  reply) and ``claims_unexpected`` (gm/persistence claim frames the
  transcript did not expect) mirror the old PurchasePeer lambdas.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from .map_state import CurrentMap

# Historical fan-out order. Reordering specs changes reply bytes.
DRIVER_ORDER = ("persistence", "shop", "warps", "tutorial", "combat", "quest", "gm")


@dataclass
class FrameContext:
    """Per-connection dispatch context, frozen at session start."""

    connection_id: int = 0
    role: str = "world"  # "login" | "world"
    current_map: CurrentMap | dict | None = None
    has_world: bool = False
    scheduler: Callable | None = None


@dataclass(frozen=True)
class DriverSpec:
    name: str
    driver: object
    when: Callable[[FrameContext], bool] | None = None
    # Persistence answers through handle(), every other driver through
    # answer(). The old peer fan-out called each by its own name; the
    # registry must not silently unify them (live-caught 10 Des: the
    # first login frame raised AttributeError and killed the session
    # before any reply could be sent).
    method: str = "answer"


class Dispatcher:
    """Ordered observer fan-out over the attached lab drivers."""

    def __init__(self, specs):
        self.specs = tuple(specs)

    @classmethod
    def from_drivers(cls, *, persistence=None, shop=None, warps=None,
                     tutorial=None, combat=None, quest=None, gm=None,
                     whens: dict | None = None) -> "Dispatcher":
        drivers = {"persistence": persistence, "shop": shop, "warps": warps,
                   "tutorial": tutorial, "combat": combat, "quest": quest,
                   "gm": gm}
        whens = whens or {}
        return cls(DriverSpec(name, drivers[name], whens.get(name),
                              method="handle" if name == "persistence" else "answer")
                   for name in DRIVER_ORDER if drivers[name] is not None)

    def _raw(self, spec: DriverSpec, frame: dict) -> list:
        result = getattr(spec.driver, spec.method)(frame)
        if result is None:
            return []
        if isinstance(result, tuple):
            return [result]
        return list(result)

    def _active(self, ctx: FrameContext):
        return [spec for spec in self.specs
                if spec.when is None or spec.when(ctx)]

    def feed_frame(self, frame: dict, ctx: FrameContext | None = None) -> list:
        """Peer semantics: flat (step, bytes) replies in driver order."""
        ctx = ctx or FrameContext()
        replies: list = []
        for spec in self._active(ctx):
            replies.extend(self._raw(spec, frame))
        return replies

    def feed_grouped(self, frame: dict, ctx: FrameContext | None = None) -> list:
        """Golden semantics: (driver_name, bytes) per generated reply."""
        ctx = ctx or FrameContext()
        grouped: list = []
        for spec in self._active(ctx):
            for _step, reply in self._raw(spec, frame):
                grouped.append((spec.name, reply))
        return grouped

    def owns_transcript(self, step: dict) -> bool:
        for spec in self.specs:
            if spec.name == "persistence":
                return bool(spec.driver.owns(step))
        return False

    def claims_unexpected(self, frame: dict, ctx: FrameContext | None = None) -> bool:
        for spec in self.specs:
            if spec.name == "gm" and spec.driver.owns(frame):
                return True
            if spec.name == "persistence" and spec.driver.claim(frame):
                return True
        return False
