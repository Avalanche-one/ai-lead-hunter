import argparse
import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

from .analysis import DEFAULT_MODEL, analyze_employer
from .discovery import filter_workua_vacancies, parse_results, search_web
from .enrichment import (
    EmployerLead,
    build_vacancy_evidence,
    group_vacancies_by_employer,
)

QUERIES = (
    "Вакансія менеджер з обробки замовлень інтернет-магазину",
    "Вакансія оператор служби підтримки клієнтів інтернет-магазину чат",
)
OUTPUT_PATH = Path("data/discovery_results.json")


def enrich_lead(
    client: httpx.Client, lead: EmployerLead, api_key: str, model: str
) -> dict:
    result = {
        **lead,
        "website": None,
        "automation_hypothesis": None,
        "evidence": [],
        "analysis_status": "skipped",
        "analysis_error": None,
        "needs_review": True,
    }
    if not api_key:
        return result

    evidence = build_vacancy_evidence(lead["vacancies"])
    if not evidence:
        return result

    try:
        opportunity, citations = analyze_employer(
            client,
            api_key,
            model,
            {
                "company_name": lead["company_name"],
                "city": lead["city"],
                "evidence": evidence,
            },
        )
    except httpx.HTTPStatusError as exc:
        error = f"Gemini returned HTTP {exc.response.status_code}"
    except httpx.RequestError as exc:
        error = f"Gemini request failed ({type(exc).__name__})"
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        error = f"Invalid or unsupported Gemini analysis ({type(exc).__name__})"
    else:
        result["analysis_status"] = "completed"
        if opportunity is not None:
            result["automation_hypothesis"] = opportunity.model_dump()
            result["evidence"] = [citation.model_dump() for citation in citations]
            result["needs_review"] = lead["needs_review"]
        return result

    result["analysis_status"] = "failed"
    result["analysis_error"] = error
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description="Build a shortlist from Work.ua vacancies."
    )
    parser.parse_args(argv)

    load_dotenv(".env")
    api_key = os.getenv("TAVILY_API_KEY", "").strip()
    if not api_key:
        raise SystemExit("Please set TAVILY_API_KEY")
    gemini_api_key = os.getenv("GEMINI_API_KEY", "").strip()
    gemini_model = os.getenv("GEMINI_MODEL", "").strip() or DEFAULT_MODEL

    with httpx.Client(timeout=45.0) as client:
        results = []
        try:
            for query in QUERIES:
                response = search_web(
                    client=client,
                    api_key=api_key,
                    query=query,
                    include_domains=["work.ua"],
                    max_results=20,
                )
                results.extend(parse_results(response.json(), deduplicate_urls=False))
        except httpx.HTTPStatusError as exc:
            raise SystemExit(
                f"Tavily returned HTTP {exc.response.status_code}"
            ) from None
        except httpx.RequestError as exc:
            raise SystemExit(f"Tavily request failed ({type(exc).__name__})") from None
        except (ValueError, KeyError, TypeError) as exc:
            raise SystemExit(
                f"Invalid Tavily response ({type(exc).__name__})"
            ) from None

        vacancies = filter_workua_vacancies(results)
        grouped = group_vacancies_by_employer(vacancies)
        leads = [
            enrich_lead(client, lead, gemini_api_key, gemini_model)
            for lead in grouped["leads"]
        ]
    output = {
        "provider": "tavily",
        "evidence_source": "tavily_search_excerpt",
        "queries": list(QUERIES),
        "results_count": len(results),
        "direct_vacancy_count": len(vacancies),
        "unique_vacancy_count": len(vacancies) - grouped["duplicate_vacancy_count"],
        "skipped_result_count": len(results) - len(vacancies),
        "lead_count": len(leads),
        "hypothesis_count": sum(
            lead["automation_hypothesis"] is not None for lead in leads
        ),
        "analysis_error_count": sum(
            lead["analysis_status"] == "failed" for lead in leads
        ),
        "analysis_skipped_count": sum(
            lead["analysis_status"] == "skipped" for lead in leads
        ),
        "results": results,
        **grouped,
        "leads": leads,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(f"Saved {output['lead_count']} lead records to {OUTPUT_PATH}")
    print(
        f"Gemini: {output['hypothesis_count']} hypotheses, "
        f"{output['analysis_error_count']} failed, {output['analysis_skipped_count']} skipped"
    )


if __name__ == "__main__":
    main()
