# hichi.server

하이치(Hichi) 백엔드 서버. **기존 가구를 활용한 공간 인테리어 시뮬레이션 플랫폼**의 API 게이트웨이입니다.

- **스택**: Python 3.11 / FastAPI / uv
- **역할**: 프론트(`hichi.client.web`)의 요청을 받아 처리하고, AI 추론은 `hichi.ai`에 위임

## 사전 준비

uv가 없다면 설치:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

## 시작하기

```bash
# 1) 의존성 설치 (.venv 자동 생성)
uv sync

# 2) 환경변수 파일 만들기
cp .env.example .env

# 3) 개발 서버 실행
uv run uvicorn main:app --reload --port 8000
```

서버 실행 후:

- API 문서: <http://localhost:8000/docs>
- 헬스체크: <http://localhost:8000/health>

## 폴더 구조

```
hichi.server/
├── main.py                  # 진입점 (uvicorn main:app)
├── pyproject.toml           # uv 프로젝트 정의
├── .env.example             # 환경변수 예시
├── app/
│   ├── main.py              # FastAPI 앱 인스턴스
│   ├── core/
│   │   └── config.py        # 환경변수 → settings 객체
│   ├── api/
│   │   └── routes/
│   │       ├── floor_plans.py   # 방 도면 업로드/검색
│   │       ├── furniture.py     # 가구 스캔/리스트
│   │       └── users.py         # 회원가입/로그인
│   ├── schemas/             # Pydantic 모델
│   └── services/            # 비즈니스 로직
└── tests/
```

## 자주 쓰는 명령

```bash
uv run pytest                  # 테스트
uv run ruff check .            # 린트
uv run ruff format .           # 포맷
uv add <패키지명>              # 의존성 추가
uv add --dev <패키지명>        # 개발 의존성 추가
```

## 주요 기능 (기획서 기준)

기획서의 주요 기능 중 백엔드가 담당하는 부분.

- 방 도면 업로드 / 주소 기반 검색 (`/api/floor-plans/*`)
- 가구 스캔 요청을 `hichi.ai`로 위임 (`/api/furniture/*`)
- 가구 리스트 CRUD
- 유저 관리 (회원가입/로그인/JWT)
- 가구 배치 시뮬레이션 데이터 영속화 (추후)
- AI 배치 추천 결과 캐싱 (추후)
