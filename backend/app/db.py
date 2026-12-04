"""SQLite 저장소. 메시지 원문과 이미지는 저장하지 않는다."""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import config
from .schemas import Alert, AnalysisResult, Consent, Guardian, RiskLevel, User

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    -- 문자·메신저 자동 확인(모니터링) 동의. 처음에는 꺼져 있다.
    monitoring_enabled INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS guardians (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    alerts_enabled INTEGER NOT NULL DEFAULT 0,
    consent_risk_types TEXT
);
CREATE TABLE IF NOT EXISTS analyses (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id),
    risk_level TEXT NOT NULL,
    risk_types TEXT NOT NULL,
    detected_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY,
    guardian_id INTEGER NOT NULL REFERENCES guardians(id),
    risk_type TEXT,
    risk_level TEXT NOT NULL,
    detected_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_alerts_guardian ON alerts(guardian_id, id);
"""

GUARDIAN_SELECT = """
SELECT g.*, u.name AS parent_name, u.phone AS parent_phone
FROM guardians g JOIN users u ON u.id = g.user_id
"""


@contextmanager
def connect():
    conn = sqlite3.connect(config.DATABASE_PATH, timeout=5)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def init_db() -> None:
    Path(config.DATABASE_PATH).parent.mkdir(parents=True, exist_ok=True)
    seed = json.loads((config.DATA_DIR / "seed_family.json").read_text(encoding="utf-8"))
    with connect() as conn:
        conn.executescript(SCHEMA)
        _add_monitoring_column(conn, seed["users"])
        # 이미 있으면 건드리지 않는다. 서버를 다시 켜도 동의 철회가 유지되어야 한다.
        conn.executemany(
            "INSERT OR IGNORE INTO users (id, name, phone, monitoring_enabled)"
            " VALUES (:id, :name, :phone, :monitoring_enabled)",
            seed["users"],
        )
        conn.executemany(
            "INSERT OR IGNORE INTO guardians (id, user_id, name, phone, alerts_enabled)"
            " VALUES (:id, :user_id, :name, :phone, :alerts_enabled)",
            seed["guardians"],
        )


def _add_monitoring_column(conn: sqlite3.Connection, seed_users: list[dict]) -> None:
    """모니터링 동의가 생기기 전에 만든 DB 파일에 칸을 추가한다."""
    columns = [r["name"] for r in conn.execute("PRAGMA table_info(users)")]
    if "monitoring_enabled" in columns:
        return
    conn.execute("ALTER TABLE users ADD COLUMN monitoring_enabled INTEGER NOT NULL DEFAULT 0")
    conn.executemany(
        "UPDATE users SET monitoring_enabled = :monitoring_enabled WHERE id = :id", seed_users
    )


def user_exists(user_id: int) -> bool:
    return get_user(user_id) is not None


def get_user(user_id: int) -> User | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
    if row is None:
        return None
    return User(
        id=row["id"],
        name=row["name"],
        phone=row["phone"],
        monitoring_enabled=bool(row["monitoring_enabled"]),
    )


def set_monitoring(user_id: int, enabled: bool) -> None:
    with connect() as conn:
        conn.execute("UPDATE users SET monitoring_enabled = ? WHERE id = ?", (int(enabled), user_id))


def _consent(row: sqlite3.Row) -> Consent:
    raw = row["consent_risk_types"]
    return Consent(
        alerts_enabled=bool(row["alerts_enabled"]),
        risk_types=json.loads(raw) if raw is not None else None,
    )


def _guardian(row: sqlite3.Row) -> Guardian:
    fields = ("id", "user_id", "name", "phone", "parent_name", "parent_phone")
    return Guardian(**{f: row[f] for f in fields}, consent=_consent(row))


def get_guardian(guardian_id: int) -> Guardian | None:
    with connect() as conn:
        row = conn.execute(GUARDIAN_SELECT + "WHERE g.id = ?", (guardian_id,)).fetchone()
    return _guardian(row) if row else None


def list_guardians(user_id: int) -> list[Guardian]:
    with connect() as conn:
        rows = conn.execute(GUARDIAN_SELECT + "WHERE g.user_id = ? ORDER BY g.id", (user_id,)).fetchall()
    return [_guardian(r) for r in rows]


def create_guardian(user_id: int, name: str, phone: str) -> Guardian:
    with connect() as conn:
        new_id = conn.execute(
            "INSERT INTO guardians (user_id, name, phone) VALUES (?, ?, ?)", (user_id, name, phone)
        ).lastrowid
    return get_guardian(new_id)


def set_consent(guardian_id: int, consent: Consent) -> None:
    types = None if consent.risk_types is None else json.dumps([t.value for t in consent.risk_types])
    with connect() as conn:
        conn.execute(
            "UPDATE guardians SET alerts_enabled = ?, consent_risk_types = ? WHERE id = ?",
            (int(consent.alerts_enabled), types, guardian_id),
        )


def record_result(user_id: int, result: AnalysisResult) -> int:
    """결과를 저장하고, 고위험이면 동의한 보호자에게 알림을 만든다. 만든 알림 수를 돌려준다."""
    detected_at = result.detected_at.isoformat()
    types = list(dict.fromkeys(r.type for r in result.reasons))
    created = 0
    with connect() as conn:
        conn.execute(
            "INSERT INTO analyses (user_id, risk_level, risk_types, detected_at) VALUES (?, ?, ?, ?)",
            (user_id, result.risk_level.value, json.dumps([t.value for t in types]), detected_at),
        )
        if result.risk_level is not RiskLevel.HIGH:
            return 0
        for row in conn.execute(
            "SELECT * FROM guardians WHERE user_id = ? AND alerts_enabled = 1", (user_id,)
        ).fetchall():
            allowed = _consent(row).risk_types
            if allowed is None:
                risk_type = types[0] if types else None
            else:
                # 동의하지 않은 유형은 알림에 드러내지 않는다.
                risk_type = next((t for t in types if t in allowed), None)
                if risk_type is None:
                    continue
            conn.execute(
                "INSERT INTO alerts (guardian_id, risk_type, risk_level, detected_at) VALUES (?, ?, ?, ?)",
                (row["id"], risk_type.value if risk_type else None, result.risk_level.value, detected_at),
            )
            created += 1
    return created


def list_alerts(guardian_id: int, limit: int = 20) -> list[Alert]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT risk_type, risk_level, detected_at FROM alerts"
            " WHERE guardian_id = ? ORDER BY id DESC LIMIT ?",
            (guardian_id, limit),
        ).fetchall()
    return [
        Alert(
            risk_type=r["risk_type"],
            risk_level=r["risk_level"],
            detected_at=datetime.fromisoformat(r["detected_at"]),
        )
        for r in rows
    ]
