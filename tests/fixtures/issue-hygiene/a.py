# Citation fixture for issue_hygiene_check tests (exactly 10 lines).
FIXTURE = "a"


def line_count() -> int:
    return 10


# The range check reads this file's real line count:
# a.py:10 is valid, a.py:11 is out of range.
