"""가구 관련 라우트.

흐름:
    프론트가 사진 여러 장 업로드 → 서버가 hichi.ai로 forward → ai_job_id 받기
        ↓
    Furniture row 생성 (status=queued, ai_job_id=<>)
        ↓
    프론트가 GET /furniture/{id} 폴링 → 서버가 hichi.ai 상태 동기화 후 반환
        ↓
    완료 시 model_url 반환 → 프론트가 .glb 다운로드 (서버가 프록시)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from loguru import logger
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

import httpx

from app.core.config import settings
from app.db.models import Furniture
from app.db.session import get_db
from app.schemas.furniture import FurnitureResponse
from app.services.ai_client import AIServiceError, ai_client

router = APIRouter()


def _to_response(f: Furniture) -> FurnitureResponse:
    model_url = (
        f"/api/furniture/{f.id}/model.glb" if f.scan_status == "completed" else None
    )
    return FurnitureResponse(
        id=f.id,
        name=f.name,
        category=f.category,
        width_mm=f.width_mm,
        depth_mm=f.depth_mm,
        height_mm=f.height_mm,
        scan_status=f.scan_status,
        scan_progress=f.scan_progress,
        scan_stage=f.scan_stage,
        ai_job_id=f.ai_job_id,
        error=f.error,
        model_url=model_url,
        created_at=f.created_at,
    )


@router.post("/scan", response_model=FurnitureResponse)
async def scan_furniture(
    files: list[UploadFile] = File(...),
    name: str = Form("새 가구"),
    category: str | None = Form(None),
    db: AsyncSession = Depends(get_db),
):
    """여러 각도 사진 업로드 → hichi.ai로 재구성 잡 시작 → Furniture 생성."""
    if len(files) < 5:
        raise HTTPException(
            status_code=400,
            detail=f"최소 5장 이상의 사진이 필요합니다 (받은 수: {len(files)})",
        )

    # AI 서버에 forward
    ai_files: list[tuple[str, bytes, str]] = []
    for f in files:
        data = await f.read()
        ai_files.append(
            (f.filename or "image.jpg", data, f.content_type or "image/jpeg")
        )

    try:
        ai_result = await ai_client.start_furniture_scan(ai_files)
    except AIServiceError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    # DB row 생성
    furniture = Furniture(
        name=name,
        category=category,
        scan_status=ai_result.get("status", "queued"),
        scan_progress=float(ai_result.get("progress", 0.0)),
        scan_stage=ai_result.get("stage"),
        ai_job_id=ai_result.get("id"),
    )
    db.add(furniture)
    await db.commit()
    await db.refresh(furniture)

    logger.info(
        f"가구 스캔 시작 - furniture_id={furniture.id}, ai_job_id={furniture.ai_job_id}"
    )
    return _to_response(furniture)


@router.get("/", response_model=list[FurnitureResponse])
async def list_furniture(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Furniture).order_by(desc(Furniture.created_at)))
    return [_to_response(f) for f in result.scalars().all()]


@router.get("/{furniture_id}", response_model=FurnitureResponse)
async def get_furniture(furniture_id: int, db: AsyncSession = Depends(get_db)):
    """가구 단건 조회. AI 서버에 잡 상태를 폴링해 DB에 동기화한다."""
    f = await db.get(Furniture, furniture_id)
    if not f:
        raise HTTPException(status_code=404, detail="가구를 찾을 수 없습니다")

    # 진행 중이면 AI에서 최신 상태 끌어오기
    if f.ai_job_id and f.scan_status not in ("completed", "failed", "cancelled"):
        try:
            status = await ai_client.get_scan_status(f.ai_job_id)
            f.scan_status = status.get("status", f.scan_status)
            f.scan_progress = float(status.get("progress", f.scan_progress))
            f.scan_stage = status.get("stage", f.scan_stage)
            f.error = status.get("error", f.error)
            await db.commit()
            await db.refresh(f)
        except AIServiceError as e:
            logger.warning(f"AI 상태 폴링 실패 - furniture_id={f.id}: {e}")
            # 일시적 통신 실패는 무시하고 기존 상태 반환

    return _to_response(f)


@router.delete("/{furniture_id}", response_model=FurnitureResponse)
async def cancel_scan(furniture_id: int, db: AsyncSession = Depends(get_db)):
    f = await db.get(Furniture, furniture_id)
    if not f:
        raise HTTPException(status_code=404, detail="가구를 찾을 수 없습니다")

    if f.ai_job_id and f.scan_status not in ("completed", "failed", "cancelled"):
        try:
            await ai_client.cancel_scan(f.ai_job_id)
        except AIServiceError as e:
            logger.warning(f"잡 취소 실패: {e}")

    f.scan_status = "cancelled"
    await db.commit()
    await db.refresh(f)
    return _to_response(f)


@router.get("/{furniture_id}/model.glb")
async def download_model(furniture_id: int, db: AsyncSession = Depends(get_db)):
    """완료된 가구의 .glb 를 hichi.ai 에서 받아 그대로 스트리밍."""
    f = await db.get(Furniture, furniture_id)
    if not f:
        raise HTTPException(status_code=404, detail="가구를 찾을 수 없습니다")
    if f.scan_status != "completed" or not f.ai_job_id:
        raise HTTPException(status_code=409, detail="아직 준비되지 않았습니다")

    upstream = f"{settings.ai_service_url}/api/reconstruction/jobs/{f.ai_job_id}/model.glb"

    async def streamer():
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream("GET", upstream) as resp:
                if resp.status_code != 200:
                    raise HTTPException(
                        status_code=resp.status_code,
                        detail="모델 다운로드 실패",
                    )
                async for chunk in resp.aiter_bytes():
                    yield chunk

    return StreamingResponse(
        streamer(),
        media_type="model/gltf-binary",
        headers={
            "Content-Disposition": f'inline; filename="furniture_{furniture_id}.glb"',
        },
    )
