# Запуск интегрированного ML MVP

Используйте только вымышленные анкеты. Не реальные решения о кредитах. Архив обновления накладывается на актуальную ветку `project-templates`, из которой получен исходный ZIP. Перед наложением проверьте `git status`, сохраните чужие изменения. Обученный артефакт включён, CSV для запуска не требуется.

Из корня, PowerShell:

```powershell
py -3.13 -m venv .venv # только если окружение ещё не создано
.\.venv\Scripts\python.exe -m pip install -r requirements-ml.txt -r backend/requirements.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -p "test_ml*.py" -v
.\.venv\Scripts\python.exe -m ml.demo
$env:APP_ENV = 'development'
$env:SCORER_MODE = 'real'
$env:GIGACHAT_MODE = 'mock'
$env:DEBUG = 'false'
.\.venv\Scripts\python.exe -m uvicorn --app-dir backend app.main:app --host 127.0.0.1 --port 8000
```

Отдельный терминал из корня:

```powershell
cd frontend
$env:BACKEND_URL = 'http://127.0.0.1:8000'
npm start
```

Сайт: http://127.0.0.1:5173 (без `?demo=1`). Health: http://127.0.0.1:8000/api/v1/health.

Две вымышленные анкеты из `ml.predict.EXAMPLES` (в порядке полей формы):

| Поле | A | B |
|---|---:|---:|
| Доход | 18000 | 6000 |
| Сумма | 500000 | 500000 |
| Платёж | 3000 | 4500 |
| Стаж | 10 | 1 |
| Возраст (не используется) | 40 | 30 |
| Семья (не используется) | 2 | 2 |
| Дети (не используется) | 0 | 1 |
| Внешний показатель 1 | 0.75 | 0.25 |
| Внешний показатель 2 | 0.75 | 0.25 |
| Внешний показатель 3 | 0.75 | 0.25 |

Результат A: пониженная оценка риска. B: повышенная с разрешённым пояснением. Эти значения условные, не рекомендации по получению кредита. Подробные ограничения и метрики — `docs/ml.md`.
