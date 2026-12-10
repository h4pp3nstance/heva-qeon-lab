"""Qash-shop/item-use answering peer on top of DecodedPeer (moved verbatim)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .common.codec_peer import DecodedPeer
from pathlib import Path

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
                 connection_id: int = 0):
        super().__init__(steps, log_path, on_frame)
        self.connection_id = connection_id
        self.shop = shop
        self.warps = warps
        self.tutorial = tutorial
        self.combat = combat
        self.persistence = persistence
        self.quest = quest
        self.gm = gm
        if gm is not None:
            # GM chat may arrive before the transcript is exhausted; claiming
            # it keeps DecodedPeer from rejecting the frame as unexpected.
            persisted = persistence.claim if persistence is not None else None
            self.claim = lambda frame: (gm.owns(frame)
                                        or (persisted is not None and persisted(frame)))
        elif persistence is not None:
            self.claim = persistence.claim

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
                               and self.persistence.owns(self.steps[step - 1]))]
        for frame in frames:
            if self.persistence is not None:
                replies.extend(self.persistence.handle(frame))
                if (self.persistence.close_requested
                        and self.persistence.close_for is None):
                    # Scope the leave-close to THIS connection: the
                    # shared Persistence object must not slam every
                    # other session loop shut on its next frame.
                    self.persistence.close_for = self.connection_id or None
            if self.shop is not None:
                generated = self.shop.answer(frame)
                if generated is not None:
                    replies.append(generated)
            if self.warps is not None:
                warped = self.warps.answer(frame)
                if warped is not None:
                    replies.append(warped)
            if self.tutorial is not None:
                replies.extend(self.tutorial.answer(frame))
            if self.combat is not None:
                replies.extend(self.combat.answer(frame))
            if self.quest is not None:
                replies.extend(self.quest.answer(frame))
            if self.gm is not None:
                replies.extend(self.gm.answer(frame))
        return replies
