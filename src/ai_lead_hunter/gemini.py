import json

import httpx
from pydantic import BaseModel

GEMINI_MODELS_URL = "https://generativelanguage.googleapis.com/v1beta/models"


def request_structured[Result: BaseModel](
    client: httpx.Client,
    api_key: str,
    model: str,
    instructions: str,
    payload: dict,
    schema: type[Result],
) -> Result:
    response = client.post(
        f"{GEMINI_MODELS_URL}/{model}:generateContent",
        headers={"x-goog-api-key": api_key},
        json={
            "systemInstruction": {"parts": [{"text": instructions}]},
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": json.dumps(payload, ensure_ascii=False)}],
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": schema.model_json_schema(),
            },
        },
    )
    response.raise_for_status()
    candidates = response.json().get("candidates", [])
    if not candidates:
        raise ValueError("Gemini returned no response candidates")
    candidate = candidates[0]
    if candidate.get("finishReason") != "STOP":
        raise ValueError("Gemini did not complete the response")
    parts = candidate.get("content", {}).get("parts", [])
    output_text = "".join(
        part.get("text", "") for part in parts if not part.get("thought")
    )
    return schema.model_validate_json(output_text)
