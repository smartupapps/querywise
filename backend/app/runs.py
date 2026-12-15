"""Query runs: executed on a worker thread under the user's own login, so they can be cancelled."""
import csv
import io
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, time as dtime
from decimal import Decimal

from .connectors.base import Connector
from .db import SessionLocal
from .models import QueryRun

_pool = ThreadPoolExecutor(max_workers=8)
_lock = threading.Lock()
_active: dict[int, Connector] = {}
_cancelled: set[int] = set()
_results: dict[int, dict] = {}  # short-lived result pages; not stored long term
RESULT_TTL_S = 600


def jsonable(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (date, datetime, dtime)):
        return v.isoformat()
    return str(v)


def start(run_id: int, connector: Connector, sql: str, max_rows: int, timeout_s: int) -> None:
    with _lock:
        _active[run_id] = connector
    _pool.submit(_work, run_id, connector, sql, max_rows, timeout_s)


def _work(run_id, connector, sql, max_rows, timeout_s):
    t0 = time.monotonic()
    status, error, rows_n = "done", "", None
    try:
        res = connector.execute(sql, max_rows, timeout_s)
        rows = [[jsonable(v) for v in r] for r in res.rows]
        rows_n = len(rows)
        with _lock:
            _results[run_id] = {"columns": res.columns, "rows": rows, "truncated": res.truncated,
                                "expires": time.time() + RESULT_TTL_S}
    except Exception as e:  # noqa: BLE001
        with _lock:
            was_cancelled = run_id in _cancelled
        status = "cancelled" if was_cancelled else "error"
        error = "Cancelled." if was_cancelled else str(e).strip().splitlines()[0]
    finally:
        with _lock:
            _active.pop(run_id, None)
            _cancelled.discard(run_id)
    db = SessionLocal()
    try:
        run = db.get(QueryRun, run_id)
        run.status, run.error, run.row_count = status, error, rows_n
        run.duration_ms = int((time.monotonic() - t0) * 1000)
        db.commit()
    finally:
        db.close()


def cancel(run_id: int) -> bool:
    with _lock:
        conn = _active.get(run_id)
        if conn:
            _cancelled.add(run_id)
    if conn:
        conn.cancel()
    return conn is not None


def get_result(run_id: int) -> dict | None:
    with _lock:
        for k in [k for k, v in _results.items() if v["expires"] < time.time()]:
            del _results[k]
        return _results.get(run_id)


def to_csv(res: dict) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(res["columns"])
    w.writerows(res["rows"])
    return buf.getvalue()
