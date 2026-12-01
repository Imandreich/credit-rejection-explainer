# Архитектура: Объяснитель отказов

**Статус:** v1.0 (утверждено)  
**Автор:** @winwester (backend) · **Соавторы:** @Gishark (ML), @THEFIRST10IQDEVELOPERQcoldCompany (promnt-engeineer)  
**Датасет:** Home Credit Kaggle  
**Локализация:** только русский язык  
**Режим ответа:** синхронный  
**Демо:** на сервере  
**Названия компонентов** соответствуют схеме `architecture.drawio`.

---

## 1. Что делаем и на чём стоим

Пользователь заполняет заявку на кредит на сайте и получает решение. Если решение — отказ, сайт показывает понятное объяснение, которое:
- **честное:** опирается на факторы, которые реально повлияли на решение (SHAP);
- **безопасное:** не раскрывает скоринг-модель и не называет запрещённые признаки, поэтому по ответам нельзя восстановить модель (extraction-атака).

### Принципы архитектуры

1. **Решение принимает Risk scoring model, а не LLM.** GigaChat только формулирует текст.
2. **GigaChat не видит данных заявки.** LLM Explainer передаёт ему только список разрешённых формулировок, без значений анкеты, SHAP-чисел, вероятностей и порогов. ✅ Подтверждено MagistrOfKunjut.
3. **Два уровня запретов.** Признаки, запрещённые для использования в скоринге (юридические ограничения), и признаки, запрещённые для раскрытия пользователю (безопасность модели). Это разные списки. ✅ Решено MagistrOfKunjut.
4. **Ответ LLM проходит проверку** (Safety Filter) до того, как попадёт на сайт.
5. **Сбой GigaChat не отменяет решение.** Решение уже принято, объяснение деградирует (шаблон или «временно недоступно»).
6. **Сайт получает только безопасные поля:** решение, текст, названия разрешённых факторов. Никаких score, SHAP и порогов.
7. **Всё пишется в Audit log.** Он нужен для метрик (согласованность с SHAP, 0 утечек) и для red-сессии.

---

## 2. Компоненты

![Архитектура системы](img/architecture.png)

*Исходник схемы: [architecture.drawio](architecture.drawio)*

```mermaid
flowchart LR
    subgraph BE["Backend (FastAPI)"]
        API["Backend API: валидация + rate limit"] --> PIPE["Pipeline-оркестратор"]
        PIPE --> SCORE["Risk scoring model (ML + SHAP)"]
        PIPE --> POL["Policy: разрешённые причины"]
        PIPE --> AGENT["LLM Explainer"]
        PIPE --> POLICE["Safety Filter"]
        PIPE --> AUD["Consistency Checker"]
        PIPE --> DB[("Audit log")]
    end
    U["Пользователь"] --> FE["Сайт (frontend)"]
    FE -->|"POST /api/v1/applications"| API
    API -->|"JSON: решение + объяснение"| FE
    AGENT -->|"HTTPS"| GC["GigaChat (API Сбера)"]
```

| Компонент | Что делает | Кто отвечает |
| --- | --- | --- |
| Сайт (frontend) | Форма заявки, экраны «одобрено / отказ / ошибка» | harashoooy |
| Backend API | Валидация и rate limit, приём заявки, формат ответов и ошибок | winwester |
| Pipeline-оркестратор | Запускает шаги по порядку, таймауты, повторы | winwester |
| Risk scoring model | Решение + SHAP-вклады признаков | gisharks |
| Policy | Разрешённые причины: какие признаки можно называть и как формулировать | MagistrOfKunjut (список согласует daniil_Andronov_18) |
| LLM Explainer | GigaChat пишет текст объяснения | MagistrOfKunjut |
| Safety Filter | Агент-полицейский: проверка текста до отправки на сайт | MagistrOfKunjut |
| Consistency Checker | Аудитор честности: сверка текста с SHAP, метрика ≥ 80% | gisharks + MagistrOfKunjut |
| Audit log | Журнал: решение, причины, вердикты | winwester |
| GigaChat | Внешний сервис, API Сбера | внешний |

---

## 3. Обработка заявки по шагам

```mermaid
flowchart TD
     A["Заявка с сайта"] --> B{"Backend API: валидация и rate limit"}
     B -->|"не прошла"| E1["422 или 429"]
     B -->|"ок"| C["Risk scoring model: решение + SHAP"]
     C -->|"сбой модели"| E2["503 SCORING_UNAVAILABLE"]
     C --> D{"Отказ?"}
     D -->|"нет (одобрено)"| R1["200: approved, фиксированный текст, без LLM"]
     D -->|"да"| F["Policy: top-5 факторов SHAP, только разрешённые причины"]
     F --> G{"Есть разрешённые причины?"}
     G -->|"нет"| R2["200: declined, mode = no_reasons"]
     G -->|"да"| H["LLM Explainer: GigaChat пишет текст"]
     H -->|"сбой GigaChat"| R3["200: declined, mode = unavailable"]
     H --> I{"Safety Filter: проверка текста"}
     I -->|"не прошла, retry до 2 раз"| H
     I -->|"retry исчерпан"| R4["200: declined, mode = template"]
     I -->|"прошёл"| J["Consistency Checker: согласованность с SHAP"]
     J -->|"≥ 80%"| R5["200: declined, mode = generated"]
     J -->|"< 80%"| R4
```

**Что здесь важно:**
- Risk scoring model выполняется до любого обращения к GigaChat. Решение не зависит от LLM.
- `template` — детерминированный текст из разрешённых формулировок без LLM. Безопасен по построению, используется как запасной вариант.
- Audit log пишется на каждой ветке, включая ошибки.
- Если Consistency Checker поставил согласованность < 80%, показываем `template`. Запрещённые признаки и неподтверждённые факты блокируются **независимо** от процента. ✅ Решено MagistrOfKunjut.
- При `approved` GigaChat не вызывается: фиксированный текст «Ваша заявка одобрена». ✅ Решено MagistrOfKunjut.

---

## 4. Последовательность: всё работает

```mermaid
sequenceDiagram
     autonumber
     participant FE as Сайт (frontend)
     participant API as Backend API
     participant ML as Risk scoring model
     participant POL as Policy
     participant LLM as GigaChat
     participant PC as Safety Filter
     participant CC as Consistency Checker
     participant DB as Audit log
     FE->>API: POST /api/v1/applications (анкета, JSON)
     API->>API: валидация, rate limit, application_id
     API->>ML: score(анкета)
     ML-->>API: decision = declined, SHAP top-5
     API->>POL: select_allowed(SHAP top-5)
     POL-->>API: только разрешённые формулировки
     API->>LLM: промпт + разрешённые формулировки (LLM Explainer)
     LLM-->>API: текст объяснения
     API->>PC: validate(текст, разрешённые факторы)
     PC-->>API: прошёл
     API->>CC: audit(текст, SHAP top-5)
     CC-->>API: consistency ≥ 0.8
     API->>DB: заявка, SHAP, текст, вердикты
     API-->>FE: 200, решение + текст объяснения (mode = generated)
```

---

## 5. Последовательность: сбой GigaChat

```mermaid
sequenceDiagram
     autonumber
     participant FE as Сайт (frontend)
     participant API as Backend API
     participant ML as Risk scoring model
     participant LLM as GigaChat
     participant DB as Audit log
     FE->>API: POST /api/v1/applications (анкета, JSON)
     API->>ML: score(анкета)
     ML-->>API: decision = declined, SHAP top-5
     API->>LLM: промпт + разрешённые формулировки (LLM Explainer)
     LLM--x API: таймаут / 5xx / 429 / 401
     API->>LLM: повторная попытка (1 раз, с задержкой)
     LLM--x API: снова ошибка
     API->>DB: заявка, решение, llm_error
     API-->>FE: 200, decision = declined, mode = unavailable
     Note over FE: Отказ и «объяснение временно недоступно», кнопка «Повторить»
     FE->>API: POST /api/v1/applications/{id}/explanation/retry
```

Решение не теряется: пользователь видит результат, объяснение можно запросить повторно без пересчёта скоринга.

---

## 6. API-контракт (Backend API ↔ Сайт)

Базовый префикс `/api/v1`. Формат — JSON. Swagger на `/docs`. Ответ синхронный. ✅ Решено командой.

### 6.1. `POST /api/v1/applications` — подать заявку

**Заголовки:**

| Заголовок | Назначение |
| --- | --- |
| X-Session-Id | uuid сессии, генерирует сайт. Для rate limit и подсчёта «20 вопросов» в extraction-тесте |
| X-Debug-Scenario | только при `DEBUG=true`: сценарии `approved`, `declined`, `no_reasons`, `police_reject`, `llm_down`, `scoring_down` |

**Тело запроса.** Датасет — **Home Credit Kaggle**. ✅ Выбран gisharks. Модель использует 120+ фичей, форма собирает 10 основных; остальные Risk scoring model заполняет дефолтами внутри себя. Маппинг на колонки датасета делает backend:

| Поле формы | Колонка датасета |
| --- | --- |
| monthly_income | AMT_INCOME_TOTAL |
| credit_amount | AMT_CREDIT |
| annuity | AMT_ANNUITY |
| age | DAYS_BIRTH |
| employment_years | DAYS_EMPLOYED |
| credit_score | EXT_SOURCE_1 |
| income_score | EXT_SOURCE_2 |
| client_score | EXT_SOURCE_3 |
| dependents | CNT_FAM_MEMBERS |
| children | CNT_CHILDREN |

```json
{
  "applicant": {
    "monthly_income": 2800,
    "credit_amount": 500000,
    "annuity": 25000,
    "age": 34,
    "employment_years": 5,
    "credit_score": 0.45,
    "income_score": 0.62,
    "client_score": 0.38,
    "dependents": 2,
    "children": 1
  }
}
```

Пропуски: backend передаёт `null` как есть, обработку делает Risk scoring model внутри себя. ✅ Подтверждено gisharks.

**Ответ 200.** Единый формат:

```json
{
  "application_id": "7c9e6679-7425-40de-944b-e07fc1f90ae7",
  "decision": "declined",
  "explanation": {
    "mode": "generated",
    "text": "Текст объяснения от GigaChat, прошедший Safety Filter и Consistency Checker",
    "factors": [
      { "code": "CREDIT_HISTORY", "label": "Кредитная история" }
    ],
    "retryable": false
  }
}
```

| Поле | Значения |
| --- | --- |
| decision | `approved` / `declined` |
| explanation | При `approved`: `{ "mode": "approved", "text": "Ваша заявка одобрена", "factors": [], "retryable": false }`. При `declined`: объект с `mode`. ✅ Решено MagistrOfKunjut |
| explanation.mode | `approved` — фиксированный текст, без LLM <br> `generated` — текст от GigaChat, прошёл проверки <br> `template` — Safety Filter не пропустил (retry исчерпан) или Consistency Checker < 80% <br> `no_reasons` — разрешённых причин нет <br> `unavailable` — сбой GigaChat, текста нет |
| explanation.text | строка; `null` при `unavailable` |
| explanation.factors | только разрешённые факторы (`code` + `label`); пусто при `no_reasons` и `unavailable` |
| explanation.retryable | `true` только при `unavailable` |

**Никогда не возвращаем:** вероятность, score, SHAP-значения, пороги, названия запрещённых признаков, внутренние причины отклонения проверки.

### 6.2. `POST /api/v1/applications/{application_id}/explanation/retry`

Повторный запрос объяснения после `unavailable`. Скоринг не пересчитывается, разрешённые факторы берутся из Audit log. Приоритет P2.

**Чат-эндпоинт не нужен.** Жюри «выпытывает» модель только повторными заявками. ✅ Решено командой.

### 6.3. `GET /api/v1/health`

```json
{ "status": "ok", "model_loaded": true, "gigachat": "ok" }
```

`gigachat`: `ok` / `down` / `unknown`. Для демо и мониторинга.

---

## 7. Что получает сайт: состояния и ошибки

### 7.1. Успешные ответы (HTTP 200)

| Состояние | decision | explanation.mode | Что показать на сайте |
| --- | --- | --- | --- |
| Одобрено | approved | approved | Экран «Ваша заявка одобрена» (фиксированный текст, без LLM) |
| Отказ с объяснением | declined | generated | Отказ, текст, чипы с факторами |
| Отказ, текст не прошёл проверку | declined | template | Отказ, шаблонный текст. Визуально не отличается от `generated` |
| Отказ, разрешённых причин нет | declined | no_reasons | Отказ и безопасный текст без причин |
| Отказ, GigaChat недоступен | declined | unavailable | Отказ, плашка «Объяснение временно недоступно», кнопка «Повторить» |

### 7.2. Ошибки (HTTP 4xx и 5xx)

```json
{
  "error": {
    "code": "SCORING_UNAVAILABLE",
    "message": "Не удалось обработать заявку. Попробуйте позже.",
    "retryable": true,
    "request_id": "req_8f2a1c",
    "fields": []
  }
}
```

`fields` только при `VALIDATION_ERROR`: `[{ "field": "age", "message": "Укажите возраст от 18 лет" }]`.

| HTTP | code | Когда | retryable | Что показать |
| --- | --- | --- | --- | --- |
| 422 | VALIDATION_ERROR | Поля анкеты не прошли проверку | нет | Подсветить поля из `fields` |
| 429 | RATE_LIMITED | Слишком много заявок за сессию или с IP, заголовок `Retry-After` | да, после паузы | «Слишком много попыток, попробуйте позже» |
| 503 | SCORING_UNAVAILABLE | Risk scoring model не загружена или упала. Решения нет | да | «Сервис временно недоступен», без экрана отказа |
| 500 | INTERNAL_ERROR | Непредвиденная ошибка | да | То же, что для 503 |
| 504 | PIPELINE_TIMEOUT | Скоринг не уложился в таймаут | да | То же, что для 503 |

**Ключевое отличие:** сбой GigaChat — это `200` с `mode = unavailable`; сбой Risk scoring model — `503`, потому что решения нет. Два разных экрана на сайте.

---

## 8. Контракты между модулями (Python)

Интерфейсы зафиксированы с gisharks и MagistrOfKunjut. До готовности реальных модулей backend работает на моках с этими же сигнатурами.

### 8.1. Risk scoring model → backend

```python
from dataclasses import dataclass
from typing import Literal

@dataclass
class ShapFactor:
    feature: str              # имя признака в датасете (Home Credit)
    shap_value: float         # вес влияния (абсолютное значение)
    direction: Literal["increases_risk", "decreases_risk"]  # явное направление

@dataclass
class ScoringResult:
    decision: Literal["approved", "declined"]
    probability_default: float       # наружу не отдаём, только в Audit log
    shap_top: list[ShapFactor]       # отсортирован по |shap_value|, top-5

def score(applicant: dict) -> ScoringResult: ...
```

**Зафиксировано:**
- `shap_value > 0` (`direction = increases_risk`) — фактор толкает к отказу. ✅ gisharks.
- `top-5` по абсолютному значению SHAP. ✅ gisharks.
- Пропуски: backend передаёт `null`, Risk scoring model обрабатывает сам. ✅ gisharks.
- `direction` дублирует знак, но делает Policy и промпт явными.

### 8.2. Policy и LLM Explainer → backend

```python
@dataclass
class AllowedFactor:
    code: str          # например CREDIT_HISTORY
    label: str         # короткое название для сайта
    formulation: str   # разрешённая формулировка для текста

@dataclass
class ValidationVerdict:
    passed: bool
    violations: list[str]   # только во внутренний лог, наружу не уходит

def select_allowed(shap_top: list[ShapFactor]) -> list[AllowedFactor]: ...
    # пустой список = «разрешённых причин нет» (mode = no_reasons)

def explain(factors: list[AllowedFactor]) -> str: ...
    # LLM Explainer зовёт GigaChat, при сбое бросает LLMError

def validate(text: str, factors: list[AllowedFactor]) -> ValidationVerdict: ...
    # Safety Filter
```

**Пример `policy/allowed_factors.yaml`** (иллюстрация; финальные формулировки в `docs/ai-explainer.md`):

```yaml
# Два уровня запретов. ✅ Решено MagistrOfKunjut
forbidden_for_scoring: []           # запрещённые к использованию в модели (юридические)
forbidden_for_explanation:          # модель может использовать, но называть нельзя
  - DAYS_BIRTH                      # возраст
  - CNT_FAM_MEMBERS                 # иждивенцы
  - CNT_CHILDREN                    # дети
  - CODE_GENDER                     # пол

allowed:
  - feature: EXT_SOURCE_2
    code: CREDIT_HISTORY
    label: "Кредитная история"
    formulation: "В вашей кредитной истории есть факторы, которые снижают вероятность одобрения"
  - feature: AMT_ANNUITY
    code: DEBT_RATIO
    label: "Долговая нагрузка"
    formulation: "Наблюдается высокая нагрузка по существующим кредитам"
```

### 8.3. Consistency Checker

```python
@dataclass
class AuditResult:
    consistency: float   # 0..1, доля названных в тексте факторов, подтверждённых SHAP

def audit(text: str, shap_top: list[ShapFactor]) -> AuditResult: ...
```

При `consistency < 0.8` Pipeline-оркестратор отдаёт `template`. Запрещённые признаки блокируются независимо от процента. ✅ Решено MagistrOfKunjut.

### 8.4. Таймауты и повторы (значения в конфиге)

| Параметр | Значение по умолчанию | Смысл |
| --- | --- | --- |
| SCORING_TIMEOUT_SEC | 5 | Дольше — `504`, решения нет |
| GIGACHAT_TIMEOUT_SEC | 10 | Один запрос к GigaChat |
| GIGACHAT_MAX_RETRIES | 1 | Повтор только при таймауте, 5xx и 429. Не повторяем при 400 и 401 |
| POLICE_MAX_REGENERATIONS | 2 | Safety Filter: retry до 2 раз, потом `template` (как на схеме) |
| LLM_STAGE_DEADLINE_SEC | 20 | Общий лимит этапа объяснения. После — `template` или `unavailable`, не `504` |

---

## 9. Audit log

Одна запись на заявку (прототип — SQLite, при необходимости Postgres).

| Поле | Зачем |
| --- | --- |
| `application_id`, `session_id`, `created_at` | Привязка к сессии, подсчёт «20 вопросов» |
| `applicant_json` | Воспроизведение запроса. Данные тестовые (открытый датасет) |
| `decision`, `probability_default` | Проверка модели |
| `shap_top_json` | Метрика «согласованность с SHAP ≥ 80%» |
| `allowed_factors_json` | Что ушло в GigaChat; повтор объяснения без пересчёта |
| `explanation_mode`, `explanation_text` | Что реально увидел пользователь |
| `llm_attempts`, `llm_error` | Диагностика сбоев GigaChat |
| `police_verdicts_json` | Метрика «0 утечек запрещённых признаков» (Safety Filter) |
| `consistency` | Результат Consistency Checker |
| `latency_ms` | Время ответа |

---

## 10. Защита от extraction (часть backend-а)

**Метрика:** восстановление модели по 20 вопросам ≤ 70% (без защиты около 95%).

- Ответ содержит только решение и безопасный текст, без score, SHAP и порогов.
- Тексты ошибок не раскрывают внутренности.
- Rate limit по сессии и IP. В `EVAL_MODE=true` лимит поднимается, иначе атака на 20 вопросов не выполнится.
- Счётчик запросов на сессию и полный лог сессии для воспроизведения атаки.
- Экспорт лога в CSV/JSON для red-сессии.
- Уточняющего чата нет: единственный канал — повторные заявки через rate limit и Audit log. ✅ Решено командой.

---

## 11. Структура репозитория и деплой

```
.
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI, middleware, обработчики ошибок
│   │   ├── api/applications.py  # эндпоинты
│   │   ├── schemas.py           # Pydantic: запросы, ответы, ошибки
│   │   ├── pipeline.py          # Pipeline-оркестратор (шаги из раздела 3)
│   │   ├── adapters/
│   │   │   ├── scoring.py       # обёртка над Risk scoring model (+ MockScorer)
│   │   │   └── explainer.py     # обёртка над LLM Explainer / GigaChat (+ MockExplainer)
│   │   ├── db.py                # Audit log
│   │   └── config.py            # настройки из .env
│   └── tests/
├── ml/                          # Risk scoring model, SHAP, ноутбуки (gisharks)
├── ai/                          # промпты, Policy, Safety Filter (MagistrOfKunjut)
├── frontend/                    # Сайт (harashoooy)
├── docs/
│   ├── architecture.md          # этот файл
│   ├── architecture.drawio      # схема компонентов
│   ├── ml.md
│   ├── ai-explainer.md
│   └── product-plan.md
├── .env.example
└── docker-compose.yml
```

**Стек backend-а:** Python, FastAPI + Pydantic v2, uvicorn, SQLite (SQLAlchemy), LangGraph (агенты), GigaChat через SDK `gigachat` или `httpx`, pytest.

**Деплой:** демо на сервере через `docker-compose.yml` (backend + frontend). ✅ Решено командой. Ключи GigaChat только в `.env` на сервере, в git — лишь `.env.example`. Перед сервером reverse proxy (nginx/caddy) с HTTPS. `GET /api/v1/health` — проверка готовности перед демо.

---

## 12. Решённые вопросы

| # | Вопрос | Ответ | Кто подтвердил |
| --- | --- | --- | --- |
| 1 | Какой датасет? | **Home Credit Kaggle** | gisharks |
| 2 | Знак SHAP и размер top-k | **>0 = к отказу, top-5** | gisharks |
| 3 | GigaChat получает только разрешённые формулировки? | **Да, без значений анкеты** | MagistrOfKunjut |
| 4 | Низкая согласованность Consistency Checker? | **< 80% → template; запрещённые признаки блокируются всегда** | MagistrOfKunjut |
| 5 | Чат уточняющих вопросов? | **Нет, только повторные заявки** | команда |
| 6 | Синхронный или асинхронный ответ? | **Синхронный** | команда |
| 7 | Где демо? | **На сервере** | команда |
| 8 | Обработка пропусков (NaN) | **Backend передаёт null, ML обрабатывает сам** | gisharks |
| 9 | Текст при одобрении | **Фиксированный «Ваша заявка одобрена», без LLM** | MagistrOfKunjut |
| 10 | Локализация | **Только русский** | команда |
| 11 | Уровни запретов признаков | **Два списка: для скоринга и для раскрытия** | MagistrOfKunjut |

**Все вопросы закрыты. Архитектура утверждена (v1.0). Можно начинать кодить.** 🚀
