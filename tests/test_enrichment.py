import json

import httpx
import pytest

from ai_lead_hunter.enrichment import (
    build_vacancy_evidence,
    search_employer_website_candidates,
)


def test_build_vacancy_evidence_keeps_duties_after_the_first_nine_fragments() -> None:
    duty = "Працювати з підтвердженням замовлень."
    vacancy = {
        "title": "Менеджер інтернет-магазину",
        "url": "https://www.work.ua/jobs/12345/",
        "description": "\n".join(
            ["Вступний рядок."] * 8 + [duty] + ["Наступний рядок."] * 10
        ),
    }

    evidence = build_vacancy_evidence([vacancy])

    assert len(evidence) == 16
    assert evidence[9] == {
        "id": "E10",
        "source_url": vacancy["url"],
        "excerpt": duty,
    }


@pytest.mark.parametrize(
    ("city", "expected_query"),
    [
        (" Київ ", '"Kurumi" Київ інтернет-магазин контакти'),
        (None, '"Kurumi" інтернет-магазин контакти'),
        ("   ", '"Kurumi" інтернет-магазин контакти'),
    ],
)
def test_search_employer_website_candidates_builds_query_and_maps_results(
    city: str | None, expected_query: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert request.url == httpx.URL("https://api.tavily.com/search")
        assert request.headers["Authorization"] == "Bearer test-key"
        payload = json.loads(request.content)
        assert payload["query"] == expected_query
        assert "include_domains" not in payload
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Kurumi",
                        "url": "https://example.com/",
                        "content": "Example store description",
                    }
                ]
            },
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = search_employer_website_candidates(
            client, "test-key", " Kurumi ", city
        )

    assert results == [
        {
            "title": "Kurumi",
            "url": "https://example.com/",
            "description": "Example store description",
        }
    ]


def test_search_employer_website_candidates_skips_blank_company_name() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail(f"Unexpected request to {request.url}")

    with httpx.Client(transport=httpx.MockTransport(handler)) as client:
        results = search_employer_website_candidates(client, "test-key", "   ", "Київ")

    assert results == []
