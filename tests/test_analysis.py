import json
from pathlib import Path

import httpx
import pytest

from ai_lead_hunter import analysis
from ai_lead_hunter.analysis import (
    AutomationOpportunity,
    Evidence,
    LeadAnalysis,
    validate_evidence,
)
from ai_lead_hunter.offer import OFFER_INSTRUCTIONS, Offer

SOURCE = Evidence(
    id="E1",
    source_url="https://example.com/job",
    excerpt="Processes customer requests",
)

TEST_OFFER = Offer(
    subject="Ідея для обробки заявок у Тестовому магазині",
    body=(
        "Вітаю команду Тестового магазину! У вашій вакансії згадано прийом та "
        "обробку клієнтських заявок. Якщо частину звернень можна згрупувати за темами, "
        "AI-помічник міг би підготувати короткий опис заявки та запропонувати чернетку "
        "відповіді на основі погоджених матеріалів. Менеджер перевіряв би кожну "
        "чернетку перед відправленням і самостійно опрацьовував нестандартні випадки. "
        "Так можна перевірити, чи зменшиться кількість ручних дій без втрати контролю "
        "над відповідями. Почати можна з невеликої добірки знеособлених прикладів та "
        "оцінити зручність такого процесу разом із командою. Чи було б вам цікаво "
        "обговорити, для яких заявок такий пілот міг би бути корисним?"
    ),
)


def make_analysis(evidence: Evidence, evidence_ids: list[str]) -> LeadAnalysis:
    return LeadAnalysis(
        industry="Retail",
        company_summary="Online store",
        is_target_customer=True,
        has_support_vacancy=None,
        has_repetitive_tasks=None,
        automation_opportunities=[
            AutomationOpportunity(
                hypothesis="A request triage assistant could help.",
                evidence_ids=evidence_ids,
            )
        ],
        evidence=[evidence],
        proposed_solution=None,
        reasoning="The vacancy describes handling requests.",
        sufficient_data=True,
    )


def test_validate_evidence_accepts_exact_source_and_reference() -> None:
    validate_evidence(make_analysis(SOURCE, ["E1"]), [SOURCE])


@pytest.mark.parametrize(
    "changes", [{"source_url": "https://example.com/other"}, {"excerpt": "New claim"}]
)
def test_validate_evidence_rejects_altered_source(changes: dict[str, str]) -> None:
    altered = SOURCE.model_copy(update=changes)
    with pytest.raises(ValueError, match="Evidence does not match input"):
        validate_evidence(make_analysis(altered, ["E1"]), [SOURCE])


@pytest.mark.parametrize("evidence_ids", [[], ["E2"]])
def test_validate_evidence_rejects_opportunities_without_valid_references(
    evidence_ids: list[str],
) -> None:
    with pytest.raises(ValueError, match="lacks valid evidence references"):
        validate_evidence(make_analysis(SOURCE, evidence_ids), [SOURCE])


@pytest.mark.parametrize(
    ("signals", "expected_flags", "score", "qualified"),
    [
        ({"vacancy": {"status": "unknown"}}, (None, None), 25, False),
        ({"vacancy": {"status": "open"}}, (True, None), 50, False),
        ({"repetitive_tasks_confirmed": True}, (None, True), 45, False),
        ({"repetitive_tasks_confirmed": False}, (None, None), 25, False),
        (
            {
                "repetitive_tasks_confirmed": True,
                "confirmed_automation_signal": True,
                "has_corporate_contact": True,
            },
            (None, True),
            75,
            True,
        ),
    ],
)
def test_main_writes_validated_structured_response(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    signals: dict,
    expected_flags: tuple[bool | None, bool | None],
    score: int,
    qualified: bool,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    analysis.INPUT_PATH.parent.mkdir()
    payload = {
        "company_name": "Тестовий магазин",
        "website": None,
        "evidence": [SOURCE.model_dump()],
        **signals,
    }
    analysis.INPUT_PATH.write_text(json.dumps(payload), encoding="utf-8")
    model_answer = make_analysis(SOURCE, ["E1"])
    model_answer.has_support_vacancy = True
    model_answer.has_repetitive_tasks = True

    request_count = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal request_count
        request_count += 1
        assert request.method == "POST"
        assert request.url == httpx.URL(
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-3.1-flash-lite:generateContent"
        )
        assert request.headers["x-goog-api-key"] == "test-key"
        sent = json.loads(request.content)
        content = json.loads(sent["contents"][0]["parts"][0]["text"])
        if request_count == 1:
            assert sent["systemInstruction"] == {
                "parts": [{"text": analysis.INSTRUCTIONS}]
            }
            assert content == payload
            assert sent["generationConfig"] == {
                "responseMimeType": "application/json",
                "responseJsonSchema": LeadAnalysis.model_json_schema(),
            }
            response_text = model_answer.model_dump_json()
        else:
            assert qualified and request_count == 2
            assert sent["systemInstruction"] == {
                "parts": [{"text": OFFER_INSTRUCTIONS}]
            }
            assert (
                sent["generationConfig"]["responseJsonSchema"]
                == Offer.model_json_schema()
            )
            assert content["company_name"] == payload["company_name"]
            assert content["evidence"] == payload["evidence"]
            response_text = TEST_OFFER.model_dump_json()
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {"parts": [{"text": response_text}]},
                    }
                ]
            },
        )

    client_class = httpx.Client

    def mock_client(*, timeout: float) -> httpx.Client:
        return client_class(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(analysis.httpx, "Client", mock_client)
    analysis.main()

    assert request_count == (2 if qualified else 1)
    expected = model_answer.model_dump()
    expected["has_support_vacancy"], expected["has_repetitive_tasks"] = expected_flags
    expected.update(
        score=score,
        qualified=qualified,
        offer=TEST_OFFER.model_dump() if qualified else None,
    )
    assert json.loads(analysis.OUTPUT_PATH.read_text(encoding="utf-8")) == expected


def test_offer_failure_preserves_scored_analysis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output_path = tmp_path / "analysis.json"
    monkeypatch.setattr(analysis, "OUTPUT_PATH", output_path)
    lead = make_analysis(SOURCE, ["E1"])
    lead.has_support_vacancy = True
    payload = {
        "company_name": "Тестовий магазин",
        "confirmed_automation_signal": True,
        "has_corporate_contact": True,
    }

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(httpx.HTTPStatusError),
    ):
        analysis.save_scored_analysis(
            lead,
            payload,
            client=client,
            api_key="test-key",
            model=analysis.DEFAULT_MODEL,
        )

    result = json.loads(output_path.read_text(encoding="utf-8"))
    assert (result["score"], result["qualified"], result["offer"]) == (80, True, None)


@pytest.mark.parametrize(
    "result", [{}, {"candidates": [{"finishReason": "MAX_TOKENS"}]}]
)
def test_analyze_lead_rejects_incomplete_response(result: dict) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=result)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(ValueError, match="Gemini"),
    ):
        analysis.analyze_lead(
            client, "test-key", analysis.DEFAULT_MODEL, {"evidence": []}
        )
