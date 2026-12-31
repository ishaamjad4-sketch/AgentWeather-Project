"""Verify that at least one configured provider returns live text."""
import json
import os

from src.config import DATA_DIR
from src.report_language import generate_text


def main():
    for name in ("GEMINI_API_KEY", "KIMI_API_KEY", "OPENAI_API_KEY"):
        print(f"{name}: {'configured' if os.getenv(name) else 'unavailable'}", flush=True)
    result = generate_text("llm_verification", "Summarize this forecast: 24 degrees Celsius, light wind.")
    path = DATA_DIR / "agent_calls.jsonl"
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                record = json.loads(line)
            except ValueError:
                continue
            if record.get("agent") == "llm_verification":
                print(f"Provider {record.get('provider')}: {record.get('status')} "
                      f"{record.get('error', '')}", flush=True)
    if not result:
        raise SystemExit("Live LLM verification failed. See provider statuses above.")
    print("Live LLM response verified.")


if __name__ == "__main__":
    main()
