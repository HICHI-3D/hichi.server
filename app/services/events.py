"""서버 센트 이벤트(SSE) 브로드캐스터 서비스."""

import asyncio
from loguru import logger

class EventBroadcaster:
    def __init__(self):
        self.queues: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q = asyncio.Queue()
        self.queues.add(q)
        logger.debug(f"SSE 클라이언트 연결 (총 {len(self.queues)}개)")
        return q

    def unsubscribe(self, q: asyncio.Queue):
        if q in self.queues:
            self.queues.remove(q)
            logger.debug(f"SSE 클라이언트 연결 해제 (총 {len(self.queues)}개)")

    def broadcast(self, event_name: str, data: str = ""):
        """모든 연결된 클라이언트에게 이벤트를 푸시합니다."""
        if not self.queues:
            return
            
        message = f"event: {event_name}\ndata: {data}\n\n"
        logger.debug(f"SSE 브로드캐스트: {event_name} - {data}")
        
        for q in list(self.queues):
            try:
                q.put_nowait(message)
            except asyncio.QueueFull:
                pass

# 전역 가구 이벤트 브로드캐스터 인스턴스
furniture_events = EventBroadcaster()
