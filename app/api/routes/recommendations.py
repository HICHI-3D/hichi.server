"""AI 배치 추천 라우트.

흐름: 방 크기 + 가구 목록 → Gemini 텍스트 프롬프트 → 배치 좌표 JSON 반환.
Gemini quota 초과(429) 시 규칙 기반 폴백 자동 적용.
"""

import json

from fastapi import APIRouter, HTTPException
from loguru import logger
from pydantic import BaseModel

from app.core.config import settings

router = APIRouter()


# ── 스키마 ────────────────────────────────────────────────────

class FurnitureInput(BaseModel):
    type: str
    name: str
    width_mm: int
    depth_mm: int


class LayoutRequest(BaseModel):
    room_width_mm: float
    room_depth_mm: float
    furniture: list[FurnitureInput]


class Point(BaseModel):
    x: float
    y: float


class FurniturePlacement(BaseModel):
    type: str
    name: str
    width_mm: int
    depth_mm: int
    position: Point
    rotation: float = 0


class LayoutResponse(BaseModel):
    placements: list[FurniturePlacement]
    source: str = "ai"   # "ai" | "rules"


# ── 규칙 기반 폴백 ────────────────────────────────────────────

# 가구 타입별 선호 벽 방향: 'bottom' | 'top' | 'left' | 'center'
_WALL_PREF: dict[str, str] = {
    "sofa":      "bottom",
    "tv-stand":  "top",
    "bed":       "top",
    "bookshelf": "left",
    "table":     "center",
    "chair":     "center",
}

def _rules_layout(
    room_w: float,
    room_d: float,
    furniture: list[FurnitureInput],
) -> list[FurniturePlacement]:
    """벽/중앙 기반 단순 배치. 겹침 검사 없이 타입별 우선 위치에 배치."""
    WALL_GAP = 80   # 벽에서 가구 중심까지 최소 여백(mm)
    placements: list[FurniturePlacement] = []

    # 각 선호 방향별 현재 오프셋 (여러 가구가 같은 벽을 원할 때 옆으로 밀기)
    cursors: dict[str, float] = {
        "bottom": WALL_GAP,   # x 방향 누적
        "top":    WALL_GAP,
        "left":   WALL_GAP,   # y 방향 누적
        "center": 0,
    }

    for f in furniture:
        pref = _WALL_PREF.get(f.type, "center")

        if pref == "bottom":
            rot = 0 if f.width_mm <= room_w else 90
            fw = f.width_mm if rot == 0 else f.depth_mm
            fd = f.depth_mm if rot == 0 else f.width_mm
            x = min(cursors["bottom"] + fw / 2, room_w - fw / 2)
            y = room_d - fd / 2 - WALL_GAP
            cursors["bottom"] += fw + 200

        elif pref == "top":
            rot = 0 if f.width_mm <= room_w else 90
            fw = f.width_mm if rot == 0 else f.depth_mm
            fd = f.depth_mm if rot == 0 else f.width_mm
            x = min(cursors["top"] + fw / 2, room_w - fw / 2)
            y = fd / 2 + WALL_GAP
            cursors["top"] += fw + 200

        elif pref == "left":
            rot = 90  # 책장은 세로로 세워 벽에
            fw = f.depth_mm   # rotated
            fd = f.width_mm
            x = fw / 2 + WALL_GAP
            y = min(cursors["left"] + fd / 2, room_d - fd / 2)
            cursors["left"] += fd + 200

        else:  # center
            rot = 0
            fw, fd = f.width_mm, f.depth_mm
            offset = cursors["center"]
            x = room_w / 2 + offset
            y = room_d / 2
            cursors["center"] += fw + 400

        # 방 경계 클램프
        half_w = (f.width_mm if rot == 0 else f.depth_mm) / 2
        half_d = (f.depth_mm if rot == 0 else f.width_mm) / 2
        x = max(half_w, min(room_w - half_w, x))
        y = max(half_d, min(room_d - half_d, y))

        placements.append(FurniturePlacement(
            type=f.type, name=f.name,
            width_mm=f.width_mm, depth_mm=f.depth_mm,
            position=Point(x=x, y=y),
            rotation=float(rot),
        ))

    return placements


# ── Gemini 호출 ───────────────────────────────────────────────

def _parse_gemini_placements(raw: str, furniture: list[FurnitureInput]) -> list[FurniturePlacement]:
    if raw.startswith("```"):
        raw = "\n".join(l for l in raw.splitlines() if not l.startswith("```")).strip()
    data = json.loads(raw)
    if not isinstance(data, list):
        raise ValueError("배열 기대")
    result = []
    for item in data:
        try:
            result.append(FurniturePlacement(
                type=item["type"], name=item["name"],
                width_mm=int(item["width_mm"]), depth_mm=int(item["depth_mm"]),
                position=Point(x=float(item["position"]["x"]), y=float(item["position"]["y"])),
                rotation=float(item.get("rotation", 0)),
            ))
        except (KeyError, TypeError, ValueError) as e:
            logger.warning(f"배치 항목 스킵: {e} — {item}")
    return result


# ── 엔드포인트 ────────────────────────────────────────────────

@router.post("/layout", response_model=LayoutResponse)
async def recommend_layout(body: LayoutRequest) -> LayoutResponse:
    if not body.furniture:
        raise HTTPException(status_code=400, detail="배치할 가구가 없습니다.")

    # Gemini를 쓸 수 없으면 바로 규칙 기반으로
    if not settings.gemini_api_key:
        logger.info("GEMINI_API_KEY 없음 → 규칙 기반 배치")
        return LayoutResponse(
            placements=_rules_layout(body.room_width_mm, body.room_depth_mm, body.furniture),
            source="rules",
        )

    try:
        from google import genai  # noqa: WPS433
        from google.genai import types  # noqa: WPS433
    except ImportError:
        logger.warning("google-genai 미설치 → 규칙 기반 배치")
        return LayoutResponse(
            placements=_rules_layout(body.room_width_mm, body.room_depth_mm, body.furniture),
            source="rules",
        )

    furniture_lines = "\n".join(
        f'  - {f.name} (type={f.type}, {f.width_mm}×{f.depth_mm}mm)'
        for f in body.furniture
    )
    prompt = f"""당신은 한국 인테리어 배치 전문가입니다.
방 크기와 가구 목록을 보고 최적의 가구 배치 좌표를 JSON으로만 응답하세요.

방 정보:
- 크기: {body.room_width_mm:.0f}mm × {body.room_depth_mm:.0f}mm
- 좌표계: 좌상단 (0,0), x=오른쪽, y=아래
- position은 가구 중심점

가구 목록:
{furniture_lines}

배치 규칙:
1. 소파·침대·책장·TV스탠드는 벽 가까이 배치
2. 가구 간 최소 통로: 600mm
3. 모든 가구가 방 안에 완전히 들어와야 함
4. rotation: 0 또는 90 (도)만 사용
5. 방 크기에 비해 가구가 너무 많으면 중요 가구만 배치해도 됩니다

JSON 배열만 응답 (코드 블록·설명 없이):
[{{"type":"sofa","name":"3인 소파","width_mm":2100,"depth_mm":900,"position":{{"x":1050,"y":450}},"rotation":0}}]"""

    logger.info(f"Gemini 배치 추천: room={body.room_width_mm:.0f}x{body.room_depth_mm:.0f}, 가구={len(body.furniture)}개")
    client = genai.Client(api_key=settings.gemini_api_key)

    try:
        response = client.models.generate_content(
            model="gemini-2.0-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(response_mime_type="application/json"),
        )
        placements = _parse_gemini_placements(response.text or "", body.furniture)
        logger.info(f"Gemini 완료: {len(placements)}개")
        return LayoutResponse(placements=placements, source="ai")

    except Exception as exc:
        err = str(exc)
        if "429" in err or "RESOURCE_EXHAUSTED" in err:
            logger.warning(f"Gemini quota 초과 → 규칙 기반 폴백: {err[:80]}")
            return LayoutResponse(
                placements=_rules_layout(body.room_width_mm, body.room_depth_mm, body.furniture),
                source="rules",
            )
        logger.error(f"Gemini 호출 실패: {exc}")
        raise HTTPException(status_code=502, detail=f"Gemini API 호출 실패: {exc}") from exc
