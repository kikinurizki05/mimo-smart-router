---
name: mimo-smart-router
description: >
  Intelligent cost router that delegates cheap AI tasks (translation, summarization, Q&A, TTS)
  to Xiaomi MiMo API while keeping complex reasoning on premium models. Saves 60-70% of token costs.
  Use when running multi-model agent setups with cost optimization goals.
---

# mimo-smart-router

Smart cost router skill for AI agents. Automatically routes requests to the cheapest capable model.

## When to use

Activate this skill when:
- You need to translate text between languages → routes to MiMo (free/cheap)
- You need to summarize a document or log → routes to MiMo
- You need a quick factual answer → routes to MiMo
- You need text-to-speech → routes to MiMo TTS
- You need complex reasoning, coding, analysis → stays on premium model

## Setup

```bash
# Install
pip install -r requirements.txt

# Configure
export MIMO_API_KEY=sk-xxx          # from platform.xiaomimimo.com
export PREMIUM_API_KEY=sk-xxx       # your Claude/GPT/Kiro key
export PREMIUM_BASE_URL=http://localhost:20128/v1  # 9Router or any OpenAI endpoint

# Start router
python -m router
# Available at http://localhost:8800/v1
```

## Usage in agent workflows

### Direct delegation
```bash
# Translate (goes to MiMo)
curl http://localhost:8800/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Translate to English: Selamat pagi"}]}'

# Complex task (goes to Premium)
curl http://localhost:8800/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model":"auto","messages":[{"role":"user","content":"Write a Python script to parse CSV files and generate a report"}]}'
```

### Force routing
```bash
# Force MiMo
-d '{"model":"mimo","messages":[...]}'

# Force Premium
-d '{"model":"premium","messages":[...]}'
```

### Check savings
```bash
curl http://localhost:8800/stats
# Returns: {"mimo":{"requests":42,"tokens":15000},"premium":{"requests":18,"tokens":8000},"estimated_savings_usd":0.045}
```

## Integration with Hermes

Set your Hermes `.env`:
```
OPENAI_BASE_URL=http://localhost:8800/v1
```

The router will handle all requests from Hermes, routing cheap tasks to MiMo and complex tasks to your premium model via 9Router.

## Fallback behavior

If MiMo API returns 5xx or times out, the router automatically falls back to the premium model. No request is lost.
