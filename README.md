# Ясно · объяснитель отказов

Локальная сборка сайта и FastAPI для показа после отказа по кредиту. Используйте вымышленные анкеты. Сайт показывает оценку учебной модели по введённым данным. Причина решения банка сервису неизвестна.

## Запуск на Windows

Нужны Python 3.10 или новее и Node.js 18 или новее. Откройте PowerShell в корне репозитория и запустите API:

```powershell
Set-Location backend
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r ../requirements.txt
Copy-Item ../.env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Если установщик Python предоставил команду `python` вместо `py`, используйте `python -m venv .venv`. Если у вас уже есть локальный `.env`, пропустите `Copy-Item`.

Во втором терминале из папки с этим README:

```powershell
Set-Location frontend
$env:BACKEND_URL = 'http://127.0.0.1:8000'
npm start
```

- [Форма с API](http://localhost:5173/)
- [Предпросмотр экранов](http://localhost:5173/?demo=1)
- [Состояние API](http://127.0.0.1:8000/api/v1/health)
- [Swagger](http://127.0.0.1:8000/docs)

### Синтетическая анкета для демо

| Поле | Значение |
| --- | ---: |
| Ежемесячный доход | 45 000 |
| Сумма из отклонённой заявки | 900 000 |
| Платёж в месяц | 26 500 |
| Стаж работы | 5 |
| Возраст | 34 |
| Членов семьи | 2 |
| Детей | 1 |
| Показатель кредитной истории | 0.45 |
| Показатель дохода | 0.62 |
| Дополнительный показатель | 0.38 |

Поставьте отметку об условиях демоверсии и отправьте анкету. С настройками из примера ожидается оценка повышенного риска и два чипа причин. Ниже приведён точный контракт и режимы.

## Контракт

| Метод и маршрут | Назначение |
| --- | --- |
| `POST /api/v1/applications` | Принимает `{"applicant":{...}}`. Возвращает `application_id`, `decision` и `explanation`. |
| `GET /api/v1/applications/{application_id}` | Возвращает ранее сохранённый результат для исходной сессии. |
| `POST /api/v1/applications/{application_id}/explanation/retry` | Принимает `{}` и возвращает объект `explanation`. Для `unavailable` повторяет только объяснение. |
| `GET /api/v1/health` | Возвращает состояние API и готовность адаптера скоринга. |

Браузер автоматически отправляет `X-Session-Id`. При ручных запросах укажите один и тот же идентификатор сессии при создании, чтении и повторе. Ответ `explanation` содержит `mode`, `text`, `factors` и `retryable`. Возможные режимы — `approved`, `generated`, `template`, `no_reasons`, `unavailable`. При сбое объяснителя API сохраняет решение и отдаёт `200 / unavailable`. При сбое или таймауте скоринга возвращается `503` или `504`. Ошибки имеют форму `{"error":{...}}`, а при `429` есть заголовок `Retry-After`.

По умолчанию API допускает `null` для дохода и трёх показателей согласно исходному контракту. Форма запрашивает все десять значений. Отметка об условиях проверяется на сайте и не входит в JSON.

## Подключение модели и GigaChat

| Режим | Настройка |
| --- | --- |
| Локальный показ | `USE_MOCKS=true`, пустой `GIGACHAT_CREDENTIALS` |
| Тестовый скоринг и GigaChat | `USE_MOCKS=true`, `DEBUG=false`, задан `GIGACHAT_CREDENTIALS` |
| Скоринг команды и GigaChat | Добавьте `backend/ml/scoring.py` и артефакты модели, задайте `USE_MOCKS=false` и `GIGACHAT_CREDENTIALS` |

`backend/ml/scoring.py` экспортирует `score(applicant: dict) -> ScoringResult`. Типы находятся в `backend/app/contracts.py`. Адаптер принимает модельное решение, вероятность и список SHAP-вкладов с направлением, нормализует величины и выбирает top-5 по модулю. Для расчёта и подготовки признаков используйте препроцессинг команды ML. Список разрешённых факторов находится в `backend/app/policy.py`.

Для GigaChat укажите ключ авторизации, scope и при необходимости путь к PEM-файлу в `GIGACHAT_CA_BUNDLE_FILE`. Ключ хранится в локальном `.env`. Проверка TLS включена. В запрос GigaChat попадают только предложения из разрешённого списка. При `DEBUG=true` и `USE_MOCKS=true` API принимает тестовый заголовок `X-Debug-Scenario` со значениями `approved`, `no_reasons`, `llm_down`, `police_reject`, `scoring_down`.

## Тесты

Выполните команду из `backend/`.

```powershell
.\.venv\Scripts\python.exe -m pytest -q ../tests
```

- [Отчёт об интеграции](docs/backend-report.md)
- [Описание архитектуры](docs/architecture/architecture.md)
- [Схема системы](docs/architecture/architecture.png)
- [Исходник схемы для diagrams.net](docs/architecture/architecture.drawio)
- [Правила формирования объяснения](docs/ai-explainer.md)
- [Сценарий демо](docs/demo-checklist.md)
