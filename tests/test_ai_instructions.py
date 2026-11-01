"""AI handwriting instructions (owner, 1 November 2026): blank boxes are normal answers, the template's
own instructions go once into each sheet's request, and an empty or cut answer says why.
No request is sent: payloads are built and answers parsed locally."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.generic import handwriting as hw  # noqa: E402
from src.generic.fields import HINT_LIMIT, INSTRUCTIONS_LIMIT, normalize_crator  # noqa: E402

KEY = "test-key-not-sent"


def _zones(*names):
    return [{"id": f"z{i}", "kind": "handwriting", "name": name, "rect": [0, 0, 10, 10], "engine": "gemini",
             "outputs": [{"name": name, "hint": f"the {name.lower()}"}]} for i, name in enumerate(names)]


def _text(extractor, boxes):
    crops = [np.full((60, 300), 255, np.uint8) for _ in range(boxes)]
    return json.loads(extractor._payload(crops))["contents"][0]["parts"][0]["text"]


def _answer(payload=None, *, finish="STOP", text=None, content=True):
    candidate = {"finishReason": finish}
    if content:
        candidate["content"] = {"parts": [{"text": text if text is not None else json.dumps(payload)}]}
    return json.dumps({"candidates": [candidate]}).encode("utf-8")


def test_the_rules_say_a_blank_box_is_a_normal_answer():
    for prompt in (hw._PROMPT, hw._JOINED_PROMPT):
        assert "Any zone may be left blank on purpose" in prompt
        assert 'do not list them\n  in "uncertain_fields"' in prompt
        assert 'List in "uncertain_fields" only the keys whose writing was hard to read.' in prompt


def test_the_rules_say_a_dash_for_none_is_answered_with_a_dash():
    # Owner, 1 November 2026: "Some people put - in the handwriting ... no need to flag".
    for prompt in (hw._PROMPT, hw._JOINED_PROMPT):
        assert 'A zone holding only a dash or a line drawn to mean "none"' in prompt
        assert 'return "-" for its keys and do not list them in "uncertain_fields"' in prompt


@pytest.mark.parametrize("boxes", [1, 3])
def test_template_instructions_are_sent_once_after_the_rules(boxes):
    names = ["Name", "Mobile", "Class"][:boxes]
    plain = _text(hw.GeminiZoneExtractor(KEY, _zones(*names)), boxes)
    assert "Instructions for this form" not in plain
    told = _text(hw.GeminiZoneExtractor(KEY, _zones(*names), instructions="  Names are written in capitals.  "), boxes)
    assert told.count("Instructions for this form (every zone):\nNames are written in capitals.\n") == 1
    assert told.index("Rules:") < told.index("Instructions for this form") < told.index("Zones and keys:")
    # Each value's own instructions stay beside its key, in the same single request.
    assert all(f"(the {name.lower()})" in told for name in names)


def test_instructions_are_capped():
    told = _text(hw.GeminiZoneExtractor(KEY, _zones("Name"), instructions="x" * (INSTRUCTIONS_LIMIT + 50)), 1)
    assert "x" * INSTRUCTIONS_LIMIT in told and "x" * (INSTRUCTIONS_LIMIT + 1) not in told


def test_blank_values_come_back_empty_and_not_unsure():
    extractor = hw.GeminiZoneExtractor(KEY, _zones("Name", "Mobile"))
    values, uncertain = extractor.parse(_answer({"name": "", "mobile": "9876543210", "uncertain_fields": []}))
    assert values == {"Name": "", "Mobile": "9876543210"} and uncertain == []


def test_an_answer_without_text_names_the_reason():
    extractor = hw.GeminiZoneExtractor(KEY, _zones("Name"))
    with pytest.raises(hw.HandwritingError, match=r"returned no answer \(MAX_TOKENS\)"):
        extractor.parse(_answer(finish="MAX_TOKENS", content=False))
    with pytest.raises(hw.HandwritingError, match=r"returned no answer \(SAFETY\)"):
        extractor.parse(_answer(finish="SAFETY", text=""))
    blocked = json.dumps({"promptFeedback": {"blockReason": "OTHER"}}).encode("utf-8")
    with pytest.raises(hw.HandwritingError, match=r"returned no answer \(OTHER\)"):
        extractor.parse(blocked)


def test_a_cut_answer_names_the_reason():
    extractor = hw.GeminiZoneExtractor(KEY, _zones("Name"))
    with pytest.raises(hw.HandwritingError, match=r"unreadable answer \(MAX_TOKENS\)"):
        extractor.parse(_answer(finish="MAX_TOKENS", text='{"name": "Ra'))
    with pytest.raises(hw.HandwritingError, match=r"unreadable answer$"):
        extractor.parse(_answer(text="not json"))


def test_the_template_keeps_its_instructions_and_longer_value_instructions():
    meta = {"name": "T", "fields": [], "handwritingInstructions": "  Any box may be blank.  ",
            "zones": [{"id": "z1", "kind": "handwriting", "name": "Name", "rect": [10, 10, 100, 40], "engine": "gemini",
                       "outputs": [{"name": "Name", "hint": "h" * (HINT_LIMIT + 10)}]}]}
    normalized = normalize_crator(meta, [1000, 1000])
    assert normalized["handwritingInstructions"] == "Any box may be blank."
    assert len(normalized["zones"][0]["outputs"][0]["hint"]) == HINT_LIMIT
    assert hw.ai_instructions(normalized) == "Any box may be blank."
    meta["handwritingInstructions"] = "   "
    assert "handwritingInstructions" not in normalize_crator(meta, [1000, 1000])
    assert hw.ai_instructions(None) == ""
