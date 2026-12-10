"""Qash-shop/item-use answering peer on top of DecodedPeer (moved verbatim)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .common.codec_peer import DecodedPeer
from pathlib import Path

from .dispatch import Dispatcher, FrameContext
from .persistence import Persistence

if TYPE_CHECKING:
    from .combat import ZoneCombat
    from .gm import GmConsole
    from .quest import QuestHandler
    from .shop import QashShop
    from .tutorial import TutorialTriggers
    from .warps import PortalWarps


class PurchasePeer(DecodedPeer):
    """Transcript peer that additionally answers generated qash-shop buys and item uses.

    Those requests arrive after the world transcript is exhausted, so the
    decoded frames are inspected here instead of being added as fixture steps;
    the replies depend on live balance/bag state that a static fixture cannot
    express.
    """

    def __init__(self, steps: list[dict], log_path: Path, on_frame, shop: QashShop | None,
                 warps: PortalWarps | None = None, tutorial: TutorialTriggers | None = None,
                 combat: ZoneCombat | None = None, persistence: Persistence | None = None,
                 quest: QuestHandler | None = None, gm: GmConsole | None = None,
                 connection_id: int = 0, dispatcher=None, frame_context=None):
        super().__init__(steps, log_path, on_frame)
        self.connection_id = connection_id
        self.shop = shop
        self.warps = warps
        self.tutorial = tutorial
        self.combat = combat
        self.persistence = persistence
        self.quest = quest
        self.gm = gm
        # One routing implementation (labserver.dispatch): specs are
        # built from the attached drivers in historical fan-out order.
        # Callers that already filtered drivers per connection (accept
        # loop, boot_probe, replay) keep that attachment filtering;
        # the context carries role/map/has_world for spec predicates.
        self.dispatcher = dispatcher if dispatcher is not None else Dispatcher.from_drivers(
            persistence=persistence, shop=shop, warps=warps, tutorial=tutorial,
            combat=combat, quest=quest, gm=gm)
        self.frame_context = frame_context if frame_context is not None else FrameContext(
            connection_id=connection_id)
        if gm is not None or persistence is not None:
            # GM chat may arrive before the transcript is exhausted; claiming
            # it keeps DecodedPeer from rejecting the frame as unexpected.
            self.claim = lambda frame: self.dispatcher.claims_unexpected(
                frame, self.frame_context)

    def feed(self, data: bytes) -> list[tuple[int | str, bytes]]:
        frames = []
        forward = self.on_frame
        self.on_frame = lambda frame: (frames.append(frame), forward(frame))
        try:
            replies = super().feed(data)
        finally:
            self.on_frame = forward
        if self.persistence is not None:
            # The profile owns some replies: drop the recorded one so the
            # client renders the saved state instead of the fixture's
            # (character list always, world entry once a profile exists).
            replies = [(step, reply) for step, reply in replies
                       if not (isinstance(step, int)
                               and 0 < step <= len(self.steps)
                               and self.dispatcher.owns_transcript(self.steps[step - 1]))]
        for frame in frames:
            replies.extend(self.dispatcher.feed_frame(frame, self.frame_context))
            if self.persistence is not None:
                if (self.persistence.close_requested
                        and self.persistence.close_for is None):
                    # Scope the leave-close to THIS connection: the
                    # shared Persistence object must not slam every
                    # other session loop shut on its next frame.
                    self.persistence.close_for = self.connection_id or None
        return replies
