"""Optional OpenAI-compatible explanation via a local or hosted endpoint."""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any, Dict, Optional

from .optimizer import OptimizationResult


class ExplainError(RuntimeError):
    """Raised when an optional LLM explanation cannot be produced."""


@dataclass(frozen=True)
class LLMConfig:
    """Settings for an OpenAI-compatible chat completions endpoint."""

    url: str = "http://localhost:11434/v1"
    model: str = "llama3.1"
    timeout: float = 20.0
    api_key_env: Optional[str] = None

    def __post_init__(self) -> None:
        url = str(self.url or "").strip()
        if not url:
            raise ExplainError("LLM URL must not be blank")
        model = str(self.model or "").strip()
        if not model:
            raise ExplainError("LLM model must not be blank")
        try:
            timeout = float(self.timeout)
        except (TypeError, ValueError):
            raise ExplainError("LLM timeout must be a number") from None
        if timeout <= 0:
            raise ExplainError("LLM timeout must be greater than zero")
        api_key_env = self.api_key_env
        if isinstance(api_key_env, str) and not api_key_env.strip():
            api_key_env = None
        object.__setattr__(self, "url", url)
        object.__setattr__(self, "model", model)
        object.__setattr__(self, "timeout", timeout)
        object.__setattr__(self, "api_key_env", api_key_env)


def chat_completions_url(url: str) -> str:
    """Accept a base URL or a full chat completions URL."""

    stripped = str(url or "").strip().rstrip("/")
    if not stripped:
        raise ExplainError("LLM URL must not be blank")
    if stripped.endswith("/chat/completions"):
        return stripped
    if stripped.endswith("/v1"):
        return stripped + "/chat/completions"
    return stripped + "/v1/chat/completions"


def build_prompt(result: OptimizationResult) -> str:
    units = result.project.units
    lines = [
        "Explain this woodworking cut-list plan to a hobby woodworker in plain English.",
        f"Units: {units}. Kerf: {result.project.kerf} {units}.",
        f"Optimization objective: {result.objective}.",
        f"Parts requested: {result.part_count}. Placed: {result.packed_count}. "
        f"Unplaced: {result.unplaced_count}.",
        f"Boards used: {result.board_count}. Board area: {result.board_area:.3f} {units}^2. "
        f"Part area: {result.part_area:.3f} {units}^2. "
        f"Waste: {result.waste_area:.3f} {units}^2 ({result.waste_percent:.1f}%).",
    ]
    if result.estimated_cost is not None:
        lines.append(f"Estimated material cost: ${result.estimated_cost:.2f}.")
    else:
        lines.append("Estimated material cost: not provided.")

    lines.append("Boards:")
    for bin_ in result.bins:
        lines.append(
            f"- Board {bin_.number}: {bin_.board.name}, "
            f"{bin_.board.length} x {bin_.board.width} x {bin_.board.thickness} {units}, "
            f"{len(bin_.placements)} parts, {bin_.waste_percent:.1f}% waste, "
            f"grain {bin_.board.grain}."
        )
    if result.unplaced:
        lines.append("Unplaced parts:")
        for item in result.unplaced:
            lines.append(
                f"- {item.label}: {item.part.length} x {item.part.width} x "
                f"{item.part.thickness} {units}, grain {item.part.grain}; {item.reason}."
            )

    lines.append(
        "In 150-250 words, explain why this board mix is reasonable, where the waste "
        "comes from, and 2-3 concrete tradeoffs. Mention grain direction, kerf, or board "
        "size only when they matter. Do not invent measurements. Do not give medical or "
        "safety-critical advice. Use short paragraphs and one short list."
    )
    return "\n".join(lines)


def request_explanation(
    result: OptimizationResult, config: Optional[LLMConfig] = None
) -> str:
    """Ask an OpenAI-compatible endpoint for a tradeoff explanation."""

    cfg = config or LLMConfig()
    endpoint = chat_completions_url(cfg.url)
    payload: Dict[str, Any] = {
        "model": cfg.model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a concise woodworking shop assistant. You explain cut lists "
                    "clearly, never invent dimensions, and never give medical advice."
                ),
            },
            {"role": "user", "content": build_prompt(result)},
        ],
        "temperature": 0.2,
        "stream": False,
    }
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if cfg.api_key_env:
        key = os.environ.get(cfg.api_key_env)
        if not key:
            raise ExplainError(
                f"environment variable {cfg.api_key_env} is not set; "
                "unset --llm-api-key-env for local Ollama"
            )
        headers["Authorization"] = f"Bearer {key}"

    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=cfg.timeout) as response:
            body = response.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise ExplainError(f"endpoint returned HTTP {exc.code}") from None
    except urllib.error.URLError as exc:
        raise ExplainError(
            f"cannot reach {endpoint}: {exc.reason}. Start Ollama or pass --llm-url."
        ) from None
    except TimeoutError:
        raise ExplainError(f"request to {endpoint} timed out") from None
    except OSError as exc:
        raise ExplainError(f"request to {endpoint} failed: {exc}") from None

    try:
        data = json.loads(body)
    except json.JSONDecodeError:
        raise ExplainError("endpoint did not return valid JSON") from None
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        raise ExplainError(
            "endpoint response is missing choices[0].message.content"
        ) from None
    if not isinstance(content, str) or not content.strip():
        raise ExplainError("endpoint returned an empty explanation")
    return content.strip()
