"""SQLite storage for 48-hour deal deduplication, #001~#100 series counter, and publish logs."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, Iterator, List, Optional

from .config import DB_PATH, DEDUP_HOURS, MAX_SERIES_EPISODE


class AutopilotDB:
    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS series_counter (
                    market TEXT PRIMARY KEY,
                    last_episode INTEGER NOT NULL DEFAULT 0,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS seen_deals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    dedup_key TEXT NOT NULL,
                    route_key TEXT NOT NULL,
                    market TEXT NOT NULL,
                    episode_label TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    depart_date TEXT NOT NULL,
                    return_date TEXT NOT NULL,
                    price INTEGER NOT NULL,
                    baseline_price INTEGER NOT NULL,
                    discount_pct REAL NOT NULL,
                    airline TEXT NOT NULL,
                    published_at TEXT NOT NULL,
                    results_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_seen_deals_dedup
                    ON seen_deals (dedup_key, published_at);
                CREATE INDEX IF NOT EXISTS idx_seen_deals_route
                    ON seen_deals (route_key, published_at);

                CREATE TABLE IF NOT EXISTS price_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    market TEXT NOT NULL,
                    origin TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    price INTEGER NOT NULL,
                    observed_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_price_history_route
                    ON price_history (market, origin, destination, observed_at);

                CREATE TABLE IF NOT EXISTS seen_trends (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trend_key TEXT NOT NULL,
                    market TEXT NOT NULL,
                    title TEXT NOT NULL,
                    source_url TEXT NOT NULL DEFAULT '',
                    published_at TEXT NOT NULL,
                    results_json TEXT NOT NULL DEFAULT '{}'
                );

                CREATE INDEX IF NOT EXISTS idx_seen_trends_key
                    ON seen_trends (trend_key, published_at);
                """
            )

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def format_episode(number: int) -> str:
        """Format episode number into #001~#100 (cycling cleanly after #100)."""
        wrapped = ((number - 1) % MAX_SERIES_EPISODE) + 1
        return f"#{wrapped:03d}"

    def peek_next_episode(self, market: str) -> tuple[int, str]:
        """Preview the next episode number without incrementing the counter."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT last_episode FROM series_counter WHERE market = ?", (market,)
            ).fetchone()
            next_num = (int(row["last_episode"]) if row else 0) + 1
            return next_num, self.format_episode(next_num)

    def consume_next_episode(self, market: str) -> tuple[int, str]:
        """Atomically increment and return the next episode number (#001~#100)."""
        now = self._now_iso()
        with self._connect() as conn:
            row = conn.execute(
                "SELECT last_episode FROM series_counter WHERE market = ?", (market,)
            ).fetchone()
            next_num = (int(row["last_episode"]) if row else 0) + 1
            if row:
                conn.execute(
                    "UPDATE series_counter SET last_episode = ?, updated_at = ? WHERE market = ?",
                    (next_num, now, market),
                )
            else:
                conn.execute(
                    "INSERT INTO series_counter (market, last_episode, updated_at) VALUES (?, ?, ?)",
                    (market, next_num, now),
                )
            return next_num, self.format_episode(next_num)

    @staticmethod
    def make_dedup_key(
        market: str, origin: str, destination: str, depart_date: str, return_date: str
    ) -> str:
        return f"{market}:{origin.upper()}-{destination.upper()}:{depart_date}:{return_date}"

    @staticmethod
    def make_route_key(market: str, origin: str, destination: str) -> str:
        return f"{market}:{origin.upper()}-{destination.upper()}"

    def is_duplicate(
        self,
        market: str,
        origin: str,
        destination: str,
        depart_date: str,
        return_date: str,
        hours: int = DEDUP_HOURS,
    ) -> bool:
        """Return True if the same deal OR same route was published within the last `hours` (48h)."""
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        dedup_key = self.make_dedup_key(market, origin, destination, depart_date, return_date)
        route_key = self.make_route_key(market, origin, destination)
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT 1 FROM seen_deals
                WHERE (dedup_key = ? OR route_key = ?) AND published_at >= ?
                LIMIT 1
                """,
                (dedup_key, route_key, cutoff),
            ).fetchone()
            return row is not None

    def record_published_deal(
        self,
        *,
        market: str,
        episode_label: str,
        origin: str,
        destination: str,
        depart_date: str,
        return_date: str,
        price: int,
        baseline_price: int,
        discount_pct: float,
        airline: str,
        results: Dict[str, object],
    ) -> None:
        now = self._now_iso()
        dedup_key = self.make_dedup_key(market, origin, destination, depart_date, return_date)
        route_key = self.make_route_key(market, origin, destination)
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO seen_deals (
                    dedup_key, route_key, market, episode_label,
                    origin, destination, depart_date, return_date,
                    price, baseline_price, discount_pct, airline,
                    published_at, results_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    dedup_key,
                    route_key,
                    market,
                    episode_label,
                    origin.upper(),
                    destination.upper(),
                    depart_date,
                    return_date,
                    int(price),
                    int(baseline_price),
                    float(discount_pct),
                    airline.upper(),
                    now,
                    json.dumps(results, ensure_ascii=False),
                ),
            )

    def record_price_observations(
        self, market: str, observations: List[tuple[str, str, int]]
    ) -> None:
        if not observations:
            return
        now = self._now_iso()
        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO price_history (market, origin, destination, price, observed_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                [(market, o.upper(), d.upper(), int(p), now) for o, d, p in observations],
            )
            # Keep last 60 days of history to keep repo SQLite file compact
            cutoff = (datetime.now(timezone.utc) - timedelta(days=60)).isoformat()
            conn.execute("DELETE FROM price_history WHERE observed_at < ?", (cutoff,))

    def get_historical_median_price(
        self, market: str, origin: str, destination: str, min_samples: int = 5
    ) -> Optional[int]:
        cutoff = (datetime.now(timezone.utc) - timedelta(days=45)).isoformat()
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT price FROM price_history
                WHERE market = ? AND origin = ? AND destination = ? AND observed_at >= ?
                ORDER BY price ASC
                """,
                (market, origin.upper(), destination.upper(), cutoff),
            ).fetchall()
        if len(rows) < min_samples:
            return None
        prices = [int(r["price"]) for r in rows]
        # 65th percentile reflects typical normal fare better than raw min
        idx = min(len(prices) - 1, int(len(prices) * 0.65))
        return prices[idx]

    def is_trend_duplicate(self, market: str, trend_key: str, days: int = 14) -> bool:
        """Return True if the same trend topic was published in the last `days` days."""
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT 1 FROM seen_trends
                WHERE market = ? AND trend_key = ? AND published_at >= ?
                LIMIT 1
                """,
                (market, trend_key, cutoff),
            ).fetchone()
            return row is not None

    def record_published_trend(
        self,
        *,
        market: str,
        trend_key: str,
        title: str,
        source_url: str,
        results: Dict[str, object],
    ) -> None:
        now = self._now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO seen_trends (trend_key, market, title, source_url, published_at, results_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (trend_key, market, title, source_url, now, json.dumps(results, ensure_ascii=False)),
            )
