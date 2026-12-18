import json
from collections.abc import Callable
from pathlib import Path

import httpx
import pytest

from ai_lead_hunter import cli

FIRST_VACANCY = {
    "title": "Вакансія: Менеджер, компанія Demo Store, робота у Києві — Work.ua",
    "url": "http://work.ua/jobs/12345",
    "content": "Інтернет-магазин у Києві",
}
LIST_PAGE = {
    "title": "Список вакансій",
    "url": "https://www.work.ua/jobs-kyiv-manager/",
    "content": "Results page",
}


@pytest.fixture
def tavily_cli(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[[list[httpx.Response]], None]:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TAVILY_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    client_class = httpx.Client

    def run(responses: list[httpx.Response]) -> None:
        calls = 0

        def handler(request: httpx.Request) -> httpx.Response:
            nonlocal calls
            assert request.method == "POST"
            assert str(request.url) == "https://api.tavily.com/search"
            assert request.headers["Authorization"] == "Bearer test-key"
            payload = json.loads(request.content)
            assert payload["include_domains"] == ["work.ua"]
            assert payload["max_results"] == 20
            assert payload["query"] == cli.QUERIES[calls]
            response = responses[calls]
            calls += 1
            return response

        def mock_client(*, timeout: float) -> httpx.Client:
            return client_class(transport=httpx.MockTransport(handler), timeout=timeout)

        monkeypatch.setattr(cli.httpx, "Client", mock_client)
        cli.main([])
        assert calls == len(cli.QUERIES)

    return run


def test_cli_exports_all_direct_vacancies_and_counts(
    tavily_cli: Callable[[list[httpx.Response]], None],
) -> None:
    rows = [
        FIRST_VACANCY,
        FIRST_VACANCY.copy(),
        {**FIRST_VACANCY, "url": "https://www.work.ua/jobs/12345/?ref=test"},
        {
            "title": "Вакансія: Оператор, компанія DEMO STORE, робота Київ — Work.ua",
            "url": "https://www.work.ua/jobs/45678/",
            "content": "Second vacancy for the same employer",
        },
        {
            "title": "Вакансія: Оператор, компанія Demo Store, робота у Львові — Work.ua",
            "url": "https://www.work.ua/jobs/56789/",
            "content": "Same name in another city",
        },
        {
            "title": "Вакансія: Оператор",
            "url": "https://www.work.ua/jobs/67890/",
            "content": "Unknown employer",
        },
        LIST_PAGE,
        {**FIRST_VACANCY, "url": "https://example.com/jobs/78901/"},
    ]
    tavily_cli(
        [
            httpx.Response(200, json={"results": rows[:2]}),
            httpx.Response(200, json={"results": rows[2:]}),
        ]
    )

    output = json.loads(cli.OUTPUT_PATH.read_text(encoding="utf-8"))
    assert output["queries"] == list(cli.QUERIES)
    assert output["results_count"] == 8
    assert output["direct_vacancy_count"] == 6
    assert output["unique_vacancy_count"] == 4
    assert output["duplicate_vacancy_count"] == 2
    assert output["unknown_employer_count"] == 1
    assert output["skipped_result_count"] == 2
    assert output["lead_count"] == 2
    assert output["analysis_skipped_count"] == 2
    assert "enriched_lead" not in output
    assert [[row["url"] for row in lead["vacancies"]] for lead in output["leads"]] == [
        [FIRST_VACANCY["url"], rows[3]["url"]],
        [rows[4]["url"]],
    ]
    assert output["leads"][0]["vacancies"][0]["description"] == FIRST_VACANCY["content"]


@pytest.mark.parametrize("rows", [[], [LIST_PAGE]])
def test_cli_writes_empty_shortlist_when_no_direct_vacancies(
    tavily_cli: Callable[[list[httpx.Response]], None], rows: list[dict[str, str]]
) -> None:
    tavily_cli(
        [
            httpx.Response(200, json={"results": []}),
            httpx.Response(200, json={"results": rows}),
        ]
    )

    output = json.loads(cli.OUTPUT_PATH.read_text(encoding="utf-8"))
    assert output["leads"] == []
    assert output["lead_count"] == output["unique_vacancy_count"] == 0
    assert output["skipped_result_count"] == len(rows)


@pytest.mark.parametrize("failed_query", [0, 1])
def test_cli_leaves_previous_output_on_tavily_failure(
    tavily_cli: Callable[[list[httpx.Response]], None], failed_query: int
) -> None:
    cli.OUTPUT_PATH.parent.mkdir()
    old_output = '{"lead_count": 1}'
    cli.OUTPUT_PATH.write_text(old_output, encoding="utf-8")

    responses = [
        httpx.Response(200, json={"results": [FIRST_VACANCY]}) for _ in cli.QUERIES
    ]
    responses[failed_query] = httpx.Response(503)
    with pytest.raises(SystemExit, match="Tavily returned HTTP 503"):
        tavily_cli(responses)

    assert cli.OUTPUT_PATH.read_text(encoding="utf-8") == old_output


@pytest.mark.parametrize("failure", ["http_error", "unknown_id", "no_citations"])
def test_cli_analyzes_groups_and_continues_after_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("TAVILY_API_KEY", "test-tavily-key")
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    rows = [
        {**FIRST_VACANCY, "content": "Приймати  та підтверджувати замовлення."},
        {
            "title": "Вакансія: Оператор, компанія Demo Store, робота у Києві — Work.ua",
            "url": "https://www.work.ua/jobs/45678/",
            "content": "Відповідати на запитання щодо доставки.",
        },
        {
            "title": "Вакансія: Оператор, компанія Second Store, робота у Києві — Work.ua",
            "url": "https://www.work.ua/jobs/56789/",
            "content": "Підтверджувати оплату.",
        },
        {
            "title": "Вакансія: Оператор, компанія Third Store, робота у Києві — Work.ua",
            "url": "https://www.work.ua/jobs/67890/",
            "content": "Інтернет-магазин.",
        },
    ]
    analyzed = []
    searches = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "api.tavily.com":
            query = json.loads(request.content)["query"]
            assert query == cli.QUERIES[len(searches)]
            searches.append(query)
            if query == cli.QUERIES[0]:
                return httpx.Response(200, json={"results": rows[:1]})
            duplicate = {**rows[0], "url": "https://www.work.ua/jobs/12345/?ref=test"}
            return httpx.Response(200, json={"results": [duplicate, *rows[1:]]})

        assert searches == list(cli.QUERIES)
        assert request.url.host == "generativelanguage.googleapis.com"
        assert request.url.path == "/v1beta/models/test-model:generateContent"
        assert request.headers["x-goog-api-key"] == "test-gemini-key"
        body = json.loads(request.content)
        payload = json.loads(body["contents"][0]["parts"][0]["text"])
        company = payload["company_name"]
        analyzed.append(company)

        opportunity = None
        if company == "Demo Store":
            assert {item["source_url"] for item in payload["evidence"]} == {
                rows[0]["url"],
                rows[1]["url"],
            }
            opportunity = {
                "hypothesis": "Можна автоматизувати підтвердження замовлень і відповіді про доставку.",
                "evidence_ids": ["E2", "E4", "E2"],
            }
        elif company == "Second Store":
            assert {item["id"] for item in payload["evidence"]} == {"E1", "E2"}
            if failure == "http_error":
                return httpx.Response(429, json={"error": {"message": "Rate limit"}})
            opportunity = {
                "hypothesis": "Можна автоматизувати підтвердження оплати.",
                "evidence_ids": ["E4"] if failure == "unknown_id" else [],
            }
        return httpx.Response(
            200,
            json={
                "candidates": [
                    {
                        "finishReason": "STOP",
                        "content": {
                            "parts": [
                                {
                                    "text": json.dumps(
                                        {"automation_hypothesis": opportunity}
                                    )
                                }
                            ]
                        },
                    }
                ]
            },
        )

    client_class = httpx.Client

    def mock_client(*, timeout: float) -> httpx.Client:
        return client_class(transport=httpx.MockTransport(handler), timeout=timeout)

    monkeypatch.setattr(cli.httpx, "Client", mock_client)
    cli.main([])

    output = json.loads(cli.OUTPUT_PATH.read_text(encoding="utf-8"))
    assert analyzed == ["Demo Store", "Second Store", "Third Store"]
    assert output["lead_count"] == 3
    assert output["direct_vacancy_count"] == 5
    assert output["unique_vacancy_count"] == 4
    assert output["duplicate_vacancy_count"] == 1
    assert output["hypothesis_count"] == output["analysis_error_count"] == 1
    assert output["analysis_skipped_count"] == 0
    first, second, third = output["leads"]
    assert first["analysis_status"] == "completed"
    assert first["automation_hypothesis"]["evidence_ids"] == ["E2", "E4"]
    assert first["evidence"] == [
        {"id": "E2", "source_url": rows[0]["url"], "excerpt": rows[0]["content"]},
        {"id": "E4", "source_url": rows[1]["url"], "excerpt": rows[1]["content"]},
    ]
    assert second["analysis_status"] == "failed"
    assert second["analysis_error"]
    assert second["automation_hypothesis"] is None
    assert second["evidence"] == []
    assert second["needs_review"] is True
    assert second["vacancies"][0]["url"] == rows[2]["url"]
    assert third["analysis_status"] == "completed"
    assert third["automation_hypothesis"] is None
    assert third["needs_review"] is True
