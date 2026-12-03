# Быстрый запуск ML MVP
Распакуйте содержимое архива в корень репозитория, не заменяя файлы команды. CSV для демонстрации не нужен.

```powershell
py -3.13 -m venv .venv-ml
.\.venv-ml\Scripts\python.exe -m pip install -r requirements-ml.txt
.\.venv-ml\Scripts\python.exe -m ml.demo
.\.venv-ml\Scripts\python.exe -m unittest discover -s tests -p test_ml.py
```
Если используете Python 3.14, сначала проверьте установку зависимостей; здесь проверен только 3.13.5.

Для backend (только синтетическая демонстрация):
```python
from ml.predict import score, EXAMPLES
result = score(EXAMPLES[0])
```
Не передавайте внутренние значения на фронтенд или в LLM. Произвольные заявки не поддерживаются. См. docs/ml.md.
