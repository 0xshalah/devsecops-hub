"""Minimal in-process Prometheus metrics.

No third-party dependency: the exposition format is small enough to render directly. Metrics are
per-process; a multi-worker deployment must scrape every worker or aggregate with a real collector.
"""

from __future__ import annotations

from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
import threading
import time
from typing import Any, Iterable, Iterator

_LOCK = threading.Lock()

HTTP_BUCKETS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)
_http_counts: dict[tuple[str, str, str], int] = defaultdict(int)
_http_buckets: dict[tuple[str, str, float], int] = defaultdict(int)
_http_sum: dict[tuple[str, str], float] = defaultdict(float)
_http_total: dict[tuple[str, str], int] = defaultdict(int)
_counters: dict[tuple[str, tuple[tuple[str, str], ...]], float] = defaultdict(float)
_gauges: dict[tuple[str, tuple[tuple[str, str], ...]], float] = {}


def _labels(labels: dict[str, Any] | None) -> tuple[tuple[str, str], ...]:
    if not labels:
        return ()
    return tuple(sorted((str(key), str(value)) for key, value in labels.items()))


def _fmt_labels(labels: Iterable[tuple[str, str]]) -> str:
    pairs = list(labels)
    if not pairs:
        return ""
    escaped = [
        f'{key}="{str(value).replace(chr(92), chr(92) * 2).replace(chr(34), chr(92) + chr(34))}"'
        for key, value in pairs
    ]
    return "{" + ",".join(escaped) + "}"


def normalize_route(request: Any) -> str:
    route = request.scope.get("route")
    path = getattr(route, "path", None)
    return str(path or request.url.path)


def record_request(*, method: str, route: str, status: int, duration_seconds: float) -> None:
    route = route[:200]
    with _LOCK:
        _http_counts[(method, route, str(status))] += 1
        _http_sum[(method, route)] += max(0.0, duration_seconds)
        _http_total[(method, route)] += 1
        for bucket in HTTP_BUCKETS:
            if duration_seconds <= bucket:
                _http_buckets[(method, route, bucket)] += 1


def inc_counter(name: str, value: float = 1.0, **labels: Any) -> None:
    with _LOCK:
        _counters[(name, _labels(labels))] += value


def set_gauge(name: str, value: float, **labels: Any) -> None:
    with _LOCK:
        _gauges[(name, _labels(labels))] = float(value)


def add_gauge(name: str, delta: float, **labels: Any) -> None:
    key = (name, _labels(labels))
    with _LOCK:
        _gauges[key] = _gauges.get(key, 0.0) + float(delta)


def record_pool_gauges(pool: Any) -> None:
    size_fn = getattr(pool, "size", None)
    checkedout_fn = getattr(pool, "checkedout", None)
    if not callable(size_fn) or not callable(checkedout_fn):
        return
    size = int(size_fn())
    checkedout = int(checkedout_fn())
    set_gauge("db_pool_connections", checkedout, state="checkedout")
    set_gauge("db_pool_connections", size, state="size")
    set_gauge("db_pool_connections", max(0, size - checkedout), state="available")


def record_backup_gauges(status_path: str) -> None:
    path = Path(status_path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError:
        set_gauge("backup_status_file_valid", 0.0)
        set_gauge("backup_last_status", 0.0)
        return

    parsed: dict[str, str] = {}
    for line in raw.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if "=" not in stripped:
            set_gauge("backup_status_file_valid", 0.0)
            set_gauge("backup_last_status", 0.0)
            return
        k, v = stripped.split("=", 1)
        parsed[k.strip()] = v.strip()

    status = parsed.get("status", "")
    if status not in {"ok", "failed"}:
        set_gauge("backup_status_file_valid", 0.0)
        set_gauge("backup_last_status", 0.0)
        return
    try:
        last_success = float(parsed["last_success_at"])
        size_bytes = float(parsed.get("size_bytes", "0") or "0")
    except (KeyError, ValueError):
        set_gauge("backup_status_file_valid", 0.0)
        set_gauge("backup_last_status", 0.0)
        return

    set_gauge("backup_status_file_valid", 1.0)
    set_gauge("backup_last_status", 1.0 if status == "ok" else 0.0)
    set_gauge("backup_last_success_timestamp_seconds", last_success)
    set_gauge("backup_last_size_bytes", max(0.0, size_bytes))


_CRON_BUCKETS = (0.1, 0.5, 1.0, 5.0, 15.0, 60.0)


@contextmanager
def cron_run(job: str) -> Iterator[None]:
    started = time.perf_counter()
    try:
        yield
    except Exception:
        observe_histogram("cron_duration_seconds", time.perf_counter() - started, _CRON_BUCKETS, job=job)
        inc_counter("cron_runs_total", job=job, status="error")
        set_gauge("cron_last_failure_timestamp_seconds", time.time(), job=job)
        raise
    else:
        observe_histogram("cron_duration_seconds", time.perf_counter() - started, _CRON_BUCKETS, job=job)
        inc_counter("cron_runs_total", job=job, status="ok")
        set_gauge("cron_last_success_timestamp_seconds", time.time(), job=job)


def observe_histogram(name: str, value: float, buckets: Iterable[float], **labels: Any) -> None:
    label_key = _labels(labels)
    with _LOCK:
        for bucket in buckets:
            if value <= bucket:
                _counters[(f"{name}_bucket", label_key + (("le", str(bucket)),))] += 1
        _counters[(f"{name}_sum", label_key)] += value
        _counters[(f"{name}_count", label_key)] += 1


def _render_lines() -> list[str]:
    lines: list[str] = []
    with _LOCK:
        counts = dict(_http_counts)
        buckets = dict(_http_buckets)
        sums = dict(_http_sum)
        totals = dict(_http_total)
        counters = dict(_counters)
        gauges = dict(_gauges)

    lines.extend(
        [
            "# HELP http_requests_total Total HTTP requests by method, route, and status.",
            "# TYPE http_requests_total counter",
        ]
    )
    for (method, route, status), value in sorted(counts.items()):
        lines.append(
            f"http_requests_total{_fmt_labels((('method', method), ('route', route), ('status', status)))} {value}"
        )

    lines.extend(
        [
            "# HELP http_request_duration_seconds HTTP request duration in seconds.",
            "# TYPE http_request_duration_seconds histogram",
        ]
    )
    for (method, route), total in sorted(totals.items()):
        for bucket in HTTP_BUCKETS:
            value = buckets.get((method, route, bucket), 0)
            lines.append(
                "http_request_duration_seconds_bucket"
                f"{_fmt_labels((('method', method), ('route', route), ('le', str(bucket))))} {value}"
            )
        lines.append(
            'http_request_duration_seconds_bucket'
            f'{_fmt_labels((("method", method), ("route", route), ("le", "+Inf")))} {total}'
        )
        lines.append(
            f"http_request_duration_seconds_sum{_fmt_labels((('method', method), ('route', route)))} {sums.get((method, route), 0.0):.6f}"
        )
        lines.append(
            f"http_request_duration_seconds_count{_fmt_labels((('method', method), ('route', route)))} {total}"
        )

    gauges_by_name: dict[str, list[tuple[tuple[tuple[str, str], ...], float]]] = defaultdict(list)
    for (name, labels), value in gauges.items():
        gauges_by_name[name].append((labels, value))
    for name in sorted(gauges_by_name):
        lines.append(f"# HELP {name} Gauge.")
        lines.append(f"# TYPE {name} gauge")
        for labels, value in sorted(gauges_by_name[name]):
            lines.append(f"{name}{_fmt_labels(labels)} {value}")

    counters_by_name: dict[str, list[tuple[tuple[tuple[str, str], ...], float]]] = defaultdict(list)
    for (name, labels), value in counters.items():
        counters_by_name[name].append((labels, value))
    for name in sorted(counters_by_name):
        if name.endswith("_bucket") or name.endswith("_sum") or name.endswith("_count"):
            continue
        lines.append(f"# HELP {name} Counter.")
        lines.append(f"# TYPE {name} counter")
        for labels, value in sorted(counters_by_name[name]):
            lines.append(f"{name}{_fmt_labels(labels)} {value}")
    return lines


def _histogram_quantile(bucket_counts: list[int], total: int, q: float) -> float:
    if total <= 0:
        return 0.0
    rank = q * total
    prev_bound = 0.0
    prev_count = 0
    for bound, count in zip(HTTP_BUCKETS, bucket_counts):
        if count >= rank:
            delta = count - prev_count
            fraction = (rank - prev_count) / delta if delta > 0 else 0.0
            return prev_bound + (bound - prev_bound) * fraction
        prev_bound = bound
        prev_count = count
    return HTTP_BUCKETS[-1]


def route_latency_summary() -> dict[str, Any]:
    with _LOCK:
        counts = dict(_http_counts)
        buckets = dict(_http_buckets)
        totals = dict(_http_total)

    per_route_total: dict[str, int] = defaultdict(int)
    per_route_5xx: dict[str, int] = defaultdict(int)
    per_route_buckets: dict[str, list[int]] = defaultdict(lambda: [0] * len(HTTP_BUCKETS))
    all_buckets = [0] * len(HTTP_BUCKETS)

    for (_method, route, status), count in counts.items():
        if status.startswith("5"):
            per_route_5xx[route] += count

    for (method, route), total in totals.items():
        per_route_total[route] += total
        rb = per_route_buckets[route]
        for idx, b in enumerate(HTTP_BUCKETS):
            v = buckets.get((method, route, b), 0)
            rb[idx] += v
            all_buckets[idx] += v

    routes_out: list[dict[str, Any]] = []
    grand_total = 0
    grand_5xx = 0
    for route in sorted(per_route_total):
        total = per_route_total[route]
        err_5xx = per_route_5xx.get(route, 0)
        grand_total += total
        grand_5xx += err_5xx
        rb = per_route_buckets[route]
        routes_out.append(
            {
                "route": route,
                "count": total,
                "p50_ms": round(_histogram_quantile(rb, total, 0.50) * 1000.0, 2),
                "p95_ms": round(_histogram_quantile(rb, total, 0.95) * 1000.0, 2),
                "error_rate": round(err_5xx / total, 6) if total > 0 else 0.0,
            }
        )

    return {
        "window": "process_lifetime",
        "totals": {
            "total_requests": grand_total,
            "total_5xx": grand_5xx,
            "error_rate": round(grand_5xx / grand_total, 6) if grand_total > 0 else 0.0,
            "p50_ms": round(_histogram_quantile(all_buckets, grand_total, 0.50) * 1000.0, 2),
            "p95_ms": round(_histogram_quantile(all_buckets, grand_total, 0.95) * 1000.0, 2),
        },
        "routes": routes_out,
    }


def render_metrics() -> str:
    return "\n".join(_render_lines()) + "\n"


def reset_metrics() -> None:
    """Test helper. Never call this from application code."""
    with _LOCK:
        _http_counts.clear()
        _http_buckets.clear()
        _http_sum.clear()
        _http_total.clear()
        _counters.clear()
        _gauges.clear()
