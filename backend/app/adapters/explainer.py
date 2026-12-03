"""GigaChat adapter and deterministic checks for public explanations."""
from __future__ import annotations

import json
import re
import ssl
import threading
import time
import uuid

import httpx

from ..config import settings
from ..contracts import AllowedFactor, AuditResult, LLMError, ValidationVerdict

INTRO = "Учебная модель оценила риск как повышенный"
ALTERNATE_INTRO = "При разборе учебная модель выявила повышенный риск"
INTRO_SENTENCES = {INTRO, ALTERNATE_INTRO}


def sentences(text: str) -> list[str]:
    return [part.strip() for part in text.strip().rstrip(".").split(".")]


class MockExplainer:
    def explain(self, factors: list[AllowedFactor], scenario: str | None = None) -> str:
        if scenario == "llm_down":
            raise LLMError("explainer unavailable")
        if scenario == "police_reject":
            return "Отказ из-за возраста."
        return ". ".join([INTRO, *(factor.formulation for factor in factors)]) + "."


class GigaChatExplainer:
    OAUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
    CHAT_URL = "https://api.giga.chat/v1/chat/completions"

    def __init__(self):
        self._token = ""
        self._expires_at = 0.0
        self._lock = threading.Lock()

    def _access_token(self, client: httpx.Client) -> str:
        with self._lock:
            if self._token and self._expires_at > time.time() + 30:
                return self._token
            response = client.post(
                self.OAUTH_URL,
                headers={
                    "Authorization": f"Basic {settings.GIGACHAT_CREDENTIALS.get_secret_value()}",
                    "RqUID": str(uuid.uuid4()),
                    "Accept": "application/json",
                },
                data={"scope": settings.GIGACHAT_SCOPE},
            )
            response.raise_for_status()
            payload = response.json()
            token = payload["access_token"]
            expires_at = int(payload["expires_at"])
            if expires_at > 100_000_000_000:
                expires_at /= 1000
            if not isinstance(token, str) or not token:
                raise ValueError("Invalid token")
            self._token, self._expires_at = token, expires_at
            return token

    def explain(self, factors: list[AllowedFactor], scenario: str | None = None) -> str:
        if not settings.GIGACHAT_CREDENTIALS.get_secret_value():
            raise LLMError("gigachat not configured")
        allowed = {
            "intro": [INTRO, ALTERNATE_INTRO],
            "factors": [factor.formulation for factor in factors],
        }
        try:
            verify = ssl.create_default_context()
            if settings.GIGACHAT_CA_BUNDLE_FILE:
                verify.load_verify_locations(cafile=settings.GIGACHAT_CA_BUNDLE_FILE)
            with httpx.Client(verify=verify, timeout=settings.GIGACHAT_TIMEOUT_SEC) as client:
                token = self._access_token(client)
                response = client.post(
                    self.CHAT_URL,
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "model": settings.GIGACHAT_MODEL,
                        "temperature": 0.2,
                        "max_tokens": 350,
                        "messages": [
                            {"role": "system", "content": (
                                "Составь объяснение на русском. Выбери одну вводную из intro, "
                                "затем включи каждое предложение из factors ровно один раз в "
                                "естественном порядке. Сохраняй формулировки дословно. "
                                "Заверши каждое предложение точкой. Верни только текст."
                            )},
                            {"role": "user", "content": json.dumps(allowed, ensure_ascii=False)},
                        ],
                    },
                )
                if response.status_code == 401:
                    with self._lock:
                        if self._token == token:
                            self._token = ""
                response.raise_for_status()
                content = response.json()["choices"][0]["message"]["content"]
                if not isinstance(content, str):
                    raise ValueError("Invalid response content")
                return content.strip()
        except (httpx.HTTPError, OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMError("gigachat request failed") from exc


class SafetyFilter:
    def validate(self, text: str, factors: list[AllowedFactor]) -> ValidationVerdict:
        parts = sentences(text)
        allowed = {factor.formulation for factor in factors}
        if (
            len(text) > 2000 or re.search(r"\d", text)
            or parts[0] not in INTRO_SENTENCES
            or any(part not in allowed for part in parts[1:])
            or len(parts) != len(set(parts))
        ):
            return ValidationVerdict(False, ["outside_permitted_sentences"])
        return ValidationVerdict(True)


class ConsistencyChecker:
    def audit(self, text: str, factors: list[AllowedFactor]) -> AuditResult:
        permitted = {factor.formulation for factor in factors}
        mentioned = permitted.intersection(sentences(text)[1:])
        if not permitted:
            return AuditResult(0.0)
        return AuditResult(len(mentioned) / len(permitted))


mock = MockExplainer()
gigachat = GigaChatExplainer()


def get_explainer():
    if settings.USE_MOCKS and (settings.DEBUG or not settings.GIGACHAT_CREDENTIALS.get_secret_value()):
        return mock
    return gigachat


safety = SafetyFilter()
checker = ConsistencyChecker()
