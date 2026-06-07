"""가구 응답 스키마."""

from datetime import datetime

from pydantic import BaseModel, Field


class FurnitureCreate(BaseModel):
    """직접 추가 요청 바디."""

    name: str = Field(..., min_length=1, max_length=100)
    category: str | None = None
    width_mm: int | None = Field(None, gt=0, le=10000)
    depth_mm: int | None = Field(None, gt=0, le=10000)
    height_mm: int | None = Field(None, gt=0, le=10000)


class FurnitureResponse(BaseModel):
    id: int
    name: str
    category: str | None = None
    width_mm: int | None = None
    depth_mm: int | None = None
    height_mm: int | None = None

    scan_status: str
    scan_progress: float
    scan_stage: str | None = None
    ai_job_id: str | None = None
    error: str | None = None

    model_url: str | None = None
    """모델 다운로드 URL (완료된 경우만)"""

    created_at: datetime
