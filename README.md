# mimo-smart-router

**Intelligent multi-model cost router** — automatically delegates AI tasks between Xiaomi MiMo (cheap, fast) and premium models (Claude, GPT) based on task complexity analysis.

Built for the [Xiaomi MiMo Orbit 100T](https://100t.xiaomimimo.com/) creator program.

## Problem

In production AI agent setups, **60-70% of token spend goes to simple tasks** that don't need expensive reasoning models:

| Task Type | Typical Model | Cost | Better Alternative |
|---|---|---|---|
| Translation (ID↔EN↔ZH) | Claude Sonnet | $3/M tokens | MiMo V2.5 → **free/cheap** |
| Log summarization | GPT-4 | $10/M tokens | MiMo V2.5 → **free/cheap** |
| Quick Q&A | Claude | $3/M tokens | MiMo V2.5 → **free/cheap** |
| Text-to-Speech | ElevenLabs | $0.30/1K chars | MiMo TTS → **free/cheap** |
| Complex reasoning | Claude/GPT | $$$ | Still Claude/GPT ✓ |

## Solution

`mimo-smart-router` sits between your agent and LLM providers, analyzing each request and routing it to the **cheapest capable model**:

```
┌──────────────────────────────────────────────────────┐
│                   Your AI Agent                       │
│            (Hermes / OpenClaw / Custom)                │
└──────────────────┬───────────────────────────────────┘
                   │ OpenAI-compatible API
                   ▼
┌──────────────────────────────────────────────────────┐
│              mimo-smart-router                        │
│                                                      │
│  ┌────────────┐  ┌──────────┐  ┌──────────────────┐  │
│  │ Classifier │→ │ Router   │→ │ Load Balancer    │  │
│  │ (analyze   │  │ (pick    │  │ (failover +      │  │
│  │  request)  │  │  model)  │  │  retry)          │  │
│  └────────────┘  └──────────┘  └──────────────────┘  │
│                                                      │
│  Routes:                                             │
│  • simple/translate/summarize → MiMo V2.5            │
│  • reasoning/coding/analysis  → Premium (passthru)   │
│  • TTS requests               → MiMo TTS             │
└──────────┬───────────────┬───────────────────────────┘
           │               │
           ▼               ▼
    ┌─────────────┐  ┌──────────────┐
    │  MiMo API   │  │ Premium API  │
    │  (cheap)    │  │ (Claude/GPT) │
    └─────────────┘  └──────────────┘
```

## Features

- **Zero-config routing** — analyzes request content to pick the right model
- **OpenAI-compatible API** — drop-in replacement, works with any client
- **Cost tracking** — logs estimated savings per request
- **Failover** — if MiMo is down, auto-fallback to premium model
- **TTS support** — routes `/audio/speech` to MiMo TTS
- **Hermes/OpenClaw skill** — install as agent skill for autonomous delegation
- **Configurable rules** — customize routing with simple YAML config

## Quick Start

### 1. Install

```bash
git clone https://github.com/YOUR_USER/mimo-smart-router.git
cd mimo-smart-router
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your API keys:
#   MIMO_API_KEY=sk-xxx        (from platform.xiaomimimo.com)
#   PREMIUM_API_KEY=sk-xxx     (your Claude/GPT/Kiro key)
#   PREMIUM_BASE_URL=http://localhost:20128/v1  (or any OpenAI-compatible endpoint)
```

### 3. Run

```bash
python -m router.server
# Router starts on port 8800
# Use http://localhost:8800/v1 as your OpenAI base URL
```

### 4. Test

```bash
# This goes to MiMo (cheap)
curl http://localhost:8800/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Translate to English: Halo apa kabar?"}]}'

# This goes to Premium (complex reasoning)
curl http://localhost:8800/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Write a recursive algorithm to solve the Tower of Hanoi problem with optimal moves, then analyze its time complexity."}]}'
```

## Install as Hermes Skill

```bash
# Copy skill to Hermes
cp -r skill/ ~/.hermes/skills/mimo-router/

# Or install via npx
npx skills add YOUR_USER/mimo-smart-router --skill mimo-router
```

## How Routing Works

The classifier analyzes each request based on:

1. **Keywords** — translation words, summarize, TTS triggers → MiMo
2. **Message length** — short Q&A → MiMo, long context → Premium
3. **System prompt** — translator/summarizer role → MiMo
4. **Model override** — `model: "mimo"` forces MiMo, `model: "premium"` forces premium
5. **Explicit `model: "auto"`** — let the router decide

### Routing Rules

| Signal | Route | Confidence |
|---|---|---|
| Contains "translate", "terjemahkan" | MiMo | High |
| Contains "summarize", "ringkas" | MiMo | High |
| System prompt is translator/summarizer | MiMo | High |
| Simple factual Q&A (< 50 words) | MiMo | Medium |
| Code generation, debugging | Premium | High |
| Multi-step reasoning | Premium | High |
| Ambiguous / long context | Premium | Default |

## Configuration

```yaml
# config.yaml
router:
  port: 8800
  default_route: premium    # fallback when classifier is unsure

mimo:
  api_key: ${MIMO_API_KEY}
  base_url: https://platform.xiaomimimo.com/api/v1
  model: mimo-v2.5-instruct
  tts_model: mimo-v2.5-tts
  timeout: 60

premium:
  api_key: ${PREMIUM_API_KEY}
  base_url: ${PREMIUM_BASE_URL}
  model: kr/claude-sonnet-4.5   # or any model your backend supports
  timeout: 120

rules:
  # Force MiMo for these patterns
  mimo_keywords:
    - translate
    - terjemahkan
    - summarize
    - ringkas
    - rangkum
    - "tts:"
    - "voice:"
  # Force Premium for these
  premium_keywords:
    - "write code"
    - "debug"
    - "analyze"
    - "explain why"
    - "implement"
```

## Cost Savings Example

Real-world usage from a Telegram AI assistant running 24/7:

| Period | Without Router | With Router | Savings |
|---|---|---|---|
| Day 1 | ~50K tokens (all premium) | 18K premium + 32K MiMo | **64% cheaper** |
| Week 1 | ~350K tokens | 120K premium + 230K MiMo | **66% cheaper** |
| Month 1 (projected) | ~1.5M tokens | 500K premium + 1M MiMo | **67% cheaper** |

## Integration with 9Router

If you're using [9Router](https://github.com/9router/9router) as your AI proxy:

```
Agent → mimo-smart-router (:8800) → 9Router (:20128) → Kiro/Claude
                                  → MiMo API (direct)
```

Set `PREMIUM_BASE_URL=http://localhost:20128/v1` to route premium requests through 9Router.

## Roadmap

- [x] Basic keyword-based classification
- [x] OpenAI-compatible proxy server
- [x] Cost tracking and logging
- [x] Hermes skill integration
- [ ] ML-based classifier (fine-tuned on routing decisions)
- [ ] Streaming support for MiMo responses
- [ ] Dashboard for monitoring routing decisions
- [ ] Auto-calibration (learn from user corrections)

## License

MIT

## Credits

Built for the [Xiaomi MiMo Orbit 100T](https://100t.xiaomimimo.com/) creator program.
Uses [Xiaomi MiMo API](https://platform.xiaomimimo.com) for cost-efficient AI inference.
