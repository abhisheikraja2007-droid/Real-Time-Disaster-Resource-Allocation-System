from services.extractor import ResourceExtractor, extract_people_quantity


def test_quantity_extraction_ignores_distance_and_parses_words() -> None:
    assert extract_people_quantity("Road blocked for 2 km, 15 people trapped.") == 15
    assert extract_people_quantity("fifteen victims stranded near bridge") == 15
    assert extract_people_quantity("around 200 stranded in school") == 200


def test_multilabel_extraction_vulnerabilities_and_spam() -> None:
    extractor = ResourceExtractor()

    r1 = extractor.extract("15 people trapped inside flooded building")
    assert r1.is_actionable is True
    assert r1.demand_vector.rescue == 15
    assert r1.vulnerability_flags["trapped_victims"].detected is True
    assert r1.vulnerability_flags["rising_water"].detected is True
    assert r1.severity in ("high", "critical")

    r2 = extractor.extract("200 people stranded in school after flooding need food and water and shelter")
    assert r2.demand_vector.food_water == 200
    assert r2.demand_vector.shelter == 200

    r_short = extractor.extract("HELP")
    assert r_short.is_actionable is True

    r_spam = extractor.extract("test 123 hello")
    assert r_spam.is_actionable is False
    assert r_spam.severity == "non_actionable"
    assert r_spam.confidence < 0.35
