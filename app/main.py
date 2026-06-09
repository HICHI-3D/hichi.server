"""FastAPI 애플리케이션 인스턴스 생성 및 라우터 등록."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from loguru import logger

from app.api import router as api_router
from app.core.config import settings
from app.db.session import init_db
from app.services.scan_poller import run_scan_poller


@asynccontextmanager
async def lifespan(app: FastAPI):
    """앱 시작/종료 시점 훅."""
    logger.info(f"하이치 서버 시작 - env={settings.app_env}, port={settings.app_port}")
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    await init_db()
    logger.info("DB 초기화 완료")

    poller = asyncio.create_task(run_scan_poller())
    try:
        yield
    finally:
        poller.cancel()
        try:
            await poller
        except asyncio.CancelledError:
            pass
    logger.info("하이치 서버 종료")


app = FastAPI(
    title="하이치 백엔드",
    description="기존 가구를 활용한 공간 인테리어 시뮬레이션 플랫폼",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")

# 업로드된 도면 이미지를 정적 파일로 노출
settings.upload_dir.mkdir(parents=True, exist_ok=True)
app.mount(
    "/static/uploads",
    StaticFiles(directory=settings.upload_dir),
    name="uploads",
)


@app.get("/", tags=["health"])
async def root():
    return {"app": "hichi-server", "version": "0.1.0", "status": "ok"}


@app.get("/health", tags=["health"])
async def health():
    return {"status": "healthy"}
