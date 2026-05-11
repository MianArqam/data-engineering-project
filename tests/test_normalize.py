def normalize(text: str) -> str:
    return " ".join(text.strip().lower().split())


def test_normalize_collapses_spaces():
    assert normalize("  Manchester    United ") == "manchester united"


def test_aliases_case_insensitive_matching():
    alias_map = {"manchester united": "Manchester United FC"}
    name = " MANCHESTER united "
    assert alias_map.get(normalize(name), name.strip()) == "Manchester United FC"
