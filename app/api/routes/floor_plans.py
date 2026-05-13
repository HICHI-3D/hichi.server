"""방 도면 관련 라우트.

흐름:
    프론트 업로드 → 디스크 저장 → DB row 생성 → hichi.ai 호출 → 결과 DB 저장 → 응답.
"""

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from loguru import logger
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import FloorPlan
from app.db.session import get_db
from app.schemas.floor_plan import FloorPlanResponse
from app.services.ai_client import AIServiceError, ai_client

router = APIRouter()


@router.post("/upload", response_model=FloorPlanResponse)
async def upload_floor_plan(
    file: UploadFile = File(...),
    pixels_per_mm: float | None = None,
    db: AsyncSession = Depends(get_db),
):
    """도면 이미지 업로드 → AI 파싱 → 결과 반환."""

    # ─── 1) 입력 검증 ────────────────────────────────────────
    if not file.content_type or not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="이미지 파일만 업로드 가능합니다")

    contents = await file.read()
    size_mb = len(contents) / (1024 * 1024)
    if size_mb > settings.max_upload_size_mb:
        raise HTTPException(
            status_code=413,
            detail=f"파일이 너무 큽니다 ({size_mb:.1f}MB > {settings.max_upload_size_mb}MB)",
        )

    # ─── 2) 디스크에 저장 ────────────────────────────────────
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "upload").suffix or ".png"
    saved_name = f"{uuid.uuid4().hex}{suffix}"
    saved_path = settings.upload_dir / saved_name
    saved_path.write_bytes(contents)

    # ─── 3) DB row 생성 ──────────────────────────────────────
    plan = FloorPlan(
        filename=file.filename or saved_name,
        file_path=str(saved_path),
        content_type=file.content_type,
        file_size=len(contents),
        status="uploaded",
    )
    db.add(plan)
    await db.commit()
    await db.refresh(plan)

    # ─── 4) hichi.ai 호출 ────────────────────────────────────
    try:
        ai_result = await ai_client.parse_floor_plan(
            file_bytes=contents,
            filename=file.filename or saved_name,
            content_type=file.content_type,
            pixels_per_mm=pixels_per_mm,
        )
        plan.parsed = ai_result
        plan.status = "parsed"
        logger.info(
            f"AI 응답: parser={ai_result.get('parser', '?')}, "
            f"walls={len(ai_result.get('walls', []))}"
        )
    except AIServiceError as e:
        logger.warning(f"AI 파싱 실패 - id={plan.id}: {e}")
        plan.status = "failed"
        plan.error = str(e)

    await db.commit()
    await db.refresh(plan)

    return FloorPlanResponse(
        id=plan.id,
        filename=plan.filename,
        status=plan.status,
        parsed=plan.parsed,
        error=plan.error,
        image_url=_image_url_for(plan.file_path),
        created_at=plan.created_at,
    )


@router.get("/{plan_id}", response_model=FloorPlanResponse)
async def get_floor_plan(plan_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(FloorPlan).where(FloorPlan.id == plan_id))
    plan = result.scalar_one_or_none()
    if not plan:
        raise HTTPException(status_code=404, detail="도면을 찾을 수 없습니다")
    return FloorPlanResponse(
        id=plan.id,
        filename=plan.filename,
        status=plan.status,
        parsed=plan.parsed,
        error=plan.error,
        image_url=_image_url_for(plan.file_path),
        created_at=plan.created_at,
    )


def _image_url_for(file_path: str | None) -> str | None:
    """저장된 파일 경로(file_path)에서 정적 URL을 만든다."""
    if not file_path:
        return None
    return f"/static/uploads/{Path(file_path).name}"


@router.get("/search")
async def search_by_address(address: str):
    """주소로 도면 자동 검색. (TODO: 공공/민간 도면 API 연동)"""
    return {"address": address, "results": [], "message": "준비 중"}
