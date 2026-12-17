from ai_lead_hunter.discovery import parse_results


def test_parse_results_keeps_first_result_for_each_url() -> None:
    url_a = "https://example.com/jobs/a"
    url_b = "https://example.com/jobs/b"
    payload = {
        "results": [
            {"title": "First A", "url": url_a, "content": "Original"},
            {"title": "First B", "url": url_b, "content": "Second job"},
            {"title": "Duplicate A", "url": url_a, "content": "Duplicate"},
        ]
    }

    assert parse_results(payload) == [
        {"title": "First A", "url": url_a, "description": "Original"},
        {"title": "First B", "url": url_b, "description": "Second job"},
    ]
