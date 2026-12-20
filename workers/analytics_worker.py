"""Background multiprocessing analytics worker for MessMate.

Demonstrates core OS / concurrency concepts in a production-style Flask app:
1. Separate OS process (`multiprocessing.Process`) isolating analytics from web requests.
2. Inter-process communication (`multiprocessing.Queue`) passing structured task payloads.
3. Mutual exclusion (`multiprocessing.Lock`) guarding:
   - shared numeric telemetry (`multiprocessing.Value`) via `stats_lock`
   - serialized analytics snapshot writes into SQLite via `db_lock`
4. Cooperative lifecycle signaling (`multiprocessing.Event` + poison-pill sentinel `None`).
5. Duplicate-worker protection across Flask Werkzeug development reloads via
   `WERKZEUG_RUN_MAIN` and an instance PID lock file.
"""

from __future__ import annotations

import atexit
import json
import logging
import multiprocessing as mp
import os
import queue
import sqlite3
import time
import uuid
from datetime import datetime
from typing import Any

from config import Config
from database import get_connection

logger = logging.getLogger("messmate.worker")

POSITIVE_LEXICON = {
    "amazing", "awesome", "balanced", "best", "clean", "comforting", "crispy",
    "delicious", "favorite", "fresh", "friendly", "generous", "good", "great",
    "highlight", "home-cooked", "hot", "hygienic", "incredible", "loved",
    "nice", "perfect", "rich", "soft", "spotless", "super", "tasty", "warm",
    "well-seasoned", "wholesome", "yummy",
}
NEGATIVE_LEXICON = {
    "bad", "bland", "burnt", "chewy", "cold", "crowded", "disappointed",
    "greasy", "hard", "late", "lukewarm", "messy", "oily", "overcooked",
    "poor", "repetitive", "salty", "slow", "soggy", "spicy", "stale",
    "undercooked", "unhygienic", "watery", "worst",
}


def compute_sentiment(comment: str, rating: int) -> float:
    """Lightweight deterministic sentiment score in range [-1.0, +1.0]."""
    cleaned = "".join(ch if ch.isalnum() or ch in (" ", "-") else " " for ch in comment.lower())
    tokens = set(cleaned.split())
    pos = len(tokens & POSITIVE_LEXICON)
    neg = len(tokens & NEGATIVE_LEXICON)
    rating_component = (rating - 3) / 2.0
    lex_component = (pos - neg) * 0.16
    return round(max(-1.0, min(1.0, rating_component * 0.72 + lex_component)), 2)


def _recompute_snapshot(
    conn: sqlite3.Connection,
    snapshot_date: str,
    meal_type: str,
    now_iso: str,
) -> dict[str, Any]:
    """Recompute daily meal analytics snapshot from raw feedback rows."""
    rows = conn.execute(
        """
        SELECT rating, comment
        FROM feedback
        WHERE feedback_date = ? AND meal_type = ?
        """,
        (snapshot_date, meal_type),
    ).fetchall()

    total = len(rows)
    dist = {1: 0, 2: 0, 3: 0, 4: 0, 5: 0}
    rating_sum = 0
    sentiment_sum = 0.0

    for row in rows:
        r = int(row["rating"])
        dist[r] += 1
        rating_sum += r
        sentiment_sum += compute_sentiment(row["comment"] or "", r)

    avg_rating = round(rating_sum / total, 2) if total else 0.0
    avg_sentiment = round(sentiment_sum / total, 2) if total else 0.0

    conn.execute(
        """
        INSERT INTO analytics_snapshots
            (snapshot_date, meal_type, total_count, avg_rating,
             rating_1, rating_2, rating_3, rating_4, rating_5,
             sentiment_score, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(snapshot_date, meal_type) DO UPDATE SET
            total_count = excluded.total_count,
            avg_rating = excluded.avg_rating,
            rating_1 = excluded.rating_1,
            rating_2 = excluded.rating_2,
            rating_3 = excluded.rating_3,
            rating_4 = excluded.rating_4,
            rating_5 = excluded.rating_5,
            sentiment_score = excluded.sentiment_score,
            updated_at = excluded.updated_at
        """,
        (
            snapshot_date,
            meal_type,
            total,
            avg_rating,
            dist[1],
            dist[2],
            dist[3],
            dist[4],
            dist[5],
            avg_sentiment,
            now_iso,
        ),
    )

    return {
        "snapshot_date": snapshot_date,
        "meal_type": meal_type,
        "total_count": total,
        "avg_rating": avg_rating,
        "sentiment_score": avg_sentiment,
        "distribution": dist,
    }


def _execute_task(
    task: dict[str, Any],
    db_path: str,
    low_rating_threshold: float,
    worker_pid: int,
) -> tuple[float, dict[str, Any]]:
    """Process one analytics task inside an explicit SQLite IMMEDIATE transaction."""
    started = time.perf_counter()
    now_iso = datetime.now().isoformat(timespec="seconds")
    task_id = str(task.get("task_id") or uuid.uuid4().hex[:16])
    task_type = str(task.get("task_type") or "PROCESS_FEEDBACK")
    feedback_id = task.get("feedback_id")
    meal_type = task.get("meal_type")
    feedback_date = task.get("feedback_date")

    summary: dict[str, Any] = {}
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE;")

        if task_type == "PROCESS_FEEDBACK" and feedback_date and meal_type:
            summary = _recompute_snapshot(conn, feedback_date, meal_type, now_iso)
            rating_val = task.get("rating")
            if rating_val is not None and int(rating_val) <= 1:
                conn.execute(
                    """
                    INSERT INTO notifications (audience, recipient_id, title, message, category, is_read, created_at)
                    VALUES ('admin', NULL, ?, ?, 'danger', 0, ?)
                    """,
                    (
                        f"Critical 1★ {meal_type.title()} Rating",
                        f"A student submitted a 1-star review for {meal_type.title()} on {feedback_date}. Check Feedback Explorer for details.",
                        now_iso,
                    ),
                )
            elif summary["total_count"] >= 3 and summary["avg_rating"] < low_rating_threshold:
                conn.execute(
                    """
                    INSERT INTO notifications (audience, recipient_id, title, message, category, is_read, created_at)
                    VALUES ('admin', NULL, ?, ?, 'warning', 0, ?)
                    """,
                    (
                        f"Low Avg Alert: {meal_type.title()} ({summary['avg_rating']:.2f}★)",
                        f"{meal_type.title()} on {feedback_date} dipped below {low_rating_threshold:.1f}★ across {summary['total_count']} reviews.",
                        now_iso,
                    ),
                )
        elif task_type == "RECOMPUTE_DAILY":
            target_dates: list[str]
            if feedback_date:
                target_dates = [feedback_date]
            else:
                target_dates = [
                    r["feedback_date"]
                    for r in conn.execute(
                        "SELECT DISTINCT feedback_date FROM feedback ORDER BY feedback_date DESC LIMIT 30"
                    ).fetchall()
                ]
            recomputed = 0
            for d_str in target_dates:
                for m in ("breakfast", "lunch", "dinner"):
                    _recompute_snapshot(conn, d_str, m, now_iso)
                    recomputed += 1
            summary = {"recomputed_snapshots": recomputed, "dates_scanned": len(target_dates)}
            conn.execute(
                """
                INSERT INTO notifications (audience, recipient_id, title, message, category, is_read, created_at)
                VALUES ('admin', NULL, ?, ?, 'info', 0, ?)
                """,
                (
                    "Worker Analytics Sync Completed",
                    f"Recomputed {recomputed} meal analytics snapshots across {len(target_dates)} day(s) on PID {worker_pid}.",
                    now_iso,
                ),
            )
        else:
            summary = {"note": "no-op task"}

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        conn.execute(
            """
            INSERT OR REPLACE INTO processed_tasks
                (task_id, feedback_id, task_type, meal_type, feedback_date,
                 worker_pid, status, processing_ms, summary_json, processed_at)
            VALUES (?, ?, ?, ?, ?, ?, 'completed', ?, ?, ?)
            """,
            (
                task_id,
                feedback_id,
                task_type,
                meal_type,
                feedback_date,
                worker_pid,
                elapsed_ms,
                json.dumps(summary),
                now_iso,
            ),
        )
        conn.execute("COMMIT;")
        return elapsed_ms, summary
    except Exception:
        if conn.in_transaction:
            conn.execute("ROLLBACK;")
        raise
    finally:
        conn.close()


def worker_loop(
    task_queue: mp.Queue,
    stop_event: mp.Event,
    stats_lock: mp.Lock,
    db_lock: mp.Lock,
    worker_pid_val: mp.Value,
    worker_alive_val: mp.Value,
    processed_count_val: mp.Value,
    failed_count_val: mp.Value,
    last_latency_val: mp.Value,
    last_heartbeat_val: mp.Value,
    db_path: str,
    low_rating_threshold: float,
    poll_timeout: float,
) -> None:
    """Top-level entry point for the spawned analytics worker process (Windows-safe)."""
    pid = os.getpid()
    with stats_lock:
        worker_pid_val.value = pid
        worker_alive_val.value = 1
        last_heartbeat_val.value = time.time()

    try:
        while not stop_event.is_set():
            try:
                task = task_queue.get(timeout=poll_timeout)
            except queue.Empty:
                with stats_lock:
                    last_heartbeat_val.value = time.time()
                continue

            # Poison-pill sentinel signals graceful shutdown
            if task is None:
                break

            try:
                # Serialize snapshot writes via multiprocessing.Lock + SQLite BEGIN IMMEDIATE
                with db_lock:
                    elapsed_ms, _summary = _execute_task(
                        task=task,
                        db_path=db_path,
                        low_rating_threshold=low_rating_threshold,
                        worker_pid=pid,
                    )
                with stats_lock:
                    processed_count_val.value += 1
                    last_latency_val.value = elapsed_ms
                    last_heartbeat_val.value = time.time()
            except Exception as exc:
                logger.exception("Analytics worker failed task %s: %s", task, exc)
                with stats_lock:
                    failed_count_val.value += 1
                    last_heartbeat_val.value = time.time()
    finally:
        with stats_lock:
            worker_alive_val.value = 0
            last_heartbeat_val.value = time.time()


class AnalyticsWorkerManager:
    """Coordinates a single background multiprocessing analytics worker."""

    def __init__(
        self,
        db_path: str | None = None,
        lock_path: str | None = None,
        low_rating_threshold: float = Config.LOW_RATING_ALERT_THRESHOLD,
        poll_timeout: float = Config.WORKER_POLL_TIMEOUT,
    ) -> None:
        self.db_path = db_path or Config.DATABASE_PATH
        self.lock_path = lock_path or Config.WORKER_LOCK_PATH
        self.low_rating_threshold = low_rating_threshold
        self.poll_timeout = poll_timeout

        ctx = mp.get_context("spawn")
        self._ctx = ctx
        self.task_queue: mp.Queue = ctx.Queue()
        self.stop_event: mp.Event = ctx.Event()
        self.stats_lock: mp.Lock = ctx.Lock()
        self.db_lock: mp.Lock = ctx.Lock()

        # Shared memory counters protected by stats_lock
        self._worker_pid = ctx.Value("i", 0)
        self._worker_alive = ctx.Value("i", 0)
        self._processed_count = ctx.Value("i", 0)
        self._failed_count = ctx.Value("i", 0)
        self._enqueued_count = ctx.Value("i", 0)
        self._last_latency_ms = ctx.Value("d", 0.0)
        self._last_heartbeat = ctx.Value("d", 0.0)

        self._process: mp.Process | None = None
        self._started_at: str | None = None
        self._owns_lock_file = False

    def _acquire_pid_lock(self) -> bool:
        """Prevent duplicate workers if app reloads or is started concurrently."""
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        if os.path.exists(self.lock_path):
            try:
                content = open(self.lock_path, "r", encoding="utf-8").read().strip()
                owner_pid = int(content) if content else 0
                if owner_pid and owner_pid != os.getpid() and _is_pid_running(owner_pid):
                    logger.info("Worker already managed by active PID %s; skipping spawn.", owner_pid)
                    return False
            except (ValueError, OSError):
                pass
        try:
            with open(self.lock_path, "w", encoding="utf-8") as fh:
                fh.write(str(os.getpid()))
            self._owns_lock_file = True
            return True
        except OSError:
            return True

    def _release_pid_lock(self) -> None:
        if self._owns_lock_file and os.path.exists(self.lock_path):
            try:
                os.remove(self.lock_path)
            except OSError:
                pass
            self._owns_lock_file = False

    def start(self, force: bool = False) -> bool:
        """Start the background worker safely (guarded against Werkzeug reloader)."""
        if self._process is not None and self._process.is_alive():
            return True

        # During Flask debug reloader, only spawn inside the actual child server process
        if not force and os.environ.get("WERKZEUG_RUN_MAIN") == "false":
            return False

        if not self._acquire_pid_lock():
            return False

        self.stop_event.clear()
        self._process = self._ctx.Process(
            target=worker_loop,
            name="MessMateAnalyticsWorker",
            args=(
                self.task_queue,
                self.stop_event,
                self.stats_lock,
                self.db_lock,
                self._worker_pid,
                self._worker_alive,
                self._processed_count,
                self._failed_count,
                self._last_latency_ms,
                self._last_heartbeat,
                self.db_path,
                self.low_rating_threshold,
                self.poll_timeout,
            ),
            daemon=True,
        )
        self._process.start()
        self._started_at = datetime.now().isoformat(timespec="seconds")
        atexit.register(self.stop)
        logger.info("Started MessMate analytics worker (PID %s)", self._process.pid)
        return True

    def enqueue(self, task: dict[str, Any]) -> str:
        """Enqueue an analytics task onto the multiprocessing Queue."""
        task_id = str(task.get("task_id") or f"task-{uuid.uuid4().hex[:12]}")
        payload = {**task, "task_id": task_id, "enqueued_at": datetime.now().isoformat(timespec="seconds")}

        if self._process is not None and self._process.is_alive():
            self.task_queue.put(payload)
            with self.stats_lock:
                self._enqueued_count.value += 1
        else:
            # Safe inline fallback when worker is explicitly disabled (e.g. unit test mode)
            with self.db_lock:
                elapsed_ms, _ = _execute_task(
                    task=payload,
                    db_path=self.db_path,
                    low_rating_threshold=self.low_rating_threshold,
                    worker_pid=os.getpid(),
                )
            with self.stats_lock:
                self._enqueued_count.value += 1
                self._processed_count.value += 1
                self._last_latency_ms.value = elapsed_ms
                self._last_heartbeat.value = time.time()

        return task_id

    def stop(self, timeout: float = Config.WORKER_SHUTDOWN_TIMEOUT) -> None:
        """Gracefully terminate the background worker process."""
        if self._process is None:
            self._release_pid_lock()
            return
        if self._process.is_alive():
            self.stop_event.set()
            try:
                self.task_queue.put(None, timeout=1.0)
            except Exception:
                pass
            self._process.join(timeout=timeout)
            if self._process.is_alive():
                self._process.terminate()
                self._process.join(timeout=2.0)
        self._process = None
        self._release_pid_lock()

    def get_status(self) -> dict[str, Any]:
        """Return thread/process-safe telemetry snapshot for Admin Console."""
        alive = bool(self._process is not None and self._process.is_alive())
        try:
            q_depth = self.task_queue.qsize()
        except NotImplementedError:
            q_depth = 0

        with self.stats_lock:
            pid = int(self._worker_pid.value) or (self._process.pid if self._process else 0)
            processed = int(self._processed_count.value)
            failed = int(self._failed_count.value)
            enqueued = int(self._enqueued_count.value)
            latency_ms = round(float(self._last_latency_ms.value), 2)
            hb = float(self._last_heartbeat.value)

        return {
            "alive": alive,
            "state": "running" if alive else "stopped",
            "worker_pid": pid,
            "parent_pid": os.getpid(),
            "started_at": self._started_at,
            "queue_depth": q_depth,
            "enqueued_count": enqueued,
            "processed_count": processed,
            "failed_count": failed,
            "last_latency_ms": latency_ms,
            "last_heartbeat": datetime.fromtimestamp(hb).isoformat(timespec="seconds") if hb else None,
            "start_method": "spawn",
            "primitives": [
                "multiprocessing.Process",
                "multiprocessing.Queue",
                "multiprocessing.Lock (stats_lock & db_lock)",
                "multiprocessing.Value",
                "multiprocessing.Event",
            ],
            "db_journal_mode": "WAL (BEGIN IMMEDIATE)",
        }


def _is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


# Singleton accessor attached to Flask app.extensions["worker_manager"]
_global_manager: AnalyticsWorkerManager | None = None


def get_worker_manager() -> AnalyticsWorkerManager:
    global _global_manager
    if _global_manager is None:
        _global_manager = AnalyticsWorkerManager()
    return _global_manager
