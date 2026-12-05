"""Shared Gemini streaming and completion with bounded, pre-output retries."""
import asyncio
import logging
import os
from google import genai
from google.genai import types

logger = logging.getLogger(__name__)

async def stream_ai_response(prompt, system=""):
    key = os.getenv("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("Gemini API key is missing.")
    models = list(dict.fromkeys(m.strip() for m in [
        os.getenv("GEMINI_MODEL", "gemini-2.5-flash"),
        *os.getenv("GEMINI_FALLBACK_MODELS", "gemini-2.5-flash,gemini-2.5-flash-lite").split(",")
    ] if m.strip()))
    last_error = None
    async with genai.Client(api_key=key).aio as client:
        for model in models:
            for attempt in range(2):
                emitted = False
                try:
                    async with asyncio.timeout(60):
                        stream = await client.models.generate_content_stream(
                            model=model, contents=prompt,
                            config=types.GenerateContentConfig(system_instruction=system))
                        async for event in stream:
                            if event.text:
                                emitted = True
                                yield event.text
                    if emitted:
                        return
                    last_error = RuntimeError("Empty AI response")
                    break
                except Exception as exc:
                    if emitted:
                        raise  # Never append a second model's answer to a partial stream.
                    last_error = exc
                    status = getattr(exc, "code", None)
                    logger.warning("Gemini model %s failed (%s)", model, status)
                    if status == 404:
                        break
                    if status not in (429, 500, 502, 503, 504) and not isinstance(exc, TimeoutError):
                        raise
                    if attempt == 0:
                        await asyncio.sleep(1)
    raise RuntimeError("AI models are temporarily unavailable.") from last_error

async def generate_ai_response(prompt, system=""):
    return "".join([part async for part in stream_ai_response(prompt, system)]).strip()
