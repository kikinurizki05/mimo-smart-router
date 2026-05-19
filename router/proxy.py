"""
Proxy layer — forwards requests to MiMo or Premium API based on routing decision.
"""

import json
import time
from dataclasses import dataclass, field
from typing import Optional

import requests

from .config import AppConfig


@dataclass
class UsageStats:
    mimo_requests: int = 0
    premium_requests: int = 0
    mimo_tokens: int = 0
    premium_tokens: int = 0
    mimo_failures: int = 0
    premium_failures: int = 0
    estimated_savings_usd: float = 0.0
    history: list = field(default_factory=list)

    def record(self, route: str, tokens: int, success: bool):
        if route == "mimo":
            self.mimo_requests += 1
            if success:
                self.mimo_tokens += tokens
                # Estimate: premium would cost ~$3/M tokens, MiMo is free/near-free
                self.estimated_savings_usd += tokens * 3.0 / 1_000_000
            else:
                self.mimo_failures += 1
        else:
            self.premium_requests += 1
            if success:
                self.premium_tokens += tokens
            else:
                self.premium_failures += 1

        self.history.append({
            "timestamp": time.time(),
            "route": route,
            "tokens": tokens,
            "success": success,
        })
        # Keep last 1000 entries
        if len(self.history) > 1000:
            self.history = self.history[-1000:]

    def to_dict(self) -> dict:
        return {
            "mimo": {
                "requests": self.mimo_requests,
                "tokens": self.mimo_tokens,
                "failures": self.mimo_failures,
            },
            "premium": {
                "requests": self.premium_requests,
                "tokens": self.premium_tokens,
                "failures": self.premium_failures,
            },
            "total_requests": self.mimo_requests + self.premium_requests,
            "estimated_savings_usd": round(self.estimated_savings_usd, 4),
            "mimo_percentage": round(
                self.mimo_requests / max(1, self.mimo_requests + self.premium_requests) * 100, 1
            ),
        }


stats = UsageStats()


def proxy_chat_completion(
    config: AppConfig,
    route: str,
    body: dict,
    reason: str,
) -> tuple[dict, int]:
    """Forward a chat completion request to the appropriate backend."""

    if route == "mimo":
        base_url = config.mimo.base_url
        api_key = config.mimo.api_key
        model = config.mimo.model
        timeout = config.mimo.timeout
    else:
        base_url = config.premium.base_url
        api_key = config.premium.api_key
        model = config.premium.model
        timeout = config.premium.timeout

    # Override model in request body
    body_copy = body.copy()
    if body_copy.get("model") in ("auto", "mimo", "premium", None):
        body_copy["model"] = model

    # Ensure non-streaming for MiMo (simplicity)
    if route == "mimo":
        body_copy["stream"] = False

    headers = {
        "Content-Type": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    url = f"{base_url}/chat/completions"

    try:
        resp = requests.post(
            url,
            json=body_copy,
            headers=headers,
            timeout=timeout,
        )

        if resp.status_code == 200:
            data = resp.json()
            # Extract token usage
            usage = data.get("usage", {})
            total_tokens = usage.get("total_tokens", 0)
            stats.record(route, total_tokens, True)

            # Inject routing metadata
            data["_routing"] = {
                "route": route,
                "reason": reason,
                "model_used": body_copy["model"],
            }
            return data, 200

        # Error from upstream
        stats.record(route, 0, False)

        # Failover: if MiMo fails, try Premium
        if route == "mimo" and resp.status_code >= 500:
            return proxy_chat_completion(config, "premium", body, f"failover from mimo ({resp.status_code})")

        try:
            error_data = resp.json()
        except Exception:
            error_data = {"error": resp.text}

        return {
            "error": error_data,
            "_routing": {"route": route, "reason": reason, "status": resp.status_code},
        }, resp.status_code

    except requests.Timeout:
        stats.record(route, 0, False)
        if route == "mimo":
            return proxy_chat_completion(config, "premium", body, "failover from mimo (timeout)")
        return {"error": {"message": f"Upstream timeout ({route})", "type": "timeout"}}, 504

    except requests.ConnectionError:
        stats.record(route, 0, False)
        if route == "mimo":
            return proxy_chat_completion(config, "premium", body, "failover from mimo (connection error)")
        return {"error": {"message": f"Upstream unreachable ({route})", "type": "connection_error"}}, 502


def proxy_tts(
    config: AppConfig,
    body: dict,
) -> tuple[bytes | dict, int, Optional[str]]:
    """Forward a TTS request to MiMo."""
    base_url = config.mimo.base_url
    api_key = config.mimo.api_key
    timeout = config.mimo.timeout

    body_copy = body.copy()
    if not body_copy.get("model"):
        body_copy["model"] = config.mimo.tts_model

    headers = {
        "Content-Type": "application/json",
    }
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    url = f"{base_url}/audio/speech"

    try:
        resp = requests.post(url, json=body_copy, headers=headers, timeout=timeout)
        if resp.status_code == 200:
            content_type = resp.headers.get("Content-Type", "audio/mpeg")
            stats.record("mimo", 100, True)  # estimate TTS tokens
            return resp.content, 200, content_type

        stats.record("mimo", 0, False)
        try:
            error_data = resp.json()
        except Exception:
            error_data = {"error": resp.text}
        return error_data, resp.status_code, None

    except Exception as e:
        stats.record("mimo", 0, False)
        return {"error": {"message": str(e), "type": "proxy_error"}}, 502, None
