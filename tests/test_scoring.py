import pytest

from ai_lead_hunter.analysis import LeadAnalysis
from ai_lead_hunter.scoring import ScoringResult, score_lead


def make_analysis(
    *,
    is_target_customer: bool | None = True,
    has_support_vacancy: bool | None = None,
    has_repetitive_tasks: bool | None = None,
    sufficient_data: bool = True,
) -> LeadAnalysis:
    return LeadAnalysis(
        industry="Retail",
        company_summary="Test online store",
        is_target_customer=is_target_customer,
        has_support_vacancy=has_support_vacancy,
        has_repetitive_tasks=has_repetitive_tasks,
        automation_opportunities=[],
        evidence=[],
        proposed_solution=None,
        reasoning="Scoring test input.",
        sufficient_data=sufficient_data,
    )


def test_unknown_criteria_add_no_points() -> None:
    assert score_lead(make_analysis()) == ScoringResult(score=25, qualified=False)
    assert score_lead(make_analysis(is_target_customer=None)) == ScoringResult(
        score=0, qualified=False
    )


@pytest.mark.parametrize(
    ("threshold", "sufficient_data", "has_contact", "expected_score", "qualified"),
    [
        (75, True, True, 75, True),
        (75, False, True, 75, False),
        (76, True, True, 75, False),
        (75, True, False, 65, False),
    ],
)
def test_qualification_threshold(
    threshold: int,
    sufficient_data: bool,
    has_contact: bool,
    expected_score: int,
    qualified: bool,
) -> None:
    analysis = make_analysis(has_repetitive_tasks=True, sufficient_data=sufficient_data)

    result = score_lead(
        analysis,
        confirmed_automation_signal=True,
        has_corporate_contact=has_contact,
        threshold=threshold,
    )

    assert result == ScoringResult(score=expected_score, qualified=qualified)


@pytest.mark.parametrize(
    ("is_target_customer", "confirmed_signal", "expected_score", "qualified"),
    [
        (True, True, 100, True),
        (None, True, 75, False),
        (True, False, 80, False),
    ],
)
def test_score_alone_does_not_override_qualification_checks(
    is_target_customer: bool | None,
    confirmed_signal: bool,
    expected_score: int,
    qualified: bool,
) -> None:
    analysis = make_analysis(
        is_target_customer=is_target_customer,
        has_support_vacancy=True,
        has_repetitive_tasks=True,
    )

    assert score_lead(
        analysis,
        confirmed_automation_signal=confirmed_signal,
        has_corporate_contact=True,
    ) == ScoringResult(score=expected_score, qualified=qualified)
