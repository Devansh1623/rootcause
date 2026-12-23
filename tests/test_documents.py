from app.documents import all_chunks, chunk, cited_numbers

PAGE = """# Guide

> A note that is left out.

## First

One.

Two is here.

## Second

Three.
"""


def test_chunks_follow_sections_and_keep_their_source():
    assert chunk(PAGE) == [("Guide, First", "One. Two is here."), ("Guide, Second", "Three.")]


def test_a_long_section_is_split_between_paragraphs():
    assert chunk(PAGE, max_chars=8) == [
        ("Guide, First", "One."), ("Guide, First (part 2)", "Two is here."), ("Guide, Second", "Three.")]


def test_real_documents_give_uniquely_named_chunks():
    names = [name for name, _ in all_chunks()]
    assert names and len(names) == len(set(names))


def test_citations_must_point_at_a_real_extract():
    assert cited_numbers("A [1]. B [3].", 3) == [1, 3]
    assert cited_numbers("Both [1, 2].", 2) == [1, 2]
    assert cited_numbers("No citation.", 3) == []
    assert cited_numbers("Made up [7].", 3) == []
