"""AI requests: a sheet's boxes go joined into one picture (src/generic/handwriting.py)."""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.generic import handwriting as hw  # noqa: E402


def _zones(*names):
    return [{"id": f"z{i}", "kind": "handwriting", "name": name, "rect": [0, 0, 10, 10], "engine": "gemini",
             "outputs": [{"name": name, "hint": f"the {name.lower()}"}]} for i, name in enumerate(names)]


def _box(width, height, value):
    box = np.full((height, width), 255, np.uint8)
    cv2.rectangle(box, (2, 2), (width - 3, height - 3), value, 2)
    return box


def _request(extractor, crops):
    body = json.loads(extractor._payload(crops).decode("utf-8"))
    parts = body["contents"][0]["parts"]
    pictures = [cv2.imdecode(np.frombuffer(base64.b64decode(p["inlineData"]["data"]), np.uint8), cv2.IMREAD_GRAYSCALE)
                for p in parts if "inlineData" in p]
    return body, parts, pictures


def test_one_box_is_sent_as_before():
    extractor = hw.GeminiZoneExtractor("test-key-not-sent", _zones("Name"))
    body, parts, pictures = _request(extractor, [_box(600, 80, 0)])
    assert [p.get("text") for p in parts[1:2]] == ["Image 1:"] and len(pictures) == 1
    assert parts[0]["text"].startswith(hw._PROMPT) and "Image 1 - zone 'Name'" in parts[0]["text"]
    assert pictures[0].shape == (80, 600)
    assert body["generationConfig"]["responseJsonSchema"] == extractor.schema


def test_several_boxes_go_in_one_picture_each_under_its_zone_band():
    extractor = hw.GeminiZoneExtractor("test-key-not-sent", _zones("Mobile", "Class", "Date"))
    crops = [_box(520, 60, 0), _box(90, 60, 60), _box(430, 60, 120)]
    _body, parts, pictures = _request(extractor, crops)
    assert len(pictures) == 1 and [p.get("text") for p in parts if "text" in p][1:] == ["Image 1:"]
    text = parts[0]["text"]
    assert text.startswith(hw._JOINED_PROMPT) and "grey band titled ZONE 1" in text
    for number, name in enumerate(("Mobile", "Class", "Date"), start=1):
        assert f"ZONE {number} - zone '{name}'" in text
    picture = pictures[0]
    gap, band = hw.JOIN_GAP, hw.JOIN_BAND
    assert picture.shape == (gap + 3 * (band + 60 + gap), 520 + 2 * gap)
    y = gap
    for crop in crops:  # every box sits whole under its band, in order
        assert abs(int(picture[y + band // 2, picture.shape[1] - gap - 5]) - 205) < 25  # the grey band
        y += band
        placed = picture[y:y + crop.shape[0], gap:gap + crop.shape[1]].astype(int)
        assert float(np.abs(placed - crop.astype(int)).mean()) < 6  # only JPEG differences
        y += crop.shape[0] + gap


def test_large_boxes_are_split_so_no_picture_is_bigger_than_a_box_may_be():
    crops = [_box(1400, 500, 0), _box(1400, 500, 0), _box(300, 40, 0), _box(1400, 1400, 0)]
    groups = hw._joined_groups(crops)
    assert groups == [[0], [1, 2], [3]]
    for group in groups:
        picture = hw._joined_picture([crops[i] for i in group], group[0] + 1)
        assert picture.shape[0] <= max(hw.JOIN_MAX_SIDE, crops[group[0]].shape[0] + 2 * hw.JOIN_GAP + hw.JOIN_BAND)
        assert len(group) == 1 or picture.shape[0] * picture.shape[1] <= hw.JOIN_MAX_PIXELS
    extractor = hw.GeminiZoneExtractor("test-key-not-sent", _zones("A", "B", "C", "D"))
    _body, parts, pictures = _request(extractor, crops)
    assert len(pictures) == 3 and [p["text"] for p in parts if p.get("text", "").startswith("Image ")] == ["Image 1:", "Image 2:", "Image 3:"]
    assert "The images below hold the zones" in parts[0]["text"] and "ZONE 4 - zone 'D'" in parts[0]["text"]


def test_answers_are_read_back_the_same_way():
    extractor = hw.GeminiZoneExtractor("test-key-not-sent", _zones("Mobile", "Class"))
    answer = {"mobile": "9876543210", "class": "5", "uncertain_fields": ["class"]}
    body = json.dumps({"candidates": [{"content": {"parts": [{"text": json.dumps(answer)}]}}]}).encode("utf-8")
    assert extractor.parse(body) == ({"Mobile": "9876543210", "Class": "5"}, ["Class"])
