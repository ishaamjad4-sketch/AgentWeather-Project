"""Generate weather text with configured providers and a local fallback."""
import os
import json
import subprocess
from pathlib import Path
import time
from datetime import datetime, timezone

import requests

from src.monitoring import append_log


def _request(provider, key, model, prompt):
    if provider == "gemini":
        response = requests.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key},
            json={"contents": [{"parts": [{"text": prompt}]}],
                  "generationConfig": {"temperature": 0.2, "maxOutputTokens": 700}}, timeout=30)
        response.raise_for_status()
        return "".join(part.get("text", "") for part in response.json()["candidates"][0]["content"]["parts"]).strip()
    url = ("https://api.moonshot.ai/v1/chat/completions" if provider == "kimi"
           else "https://api.openai.com/v1/chat/completions")
    response = requests.post(url, headers={"Authorization": f"Bearer {key}"},
        json={"model": model, "messages": [{"role": "user", "content": prompt}],
              "temperature": 0.2, "max_tokens": 700}, timeout=30)
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()


def _local_request(prompt):
    python = os.environ["LOCAL_LLM_PYTHON"]
    model = os.environ["LOCAL_LLM_MODEL"]
    worker = Path(__file__).with_name("local_llm_worker.py")
    result = subprocess.run([python, str(worker), model], input=json.dumps({"prompt": prompt}),
                            text=True, capture_output=True, timeout=180, check=True)
    return json.loads(result.stdout)["text"].strip()


def _accept(record, content, validate, agent):
    """Record the outcome and report whether the text passed validation."""
    reason = validate(content) if validate else None
    if reason is None:
        record.update(response=content, status="success")
        return True
    record.update(response=content, status="rejected", error=reason)
    append_log("failure_log.jsonl", {"time": record["time"], "agent": agent,
                                     "provider": record["provider"], "error": f"rejected: {reason}"})
    return False


def generate_text(agent: str, prompt: str, *, only: str | None = None, validate=None) -> str | None:
    if os.getenv("AGENTWEATHER_LLM_ENABLED", "1") != "1":
        return None
    providers = [
        ("gemini", "GEMINI_API_KEY", os.getenv("GEMINI_MODEL", "gemini-2.5-flash")),
        ("kimi", "KIMI_API_KEY", os.getenv("KIMI_MODEL", "moonshot-v1-8k")),
        ("openai", "OPENAI_API_KEY", os.getenv("OPENAI_MODEL", "gpt-4o-mini")),
    ]
    for provider, variable, model in providers:
        if only and provider != only:
            continue
        key = os.getenv(variable)
        if not key:
            continue
        record = {"time": datetime.now(timezone.utc).isoformat(), "agent": agent,
                  "provider": provider, "model": model, "prompt": prompt,
                  "response": None, "status": "failed"}
        start = time.perf_counter()
        try:
            content = _request(provider, key, model, prompt)
            if not content:
                raise ValueError("Empty response")
            if _accept(record, content, validate, agent):
                return content
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            status = getattr(getattr(error, "response", None), "status_code", None)
            record["error"] = f"HTTP {status}" if status else type(error).__name__
            append_log("failure_log.jsonl", {"time": record["time"], "agent": agent,
                                             "provider": provider, "error": record["error"]})
        finally:
            record["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
            append_log("agent_calls.jsonl", record)
    if os.getenv("LOCAL_LLM_PYTHON") and os.getenv("LOCAL_LLM_MODEL"):
        record = {"time": datetime.now(timezone.utc).isoformat(), "agent": agent,
                  "provider": "local_llama_cpp", "model": "qwen2.5-0.5b-instruct",
                  "prompt": prompt, "response": None, "status": "failed"}
        start = time.perf_counter()
        try:
            content = _local_request(prompt)
            if not content:
                raise ValueError("Empty response")
            if _accept(record, content, validate, agent):
                return content
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as error:
            record["error"] = type(error).__name__
            append_log("failure_log.jsonl", {"time": record["time"], "agent": agent,
                                             "provider": "local_llama_cpp", "error": record["error"]})
        finally:
            record["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
            append_log("agent_calls.jsonl", record)
    return None
