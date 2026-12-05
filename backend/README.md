# Backend — «Объяснитель отказов» (архитектура v1.0)

Это отдельный backend-пакет. Он реализует контракт `architecture (2).md`: FastAPI + Pydantic v2, синхронный pipeline, адаптер Risk Scoring Model, Policy, GigaChat Explainer, Safety Filter, Consistency Checker, SQLite Audit Log, rate limit и retry объяснения.

> Важно: `SCORER_MODE=mock` — только синтетический демонстрационный алгоритм, не настоящая ML-модель и не пригоден для принятия кредитных решений. Для интеграции реальной модели переключите `SCORER_MODE=real` и подключите модуль `ml.model.score` с контрактом из архитектуры. Пока реальный модуль отсутствует, режим `real` корректно возвращает 503, а не подменяет ML случайной логикой.

## Быстрый запуск Windows

```powershell
cd backend
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe run.py
```

API: `http://127.0.0.1:8000` · Swagger: `/docs` · Health: `/api/v1/health`

## Конфигурация

По умолчанию включены `SCORER_MODE=mock` и `GIGACHAT_MODE=mock`. Для GigaChat задайте `GIGACHAT_MODE=real` и `GIGACHAT_AUTH_KEY` в `.env`. Не публикуйте `.env` и не отправляйте ключи в чат/репозиторий. GigaChat получает только список разрешённых формулировок.

## API

- `POST /api/v1/applications` — синхронная обработка заявки; обязателен `X-Session-Id`.
- `POST /api/v1/applications/{application_id}/explanation/retry` — повтор только объяснения, без повторного скоринга.
- `GET /api/v1/health` — состояние API, адаптера модели и GigaChat.

### Канонический контракт архитектуры

```json
{
  "applicant": {
    "monthly_income": 80000, "credit_amount": 120000, "annuity": 8000,
    "age": 30, "employment_years": 2, "credit_score": null,
    "income_score": null, "client_score": null, "dependents": null, "children": null
  }
}
```

Для совместимости с текущей локальной HTML-формой дополнительно принимается её payload (`requested_amount`, `term_months`, `monthly_expenses`, `existing_monthly_payments`, `credit_card_debt`, `delinquency_status`, `employment_months`). Преобразуются только поля с однозначным смыслом; отсутствующие ML-признаки передаются как `null`. Нельзя считать, что эта короткая анкета содержит все 10 признаков модели.

### Успешный ответ

Сайт получает только `application_id`, `decision` и `explanation` (`mode`, `text`, `factors`, `retryable`). Внутренние probability, SHAP, промпт, причины срабатывания фильтров и пороги не возвращаются.

## Проверки

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Что подключается командой ML/AI

- ML: модуль `ml.model.score(applicant: dict) -> ScoringResult` с `decision`, `probability_default`, `shap_top` (top-5 по `abs(shap_value)`).
- AI: окончательный allowlist/formulations из `docs/ai-explainer.md`. Сейчас Policy содержит только явно перечисленные в архитектуре примеры, а Safety/Consistency — консервативные проверочные реализации. Перед публичным демо финальный список должен быть согласован с владельцами ML/AI.
