"""Run in the isolated llama-cpp-python environment."""
import json
import sys


def main():
    from llama_cpp import Llama
    prompt = json.load(sys.stdin)["prompt"]
    model = Llama(model_path=sys.argv[1], n_ctx=2048, n_threads=4, verbose=False)
    result = model.create_chat_completion(
        messages=[{"role": "user", "content": prompt}], temperature=0.2, max_tokens=300)
    print(json.dumps({"text": result["choices"][0]["message"]["content"]}))


if __name__ == "__main__":
    main()
