"""API 라우터 통합."""

from fastapi import APIRouter

from app.api.routes import floor_plans, furniture, users

router = APIRouter()
router.include_router(floor_plans.router, prefix="/floor-plans", tags=["floor-plans"])
router.include_router(furniture.router, prefix="/furniture", tags=["furniture"])
router.include_router(users.router, prefix="/users", tags=["users"])
