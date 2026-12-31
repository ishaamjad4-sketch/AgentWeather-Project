"""Verify a real OpenAI response without accepting the local fallback."""
import json

from src.config import DATA_DIR
from src.report_language import generate_text


def main():
    result = generate_text("openai_verification", "Summarize this forecast: 24 degrees Celsius, light wind.", only="openai")
    if not result:
        path = DATA_DIR / "agent_calls.jsonl"
        reason = "disabled_or_no_record"
        if path.exists():
            for line in reversed(path.read_text(encoding="utf-8").splitlines()):
                try:
                    record = json.loads(line)
                except ValueError:
                    continue
                if record.get("agent") == "openai_verification":
                    reason = record.get("error", "unknown")
                    break
        raise SystemExit(f"OpenAI verification failed: {reason}")
    print("OpenAI live response verified.")


if __name__ == "__main__":
    main()
