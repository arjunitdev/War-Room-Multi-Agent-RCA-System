"""Gemini plumbing shared by every agent.

Sentinel uses Google's current `google-genai` SDK. Every call is async, asks
for JSON that fits a Pydantic class, and is validated before anyone sees it.
"""

import asyncio
import logging
import os
from functools import lru_cache
from typing import TypeVar

from google import genai
from google.genai import types
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Change either model with an environment variable, no code change needed.
SPECIALIST_MODEL = os.getenv("SENTINEL_SPECIALIST_MODEL", "gemini-3.8-flash")
JUDGE_MODEL = os.getenv("SENTINEL_JUDGE_MODEL", "gemini-3.8-flash")

T = TypeVar("T", bound=BaseModel)


def resolve_api_key(override: str | None = None) -> str | None:
    """Key typed in the UI wins, then GOOGLE_API_KEY, then GEMINI_API_KEY."""
    return override or os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")


@lru_cache(maxsize=8)
def get_client(api_key: str) -> genai.Client:
    """One client per key, reused across requests."""
    return genai.Client(api_key=api_key)


async def generate_structured(
    client: genai.Client,
    *,
    model: str,
    instructions: str,
    prompt: str,
    schema: type[T],
    attempts: int = 3,
    timeout_seconds: float = 90,
) -> T:
    """Ask Gemini for JSON shaped like `schema`, retrying with a growing pause."""
    config = types.GenerateContentConfig(
        system_instruction=instructions,
        response_mime_type="application/json",
        response_schema=schema,
        temperature=0.2,
    )
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        try:
            response = await asyncio.wait_for(
                client.aio.models.generate_content(model=model, contents=prompt, config=config),
                timeout=timeout_seconds,
            )
            return schema.model_validate_json(response.text or "")
        except Exception as error:  # network, quota, timeout or a reply that fails validation
            last_error = error
            logger.warning("%s call failed (attempt %d/%d): %s", schema.__name__, attempt, attempts, error)
            if attempt < attempts:
                await asyncio.sleep(attempt)
    raise RuntimeError(f"{schema.__name__} failed after {attempts} attempts: {last_error}")
