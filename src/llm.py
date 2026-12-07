from __future__ import annotations

import os
from typing import Optional


class LLMClient:
    """Optional Gemini LLM wrapper with safe deterministic fallback."""

    def __init__(self, api_key: Optional[str] = None, model: str = "gemini-2.5-flash") -> None:
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "").strip()
        self.model = model
        self._client = None
        if self.api_key:
            try:
                from google import genai  # type: ignore

                self._client = genai.Client(api_key=self.api_key)
            except Exception:
                self._client = None

    @property
    def is_available(self) -> bool:
        return self._client is not None

    def generate(self, prompt: str) -> Optional[str]:
        """Return generated text if LLM is configured, else None."""
        if not self._client:
            return None
        try:
            response = self._client.models.generate_content(
                model=self.model,
                contents=prompt,
            )
            text = getattr(response, "text", None)
            return text.strip() if text else None
        except Exception:
            return None
