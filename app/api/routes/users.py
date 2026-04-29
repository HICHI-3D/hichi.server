"""유저 관리 라우트.

기획서 일정: 2026.04.26 ~ 05.02 주차 작업.
회원가입 / 로그인 / JWT 인증.
"""

from fastapi import APIRouter

router = APIRouter()


@router.post("/signup")
async def signup():
    """회원가입. (TODO: 실제 구현)"""
    return {"status": "not implemented"}


@router.post("/login")
async def login():
    """로그인 → JWT 발급. (TODO: 실제 구현)"""
    return {"status": "not implemented"}


@router.get("/me")
async def me():
    """현재 로그인한 유저 정보. (TODO: 실제 구현)"""
    return {"status": "not implemented"}
