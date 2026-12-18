"""Small server-side REST adapters. No web tools, files, or training endpoints."""
import json
import os
import re
import time
import urllib.error
import urllib.request
from urllib.parse import quote

KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}


def settings():
    provider = os.getenv("MEDALERT_PROVIDER", "gemini").lower()
    if provider not in KEYS:
        raise ValueError("MEDALERT_PROVIDER must be openai, anthropic or gemini")
    model = os.getenv("MEDALERT_MODEL", "") or (os.getenv("GEMINI_MODEL", "") if provider == "gemini" else "")
    key = os.getenv(KEYS[provider], "")
    if provider == "gemini":
        key = key or os.getenv("GOOGLE_API_KEY", "")
    return provider, model, key


def request_spec(provider, model, key, system, prompt):
    headers = {"Content-Type": "application/json"}
    if provider == "openai":
        url = "https://api.openai.com/v1/responses"
        headers["Authorization"] = "Bearer " + key
        body = {"model": model, "instructions": system, "input": prompt, "store": False,
                "max_output_tokens": 4096, "text": {"format": {"type": "json_object"}}}
    elif provider == "anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
        body = {"model": model, "max_tokens": 4096, "system": system,
                "messages": [{"role": "user", "content": prompt}]}
    elif provider == "gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + quote(model.removeprefix("models/"), safe="") + ":generateContent"
        headers["x-goog-api-key"] = key
        body = {"systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseMimeType": "application/json", "maxOutputTokens": 4096}}
    else:
        raise ValueError("Unsupported provider")
    return url, headers, body


def extract(provider, data):
    if provider == "openai":
        if data.get("status") == "incomplete":
            raise ValueError("Provider output was truncated")
        return "".join(c.get("text", "") for o in data.get("output", []) for c in o.get("content", []) if c.get("type") == "output_text")
    if provider == "anthropic":
        if data.get("stop_reason") == "max_tokens":
            raise ValueError("Provider output was truncated")
        return "".join(c.get("text", "") for c in data.get("content", []) if c.get("type") == "text")
    candidates = data.get("candidates", [])
    if not candidates or candidates[0].get("finishReason", "STOP") != "STOP":
        raise ValueError("Provider refused or truncated output")
    return "".join(p.get("text", "") for p in candidates[0].get("content", {}).get("parts", []))


def generate_json(system, payload, schema=None):
    provider, model, key = settings()
    if not key or not model:
        raise ValueError("Set the provider API key and MEDALERT_MODEL to an available text model ID")
    system += "\nReturn a single JSON object, no markdown."
    if schema:
        system += "\nRequired JSON schema: " + json.dumps(schema)
    url, headers, body = request_spec(provider, model, key, system, json.dumps(payload, ensure_ascii=False))
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, json.dumps(body).encode(), headers, method="POST")
            with urllib.request.urlopen(req, timeout=120) as response:
                data = json.loads(response.read())
            raw = extract(provider, data).strip()
            result = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", raw))
            if not isinstance(result, dict):
                raise ValueError("Expected an object")
            return result
        except urllib.error.HTTPError as exc:
            # Never log response bodies, URLs or headers: these may contain secrets/data.
            if exc.code not in (429, 500, 502, 503, 504) or attempt == 3:
                raise RuntimeError(f"{provider} HTTP {exc.code}; check model, billing, quota and permissions") from None
            try:
                pause = max(2 ** attempt * 3, float(exc.headers.get("Retry-After", "0")))
            except ValueError:
                pause = 2 ** attempt * 3
            if pause > 60:
                raise RuntimeError("Provider requests a long wait; rerun later to resume") from None
            time.sleep(pause)
