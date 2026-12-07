import json
import urllib.error

import pytest

import woodcut.explain as explain
from woodcut.models import Board, Part, Project
from woodcut.optimizer import optimize


def sample_result():
    project = Project(
        parts=[Part(name="Seat", length=48, width=12, thickness=0.75, grain="length")],
        boards=[
            Board(
                name="Pine",
                length=96,
                width=24,
                thickness=0.75,
                price=42,
                grain="length",
            )
        ],
        kerf=0.125,
        units="in",
    )
    return optimize(project)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        if isinstance(self.payload, bytes):
            return self.payload
        return json.dumps(self.payload).encode("utf-8")


def test_chat_completions_url_accepts_base_or_full_url():
    assert (
        explain.chat_completions_url("http://localhost:11434")
        == "http://localhost:11434/v1/chat/completions"
    )
    assert (
        explain.chat_completions_url("http://localhost:11434/v1")
        == "http://localhost:11434/v1/chat/completions"
    )
    assert (
        explain.chat_completions_url("http://localhost:11434/v1/chat/completions")
        == "http://localhost:11434/v1/chat/completions"
    )


def test_build_prompt_includes_plan_facts():
    prompt = explain.build_prompt(sample_result())
    assert "woodworking cut-list plan" in prompt
    assert "Optimization objective: waste" in prompt
    assert "Kerf: 0.125 in" in prompt
    assert "Board 1: Pine" in prompt
    assert "Estimated material cost: $42.00" in prompt
    assert "Do not invent measurements" in prompt


def test_request_explanation_uses_openai_compatible_payload(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["headers"] = dict(request.header_items())
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse(
            {"choices": [{"message": {"content": "Use the offcuts for the rails."}}]}
        )

    monkeypatch.setattr(explain.urllib.request, "urlopen", fake_urlopen)
    config = explain.LLMConfig(
        url="http://localhost:11434/v1", model="test-model", timeout=3
    )
    text = explain.request_explanation(sample_result(), config)

    assert text == "Use the offcuts for the rails."
    assert captured["url"] == "http://localhost:11434/v1/chat/completions"
    assert captured["timeout"] == 3.0
    assert captured["payload"]["model"] == "test-model"
    assert captured["payload"]["stream"] is False
    assert "Authorization" not in captured["headers"]
    assert "woodworking" in captured["payload"]["messages"][1]["content"]


def test_request_explanation_reads_optional_key_from_environment(monkeypatch):
    captured = {}

    def fake_urlopen(request, timeout):
        captured["headers"] = dict(request.header_items())
        return FakeResponse({"choices": [{"message": {"content": "ok"}}]})

    monkeypatch.setenv("WOODCUT_TEST_KEY", "test-secret")
    monkeypatch.setattr(explain.urllib.request, "urlopen", fake_urlopen)
    config = explain.LLMConfig(
        url="https://example.invalid/v1",
        model="m",
        api_key_env="WOODCUT_TEST_KEY",
    )
    assert explain.request_explanation(sample_result(), config) == "ok"
    assert captured["headers"]["Authorization"] == "Bearer test-secret"


def test_missing_api_key_environment_variable_is_reported(monkeypatch):
    monkeypatch.delenv("WOODCUT_MISSING_KEY", raising=False)
    config = explain.LLMConfig(
        url="https://example.invalid/v1",
        model="m",
        api_key_env="WOODCUT_MISSING_KEY",
    )
    with pytest.raises(explain.ExplainError, match="WOODCUT_MISSING_KEY"):
        explain.request_explanation(sample_result(), config)


def test_request_explanation_rejects_bad_json(monkeypatch):
    def fake_urlopen(request, timeout):
        return FakeResponse(b"not json")

    monkeypatch.setattr(explain.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(explain.ExplainError, match="valid JSON"):
        explain.request_explanation(sample_result())


def test_request_explanation_rejects_empty_content(monkeypatch):
    def fake_urlopen(request, timeout):
        return FakeResponse({"choices": [{"message": {"content": "  "}}]})

    monkeypatch.setattr(explain.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(explain.ExplainError, match="empty"):
        explain.request_explanation(sample_result())


def test_request_explanation_wraps_network_error(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.URLError("connection refused")

    monkeypatch.setattr(explain.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(explain.ExplainError, match="cannot reach"):
        explain.request_explanation(sample_result())


def test_request_explanation_wraps_http_error(monkeypatch):
    def fake_urlopen(request, timeout):
        raise urllib.error.HTTPError(
            "http://localhost:11434/v1/chat/completions", 500, "server error", None, None
        )

    monkeypatch.setattr(explain.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(explain.ExplainError, match="HTTP 500"):
        explain.request_explanation(sample_result())
