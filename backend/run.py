import sys
from pathlib import Path

# При запуске из backend/ ML находится на уровень выше.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.main import app

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
