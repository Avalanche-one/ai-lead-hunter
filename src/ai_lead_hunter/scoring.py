from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .analysis import LeadAnalysis


@dataclass(frozen=True)
class ScoringResult:
    score: int
    qualified: bool


def score_lead(
    analysis: LeadAnalysis,
    *,
    confirmed_automation_signal: bool = False,
    has_corporate_contact: bool = False,
    threshold: int = 75,
) -> ScoringResult:
    """Score confirmed criteria and apply the mandatory qualification checks."""
    criteria = (
        (analysis.is_target_customer, 25),
        (analysis.has_support_vacancy, 25),
        (analysis.has_repetitive_tasks, 20),
        (confirmed_automation_signal, 20),
        (has_corporate_contact, 10),
    )
    score = sum(points for criterion, points in criteria if criterion is True)

    qualified = (
        score >= threshold
        and analysis.is_target_customer is True
        and analysis.sufficient_data is True
        and confirmed_automation_signal is True
    )

    return ScoringResult(score=score, qualified=qualified)
