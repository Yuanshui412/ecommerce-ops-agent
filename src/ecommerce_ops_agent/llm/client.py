"""OpenAI-compatible chat client. Key must come from env; never hardcode."""

from __future__ import annotations

import json
from typing import Any

from openai import OpenAI

from ecommerce_ops_agent.config import Settings, get_settings


class LLMError(RuntimeError):
    pass


class LLMClient:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    @property
    def available(self) -> bool:
        return bool(self.settings.llm_api_key)

    def _client(self) -> OpenAI:
        if not self.settings.llm_api_key:
            raise LLMError(
                "LLM_API_KEY is empty. Set it in .env before calling the model. "
                "Do not paste keys into source files."
            )
        return OpenAI(
            api_key=self.settings.llm_api_key,
            base_url=self.settings.llm_api_base,
        )

    def chat_json(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        client = self._client()
        temp = self.settings.llm_temperature if temperature is None else temperature
        try:
            resp = client.chat.completions.create(
                model=self.settings.llm_model,
                temperature=temp,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
            )
        except LLMError:
            raise
        except Exception as e:  # noqa: BLE001
            raise LLMError(f"LLM API error: {e}") from e
        content = resp.choices[0].message.content or "{}"
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            raise LLMError(f"Model returned non-JSON: {e}") from e
        if not isinstance(data, dict):
            raise LLMError("Model JSON root must be an object")
        return data

    def chat_text(
        self,
        *,
        system: str,
        user: str,
        temperature: float | None = None,
    ) -> str:
        client = self._client()
        temp = self.settings.llm_temperature if temperature is None else temperature
        resp = client.chat.completions.create(
            model=self.settings.llm_model,
            temperature=temp,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        return resp.choices[0].message.content or ""
