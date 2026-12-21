import httpx
import pytest

from ai_lead_hunter import analysis


@pytest.mark.parametrize(
    "result", [{}, {"candidates": [{"finishReason": "MAX_TOKENS"}]}]
)
def test_analyze_employer_rejects_incomplete_response(result: dict) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=result)

    with (
        httpx.Client(transport=httpx.MockTransport(handler)) as client,
        pytest.raises(ValueError, match="Gemini"),
    ):
        analysis.analyze_employer(
            client, "test-key", analysis.DEFAULT_MODEL, {"evidence": []}
        )
