import asyncio, base64, time
import httpx
from app.config import settings
from app.errors import LLMUnavailable
from app.services.policy import AllowedFactor

class MockExplainer:
    async def explain(self, factors: list[AllowedFactor]) -> str:
        if not factors: raise LLMUnavailable("No allowed factors")
        return "Факторы, повысившие оценку риска модели: " + "; ".join(x.formulation[0].lower()+x.formulation[1:] for x in factors) + "."

class GigaChatExplainer:
    """GigaChat REST adapter. Only approved formulations are placed in the prompt."""
    def __init__(self): self._token=None; self._token_expiry=0

    async def _access_token(self, client: httpx.AsyncClient) -> str:
        if self._token and time.time() < self._token_expiry - 30: return self._token
        if not settings.gigachat_auth_key: raise LLMUnavailable("GigaChat credentials are not configured")
        auth=base64.b64encode(settings.gigachat_auth_key.encode()).decode()
        response=await client.post("https://ngw.devices.sberbank.ru:9443/api/v2/oauth", headers={
            "Authorization": f"Basic {auth}", "RqUID": __import__('uuid').uuid4().hex,
            "Content-Type":"application/x-www-form-urlencoded"
        }, data={"scope":settings.gigachat_scope})
        response.raise_for_status(); data=response.json()
        self._token=data["access_token"]; self._token_expiry=float(data.get("expires_at", int(time.time()+1700)))
        return self._token

    async def explain(self, factors: list[AllowedFactor]) -> str:
        if not factors: raise LLMUnavailable("No allowed factors")
        # Deliberately pass no applicant fields, model scores, SHAP values, probabilities or thresholds.
        safe=[{"label":x.label,"formulation":x.formulation} for x in factors]
        system=("Ты пишешь краткое объяснение оценки риска учебной модели на вымышленных данных. Не представляй результат как решение банка. "
                "Используй только переданные формулировки. Не добавляй новые причины, числа, советы по обходу оценки, "
                "не раскрывай модель. Не утверждай факты, которых нет в списке. 2-3 предложения.")
        payload={"model":settings.gigachat_model,"messages":[
            {"role":"system","content":system},
            {"role":"user","content":"Разрешённые формулировки: "+str(safe)}
        ],"temperature":0.2,"max_tokens":250}
        last_error = None
        attempts = 1 + max(0, settings.gigachat_max_retries)
        for attempt in range(attempts):
            try:
                async with httpx.AsyncClient(timeout=settings.gigachat_timeout_sec, verify=True) as client:
                    token=await self._access_token(client)
                    r=await client.post("https://gigachat.devices.sberbank.ru/api/v1/chat/completions",
                        headers={"Authorization":f"Bearer {token}","Content-Type":"application/json"},json=payload)
                    # Retry only on 429 and 5xx. 4xx (including 400/401) is not retried.
                    if r.status_code == 429 or r.status_code >= 500:
                        r.raise_for_status()
                    r.raise_for_status(); data=r.json()
                    return data["choices"][0]["message"]["content"].strip()
            except (httpx.TimeoutException, httpx.TransportError) as exc:
                last_error = exc
            except httpx.HTTPStatusError as exc:
                last_error = exc
                status = exc.response.status_code
                if status not in (429,) and status < 500:
                    break
            except Exception as exc:
                last_error = exc
                break
            if attempt + 1 < attempts:
                await asyncio.sleep(0.35 * (attempt + 1))
        raise LLMUnavailable("GigaChat request failed") from last_error

def get_explainer():
    if settings.gigachat_mode.lower()=="mock": return MockExplainer()
    if settings.gigachat_mode.lower()=="real": return GigaChatExplainer()
    raise ValueError("GIGACHAT_MODE must be mock or real")
