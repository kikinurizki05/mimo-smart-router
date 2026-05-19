#!/usr/bin/env bash
# mimo.sh — thin wrapper for Xiaomi MiMo API (direct, without router)
# Usage: bash mimo.sh <ask|translate|summarize|tts> [args...]
set -u
set -o pipefail

case "${1:-help}" in
  help|-h|--help)
    cat <<EOF
mimo.sh — Xiaomi MiMo API helper

Commands:
  ask <prompt>                    Quick chat completion
  translate <lang> <text>         Translate to target language
  summarize <file|->              Summarize file or stdin
  tts <text> [voice] [out.mp3]    Text to speech

Env:
  MIMO_API_KEY      (required) API key from platform.xiaomimimo.com
  MIMO_BASE_URL     default: https://platform.xiaomimimo.com/api/v1
  MIMO_MODEL        default: mimo-v2.5-instruct
  MIMO_TTS_MODEL    default: mimo-v2.5-tts
  MIMO_TTS_VOICE    default: default
  MIMO_TIMEOUT      default: 60

Config file: ~/.config/mimo/env
EOF
    exit 0
    ;;
  ask|translate|summarize|tts)
    : # fall through
    ;;
  *)
    echo "unknown command: ${1}" >&2
    echo "run: bash mimo.sh help" >&2
    exit 2
    ;;
esac

# Load config
if [ -f "${HOME}/.config/mimo/env" ]; then
  set -a; source "${HOME}/.config/mimo/env"; set +a
fi

: "${MIMO_API_KEY:?Set MIMO_API_KEY (export or ~/.config/mimo/env)}"
: "${MIMO_BASE_URL:=https://platform.xiaomimimo.com/api/v1}"
: "${MIMO_MODEL:=mimo-v2.5-instruct}"
: "${MIMO_TTS_MODEL:=mimo-v2.5-tts}"
: "${MIMO_TTS_VOICE:=default}"
: "${MIMO_TIMEOUT:=60}"

json_escape() {
  python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))'
}

extract_content() {
  python3 <<'PYEOF'
import json, sys
try:
    d = json.load(sys.stdin)
    if "error" in d:
        sys.stderr.write("API error: " + str(d["error"]) + "\n")
        sys.exit(2)
    print(d["choices"][0]["message"]["content"])
except Exception as e:
    sys.stderr.write("Parse error: " + str(e) + "\n")
    sys.exit(3)
PYEOF
}

call_chat() {
  local system_prompt="$1"
  local user_prompt="$2"
  local model="${3:-$MIMO_MODEL}"
  local sys_json user_json
  sys_json=$(printf '%s' "$system_prompt" | json_escape)
  user_json=$(printf '%s' "$user_prompt" | json_escape)

  local body
  body=$(cat <<EOF
{
  "model": "$model",
  "messages": [
    {"role": "system", "content": $sys_json},
    {"role": "user", "content": $user_json}
  ],
  "temperature": 0.3,
  "stream": false
}
EOF
)

  local attempt=0
  local max=3
  local resp
  while [ $attempt -lt $max ]; do
    resp=$(curl -sS -X POST "$MIMO_BASE_URL/chat/completions" \
      --max-time "$MIMO_TIMEOUT" \
      -H "Authorization: Bearer $MIMO_API_KEY" \
      -H "Content-Type: application/json" \
      --data "$body" 2>&1) || true

    if printf '%s' "$resp" | grep -qE '"code":\s*429|rate_limit'; then
      attempt=$((attempt+1))
      sleep $((attempt * 5))
      continue
    fi

    printf '%s' "$resp" | extract_content
    return $?
  done

  echo "Failed after $max attempts" >&2
  return 1
}

cmd_ask() {
  local prompt="${*:-}"
  if [ -z "$prompt" ]; then
    prompt=$(cat)
  fi
  call_chat "You are a helpful, concise assistant. Reply directly without preamble." "$prompt"
}

cmd_translate() {
  local target="${1:-}"; shift || true
  local text="${*:-}"
  [ -z "$target" ] && { echo "usage: mimo.sh translate <lang-code> <text>" >&2; return 2; }
  if [ -z "$text" ]; then
    text=$(cat)
  fi
  local sys="You are a translator. Translate the user's text to language code: $target. Reply with ONLY the translation, no quotes, no explanations, no preamble."
  call_chat "$sys" "$text"
}

cmd_summarize() {
  local input="${1:--}"
  local text
  if [ "$input" = "-" ]; then
    text=$(cat)
  elif [ -f "$input" ]; then
    text=$(cat "$input")
  else
    echo "usage: mimo.sh summarize <file|->" >&2
    return 2
  fi
  local sys="Summarize the user's content into 3-7 concise bullet points. Use plain text dashes (-). No preamble, no closing remarks."
  call_chat "$sys" "$text"
}

cmd_tts() {
  local text="${1:-}"
  local voice="${2:-$MIMO_TTS_VOICE}"
  local out="${3:-./mimo-tts.mp3}"
  [ -z "$text" ] && { echo "usage: mimo.sh tts <text> [voice] [output.mp3]" >&2; return 2; }

  local body
  body=$(python3 -c "
import json, sys
print(json.dumps({
    'model': '$MIMO_TTS_MODEL',
    'input': sys.argv[1],
    'voice': '$voice',
    'response_format': 'mp3'
}))
" "$text")

  curl -sS -X POST "$MIMO_BASE_URL/audio/speech" \
    --max-time "$MIMO_TIMEOUT" \
    -H "Authorization: Bearer $MIMO_API_KEY" \
    -H "Content-Type: application/json" \
    --data "$body" \
    --output "$out"

  if [ -s "$out" ]; then
    echo "$out"
  else
    echo "TTS failed (empty output)" >&2
    return 1
  fi
}

main() {
  local sub="${1:-help}"; shift || true
  case "$sub" in
    ask)        cmd_ask "$@" ;;
    translate)  cmd_translate "$@" ;;
    summarize)  cmd_summarize "$@" ;;
    tts)        cmd_tts "$@" ;;
    *) echo "unknown command: $sub" >&2; exit 2 ;;
  esac
}

main "$@"
