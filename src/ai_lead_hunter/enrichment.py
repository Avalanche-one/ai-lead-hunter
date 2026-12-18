import re
from typing import TypedDict

import httpx

from .discovery import (
    extract_workua_city,
    extract_workua_company_name,
    extract_workua_vacancy_id,
    parse_results,
    search_web,
)

UNKNOWN_EMPLOYER_LABELS = {
    "анонімний роботодавець",
    "інтернет магазин",
    "інтернет-магазин",
    "компанія не вказана",
    "конфіденційно",
    "роботодавця не вказано",
}


class EmployerLead(TypedDict):
    company_name: str
    city: str | None
    vacancies: list[dict[str, str]]
    needs_review: bool


class GroupedVacancies(TypedDict):
    leads: list[EmployerLead]
    duplicate_vacancy_count: int
    unknown_employer_count: int


def group_vacancies_by_employer(results: list[dict[str, str]]) -> GroupedVacancies:
    """Group direct vacancies by employer and city without external lookups."""
    leads: list[EmployerLead] = []
    groups: dict[tuple[str, str], EmployerLead] = {}
    seen_vacancy_ids: set[str] = set()
    duplicate_count = 0
    unknown_employer_count = 0

    for vacancy in results:
        vacancy_id = extract_workua_vacancy_id(vacancy["url"])
        if vacancy_id is None:
            continue
        if vacancy_id in seen_vacancy_ids:
            duplicate_count += 1
            continue
        seen_vacancy_ids.add(vacancy_id)

        company_name = " ".join(
            (extract_workua_company_name(vacancy["title"]) or "").split()
        )
        normalized_name = company_name.casefold()
        if not company_name or normalized_name in UNKNOWN_EMPLOYER_LABELS:
            unknown_employer_count += 1
            continue

        city = extract_workua_city(vacancy["title"])
        key = (normalized_name, city.casefold()) if city else None
        if key is not None and key in groups:
            groups[key]["vacancies"].append(vacancy)
            continue

        lead = EmployerLead(
            company_name=company_name,
            city=city,
            vacancies=[vacancy],
            needs_review=city is None,
        )
        leads.append(lead)
        if key is not None:
            groups[key] = lead

    return {
        "leads": leads,
        "duplicate_vacancy_count": duplicate_count,
        "unknown_employer_count": unknown_employer_count,
    }


def search_employer_website_candidates(
    client: httpx.Client,
    api_key: str,
    company_name: str,
    city: str | None = None,
) -> list[dict[str, str]]:
    company_name = company_name.strip()
    if not company_name:
        return []

    query_parts = [f'"{company_name}"']
    if city and city.strip():
        query_parts.append(city.strip())
    query_parts.append("інтернет-магазин контакти")
    query = " ".join(query_parts)

    response = search_web(client=client, api_key=api_key, query=query)
    return parse_results(response.json())


def build_vacancy_evidence(vacancies: list[dict[str, str]]) -> list[dict[str, str]]:
    """Extract exact search excerpts with unique IDs across all supplied vacancies."""
    evidence = []
    for vacancy in vacancies:
        fragments = [vacancy["title"].strip()]
        for paragraph in re.split(r"\n+|(?<=[.!?])\s+", vacancy["description"].strip()):
            fragments.extend(re.findall(r"\S+(?:[^\S\n]+\S+){0,9}", paragraph))
        for text in fragments[:16]:
            if text:
                evidence.append(
                    {
                        "id": f"E{len(evidence) + 1}",
                        "source_url": vacancy["url"],
                        "excerpt": text,
                    }
                )
    return evidence


def build_analysis_input(vacancy: dict[str, str], company_name: str | None) -> dict:
    """Prepare evidence from Tavily results without assuming the listing is active."""
    source_url = vacancy["url"]
    title = vacancy["title"].strip()
    return {
        "company_name": company_name,
        "website": None,
        "website_status": "unconfirmed",
        "vacancy": {"title": title, "source_url": source_url, "status": "unknown"},
        "sources": [
            {"source_url": source_url, "access_method": "tavily_search_excerpt"}
        ],
        "evidence": build_vacancy_evidence([vacancy]),
        "limitations": [
            "Source material is limited to the search result title and excerpt.",
            "Vacancy status, task recurrence, and corporate contact are unverified.",
        ],
    }
