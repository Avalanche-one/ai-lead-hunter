# AI Lead Hunter

AI Lead Hunter is a CLI project for finding Ukrainian online stores that may
benefit from customer support or order-processing automation. Its goal is a
JSON shortlist of businesses for human review, with vacancy links and evidence
for each automation hypothesis.

## Current status

The CLI searches Work.ua via Tavily for order processing and customer support,
with up to 20 results per query. It combines the results, removes duplicate
vacancy IDs, and groups direct vacancies by employer and city. Gemini reads the
available excerpts for each company and can suggest an automation hypothesis
with citations. The CLI writes `leads` and run counters to
`data/discovery_results.json`.

Offer writing and delivery are manual. Mailpit, FastAPI, n8n, and a database are
future work.

## Run the current CLI

Requirements include Python 3.14, uv, and a Tavily API key. Set a Gemini API key
to enable analysis.

```powershell
uv sync
```

Create a local `.env` from `.env.example` if you do not already have one, then
set `TAVILY_API_KEY` and `GEMINI_API_KEY`. Override the default model with
`GEMINI_MODEL` if needed.

```powershell
uv run python -m ai_lead_hunter.cli
```

The `queries` array lists the searches used. Each lead includes its source
vacancies. Records without a clear city remain
separate for review. `direct_vacancy_count` includes duplicates, while
`unique_vacancy_count` counts vacancy IDs after deduplication. Vacancies without
an identified employer are counted separately in `unknown_employer_count`.

`automation_hypothesis` contains a suggestion and the IDs of its citations.
The CLI resolves those IDs to the exact excerpts and URLs in `evidence`. The
excerpts come from Tavily's search results. If the material is insufficient,
the hypothesis is `null`. If a Gemini request or validation fails, the lead keeps
its vacancies, records the failure in `analysis_error`, and processing continues.
With an empty `GEMINI_API_KEY`, the CLI saves the shortlist with analysis skipped.
Local credentials and generated JSON are ignored by Git.

See the [example output](examples/discovery_results.json) for two leads from
one live run using both Tavily queries. Gemini suggested testing automation
for order confirmation at one business and for routine support replies at the
other. Both hypotheses have verified citations from the vacancy excerpts.
The example contains the two leads and their source vacancies. Its counters
describe this selection.

## Revised MVP

1. Find direct Work.ua vacancies through Tavily and remove duplicate vacancy IDs.
2. Group vacancies for the same employer. Keep uncertain matches separate for
   review.
3. Attach source links, excerpts, and an evidence-backed automation hypothesis
   when there is enough information.
4. Save the shortlist as JSON. A score may help order the list; the user decides
   which businesses to contact.

See [PROJECT_SPEC.md](PROJECT_SPEC.md) for the grouping rules, output format,
and acceptance criteria.
