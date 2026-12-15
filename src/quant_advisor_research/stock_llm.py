"""Config hook for optional LLM summaries of stock cards (off by default, no provider called).

If enabled later, summaries must go through the unified AI gateway (class b, cheap text) via an
injected client, cite only source URLs already on the card, and fail closed: any uncited or
unknown citation drops the summary and the deterministic text stays.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

ENV_ENABLED = "QAR_STOCK_LLM_ENABLED"
ENV_GATEWAY = "QAR_AI_GATEWAY_URL"
MODEL_CLASS = "b_cheap_text"
DEFAULT_MONTHLY_CAP_USD = 5.0


class LlmNotConfigured(RuntimeError):
    """Raised when the hook is enabled without an injected gateway client."""


@dataclass(frozen=True)
class LlmSettings:
    enabled: bool = False
    gateway_url: str = ""
    model_class: str = MODEL_CLASS
    monthly_cap_usd: float = DEFAULT_MONTHLY_CAP_USD

    def public(self) -> dict[str, Any]:
        return {"enabled": self.enabled, "model_class": self.model_class, "provider_called": False}


def settings_from_env(env: Mapping[str, str] | None = None) -> LlmSettings:
    source = os.environ if env is None else env
    enabled = str(source.get(ENV_ENABLED, "")).strip().lower() in {"1", "true", "yes"}
    return LlmSettings(enabled=enabled, gateway_url=str(source.get(ENV_GATEWAY, "")).strip())


def cited_urls(card: Mapping[str, Any]) -> set[str]:
    return {r["source_url"] for key in ("reasons", "risks") for r in card.get(key, []) if r.get("source_url")}


def validate_summary(summary: Mapping[str, Any], allowed: set[str]) -> bool:
    """Fail closed: every sentence must cite at least one known URL, and nothing else."""

    sentences = summary.get("sentences")
    if not isinstance(sentences, list) or not sentences:
        return False
    for sentence in sentences:
        urls = sentence.get("cites") if isinstance(sentence, dict) else None
        if not str(sentence.get("text", "")).strip() or not urls or not set(urls) <= allowed:
            return False
    return True


def summarise_cards(
    cards: list[dict[str, Any]],
    settings: LlmSettings,
    client: Callable[[dict[str, Any]], Mapping[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """Return cards unchanged when disabled; attach validated summaries only when enabled."""

    if not settings.enabled:
        return cards
    if client is None:
        raise LlmNotConfigured("LLM summaries are enabled but no gateway client is configured")
    for card in cards:
        allowed = cited_urls(card)
        try:
            summary = client({"ticker": card["ticker"], "reasons": card["reasons"], "risks": card["risks"]})
        except Exception:  # noqa: BLE001 - gateway failure keeps deterministic text.
            continue
        if validate_summary(summary, allowed):
            card["summary"] = {"sentences": summary["sentences"], "model_class": settings.model_class}
    return cards
