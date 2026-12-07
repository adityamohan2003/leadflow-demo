import json

import pytest

from leadflow import ai, config
from leadflow.scoring import cashback_estimate, score_lead


def test_cashback_estimate_matches_calculator_example():
    assert cashback_estimate(850_000, 0.05, 0.5) == 21_250


def test_hot_lead_rules():
    score, points, reasons = score_lead({
        "budget_aud": 650_000, "timeline_months": 2, "finance_status": "pre_approved",
        "suburbs": ["Southport"]})
    assert score == "hot" and points == 6 and len(reasons) == 4


def test_cold_lead_when_nothing_known():
    score, points, reasons = score_lead({"suburbs": [], "finance_status": "unknown"})
    assert score == "cold" and points == 0
    assert reasons == ["Not enough detail yet"]


def test_rule_extraction_reads_common_phrasing():
    f = ai.extract_with_rules(
        "Sarah", "First home buyers, 2 bedroom in Southport, budget around $650k, "
        "pre-approved, buying within 2 months", None)
    assert f["buyer_type"] == "first_home"
    assert f["budget_aud"] == 650_000
    assert f["suburbs"] == ["Southport"]
    assert f["timeline_months"] == 2
    assert f["finance_status"] == "pre_approved"
    assert f["bedrooms"] == 2
    assert "Sarah" in f["follow_up_draft"]


def test_rule_extraction_prefers_specific_suburb():
    f = ai.extract_with_rules("A", "Looking in South Brisbane", None)
    assert f["suburbs"] == ["South Brisbane"]


@pytest.mark.parametrize("text,expected", [
    ("1.2m budget", 1_200_000), ("$725,000 max", 725_000), ("no idea", None)])
def test_money_parsing(text, expected):
    assert ai._parse_money(text) == expected


def test_validation_rejects_bad_ai_output():
    good = {"buyer_type": "investor", "budget_aud": 500000, "suburbs": ["Coomera"],
            "timeline_months": 6, "finance_status": "applying", "bedrooms": None,
            "summary": "Investor.", "follow_up_draft": "Hi"}
    assert ai.validate_extraction(json.dumps(good))["budget_aud"] == 500000
    with pytest.raises(ValueError):
        ai.validate_extraction({**good, "buyer_type": "billionaire"})
    with pytest.raises(ValueError):
        ai.validate_extraction({**good, "budget_aud": 5})
    with pytest.raises(ValueError):
        ai.validate_extraction("not json")


def test_ai_retries_once_then_falls_back(monkeypatch):
    calls = []

    def fake_call(system, user, schema=None, temperature=0.1):
        calls.append(user)
        return '{"buyer_type": "nonsense"}'

    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(ai, "_call_gemini", fake_call)
    fields, method, detail = ai.extract("Tom", "Investor in Coomera, 500k", None)
    assert len(calls) == 2  # first try + one retry with the error message
    assert "rejected" in calls[1]
    assert method == "fallback rules" and fields["budget_aud"] == 500_000


def test_ai_success_path(monkeypatch):
    answer = {"buyer_type": "investor", "budget_aud": 500000, "suburbs": ["Coomera"],
              "timeline_months": 3, "finance_status": "pre_approved", "bedrooms": 2,
              "summary": "Investor.", "follow_up_draft": "Hi Tom"}
    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(ai, "_call_gemini", lambda *a, **k: json.dumps(answer))
    fields, method, _ = ai.extract("Tom", "msg", None)
    assert method == "ai" and fields["timeline_months"] == 3


class _Resp:
    def __init__(self, code, payload):
        self.status_code, self._payload, self.text = code, payload, str(payload)

    def json(self):
        return self._payload


def test_gemini_falls_back_to_older_request_format(monkeypatch):
    sent = []
    ok_payload = {"candidates": [{"content": {"parts": [{"text": "{}"}]}}]}

    def fake_post(url, headers, json, timeout):
        sent.append(json["generationConfig"])
        if "responseFormat" in json["generationConfig"]:
            return _Resp(400, {"error": "Unknown name responseFormat"})
        return _Resp(200, ok_payload)

    monkeypatch.setattr(config, "GEMINI_API_KEY", "fake")
    monkeypatch.setattr(ai, "_working_mode", None)
    monkeypatch.setattr(ai.requests, "post", fake_post)
    assert ai._call_gemini("sys", "user", schema=ai.EXTRACTION_SCHEMA) == "{}"
    assert "responseJsonSchema" in sent[1]
    assert ai._working_mode == "responseJsonSchema"
