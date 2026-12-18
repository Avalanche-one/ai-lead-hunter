import re
from urllib.parse import urlsplit

import httpx

TAVILY_SEARCH_URL = "https://api.tavily.com/search"


def search_web(
    client: httpx.Client,
    api_key: str,
    query: str,
    include_domains: list[str] | None = None,
    *,
    max_results: int = 3,
) -> httpx.Response:
    headers = {"Authorization": f"Bearer {api_key}"}
    payload: dict[str, str | int | list[str]] = {
        "query": query,
        "search_depth": "basic",
        "max_results": max_results,
    }
    if include_domains is not None:
        payload["include_domains"] = include_domains
    response = client.post(
        TAVILY_SEARCH_URL,
        headers=headers,
        json=payload,
    )
    response.raise_for_status()
    return response


def parse_results(
    payload: dict, *, deduplicate_urls: bool = True
) -> list[dict[str, str]]:
    raw_results = payload["results"]
    parsed_results: list[dict[str, str]] = []
    seen_urls: set[str] = set()
    for item in raw_results:
        url = item["url"]
        if deduplicate_urls:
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


def filter_workua_vacancies(
    results: list[dict[str, str]],
) -> list[dict[str, str]]:
    return [result for result in results if extract_workua_vacancy_id(result["url"])]


def extract_workua_vacancy_id(source_url: str) -> str | None:
    """Read the vacancy ID from a direct Work.ua URL."""
    try:
        url = urlsplit(source_url)
    except ValueError:
        return None
    if url.scheme not in {"http", "https"} or url.hostname not in {
        "work.ua",
        "www.work.ua",
    }:
        return None

    match = re.fullmatch(r"/jobs/([0-9]+)/?", url.path)
    return match.group(1) if match else None


def extract_workua_company_name(title: str) -> str | None:
    """Read the employer label when the Work.ua result includes it explicitly."""
    match = re.search(
        r",\s*компанія\s+(.+?)(?=,\s*робота\b|\s*[–—]\s*Work\.ua\s*$|$)",
        title,
        re.IGNORECASE,
    )
    return (match.group(1).strip() or None) if match else None


def extract_workua_city(title: str) -> str | None:
    """Read a single location explicitly shown in the Work.ua result title."""
    match = re.search(
        r",\s*робота\s+(?:[ув]\s+)?([^,–—]+?)\s*(?:[–—]\s*Work\.ua\s*)?$",
        title,
        re.IGNORECASE,
    )
    if not match:
        return None

    city = " ".join(match.group(1).split())
    if re.search(
        r"[/;()]|\b(?:або|та|і|дистанційно|віддалено|україна|україні|область|області)\b",
        city,
        re.IGNORECASE,
    ):
        return None
    return "Київ" if city.casefold() in {"київ", "києві"} else city
