from app.rag.citations import REFUSAL, parse_and_validate


def _chunk(tmp_path, doc_id="04_business_travel_policy", section="4"):
    path = tmp_path / f"{doc_id}.md"
    path.write_text(
        "## 4. Accommodation\n- Domestic hotels: maximum **NGN 80,000 per night**.\n",
        encoding="utf-8",
    )
    return {
        "doc_id": doc_id,
        "section": section,
        "text": "Domestic hotels: maximum **NGN 80,000 per night**.",
        "source_path": str(path),
    }


def _output(doc_id, section, quote):
    return (
        "Yes. NGN 70,000 is within the domestic hotel limit.\n"
        "CITATIONS:\n"
        f'- doc_id: {doc_id}, section: {section}, quote: "{quote}"\n'
    )


def test_valid_citation_is_preserved(tmp_path):
    chunk = _chunk(tmp_path)
    quote = "Domestic hotels: maximum **NGN 80,000 per night**."
    answer, citations = parse_and_validate(_output(chunk["doc_id"], "4", quote), [chunk])
    assert answer.startswith("Yes.")
    assert len(citations) == 1
    assert citations[0].doc_id == "04_business_travel_policy"
    assert citations[0].section == "4"
    assert citations[0].quote == quote


def test_quote_not_in_source_is_dropped(tmp_path):
    chunk = _chunk(tmp_path)
    answer, citations = parse_and_validate(
        _output(chunk["doc_id"], "4", "The limit is NGN 10 per night."),
        [chunk],
    )
    assert answer == REFUSAL
    assert citations == []


def test_hallucinated_doc_id_is_dropped(tmp_path):
    chunk = _chunk(tmp_path)
    quote = "Domestic hotels: maximum **NGN 80,000 per night**."
    answer, citations = parse_and_validate(_output("not_a_doc", "4", quote), [chunk])
    assert answer == REFUSAL
    assert citations == []
    assert all(item.doc_id != "not_a_doc" for item in citations)


def test_duplicate_section_keeps_longest_quote(tmp_path):
    chunk = _chunk(tmp_path)
    short = "NGN 80,000 per night"
    long = "Domestic hotels: maximum **NGN 80,000 per night**."
    text = (
        "Yes.\n"
        "CITATIONS:\n"
        f'- doc_id: {chunk["doc_id"]}, section: 4, quote: "{short}"\n'
        f'- doc_id: {chunk["doc_id"]}, section: 4, quote: "{long}"\n'
    )
    _answer, citations = parse_and_validate(text, [chunk])
    assert len(citations) == 1
    assert citations[0].quote == long


def test_all_invalid_citations_downgrade_to_refusal(tmp_path):
    chunk = _chunk(tmp_path)
    text = (
        "Yes.\n"
        "CITATIONS:\n"
        '- doc_id: not_a_doc, section: 4, quote: "Domestic hotels: maximum **NGN 80,000 per night**."\n'
        '- doc_id: 04_business_travel_policy, section: 4, quote: "This sentence is not in the file."\n'
    )
    answer, citations = parse_and_validate(text, [chunk])
    assert answer == REFUSAL
    assert citations == []
