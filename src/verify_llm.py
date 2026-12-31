"""Verify that at least one configured provider returns live text."""
from src.report_language import generate_text


def main():
    if not generate_text("llm_verification", "Summarize this forecast: 24 degrees Celsius, light wind."):
        raise SystemExit("All configured providers failed or no keys were available. Check agent_calls.jsonl.")
    print("Live LLM response verified. See agent_calls.jsonl for the provider.")


if __name__ == "__main__":
    main()
