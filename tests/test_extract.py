"""Unit tests for extract module post-processing (dedup, verbatim quote check)."""
import pytest

from brainstorm import extract as extract_mod
from brainstorm.errors import LLMError
from brainstorm.extract import (
    normalize_for_substring, _dedup_all, _verify_quotes_verbatim,
    _first_balanced_json, _try_parse_json, _enforce_pre_validation_limits, merge,
    make_failure_dumper, extract_one,
    EXTRACT_MAX_TOKENS, EXTRACT_RETRY_MAX_TOKENS,
)
from brainstorm.models import (
    Chunk, ChunkExtract, Idea, Reference, TimedItem,
)
from brainstorm.progress import Mode, Progress
from brainstorm.prompts import Prompt


def test_normalize_strips_timestamps():
    raw = "[00:24] Hello world\n[00:30] More text"
    assert normalize_for_substring(raw) == "hello world more text"


def test_normalize_collapses_whitespace():
    raw = "  spaces\n\nand\tnewlines  "
    assert normalize_for_substring(raw) == "spaces and newlines"


def test_normalize_lowercases():
    assert normalize_for_substring("Juniper") == "juniper"


def test_dedup_quotes_by_text_timestamp():
    parsed = {
        "quotes": [
            {"text": "hello", "timestamp": "00:01"},
            {"text": "hello", "timestamp": "00:01"},
            {"text": "different", "timestamp": "00:01"},
        ]
    }
    result = _dedup_all(parsed)
    assert len(result["quotes"]) == 2


def test_dedup_references_by_name_kind():
    parsed = {
        "references": [
            {"name": "Juniper", "kind": "project", "first_timestamp": "00:01"},
            {"name": "juniper", "kind": "project", "first_timestamp": "01:00"},  # case-insensitive dup
            {"name": "Juniper", "kind": "person", "first_timestamp": "00:01"},  # different kind
        ]
    }
    result = _dedup_all(parsed)
    assert len(result["references"]) == 2


def test_dedup_handles_empty_categories():
    parsed = {}
    result = _dedup_all(parsed)
    assert result.get("quotes", []) == []
    assert result.get("references", []) == []


def test_verbatim_check_keeps_verbatim_quote():
    raw = "[00:24] I want to make Juniper really, really simple."
    parsed = {
        "quotes": [
            {"text": "I want to make Juniper really, really simple.", "timestamp": "00:24"}
        ]
    }
    progress = Progress(mode=Mode.PLAIN)
    result = _verify_quotes_verbatim(parsed, raw, progress)
    assert len(result["quotes"]) == 1


def test_verbatim_check_drops_paraphrase():
    raw = "[00:24] I want to make Juniper really, really simple."
    parsed = {
        "quotes": [
            {"text": "I want Juniper to be really simple.", "timestamp": "00:24"}  # paraphrased
        ]
    }
    progress = Progress(mode=Mode.PLAIN)
    result = _verify_quotes_verbatim(parsed, raw, progress)
    assert len(result["quotes"]) == 0


def test_verbatim_check_handles_multi_segment_quote():
    """The Phase 0 v2 false-positive case — quote spans multiple [MM:SS] lines."""
    raw = "[00:24] I think I want to start keeping a garden log\n[00:27] and then review it every week"
    parsed = {
        "quotes": [
            {"text": "I think I want to start keeping a garden log and then review it every week",
             "timestamp": "00:24"}
        ]
    }
    progress = Progress(mode=Mode.PLAIN)
    result = _verify_quotes_verbatim(parsed, raw, progress)
    # With normalize-and-strip-markers, this SHOULD be considered verbatim
    assert len(result["quotes"]) == 1


# Review #18 — balanced-brace JSON parser (replaces old greedy regex)

def test_first_balanced_json_simple():
    assert _first_balanced_json('{"a": 1}') == '{"a": 1}'


def test_first_balanced_json_picks_first_object():
    """Original greedy regex would match across multiple JSON objects."""
    raw = '{"a": 1} blah {"b": 2}'
    assert _first_balanced_json(raw) == '{"a": 1}'


def test_first_balanced_json_handles_nested():
    raw = 'preamble {"outer": {"inner": [1, 2]}} suffix'
    assert _first_balanced_json(raw) == '{"outer": {"inner": [1, 2]}}'


def test_first_balanced_json_respects_braces_in_strings():
    """A `{` inside a string must not start a new object."""
    raw = '{"text": "this { is }} not a brace"}'
    assert _first_balanced_json(raw) == raw


def test_first_balanced_json_no_match():
    assert _first_balanced_json("no braces here") is None
    assert _first_balanced_json("{ unclosed") is None


def test_try_parse_json_recovers_from_fence():
    raw = '```json\n{"a": 1}\n```'
    assert _try_parse_json(raw) == {"a": 1}


# Review #16 — pre-validation theme_signals truncation

def test_enforce_pre_validation_limits_truncates_themes():
    parsed = {"theme_signals": [f"theme-{i}" for i in range(12)]}
    result = _enforce_pre_validation_limits(parsed)
    assert len(result["theme_signals"]) == 8


def test_enforce_pre_validation_limits_no_op_when_under_limit():
    parsed = {"theme_signals": ["one", "two"]}
    result = _enforce_pre_validation_limits(parsed)
    assert result["theme_signals"] == ["one", "two"]


# Review #13 — cross-chunk dedup in merge

def _make_extract(**fields) -> ChunkExtract:
    return ChunkExtract(**fields)


def test_merge_dedups_ideas_across_chunks():
    """Same idea text + timestamp in two chunks should appear once after merge."""
    a = _make_extract(ideas=[Idea(text="build Juniper", timestamp="00:01", confidence="stated")])
    b = _make_extract(ideas=[Idea(text="build Juniper", timestamp="00:01", confidence="stated")])
    merged = merge([a, b])
    assert len(merged.ideas) == 1


def test_merge_keeps_distinct_items():
    a = _make_extract(claims=[TimedItem(text="X", timestamp="00:01")])
    b = _make_extract(claims=[TimedItem(text="Y", timestamp="00:02")])
    merged = merge([a, b])
    assert len(merged.claims) == 2


def test_merge_dedups_themes_case_insensitive():
    a = _make_extract(theme_signals=["Juniper plant log"])
    b = _make_extract(theme_signals=["juniper plant log", "soil sensors"])
    merged = merge([a, b])
    # "Juniper plant log" wins (first seen); duplicate dropped
    assert len(merged.theme_signals) == 2
    assert merged.theme_signals[0] == "Juniper plant log"


def test_merge_dedups_references_by_name_kind():
    a = _make_extract(references=[Reference(name="Juniper", kind="project", first_timestamp="00:01")])
    b = _make_extract(references=[
        Reference(name="juniper", kind="project", first_timestamp="01:00"),  # case-insensitive dup
        Reference(name="Juniper", kind="person", first_timestamp="02:00"),   # different kind
    ])
    merged = merge([a, b])
    assert len(merged.references) == 2


def test_merge_handles_empty_list():
    merged = merge([])
    assert merged.ideas == []
    assert merged.claims == []
    assert merged.theme_signals == []


# Failure dumper — saves raw model response on parse failure for diagnosis.

def test_make_failure_dumper_writes_chunk_and_responses(tmp_path):
    dumper = make_failure_dumper(state_dir=tmp_path, audio_name="Sample Memo.m4a")
    out = dumper("[00:01] hello\n[00:02] world", "first garbled output", "retry garbled output")
    assert out is not None
    assert out.exists()
    body = out.read_text()
    assert "Sample Memo.m4a" in body
    assert "[00:01] hello" in body
    assert "first garbled output" in body
    assert "retry garbled output" in body
    # Path lives under state_dir/extract_failures/
    assert out.parent.name == "extract_failures"
    assert out.parent.parent == tmp_path


def test_make_failure_dumper_sanitizes_audio_name(tmp_path):
    """Spaces and odd chars in the audio name shouldn't end up in the filename verbatim."""
    dumper = make_failure_dumper(state_dir=tmp_path, audio_name="weird /name?with*chars.m4a")
    out = dumper("chunk", "first", "retry")
    assert out is not None
    # No path traversal or shell-meaningful chars in the basename
    assert "/" not in out.name
    assert "?" not in out.name
    assert "*" not in out.name


def test_make_failure_dumper_returns_none_on_unwritable_dir(tmp_path, monkeypatch):
    """If the dump can't be written, return None instead of raising — the LLMError
    is the real error and must surface even when logging is broken."""
    # Point at a path we can't create under (a regular file, not a dir)
    blocked = tmp_path / "not-a-dir"
    blocked.write_text("file in the way")
    dumper = make_failure_dumper(state_dir=blocked, audio_name="x.m4a")
    out = dumper("chunk", "first", "retry")
    assert out is None


# extract_one retry behavior — confirms second attempt uses a higher token cap
# than the first (the original failure mode was same-cap retry hitting the
# same truncation wall).

class _FakeLLM:
    """Stand-in for the real LLM. Records calls so we can assert on them."""
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []  # list of (system, user, max_tokens) tuples
        self._sampler = object()  # extract_one expects to be able to swap this

    def chat(self, system, user, max_tokens=4096):
        self.calls.append((system, user, max_tokens))
        return self.responses.pop(0)


def _trivial_chunk(text="[00:01] hello world"):
    return Chunk(
        text=text, start_timestamp="00:01", end_timestamp="00:01",
        token_count=4, chunk_index=0,
    )


def _trivial_prompt():
    return Prompt(name="extract", body="be nice", sha256="x", version="t", path=None)


def test_extract_retry_uses_higher_token_budget_than_first_attempt():
    """Regression for truncated output: first attempt fails (truncated), retry must
    actually have more room to escape the failure mode."""
    bad_first = "garbage that does not parse {"
    bad_retry = "still garbage no closing brace {"
    llm = _FakeLLM(responses=[bad_first, bad_retry])
    progress = Progress(mode=Mode.PLAIN)

    # mlx_lm.sample_utils.make_sampler is imported lazily inside extract_one's
    # retry branch; stub it via the real module so we don't need mlx-lm installed.
    pytest.importorskip("mlx_lm.sample_utils")

    with pytest.raises(LLMError) as exc_info:
        extract_one(_trivial_chunk(), "[00:01] hello world",
                    llm=llm, prompt=_trivial_prompt(), progress=progress)

    assert exc_info.value.code == "extract_json_invalid"
    # First call used the standard budget; retry used the larger one.
    assert len(llm.calls) == 2
    assert llm.calls[0][2] == EXTRACT_MAX_TOKENS
    assert llm.calls[1][2] == EXTRACT_RETRY_MAX_TOKENS
    assert EXTRACT_RETRY_MAX_TOKENS > EXTRACT_MAX_TOKENS


def test_extract_failure_invokes_debug_dump_and_attaches_log_path(tmp_path):
    """When both attempts fail, the dumper is called and its path lands on the LLMError."""
    pytest.importorskip("mlx_lm.sample_utils")

    llm = _FakeLLM(responses=["bad {", "still bad {"])
    progress = Progress(mode=Mode.PLAIN)
    captured: dict = {}

    def dumper(chunk_text, first_response, retry_response):
        captured["chunk_text"] = chunk_text
        captured["first"] = first_response
        captured["retry"] = retry_response
        out = tmp_path / "dump.txt"
        out.write_text("dumped")
        return out

    with pytest.raises(LLMError) as exc_info:
        extract_one(_trivial_chunk(), "[00:01] hello world",
                    llm=llm, prompt=_trivial_prompt(), progress=progress,
                    debug_dump=dumper)

    assert captured["first"] == "bad {"
    assert captured["retry"] == "still bad {"
    assert exc_info.value.log_path == str(tmp_path / "dump.txt")
    assert "saved to" in exc_info.value.next_action.lower()


def test_extract_dumper_io_failure_does_not_mask_llm_error():
    """If the dumper itself raises, the original LLMError must still surface
    — losing the dump is acceptable, hiding the real failure is not."""
    pytest.importorskip("mlx_lm.sample_utils")

    llm = _FakeLLM(responses=["bad {", "still bad {"])
    progress = Progress(mode=Mode.PLAIN)

    def broken_dumper(chunk_text, first_response, retry_response):
        raise OSError("disk full")

    with pytest.raises(LLMError) as exc_info:
        extract_one(_trivial_chunk(), "[00:01] hello world",
                    llm=llm, prompt=_trivial_prompt(), progress=progress,
                    debug_dump=broken_dumper)
    assert exc_info.value.code == "extract_json_invalid"
    assert exc_info.value.log_path is None


def test_extract_succeeds_on_first_attempt_does_not_call_dumper():
    """Sanity: a happy-path extract must not invoke the dumper."""
    valid = (
        '{"ideas":[],"claims":[],"quotes":[],"questions":[],"tangents":[],'
        '"action_items":[],"references":[],"theme_signals":[]}'
    )
    llm = _FakeLLM(responses=[valid])
    progress = Progress(mode=Mode.PLAIN)
    called = {"n": 0}

    def dumper(*args, **kwargs):
        called["n"] += 1
        return None

    result = extract_one(_trivial_chunk(), "[00:01] hello world",
                        llm=llm, prompt=_trivial_prompt(), progress=progress,
                        debug_dump=dumper)
    assert isinstance(result, ChunkExtract)
    assert called["n"] == 0
    assert len(llm.calls) == 1
