"""Self-hosted in-process RealtimeHub with bounded per-subscriber queues and Postgres LISTEN/NOTIFY + poll wakeups."""

import asyncio
from collections import defaultdict, deque
import logging
from typing import Any
from uuid import UUID

from sqlalchemy import func, select

from app.core.config import settings
from app.core.database import get_session_factory, is_postgres_configured
from app.models.domain import RealtimeEvent

logger = logging.getLogger(__name__)
REALTIME_NOTIFY_CHANNEL = "realtime_events"


class RealtimeConnectionLimitError(Exception):
    """Raised when per-workspace or per-user SSE connection cap is exceeded."""


class RealtimeSubscriber:
    """Bounded subscriber queue for one SSE stream; closes cleanly on slow-consumer overflow."""

    def __init__(self, workspace_id: str, user_id: str, maxsize: int) -> None:
        self.workspace_id = workspace_id
        self.user_id = user_id
        self.queue: asyncio.Queue[dict[str, Any] | None] = asyncio.Queue(maxsize=max(1, maxsize))
        self.closed = False

    def push_or_close(self, event: dict[str, Any]) -> bool:
        if self.closed:
            return False
        try:
            self.queue.put_nowait(event)
            return True
        except asyncio.QueueFull:
            self.close()
            return False

    def close(self) -> None:
        if self.closed:
            return
        self.closed = True
        while self.queue.full():
            try:
                self.queue.get_nowait()
            except asyncio.QueueEmpty:
                break
        try:
            self.queue.put_nowait(None)
        except asyncio.QueueFull:
            pass


def _serialize_row(row: RealtimeEvent) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "sequence": int(row.sequence),
        "workspace_id": str(row.workspace_id),
        "event_type": row.event_type,
        "resource_type": row.resource_type,
        "resource_id": row.resource_id,
        "payload": dict(row.payload or {}),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


def _asyncpg_dsn() -> str:
    raw = settings.async_database_url
    if raw.startswith("postgresql+asyncpg://"):
        return "postgresql://" + raw[len("postgresql+asyncpg://") :]
    return raw


class RealtimeHub:
    """Workspace-scoped pub/sub hub backed by Postgres LISTEN/NOTIFY with 1s DB catch-up fallback."""

    def __init__(self) -> None:
        self._subscribers: dict[str, set[RealtimeSubscriber]] = defaultdict(set)
        self._user_counts: dict[str, int] = defaultdict(int)
        self._recent_ids: deque[str] = deque(maxlen=8192)
        self._recent_id_set: set[str] = set()
        self._wake_event: asyncio.Event | None = None
        self._last_seen_seq: int = 0
        self._running = False

    def reset_for_tests(self) -> None:
        for subs in list(self._subscribers.values()):
            for sub in list(subs):
                sub.close()
        self._subscribers.clear()
        self._user_counts.clear()
        self._recent_ids.clear()
        self._recent_id_set.clear()
        self._last_seen_seq = 0

    def active_counts(self, workspace_id: str | None = None) -> dict[str, int]:
        if workspace_id:
            return {"workspace": len(self._subscribers.get(workspace_id, set()))}
        return {
            "total": sum(len(s) for s in self._subscribers.values()),
            "workspaces": len([k for k, v in self._subscribers.items() if v]),
        }

    def subscribe(
        self,
        workspace_id: str,
        user_id: str,
        *,
        queue_size: int | None = None,
    ) -> RealtimeSubscriber:
        ws_subs = self._subscribers[workspace_id]
        if len(ws_subs) >= settings.realtime_max_sse_per_workspace:
            raise RealtimeConnectionLimitError("Workspace realtime SSE connection limit exceeded")
        if self._user_counts[user_id] >= settings.realtime_max_sse_per_user:
            raise RealtimeConnectionLimitError("User realtime SSE connection limit exceeded")
        sub = RealtimeSubscriber(
            workspace_id=workspace_id,
            user_id=user_id,
            maxsize=queue_size if queue_size is not None else settings.realtime_subscriber_queue_size,
        )
        ws_subs.add(sub)
        self._user_counts[user_id] += 1
        return sub

    def unsubscribe(self, sub: RealtimeSubscriber) -> None:
        sub.close()
        ws_subs = self._subscribers.get(sub.workspace_id)
        if ws_subs and sub in ws_subs:
            ws_subs.discard(sub)
            if not ws_subs:
                self._subscribers.pop(sub.workspace_id, None)
            new_cnt = self._user_counts.get(sub.user_id, 0) - 1
            if new_cnt <= 0:
                self._user_counts.pop(sub.user_id, None)
            else:
                self._user_counts[sub.user_id] = new_cnt

    def publish(self, event: dict[str, Any]) -> int:
        event_id = str(event.get("id") or "")
        seq = int(event.get("sequence") or 0)
        if seq > self._last_seen_seq:
            self._last_seen_seq = seq
        if event_id:
            if event_id in self._recent_id_set:
                return 0
            if len(self._recent_ids) == self._recent_ids.maxlen:
                evicted = self._recent_ids.popleft()
                self._recent_id_set.discard(evicted)
            self._recent_ids.append(event_id)
            self._recent_id_set.add(event_id)

        ws_id = str(event.get("workspace_id") or "")
        subs = list(self._subscribers.get(ws_id, ()))
        delivered = 0
        for sub in subs:
            if sub.push_or_close(event):
                delivered += 1
            else:
                self.unsubscribe(sub)
        return delivered

    async def notify_postgres(self, max_sequence: int) -> None:
        if not is_postgres_configured():
            return
        try:
            import asyncpg  # type: ignore

            conn = await asyncpg.connect(_asyncpg_dsn(), timeout=2.0)
            try:
                await conn.execute(f"SELECT pg_notify($1, $2)", REALTIME_NOTIFY_CHANNEL, str(max_sequence))
            finally:
                await conn.close()
        except Exception as exc:
            logger.debug("pg_notify realtime_events skipped: %s", type(exc).__name__)

    async def _poll_outbox_once(self) -> int:
        active_ws: list[str] = []
        for ws, subs in self._subscribers.items():
            if not subs:
                continue
            try:
                UUID(str(ws))
                active_ws.append(ws)
            except ValueError:
                continue
        if not active_ws:
            return 0
        factory = get_session_factory()
        async with factory() as db:
            rows = (
                await db.execute(
                    select(RealtimeEvent)
                    .where(
                        RealtimeEvent.sequence > self._last_seen_seq,
                        RealtimeEvent.workspace_id.in_(active_ws),
                    )
                    .order_by(RealtimeEvent.sequence.asc())
                    .limit(500)
                )
            ).scalars().all()
        for row in rows:
            self.publish(_serialize_row(row))
        return len(rows)

    async def _init_cursor_to_now(self) -> None:
        try:
            factory = get_session_factory()
            async with factory() as db:
                max_seq = (await db.execute(select(func.max(RealtimeEvent.sequence)))).scalar_one_or_none()
                if max_seq is not None and int(max_seq) > self._last_seen_seq:
                    self._last_seen_seq = int(max_seq)
        except Exception as exc:
            logger.debug("RealtimeHub initial cursor query skipped: %s", type(exc).__name__)

    async def run_listener_loop(self) -> None:
        """Background lifespan loop: Postgres LISTEN wakeup + 1s DB poll fallback + hourly retention cleanup."""
        from app.services.realtime_service import cleanup_expired_realtime_events

        self._running = True
        self._wake_event = asyncio.Event()
        await self._init_cursor_to_now()
        pg_conn: Any = None
        last_cleanup = asyncio.get_running_loop().time()

        async def _ensure_pg_listener() -> Any:
            if not is_postgres_configured():
                return None
            try:
                import asyncpg  # type: ignore

                conn = await asyncpg.connect(_asyncpg_dsn(), timeout=3.0)

                def _on_notify(_c: Any, _pid: int, _ch: str, _payload: str) -> None:
                    if self._wake_event is not None:
                        self._wake_event.set()

                await conn.add_listener(REALTIME_NOTIFY_CHANNEL, _on_notify)
                return conn
            except Exception as exc:
                logger.debug("RealtimeHub Postgres LISTEN unavailable, using poll fallback: %s", type(exc).__name__)
                return None

        try:
            pg_conn = await _ensure_pg_listener()
            while self._running:
                try:
                    await asyncio.wait_for(
                        self._wake_event.wait(),
                        timeout=max(0.25, settings.realtime_db_poll_seconds),
                    )
                    self._wake_event.clear()
                except asyncio.TimeoutError:
                    pass

                try:
                    await self._poll_outbox_once()
                except Exception as exc:
                    logger.warning("RealtimeHub outbox catch-up failed: %s", type(exc).__name__)

                now_mono = asyncio.get_running_loop().time()
                if now_mono - last_cleanup >= 3600:
                    last_cleanup = now_mono
                    try:
                        factory = get_session_factory()
                        async with factory() as db:
                            deleted = await cleanup_expired_realtime_events(db)
                            await db.commit()
                            if deleted:
                                logger.info("Pruned %d expired realtime_events rows", deleted)
                    except Exception as exc:
                        logger.warning("Realtime retention cleanup failed: %s", type(exc).__name__)

                if is_postgres_configured() and (pg_conn is None or pg_conn.is_closed()):
                    pg_conn = await _ensure_pg_listener()
        except asyncio.CancelledError:
            raise
        finally:
            self._running = False
            if pg_conn is not None and not pg_conn.is_closed():
                try:
                    await pg_conn.close()
                except Exception:
                    pass


realtime_hub = RealtimeHub()
