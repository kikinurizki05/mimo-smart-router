"""
HTTP server — OpenAI-compatible API proxy with smart routing.
"""

import json
import logging
import time

from http.server import HTTPServer, BaseHTTPRequestHandler

from .classifier import classify_request
from .config import load_config, AppConfig
from .proxy import proxy_chat_completion, proxy_tts, stats

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
)
logger = logging.getLogger("mimo-router")


class RouterHandler(BaseHTTPRequestHandler):
    config: AppConfig

    def log_message(self, format, *args):
        logger.info(format, *args)

    def _send_json(self, data: dict, status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, data: bytes, content_type: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization")
        self.end_headers()

    def do_GET(self):
        if self.path == "/v1/models":
            self._send_json({
                "object": "list",
                "data": [
                    {"id": "auto", "object": "model", "owned_by": "mimo-router", "description": "Auto-route between MiMo and Premium"},
                    {"id": "mimo", "object": "model", "owned_by": "xiaomi", "description": "Force MiMo V2.5"},
                    {"id": "premium", "object": "model", "owned_by": "premium", "description": "Force Premium model"},
                ],
            })
        elif self.path in ("/health", "/v1/health"):
            self._send_json({"status": "ok", "timestamp": time.time()})
        elif self.path in ("/stats", "/v1/stats"):
            self._send_json(stats.to_dict())
        else:
            self._send_json({"error": "Not found"}, 404)

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(content_length)

        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            self._send_json({"error": {"message": "Invalid JSON", "type": "invalid_request"}}, 400)
            return

        # Route: /v1/chat/completions
        if self.path in ("/v1/chat/completions", "/chat/completions"):
            self._handle_chat(body)

        # Route: /v1/audio/speech
        elif self.path in ("/v1/audio/speech", "/audio/speech"):
            self._handle_tts(body)

        else:
            self._send_json({"error": "Endpoint not found"}, 404)

    def _handle_chat(self, body: dict):
        messages = body.get("messages", [])
        model = body.get("model", "auto")

        start = time.time()
        result = classify_request(messages, model if model not in ("auto",) else None)
        classify_ms = (time.time() - start) * 1000

        route = result.route.value
        logger.info(
            "ROUTE: %s (confidence=%.2f, reason=%s, classify=%.1fms)",
            route, result.confidence, result.reason, classify_ms,
        )

        data, status = proxy_chat_completion(self.config, route, body, result.reason)
        self._send_json(data, status)

    def _handle_tts(self, body: dict):
        logger.info("ROUTE: mimo (TTS request)")
        result, status, content_type = proxy_tts(self.config, body)

        if isinstance(result, bytes) and content_type:
            self._send_bytes(result, content_type, status)
        else:
            self._send_json(result, status)


def run(config_path: str = "config.yaml"):
    config = load_config(config_path)

    if not config.mimo.api_key:
        logger.warning("MIMO_API_KEY not set — MiMo routing will fail. Set it in .env or config.yaml")
    if not config.premium.api_key:
        logger.warning("PREMIUM_API_KEY not set — Premium routing will fail.")

    RouterHandler.config = config
    server = HTTPServer((config.router.host, config.router.port), RouterHandler)

    logger.info("mimo-smart-router starting on %s:%d", config.router.host, config.router.port)
    logger.info("  MiMo:    %s (model: %s)", config.mimo.base_url, config.mimo.model)
    logger.info("  Premium: %s (model: %s)", config.premium.base_url, config.premium.model)
    logger.info("  Stats:   http://localhost:%d/stats", config.router.port)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        logger.info("Shutting down...")
        server.shutdown()
