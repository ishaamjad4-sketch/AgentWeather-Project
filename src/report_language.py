"""Optional language generation for public forecast summaries and alerts."""
import os
import time
from datetime import datetime, timezone

import requests

from src.monitoring import append_log


def generate_text(agent: str, prompt: str) -> str | None:
    if os.getenv("AGENTWEATHER_GROQ_ENABLED", "0") != "1":
        return None
    key = os.getenv("GROQ_API_KEY")
    model = os.getenv("GROQ_MODEL", "llama-3.3-70b-versatile")
    record = {"time": datetime.now(timezone.utc).isoformat(), "agent": agent,
              "model": model, "prompt": prompt, "response": None, "status": "failed"}
    start = time.perf_counter()
    try:
        if not key:
            record["error"] = "missing_key"
            append_log("failure_log.jsonl", {"time": record["time"], "agent": agent, "error": "missing_key"})
            return None
        response = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": model, "messages": [{"role": "user", "content": prompt}],
                  "temperature": 0.2, "max_tokens": 350}, timeout=30)
        response.raise_for_status()
        content = response.json()["choices"][0]["message"]["content"].strip()
        if not content:
            raise ValueError("Empty response")
        record.update(response=content, status="success")
        return content
    except (requests.RequestException, ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
        status = getattr(getattr(error, "response", None), "status_code", None)
        record["error"] = f"HTTP {status}" if status else type(error).__name__
        append_log("failure_log.jsonl", {"time": record["time"], "agent": agent, "error": record["error"]})
        return None
    finally:
        record["latency_ms"] = round((time.perf_counter() - start) * 1000, 1)
        append_log("agent_calls.jsonl", record)
