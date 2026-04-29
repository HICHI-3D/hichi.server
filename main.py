"""하이치 백엔드 서버 진입점.

실행:
    uv run uvicorn main:app --reload --port 8000
"""

from app.main import app

__all__ = ["app"]
