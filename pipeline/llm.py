#!/usr/bin/env python3
"""Provider-agnostic JSON chat helper (Zhipu / Gemini / OpenAI-compatible / mock)."""
import json
import os
import re
import time
from pathlib import Path

import requests
import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = ROOT / "config.yaml"

_cache = {}
_dotenv_loaded = False


def _load_dotenv() -> None:
    global _dotenv_loaded
    if _dotenv_loaded:
        return
    _dotenv_loaded = True
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class LLMError(RuntimeError):
    pass


def config() -> dict:
    _load_dotenv()
    path = Path(os.environ.get("DAILY_AI_CONFIG", DEFAULT_CONFIG))
    key = str(path)
    if key not in _cache:
        _cache[key] = yaml.safe_load(path.read_text(encoding="utf-8"))
    return _cache[key]


def provider_name(explicit: str | None = None) -> str:
    return explicit or os.environ.get("DAILY_AI_LLM_PROVIDER") or config()["llm"]["default"]


def available(provider: str | None = None) -> bool:
    """True when the provider can run (mock, or a real key is configured)."""
    name = provider_name(provider)
    prov = config()["llm"]["providers"].get(name, {})
    if prov.get("kind") in ("mock", "heuristic"):
        return True
    return bool(os.environ.get(prov.get("api_key_env", ""), "").strip())


def _extract_json(text: str):
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|```$", "", text, flags=re.MULTILINE).strip()
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        end = text.rfind(closer)
        if start != -1 and end > start:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                continue
    raise LLMError(f"no JSON in model reply: {text[:200]}")


def _post(url: str, headers: dict, payload: dict, timeout: int = 180) -> dict:
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    if resp.status_code >= 400:
        raise LLMError(f"{resp.status_code} {resp.text[:400]}")
    return resp.json()


class Provider:
    def __init__(self, name: str):
        self.name = name
        self.cfg = config()["llm"]["providers"][name]
        self.kind = self.cfg["kind"]

    def model_for(self, role: str) -> str:
        key = "writer_model" if role == "writer" else "filter_model"
        return self.cfg.get(key, "mock")

    def chat(self, system: str, user: str, role: str, temperature: float = 0.4) -> str:
        model = self.model_for(role)
        if self.kind == "mock":
            path = ROOT / self.cfg["dir"] / f"{role}.json"
            if not path.exists():
                raise LLMError(f"mock fixture missing: {path}")
            return path.read_text(encoding="utf-8")
        if self.kind == "gemini":
            key = os.environ.get(self.cfg["api_key_env"], "").strip()
            if not key:
                raise LLMError(f"missing env {self.cfg['api_key_env']}")
            url = (
                "https://generativelanguage.googleapis.com/v1beta/models/"
                f"{model}:generateContent?key={key}"
            )
            payload = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [{"role": "user", "parts": [{"text": user}]}],
                "generationConfig": {
                    "temperature": temperature,
                    "maxOutputTokens": 8192,
                    "responseMimeType": "application/json",
                },
            }
            data = _post(url, {"Content-Type": "application/json"}, payload)
            return data["candidates"][0]["content"]["parts"][0]["text"]
        if self.kind == "openai":
            key = os.environ.get(self.cfg["api_key_env"], "").strip()
            if not key:
                raise LLMError(f"missing env {self.cfg['api_key_env']}")
            base = self.cfg.get("base_url") or os.environ.get(self.cfg.get("base_url_env", ""), "").strip()
            if not base:
                raise LLMError("no base_url configured for provider")
            payload = {
                "model": model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "temperature": temperature,
            }
            data = _post(
                base.rstrip("/") + "/chat/completions",
                {"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                payload,
            )
            return data["choices"][0]["message"]["content"]
        raise LLMError(f"unknown provider kind: {self.kind}")


def ask_json(system: str, user: str, role: str = "filter", provider: str | None = None, temperature: float = 0.4):
    """Send a JSON-only request with 3 attempts."""
    prov = Provider(provider_name(provider))
    last = None
    for attempt in range(3):
        try:
            return _extract_json(prov.chat(system, user, role, temperature))
        except (LLMError, requests.RequestException) as exc:
            last = exc
            time.sleep(1.5 * (attempt + 1))
    raise LLMError(f"LLM request failed after 3 attempts: {last}")
