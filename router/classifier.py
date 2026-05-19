"""
Request classifier — analyzes incoming chat completion requests and decides
whether to route to MiMo (cheap) or Premium (expensive) model.
"""

import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class Route(Enum):
    MIMO = "mimo"
    PREMIUM = "premium"


@dataclass
class ClassificationResult:
    route: Route
    confidence: float  # 0.0 - 1.0
    reason: str


# Keywords that strongly indicate MiMo-suitable tasks
MIMO_KEYWORDS = [
    # Translation
    r"\btranslat(e|ion)\b",
    r"\bterjemah(kan)?\b",
    r"\b翻译\b",
    # Summarization
    r"\bsummari[zs](e|ation)\b",
    r"\bringkas(an|kan)?\b",
    r"\brangkum(an|kan)?\b",
    r"\b总结\b",
    r"\bbullet\s*point",
    # Simple Q&A
    r"\bwhat\s+is\b",
    r"\bapa\s+(itu|arti)\b",
    r"\bdefin(e|ition)\b",
    # TTS
    r"\btts\b",
    r"\btext[\s-]*to[\s-]*speech\b",
    r"\bvoice\s*(note|message|reply)\b",
    # Format conversion
    r"\bformat\s+(as|to|into)\b",
    r"\brewrite\s+(as|to|into)\b",
    r"\bconvert\s+(to|into)\b",
]

# Keywords that strongly indicate Premium-suitable tasks
PREMIUM_KEYWORDS = [
    # Coding
    r"\b(write|create|build|implement)\s+(a\s+)?(code|function|class|script|program|api)\b",
    r"\bdebug\b",
    r"\brefactor\b",
    r"\bfix\s+(the\s+)?(bug|error|issue)\b",
    # Reasoning
    r"\bexplain\s+why\b",
    r"\banalyze?\b",
    r"\bcompare\s+and\s+contrast\b",
    r"\bpros?\s+and\s+cons?\b",
    r"\bstep[\s-]*by[\s-]*step\b",
    # Complex tasks
    r"\barchitect(ure)?\b",
    r"\bdesign\s+(a|the)\b",
    r"\boptimiz(e|ation)\b",
    r"\breview\s+(this|the|my)\s+(code|pr|pull)\b",
    # Planning
    r"\bplan\s+(a|the|for)\b",
    r"\bstrateg(y|ize)\b",
    r"\broadmap\b",
]

# System prompts that indicate MiMo suitability
MIMO_SYSTEM_PATTERNS = [
    r"you\s+are\s+a\s+translator",
    r"translate\s+(the\s+)?(user|input|text)",
    r"you\s+are\s+a\s+summar",
    r"summarize\s+(the\s+)?(user|input|text)",
    r"reply\s+with\s+only\s+the\s+translation",
    r"concise\s+assistant",
    r"brief(ly)?\s+(answer|reply|respond)",
]


def classify_request(messages: list[dict], model: Optional[str] = None) -> ClassificationResult:
    """Classify a chat completion request to determine routing."""

    # Explicit model override
    if model and model.lower().startswith("mimo"):
        return ClassificationResult(Route.MIMO, 1.0, "explicit model override: mimo")
    if model and model.lower() in ("premium", "claude", "gpt", "kiro"):
        return ClassificationResult(Route.PREMIUM, 1.0, f"explicit model override: {model}")

    # Extract text content for analysis
    system_text = ""
    user_text = ""
    total_tokens_estimate = 0

    for msg in messages:
        content = msg.get("content", "")
        if isinstance(content, list):
            # Vision/multimodal → premium
            return ClassificationResult(Route.PREMIUM, 0.9, "multimodal content detected")
        role = msg.get("role", "")
        total_tokens_estimate += len(content.split())
        if role == "system":
            system_text += content + " "
        elif role == "user":
            user_text += content + " "

    combined = (system_text + " " + user_text).strip().lower()

    # Check system prompt patterns → MiMo
    for pattern in MIMO_SYSTEM_PATTERNS:
        if re.search(pattern, system_text.lower()):
            return ClassificationResult(Route.MIMO, 0.9, f"system prompt matches mimo pattern: {pattern}")

    # Check MiMo keywords
    mimo_score = 0
    mimo_reason = ""
    for pattern in MIMO_KEYWORDS:
        if re.search(pattern, combined, re.IGNORECASE):
            mimo_score += 1
            mimo_reason = pattern

    # Check Premium keywords
    premium_score = 0
    premium_reason = ""
    for pattern in PREMIUM_KEYWORDS:
        if re.search(pattern, combined, re.IGNORECASE):
            premium_score += 1
            premium_reason = pattern

    # Decision logic
    if mimo_score > 0 and premium_score == 0:
        confidence = min(0.6 + mimo_score * 0.15, 0.95)
        return ClassificationResult(Route.MIMO, confidence, f"mimo keyword: {mimo_reason}")

    if premium_score > 0 and mimo_score == 0:
        confidence = min(0.6 + premium_score * 0.15, 0.95)
        return ClassificationResult(Route.PREMIUM, confidence, f"premium keyword: {premium_reason}")

    if mimo_score > premium_score:
        return ClassificationResult(Route.MIMO, 0.6, f"mimo keywords ({mimo_score}) > premium ({premium_score})")

    if premium_score > mimo_score:
        return ClassificationResult(Route.PREMIUM, 0.6, f"premium keywords ({premium_score}) > mimo ({mimo_score})")

    # Heuristic: short messages → MiMo (but not empty)
    user_word_count = len(user_text.split())
    if user_word_count > 0 and user_word_count < 20 and total_tokens_estimate < 50:
        return ClassificationResult(Route.MIMO, 0.4, f"short message ({user_word_count} words)")

    # Heuristic: very long context → Premium (likely needs reasoning)
    if total_tokens_estimate > 500:
        return ClassificationResult(Route.PREMIUM, 0.5, f"long context ({total_tokens_estimate} est. tokens)")

    # Default: Premium (safer choice)
    return ClassificationResult(Route.PREMIUM, 0.3, "no strong signal, defaulting to premium")
