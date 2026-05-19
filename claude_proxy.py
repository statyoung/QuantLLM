"""
Minimal OpenAI-compatible proxy that forwards requests to Anthropic Claude API.
Run this before quantaalpha: python claude_proxy.py
"""
import json
import os
import sys
import time
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
import urllib.request
import ssl

def _load_dotenv():
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if not os.path.exists(env_path):
        return
    with open(env_path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())

_load_dotenv()

PORT = 4000
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
DEFAULT_MODEL = "claude-sonnet-4-6"

# Map OpenAI model names to Anthropic model names
MODEL_MAP = {
    "gpt-4": "claude-sonnet-4-6",
    "gpt-4o": "claude-sonnet-4-6",
    "gpt-4o-mini": "claude-haiku-4-5-20251001",
    "gpt-4-turbo": "claude-sonnet-4-6",
    "gpt-3.5-turbo": "claude-haiku-4-5-20251001",
}


def to_anthropic_model(model: str) -> str:
    if model.startswith("claude-"):
        return model
    if model.startswith("anthropic/"):
        return model[len("anthropic/"):]
    return MODEL_MAP.get(model, DEFAULT_MODEL)


def openai_to_anthropic(body: dict) -> dict:
    messages = body.get("messages", [])
    system = None
    filtered = []
    for m in messages:
        if m.get("role") == "system":
            system = m.get("content", "")
        else:
            filtered.append({"role": m["role"], "content": m.get("content", "")})

    payload = {
        "model": to_anthropic_model(body.get("model", DEFAULT_MODEL)),
        "messages": filtered,
        "max_tokens": body.get("max_tokens") or body.get("max_completion_tokens") or 4096,
    }
    if system:
        payload["system"] = system
    if "temperature" in body:
        payload["temperature"] = body["temperature"]
    return payload


def anthropic_to_openai(resp: dict, model: str) -> dict:
    content = ""
    for block in resp.get("content", []):
        if block.get("type") == "text":
            content += block.get("text", "")

    usage = resp.get("usage", {})
    return {
        "id": resp.get("id", "chatcmpl-proxy"),
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": content},
                "finish_reason": resp.get("stop_reason", "stop"),
            }
        ],
        "usage": {
            "prompt_tokens": usage.get("input_tokens", 0),
            "completion_tokens": usage.get("output_tokens", 0),
            "total_tokens": usage.get("input_tokens", 0) + usage.get("output_tokens", 0),
        },
    }


class ProxyHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        print(f"[proxy] {self.address_string()} - {format % args}")

    def send_json(self, code: int, data: dict):
        body = json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.send_json(200, {"status": "ok"})
        elif self.path in ("/v1/models", "/models"):
            self.send_json(200, {"object": "list", "data": [
                {"id": "claude-sonnet-4-6", "object": "model"},
                {"id": "claude-haiku-4-5-20251001", "object": "model"},
            ]})
        else:
            self.send_json(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            self.send_json(400, {"error": "invalid JSON"})
            return

        openai_model = body.get("model", DEFAULT_MODEL)
        anthropic_payload = openai_to_anthropic(body)

        headers = {
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        }

        try:
            data = json.dumps(anthropic_payload).encode()
            req = urllib.request.Request(ANTHROPIC_URL, data=data, headers=headers, method="POST")
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            with urllib.request.urlopen(req, timeout=120, context=ctx) as resp:
                resp_body = json.loads(resp.read().decode())
                openai_resp = anthropic_to_openai(resp_body, openai_model)
                self.send_json(200, openai_resp)
        except urllib.error.HTTPError as e:
            self.send_json(e.code, json.loads(e.read().decode()))
        except Exception as e:
            self.send_json(500, {"error": str(e)})


def run(api_key: str):
    global ANTHROPIC_API_KEY
    ANTHROPIC_API_KEY = api_key
    server = HTTPServer(("127.0.0.1", PORT), ProxyHandler)
    print(f"[proxy] Claude proxy running on http://127.0.0.1:{PORT}")
    print(f"[proxy] Using model: {DEFAULT_MODEL}")
    server.serve_forever()


if __name__ == "__main__":
    key = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        print("Usage: python claude_proxy.py <ANTHROPIC_API_KEY>")
        sys.exit(1)
    run(key)
