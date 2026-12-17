import httpx

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def search_web(client: httpx.Client, api_key: str, query: str) -> httpx.Response:
    headers = {"Authorization": f"Bearer {api_key}"}
    payload = {
        "query": query,
        "search_depth": "basic",
        "max_results": 3,
    }
    response = client.post(
        TAVILY_SEARCH_URL,
        headers=headers,
        json=payload,
    )
    response.raise_for_status()
    return response


def parse_results(payload: dict) -> list[dict[str, str]]:
    raw_results = payload["results"]
    parsed_results: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for item in raw_results:
        url = item["url"]
        if url in seen_urls:
            continue
        seen_urls.add(url)
        result = {
            "title": item["title"],
            "url": item["url"],
            "description": item["content"],
        }
        parsed_results.append(result)
    return parsed_results
