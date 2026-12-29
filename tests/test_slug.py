"""Unit tests for slug sanitization."""
from brainstorm.slug import sanitize, FALLBACK_SLUG


def test_basic_sanitization():
    assert sanitize("garden-plan-to-markdown") == "garden-plan-to-markdown"


def test_uppercase_lowercased():
    assert sanitize("Juniper-Plant-Log") == "juniper-plant-log"


def test_special_chars_become_hyphens():
    assert sanitize("hello world! foo") == "hello-world-foo"


def test_strips_punctuation():
    assert sanitize('"garden-plan!"') == "garden-plan"


def test_collapses_consecutive_hyphens():
    assert sanitize("a--b---c") == "a-b-c"


def test_strips_leading_trailing_hyphens():
    assert sanitize("---abc---") == "abc"


def test_empty_falls_back():
    assert sanitize("") == FALLBACK_SLUG
    assert sanitize("    ") == FALLBACK_SLUG
    assert sanitize("!!!") == FALLBACK_SLUG


def test_takes_first_line_only():
    assert sanitize("garden-plan\nextra junk\n") == "garden-plan"


def test_max_length_truncation():
    long = "a" * 100
    result = sanitize(long, max_length=20)
    assert len(result) == 20
    assert result == "a" * 20


def test_truncation_trims_trailing_hyphen():
    # If truncation falls right after a hyphen, strip it (review #15)
    s = sanitize("abc-defghij-klmnop", max_length=4)
    assert s == "abc"  # truncated to "abc-", then rstripped


def test_truncation_falls_back_when_only_hyphens_remain():
    # Edge case: post-truncation could strip down to ""
    s = sanitize("x" + "-" * 100, max_length=2)
    assert s == "x"


def test_unicode_stripped():
    assert sanitize("café-naïve") == "caf-na-ve"
