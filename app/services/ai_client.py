"""hichi.ai 추론 서버 호출 클라이언트."""

import httpx
from loguru import logger

from app.core.config import settings


class AIServiceError(Exception):
    """hichi.ai 호출 실패."""


class AIClient:
    """가벼운 httpx 래퍼."""

    def __init__(self, base_url: str | None = None, timeout: float = 60.0):
        self.base_url = base_url or settings.ai_service_url
        self.timeout = timeout

    async def parse_floor_plan(
        self,
        file_bytes: bytes,
        filename: str,
        content_type: str = "image/png",
        pixels_per_mm: float | None = None,
    ) -> dict:
        """도면 이미지를 hichi.ai에 보내 파싱 결과(JSON)를 받아온다."""
        url = f"{self.base_url}/api/floor-plans/parse"
        params = {}
        if pixels_per_mm:
            params["pixels_per_mm"] = pixels_per_mm

        files = {"file": (filename, file_bytes, content_type)}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, files=files, params=params)
            except httpx.HTTPError as e:
                logger.error(f"hichi.ai 호출 실패: {e}")
                raise AIServiceError(f"AI 서버 통신 실패: {e}") from e

        if response.status_code != 200:
            logger.error(f"hichi.ai 에러 응답: {response.status_code} {response.text}")
            raise AIServiceError(
                f"AI 서버 에러 ({response.status_code}): {response.text[:200]}"
            )
        return response.json()

    async def start_furniture_scan(
        self,
        files: list[tuple[str, bytes, str]],
    ) -> dict:
        """여러 사진으로 재구성 잡 시작. 반환: {id, status, ...}.

        Args:
            files: (filename, bytes, content_type) 튜플 리스트
        """
        url = f"{self.base_url}/api/reconstruction/jobs"
        # httpx multipart: 같은 키 'files'로 여러 파일 전송
        multipart = [("files", (name, data, ct)) for name, data, ct in files]
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            try:
                response = await client.post(url, files=multipart)
            except httpx.HTTPError as e:
                logger.error(f"hichi.ai 호출 실패: {e}")
                raise AIServiceError(f"AI 서버 통신 실패: {e}") from e

        if response.status_code != 200:
            raise AIServiceError(
                f"AI 서버 에러 ({response.status_code}): {response.text[:200]}"
            )
        return response.json()

    async def get_scan_status(self, job_id: str) -> dict:
        url = f"{self.base_url}/api/reconstruction/jobs/{job_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.get(url)
            except httpx.HTTPError as e:
                raise AIServiceError(f"AI 서버 통신 실패: {e}") from e
        if response.status_code != 200:
            raise AIServiceError(f"잡 조회 실패 ({response.status_code})")
        return response.json()

    async def cancel_scan(self, job_id: str) -> dict:
        url = f"{self.base_url}/api/reconstruction/jobs/{job_id}"
        async with httpx.AsyncClient(timeout=10.0) as client:
            try:
                response = await client.delete(url)
            except httpx.HTTPError as e:
                raise AIServiceError(f"AI 서버 통신 실패: {e}") from e
        if response.status_code != 200:
            raise AIServiceError(f"잡 취소 실패 ({response.status_code})")
        return response.json()


# 싱글톤
ai_client = AIClient()
