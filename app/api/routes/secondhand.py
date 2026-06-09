"""중고 매물 추천 라우트.

가구 검색어 → SerpAPI Google Shopping → 중고 매물 목록 반환.
SERPAPI_API_KEY 없으면 mock 데이터 폴백.
"""

import httpx
from fastapi import APIRouter, Query
from loguru import logger
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter()


# ── 스키마 ─────────────────────────────────────────────────────

class SecondhandItem(BaseModel):
    title: str
    price: str
    source: str
    link: str
    thumbnail: str | None = None


class SecondhandResponse(BaseModel):
    items: list[SecondhandItem]
    source: str = "api"   # "api" | "mock"
    query: str


# ── Mock 데이터 (API 키 없을 때 폴백) ─────────────────────────

_MOCK_DATA: dict[str, list[dict]] = {
    "sofa": [
        {"title": "3인 패브릭 소파 (베이지)", "price": "85,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "L형 가죽 소파 (브라운)", "price": "120,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
        {"title": "2인 소파 (그레이 패브릭)", "price": "45,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "북유럽 스타일 소파 (연그린)", "price": "65,000원", "source": "중고나라", "link": "https://www.joonggonara.co.kr/"},
    ],
    "table": [
        {"title": "원목 식탁 4인 (월넛)", "price": "95,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "유리 다이닝 테이블", "price": "55,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
        {"title": "이케아 EKEDALEN 식탁", "price": "70,000원", "source": "중고나라", "link": "https://www.joonggonara.co.kr/"},
        {"title": "원형 카페 테이블 (화이트)", "price": "35,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
    ],
    "chair": [
        {"title": "의자 4개 세트 (원목)", "price": "40,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "카페 의자 (화이트 철제)", "price": "15,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
        {"title": "이케아 HENRIKSDAL 의자", "price": "25,000원", "source": "중고나라", "link": "https://www.joonggonara.co.kr/"},
        {"title": "패브릭 다이닝 의자 (베이지)", "price": "18,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
    ],
    "bed": [
        {"title": "퀸 침대 프레임 + 매트리스 세트", "price": "150,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "원목 더블 침대 프레임 (월넛)", "price": "80,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
        {"title": "수납 침대 퀸 (그레이)", "price": "200,000원", "source": "중고나라", "link": "https://www.joonggonara.co.kr/"},
        {"title": "이케아 MALM 침대 (화이트)", "price": "60,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
    ],
    "bookshelf": [
        {"title": "5단 책장 (화이트)", "price": "30,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "이케아 KALLAX 4×2 (오크)", "price": "45,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
        {"title": "원목 수납장 (월넛, 4단)", "price": "60,000원", "source": "중고나라", "link": "https://www.joonggonara.co.kr/"},
        {"title": "이케아 BILLY 책장 (화이트)", "price": "20,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
    ],
    "tv-stand": [
        {"title": "TV 스탠드 1500mm (화이트)", "price": "40,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
        {"title": "TV 거실장 + 사이드 수납장 세트", "price": "75,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
        {"title": "이케아 BESTA TV 스탠드 (오크)", "price": "55,000원", "source": "중고나라", "link": "https://www.joonggonara.co.kr/"},
        {"title": "저상형 TV 장식장 (그레이)", "price": "35,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
    ],
}

_DEFAULT_MOCK = [
    {"title": "가구 (상태 양호, 직거래)", "price": "50,000원", "source": "당근마켓", "link": "https://www.daangn.com/"},
    {"title": "가구 (깨끗하게 사용)", "price": "30,000원", "source": "번개장터", "link": "https://www.bunjang.co.kr/"},
]


# ── 엔드포인트 ─────────────────────────────────────────────────

@router.get("/", response_model=SecondhandResponse)
async def search_secondhand(
    query: str = Query(..., description="검색어 (가구 한국어 이름)"),
    furniture_type: str = Query("", description="가구 타입 (mock 폴백 키)"),
    count: int = Query(4, ge=1, le=10),
) -> SecondhandResponse:
    """가구 검색어로 중고 매물을 조회한다."""

    if not settings.serpapi_api_key:
        logger.info(f"SERPAPI_API_KEY 없음 → mock 데이터 반환: {query}")
        mock = _MOCK_DATA.get(furniture_type, _DEFAULT_MOCK)[:count]
        return SecondhandResponse(
            items=[SecondhandItem(**m) for m in mock],
            source="mock",
            query=query,
        )

    search_query = f"{query} 중고"
    logger.info(f"SerpAPI 검색: {search_query!r}")

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(
                "https://serpapi.com/search.json",
                params={
                    "engine": "google_shopping",
                    "q": search_query,
                    "api_key": settings.serpapi_api_key,
                    "hl": "ko",
                    "gl": "kr",
                    "num": count,
                },
            )
            resp.raise_for_status()
            data = resp.json()

        shopping = data.get("shopping_results", [])[:count]
        items = [
            SecondhandItem(
                title=r.get("title", ""),
                price=r.get("price", "가격 미상"),
                source=r.get("source", ""),
                link=r.get("link", "#"),
                thumbnail=r.get("thumbnail"),
            )
            for r in shopping
        ]
        logger.info(f"SerpAPI 완료: {len(items)}개")
        return SecondhandResponse(items=items, source="api", query=query)

    except Exception as exc:
        logger.warning(f"SerpAPI 실패 → mock 폴백: {exc}")
        mock = _MOCK_DATA.get(furniture_type, _DEFAULT_MOCK)[:count]
        return SecondhandResponse(
            items=[SecondhandItem(**m) for m in mock],
            source="mock",
            query=query,
        )
