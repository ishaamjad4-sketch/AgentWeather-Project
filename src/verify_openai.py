"""Verify a real OpenAI response without accepting the local fallback."""
from src.report_language import generate_text


def main():
    result = generate_text("openai_verification", "Summarize this forecast: 24 degrees Celsius, light wind.")
    if not result:
        raise SystemExit("OpenAI verification failed or is disabled. Check agent_calls.jsonl for the status.")
    print("OpenAI live response verified.")


if __name__ == "__main__":
    main()
