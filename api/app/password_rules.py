"""What a password must look like, in one place so every way of setting one follows the same rules.

Length, plus at least one lowercase letter, one uppercase letter, one digit and one symbol
(decided at step 81b). A letter that has no case, such as a Hebrew one, counts for neither case, so
a Hebrew password also needs some Latin letters. The function returns the first error code it
finds, and the endpoint turns it into a 422, so the app can show the sentence in the person's
language.
"""

MIN_LENGTH = 10
# Hashing is deliberately slow, so a megabyte-long "password" would be a cheap way to burn CPU.
MAX_LENGTH = 128


def password_problem(password: str) -> str | None:
    """The error code for a password that breaks a rule, or None when it is acceptable."""
    if len(password) < MIN_LENGTH:
        return "password_too_short"
    if len(password) > MAX_LENGTH:
        return "password_too_long"
    if not any(c.islower() for c in password):
        return "password_needs_lowercase"
    if not any(c.isupper() for c in password):
        return "password_needs_uppercase"
    if not any(c.isdecimal() for c in password):
        return "password_needs_digit"
    # A symbol is anything that is not a letter, a digit or whitespace.
    if not any(not c.isalnum() and not c.isspace() for c in password):
        return "password_needs_symbol"
    return None
