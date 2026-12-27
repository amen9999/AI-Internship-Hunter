"""Asks Gemini a question and gets the answer in a fixed format."""

from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel, ValidationError

from internship_hunter.config import model_name, required_setting
from internship_hunter.errors import HunterError

Answer = TypeVar("Answer", bound=BaseModel)


def ask(prompt: str, answer_type: type[Answer], model: str | None = None) -> Answer:
    api_key = required_setting("GEMINI_API_KEY")
    options = types.HttpOptions(
        timeout=180_000,
        # Try again when Gemini is busy
        retry_options=types.HttpRetryOptions(attempts=4, http_status_codes=[429, 500, 503, 504]),
    )
    try:
        with genai.Client(api_key=api_key, http_options=options) as client:
            response = client.models.generate_content(
                model=model or model_name(),
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json", response_schema=answer_type
                ),
            )
        return answer_type.model_validate_json(response.text or "")
    except ValidationError as error:
        raise HunterError("Gemini's answer was not in the expected format. Try again.") from error
    except Exception as error:
        raise HunterError(f"Gemini request failed: {error}") from error
