"""도면 관련 응답 스키마."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel


class FloorPlanResponse(BaseModel):
    """업로드 + 파싱 결과 응답."""

    id: int
    filename: str
    status: str
    parsed: dict[str, Any] | None = None
    error: str | None = None
    image_url: str | None = None
    created_at: datetime
