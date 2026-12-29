"""Unit tests for transcribe module's pure-functional helpers."""
from brainstorm.transcribe import strip_special_tokens, SPECIAL_TOKEN


def test_strip_basic_special_tokens():
    raw = "<|startoftranscript|><|en|><|transcribe|><|1.38|> Hello world.<|8.64|>"
    assert strip_special_tokens(raw) == "Hello world."


def test_strip_endoftext():
    raw = "Some text<|endoftext|>"
    assert strip_special_tokens(raw) == "Some text"


def test_strip_collapses_whitespace():
    raw = "  multiple   spaces   here  "
    assert strip_special_tokens(raw) == "multiple spaces here"


def test_strip_handles_no_special_tokens():
    raw = "Plain text with no markers."
    assert strip_special_tokens(raw) == "Plain text with no markers."


def test_strip_handles_empty():
    assert strip_special_tokens("") == ""
    assert strip_special_tokens("<|startoftranscript|><|endoftext|>") == ""


def test_strip_handles_time_markers():
    # In real Whisper output, tokens have spaces around them — verify both cases
    raw_spaced = "<|0.00|> One <|2.40|> Two <|N.NN|> Three"
    assert strip_special_tokens(raw_spaced) == "One Two Three"
    # Adjacent tokens (no spaces) — content concatenates, which is correct
    raw_adjacent = "<|0.00|>One<|2.40|>Two"
    assert strip_special_tokens(raw_adjacent) == "OneTwo"
