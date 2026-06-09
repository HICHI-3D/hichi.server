"""백그라운드 AI 상태 폴링 태스크.

매 1초마다 active Furniture 잡을 hichi.ai 에서 조회하고,
변경이 있으면 DB 를 갱신한 뒤 SSE 로 브로드캐스트한다.

이 서비스 덕분에 GET /furniture/{id} 는 단순 DB read 만 하면 된다.
"""

from __future__ import annotations

import asyncio

from loguru import logger
from sqlalchemy import select

from app.db.models import Furniture
from app.db.session import AsyncSessionLocal
from app.services.ai_client import AIServiceError, ai_client
from app.services.events import furniture_events

_TERMINAL = frozenset({"completed", "failed", "cancelled"})
_POLL_INTERVAL = 1.0  # seconds


def _extract_detected_category(ai_result: dict) -> str | None:
    """AI 응답에서 detected_category 를 끄집어낸다."""
    if not isinstance(ai_result, dict):
        return None
    result = ai_result.get("result") or {}
    if isinstance(result, dict) and result.get("detected_category"):
        return str(result["detected_category"])
    meta = ai_result.get("metadata") or {}
    if isinstance(meta, dict) and meta.get("detected_category"):
        return str(meta["detected_category"])
    return None


async def _poll_once() -> None:
    """active 잡 1 사이클 폴링."""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Furniture).where(
                Furniture.ai_job_id.is_not(None),
                Furniture.scan_status.not_in(list(_TERMINAL)),
            )
        )
        rows = list(result.scalars().all())

    for f in rows:
        try:
            status = await ai_client.get_scan_status(f.ai_job_id)  # type: ignore[arg-type]
        except AIServiceError as e:
            logger.debug(f"[scan_poller] AI 조회 실패 furniture_id={f.id}: {e}")
            continue

        new_status = status.get("status", f.scan_status)
        new_progress = float(status.get("progress", f.scan_progress))
        new_stage = status.get("stage", f.scan_stage)
        new_error = status.get("error", f.error)

        # 의미 있는 변경만 DB 쓰기
        changed = (
            new_status != f.scan_status
            or abs(new_progress - (f.scan_progress or 0.0)) > 0.001
            or new_stage != f.scan_stage
        )
        if not changed:
            continue

        async with AsyncSessionLocal() as db:
            row = await db.get(Furniture, f.id)
            if row is None:
                continue
            row.scan_status = new_status
            row.scan_progress = new_progress
            row.scan_stage = new_stage
            row.error = new_error
            if not row.category:
                detected = _extract_detected_category(status)
                if detected:
                    row.category = detected
            await db.commit()

        furniture_events.broadcast("furniture_updated", str(f.id))
        logger.debug(
            f"[scan_poller] furniture_id={f.id} → {new_status} {new_progress:.0%}"
        )


async def run_scan_poller() -> None:
    """앱 lifespan 에서 asyncio.create_task 로 실행."""
    logger.info("[scan_poller] 시작")
    while True:
        try:
            await _poll_once()
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"[scan_poller] 예외 (무시): {exc}")
        await asyncio.sleep(_POLL_INTERVAL)
