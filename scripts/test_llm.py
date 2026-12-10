"""Send a tiny connectivity request to the configured LLM models."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx

from config import LLM_API_KEY, LLM_FALLBACK_MODEL, LLM_MODEL


def check_model(model: str) -> None:
    payload = {
        "contents": [{"role": "user", "parts": [{"text": 'Reply with the JSON {"ok": true}'}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    try:
        response = httpx.post(
            url, headers={"x-goog-api-key": LLM_API_KEY}, json=payload, timeout=40.0
        )
        try:
            response.raise_for_status()
            response.json()["candidates"][0]["content"]["parts"][0]["text"]
            result = "OK"
        except (httpx.HTTPStatusError, ValueError, KeyError, IndexError, TypeError):
            result = "HTTP error" if response.status_code >= 400 else "Invalid response"
        print(f"{model} {response.status_code} {result}")
    except httpx.TimeoutException:
        print(f"{model} TIMEOUT Timeout")
    except httpx.RequestError:
        print(f"{model} ERROR Request failed")


def main() -> None:
    models = [LLM_MODEL]
    if LLM_FALLBACK_MODEL and LLM_FALLBACK_MODEL != LLM_MODEL:
        models.append(LLM_FALLBACK_MODEL)
    for model in models:
        if not model:
            print("(unset) CONFIG Missing model")
        else:
            check_model(model)


if __name__ == "__main__":
    main()
