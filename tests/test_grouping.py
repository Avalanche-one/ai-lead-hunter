from ai_lead_hunter.enrichment import group_vacancies_by_employer


def vacancy(title: str, url: str) -> dict[str, str]:
    return {"title": title, "url": url, "description": "Test vacancy description"}


def test_group_vacancies_deduplicates_ids_and_groups_normalized_employer_city() -> None:
    first = vacancy(
        "Вакансія: Менеджер, компанія Demo Store, робота у Києві — Work.ua",
        "http://work.ua/jobs/12345",
    )
    duplicate = vacancy(
        first["title"], "https://www.work.ua/jobs/12345/?utm_source=test"
    )
    second = vacancy(
        "Вакансія: Оператор, компанія DEMO  STORE, робота Київ — Work.ua",
        "https://www.work.ua/jobs/67890/",
    )

    result = group_vacancies_by_employer([first, duplicate, second])

    assert result == {
        "leads": [
            {
                "company_name": "Demo Store",
                "city": "Київ",
                "vacancies": [first, second],
                "needs_review": False,
            }
        ],
        "duplicate_vacancy_count": 1,
        "unknown_employer_count": 0,
    }


def test_group_vacancies_keeps_uncertain_matches_separate() -> None:
    titles = [
        "Вакансія: Менеджер, компанія Demo Store, робота у Києві — Work.ua",
        "Вакансія: Менеджер, компанія Demo Store, робота у Львові — Work.ua",
        "Вакансія: Менеджер, компанія Demo Store — Work.ua",
        "Вакансія: Оператор, компанія Demo Store, робота дистанційно — Work.ua",
        "Вакансія: Оператор, компанія Demo Shop, робота у Києві — Work.ua",
    ]
    rows = [
        vacancy(title, f"https://www.work.ua/jobs/{index}/")
        for index, title in enumerate(titles, start=100)
    ]

    result = group_vacancies_by_employer(rows)

    assert [lead["vacancies"] for lead in result["leads"]] == [[row] for row in rows]
    assert [lead["needs_review"] for lead in result["leads"]] == [
        False,
        False,
        True,
        True,
        False,
    ]


def test_group_vacancies_counts_unique_unknown_employers_separately() -> None:
    unknown_title = "Менеджер інтернет-магазину — Work.ua"
    rows = [
        vacancy(unknown_title, "https://www.work.ua/jobs/12345/"),
        vacancy(unknown_title, "http://work.ua/jobs/12345?ref=test"),
        vacancy(
            "Вакансія: Менеджер, компанія Інтернет-магазин, робота у Києві — Work.ua",
            "https://www.work.ua/jobs/67890/",
        ),
        vacancy(unknown_title, "https://www.work.ua/jobs-kyiv-manager/"),
        vacancy(unknown_title, "https://example.com/jobs/99999/"),
    ]

    assert group_vacancies_by_employer(rows) == {
        "leads": [],
        "duplicate_vacancy_count": 1,
        "unknown_employer_count": 2,
    }
