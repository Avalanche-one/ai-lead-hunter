import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

from .discovery import parse_results, search_web


def main():
    load_dotenv(".env")
    api_key = os.environ.get("TAVILY_API_KEY")
    query = "Знайди вакансії операторів чату підтримки для інтернет-магазинів в Україні"
    if not api_key:
        raise SystemExit("Please set TAVILY_API_KEY")

    with httpx.Client(timeout=15.0) as client:
        response = search_web(client=client, api_key=api_key, query=query)
        parsed_results = parse_results(response.json())

    output = {
        "provider": "tavily",
        "query": query,
        "results_count": len(parsed_results),
        "results": parsed_results,
    }

    output_path = Path("data") / "discovery_results.json"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    print(f"Saved {len(parsed_results)} results to {output_path}")


if __name__ == "__main__":
    main()
