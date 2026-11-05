import pytest

from app.password_rules import MAX_LENGTH, MIN_LENGTH, password_problem

STRONG = "Correct-horse-9-staple"


def test_a_password_with_every_kind_of_character_is_fine():
    assert password_problem(STRONG) is None


def test_the_length_limits_are_inclusive():
    assert password_problem("aA1!" * 2 + "x") == "password_too_short"  # 9
    assert password_problem("aA1!" * 2 + "xy") is None  # 10 = MIN_LENGTH
    assert MIN_LENGTH == 10
    assert password_problem(("aA1!" * 32)[:MAX_LENGTH]) is None
    assert password_problem(("aA1!" * 33)[: MAX_LENGTH + 1]) == "password_too_long"


@pytest.mark.parametrize(
    ("password", "code"),
    [
        ("CORRECT-HORSE-9-STAPLE", "password_needs_lowercase"),
        ("correct-horse-9-staple", "password_needs_uppercase"),
        ("Correct-horse-nine-staple", "password_needs_digit"),
        ("CorrectHorse9Staple", "password_needs_symbol"),
        ("Correct horse 9 staple", "password_needs_symbol"),  # spaces are not symbols
    ],
)
def test_each_missing_kind_of_character_has_its_own_error(password, code):
    assert password_problem(password) == code


def test_the_first_problem_found_is_the_one_reported():
    assert password_problem("short") == "password_too_short"
    assert password_problem("alllowercaseletters") == "password_needs_uppercase"


def test_hebrew_letters_have_no_case_so_latin_letters_are_needed_too():
    assert password_problem("סיסמה-ארוכה-9") == "password_needs_lowercase"
    assert password_problem("סיסמה-Aa9-ארוכה") is None


def test_a_common_password_that_meets_the_rules_is_accepted():
    assert password_problem("Password123!") is None  # decided: no common-password list
