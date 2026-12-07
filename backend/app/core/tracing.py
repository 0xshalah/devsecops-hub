"""In-process W3C traceparent correlation tracing for API -> DB -> connector calls.

Limitations:
- Traces are held in a bounded per-process memory ring buffer (`TRACE_BUFFER_SIZE`).
- Traces are lost on process restart and are not exported to an external collector.
"""

from __future__ import annotations

from collections import deque
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from datetime import datetime, timezone
import random
import re
import secrets
import threading
import time
from typing import Any, Iterator, Literal

from sqlalchemy import event
from sqlalchemy.engine import Engine

from app.core.config import settings

SpanKind = Literal["server", "db", "http_client"]
SpanStatus = Literal["ok", "error"]

MAX_SPANS_PER_TRACE = 200
TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-[0-9a-f]{2}$")
_ALLOWED_SQL_OPS = frozenset(
    {"SELECT", "INSERT", "UPDATE", "DELETE", "WITH", "BEGIN", "COMMIT", "ROLLBACK", "SAVEPOINT", "RELEASE"}
)

_current_trace: ContextVar[Trace | None] = ContextVar("dsh_current_trace", default=None)
_db_hooks_installed = False
_db_hooks_lock = threading.Lock()


@dataclass
class Span:
    span_id: str
    parent_id: str | None
    name: str
    kind: SpanKind
    start_offset_ms: float
    duration_ms: float
    status: SpanStatus
    attributes: dict[str, str | int | float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "span_id": self.span_id,
            "parent_id": self.parent_id,
            "name": self.name,
            "kind": self.kind,
            "start_offset_ms": self.start_offset_ms,
            "duration_ms": self.duration_ms,
            "status": self.status,
            "attributes": dict(self.attributes),
        }


@dataclass
class Trace:
    trace_id: str
    root_span_id: str
    parent_span_id: str | None
    workspace_id: str | None
    method: str
    route: str
    status: int
    started_at: str
    duration_ms: float
    start_perf: float
    spans: list[Span] = field(default_factory=list)
    dropped_spans: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def append_span(self, span: Span, *, prepend: bool = False) -> None:
        with self._lock:
            if not prepend and len(self.spans) >= MAX_SPANS_PER_TRACE:
                self.dropped_spans += 1
                return
            if prepend:
                self.spans.insert(0, span)
            else:
                self.spans.append(span)

    def to_summary(self) -> dict[str, Any]:
        with self._lock:
            span_count = len(self.spans)
        return {
            "trace_id": self.trace_id,
            "workspace_id": self.workspace_id,
            "method": self.method,
            "route": self.route,
            "status": self.status,
            "started_at": self.started_at,
            "duration_ms": self.duration_ms,
            "span_count": span_count,
            "dropped_spans": self.dropped_spans,
        }

    def to_dict(self) -> dict[str, Any]:
        with self._lock:
            serialized_spans = [s.to_dict() for s in self.spans]
        return {
            "trace_id": self.trace_id,
            "workspace_id": self.workspace_id,
            "method": self.method,
            "route": self.route,
            "status": self.status,
            "started_at": self.started_at,
            "duration_ms": self.duration_ms,
            "spans": serialized_spans,
            "dropped_spans": self.dropped_spans,
        }


class TraceStore:
    def __init__(self, max_size: int) -> None:
        self._max_size = max(1, int(max_size))
        self._order: deque[str] = deque()
        self._by_id: dict[str, Trace] = {}
        self._lock = threading.Lock()

    def add(self, trace: Trace) -> None:
        limit = max(1, int(settings.trace_buffer_size or self._max_size))
        with self._lock:
            if trace.trace_id in self._by_id:
                self._by_id[trace.trace_id] = trace
                return
            while len(self._order) >= limit:
                oldest = self._order.popleft()
                self._by_id.pop(oldest, None)
            self._order.append(trace.trace_id)
            self._by_id[trace.trace_id] = trace

    def get(self, trace_id: str) -> Trace | None:
        with self._lock:
            return self._by_id.get(trace_id)

    def list_for_workspace(self, workspace_id: str, limit: int = 50) -> list[Trace]:
        capped = max(1, min(limit, 200))
        with self._lock:
            matches: list[Trace] = []
            for tid in reversed(self._order):
                tr = self._by_id.get(tid)
                if tr is not None and tr.workspace_id == workspace_id:
                    matches.append(tr)
                    if len(matches) >= capped:
                        break
            return matches

    def clear(self) -> None:
        with self._lock:
            self._order.clear()
            self._by_id.clear()


trace_store = TraceStore(settings.trace_buffer_size)


def parse_traceparent(raw: str | None) -> tuple[str, str] | None:
    if not raw:
        return None
    match = TRACEPARENT_RE.fullmatch(raw.strip().lower())
    if not match:
        return None
    trace_id, parent_id = match.group(1), match.group(2)
    if trace_id == "0" * 32 or parent_id == "0" * 16:
        return None
    return trace_id, parent_id


def get_current_trace() -> Trace | None:
    return _current_trace.get()


def start_trace(
    *,
    method: str,
    route: str,
    traceparent: str | None,
) -> tuple[Trace, Token[Trace | None]]:
    parsed = parse_traceparent(traceparent)
    trace_id = parsed[0] if parsed else secrets.token_hex(16)
    parent_span_id = parsed[1] if parsed else None
    root_span_id = secrets.token_hex(8)
    trace = Trace(
        trace_id=trace_id,
        root_span_id=root_span_id,
        parent_span_id=parent_span_id,
        workspace_id=None,
        method=method,
        route=route,
        status=0,
        started_at=datetime.now(timezone.utc).isoformat(),
        duration_ms=0.0,
        start_perf=time.perf_counter(),
    )
    token = _current_trace.set(trace)
    return trace, token


def finish_trace(
    trace: Trace,
    token: Token[Trace | None],
    *,
    workspace_id: str | None,
    route: str,
    status: int,
    duration_ms: float,
) -> None:
    trace.workspace_id = workspace_id
    trace.route = route
    trace.status = status
    trace.duration_ms = duration_ms
    root = Span(
        span_id=trace.root_span_id,
        parent_id=trace.parent_span_id,
        name=f"{trace.method} {route}",
        kind="server",
        start_offset_ms=0.0,
        duration_ms=duration_ms,
        status="error" if status >= 500 else "ok",
        attributes={"http.method": trace.method, "http.route": route, "http.status_code": status},
    )
    trace.append_span(root, prepend=True)
    _current_trace.reset(token)

    rate = max(0.0, min(1.0, float(settings.trace_sample_rate)))
    if status >= 500 or (rate > 0.0 and (rate >= 1.0 or random.random() < rate)):
        trace_store.add(trace)


def format_traceparent(trace: Trace) -> str:
    return f"00-{trace.trace_id}-{trace.root_span_id}-01"


@contextmanager
def http_client_span(*, method: str, peer_name: str) -> Iterator[dict[str, str | int | float]]:
    trace = get_current_trace()
    attrs: dict[str, str | int | float] = {"http.method": method.upper(), "net.peer.name": peer_name}
    if trace is None:
        yield attrs
        return
    t0 = time.perf_counter()
    offset_ms = round(max(0.0, (t0 - trace.start_perf) * 1000.0), 2)
    status: SpanStatus = "ok"
    try:
        yield attrs
    except Exception as exc:
        status = "error"
        attrs["error.type"] = type(exc).__name__
        raise
    finally:
        dur_ms = round(max(0.0, (time.perf_counter() - t0) * 1000.0), 2)
        trace.append_span(
            Span(
                span_id=secrets.token_hex(8),
                parent_id=trace.root_span_id,
                name=f"HTTP {method.upper()} {peer_name}",
                kind="http_client",
                start_offset_ms=offset_ms,
                duration_ms=dur_ms,
                status=status,
                attributes=attrs,
            )
        )


def _extract_sql_op(statement: str) -> str:
    stripped = (statement or "").lstrip()
    if not stripped:
        return "OTHER"
    first = stripped.split(None, 1)[0].upper()
    return first if first in _ALLOWED_SQL_OPS else "OTHER"


def _before_cursor_execute(conn: Any, _cursor: Any, _statement: str, _params: Any, context: Any, _execmany: bool) -> None:
    trace = get_current_trace()
    if trace is None or context is None:
        return
    context._dsh_trace = trace
    context._dsh_span_t0 = time.perf_counter()


def _after_cursor_execute(conn: Any, _cursor: Any, statement: str, _params: Any, context: Any, _execmany: bool) -> None:
    if context is None:
        return
    trace: Trace | None = getattr(context, "_dsh_trace", None)
    t0: float | None = getattr(context, "_dsh_span_t0", None)
    if trace is None or t0 is None:
        return
    op = _extract_sql_op(statement)
    dialect = str(getattr(conn.dialect, "name", "sql"))
    offset_ms = round(max(0.0, (t0 - trace.start_perf) * 1000.0), 2)
    dur_ms = round(max(0.0, (time.perf_counter() - t0) * 1000.0), 2)
    trace.append_span(
        Span(
            span_id=secrets.token_hex(8),
            parent_id=trace.root_span_id,
            name=f"DB {op}",
            kind="db",
            start_offset_ms=offset_ms,
            duration_ms=dur_ms,
            status="ok",
            attributes={"db.system": dialect, "db.operation": op},
        )
    )


def _handle_db_error(exception_context: Any) -> None:
    context = getattr(exception_context, "execution_context", None)
    if context is None:
        return
    trace: Trace | None = getattr(context, "_dsh_trace", None)
    t0: float | None = getattr(context, "_dsh_span_t0", None)
    if trace is None or t0 is None:
        return
    op = _extract_sql_op(getattr(exception_context, "statement", "") or "")
    dialect = str(getattr(getattr(exception_context, "dialect", None), "name", "sql"))
    err = getattr(exception_context, "original_exception", None)
    offset_ms = round(max(0.0, (t0 - trace.start_perf) * 1000.0), 2)
    dur_ms = round(max(0.0, (time.perf_counter() - t0) * 1000.0), 2)
    trace.append_span(
        Span(
            span_id=secrets.token_hex(8),
            parent_id=trace.root_span_id,
            name=f"DB {op}",
            kind="db",
            start_offset_ms=offset_ms,
            duration_ms=dur_ms,
            status="error",
            attributes={
                "db.system": dialect,
                "db.operation": op,
                "error.type": type(err).__name__ if err is not None else "DatabaseError",
            },
        )
    )


def install_db_tracing() -> None:
    global _db_hooks_installed
    with _db_hooks_lock:
        if _db_hooks_installed:
            return
        event.listen(Engine, "before_cursor_execute", _before_cursor_execute)
        event.listen(Engine, "after_cursor_execute", _after_cursor_execute)
        event.listen(Engine, "handle_error", _handle_db_error)
        _db_hooks_installed = True
