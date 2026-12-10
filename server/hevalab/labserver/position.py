"""Shared player position-report window (Fase 5b extraction).

Both drivers track where the player last reported standing
(POSITION_SAMPLE_WINDOW seconds) and hand the samples to
SkillResponder's second-tick interpolation. Moved verbatim from
combat.py; TutorialTriggers and ZoneCombat mix it in unchanged.
"""

from __future__ import annotations

from .constants import POSITION_SAMPLE_WINDOW
from .proto import unpack_position


class PositionSamples:
    """The trailing position-report window the skill tick interpolates against.

    Requires ``self.clock`` and ``self.position_samples`` on the
    mixing-in class.
    """

    def _sample_position(self, packed: str) -> None:
        """Keep the last POSITION_SAMPLE_WINDOW seconds of position reports."""
        decoded = unpack_position(packed)
        if decoded is None:
            return
        now = self.clock()
        self.position_samples.append((now, decoded[0], decoded[1]))
        cutoff = now - POSITION_SAMPLE_WINDOW
        if self.position_samples[0][0] < cutoff:
            self.position_samples = [sample for sample in self.position_samples
                                     if sample[0] >= cutoff]

    def _skill_position(self) -> list[tuple[float, float, float]]:
        """Timestamped position reports for the skill tick interpolation."""
        return self.position_samples
