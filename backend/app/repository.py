from __future__ import annotations

from typing import Any

from .bkt import bkt_update
from .database import get_connection, utc_now_iso


def get_or_create_topic(topic_name: str, description: str = "") -> int:
    cleaned = topic_name.strip() or "General ML"
    with get_connection() as conn:
        row = conn.execute("SELECT id FROM Topics WHERE name = ?", (cleaned,)).fetchone()
        if row:
            return int(row["id"])

        now = utc_now_iso()
        cur = conn.execute(
            "INSERT INTO Topics(name, description, created_at) VALUES (?, ?, ?)",
            (cleaned, description, now),
        )
        topic_id = int(cur.lastrowid)
        conn.execute(
            """
            INSERT INTO Mastery(topic_id, p_know, p_slip, p_guess, p_transit, updated_at)
            VALUES (?, 0.20, 0.10, 0.20, 0.15, ?)
            """,
            (topic_id, now),
        )
        return topic_id


def ensure_mastery(topic_id: int) -> None:
    with get_connection() as conn:
        row = conn.execute("SELECT topic_id FROM Mastery WHERE topic_id = ?", (topic_id,)).fetchone()
        if row:
            return
        conn.execute(
            """
            INSERT INTO Mastery(topic_id, p_know, p_slip, p_guess, p_transit, updated_at)
            VALUES (?, 0.20, 0.10, 0.20, 0.15, ?)
            """,
            (topic_id, utc_now_iso()),
        )


def get_mastery(topic_id: int) -> dict[str, float]:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT p_know, p_slip, p_guess, p_transit FROM Mastery WHERE topic_id = ?",
            (topic_id,),
        ).fetchone()
        if not row:
            ensure_mastery(topic_id)
            return get_mastery(topic_id)
        return {
            "p_know": float(row["p_know"]),
            "p_slip": float(row["p_slip"]),
            "p_guess": float(row["p_guess"]),
            "p_transit": float(row["p_transit"]),
        }


def update_mastery_from_observation(topic_id: int, correctness: float) -> float:
    params = get_mastery(topic_id)
    observation_correct = correctness >= 0.65
    next_p_know = bkt_update(
        p_know=params["p_know"],
        observation_correct=observation_correct,
        p_slip=params["p_slip"],
        p_guess=params["p_guess"],
        p_transit=params["p_transit"],
    )

    with get_connection() as conn:
        conn.execute(
            "UPDATE Mastery SET p_know = ?, updated_at = ? WHERE topic_id = ?",
            (next_p_know, utc_now_iso(), topic_id),
        )
    return next_p_know


def log_interaction(
    *,
    topic_id: int,
    mode: str,
    user_message: str,
    assistant_message: str,
    correctness: float,
) -> None:
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO Interactions(topic_id, mode, user_message, assistant_message, correctness, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (topic_id, mode, user_message, assistant_message, correctness, utc_now_iso()),
        )


def get_mastery_snapshot() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                t.id AS topic_id,
                t.name AS topic,
                m.p_know AS mastery,
                m.updated_at AS updated_at
            FROM Topics t
            LEFT JOIN Mastery m ON m.topic_id = t.id
            ORDER BY t.name ASC
            """
        ).fetchall()

    return [
        {
            "topic_id": int(row["topic_id"]),
            "topic": str(row["topic"]),
            "mastery": float(row["mastery"] if row["mastery"] is not None else 0.0),
            "updated_at": str(row["updated_at"] or ""),
        }
        for row in rows
    ]


def get_topic_name(topic_id: int) -> str:
    with get_connection() as conn:
        row = conn.execute("SELECT name FROM Topics WHERE id = ?", (topic_id,)).fetchone()
    return str(row["name"]) if row else "General ML"


def get_first_topic_name() -> str | None:
    with get_connection() as conn:
        row = conn.execute("SELECT name FROM Topics ORDER BY id ASC LIMIT 1").fetchone()
    return str(row["name"]) if row else None


def set_active_mode(mode: str) -> None:
    normalized = mode if mode in {"practice", "interview"} else "practice"
    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO AppState(key, value, updated_at)
            VALUES ('active_mode', ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (normalized, utc_now_iso()),
        )


def get_active_mode() -> str:
    with get_connection() as conn:
        row = conn.execute("SELECT value FROM AppState WHERE key = 'active_mode'").fetchone()
    value = str(row["value"]) if row else "practice"
    return value if value in {"practice", "interview"} else "practice"


def clear_interactions(mode: str = "all") -> int:
    normalized = mode if mode in {"practice", "interview"} else "all"
    with get_connection() as conn:
        if normalized == "all":
            conn.execute("DELETE FROM Interactions")
            deleted = int(conn.execute("SELECT changes()").fetchone()[0])
            set_mode = "practice"
        else:
            conn.execute("DELETE FROM Interactions WHERE mode = ?", (normalized,))
            deleted = int(conn.execute("SELECT changes()").fetchone()[0])
            set_mode = normalized
    set_active_mode(set_mode)
    return deleted


def get_recent_messages_by_mode(mode: str, limit_pairs: int = 20) -> list[dict[str, Any]]:
    normalized = mode if mode in {"practice", "interview"} else "practice"
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                i.user_message,
                i.assistant_message,
                i.correctness,
                i.created_at,
                t.name AS topic
            FROM Interactions i
            LEFT JOIN Topics t ON t.id = i.topic_id
            WHERE i.mode = ?
            ORDER BY i.id DESC
            LIMIT ?
            """,
            (normalized, max(1, limit_pairs)),
        ).fetchall()

    messages: list[dict[str, Any]] = []
    for row in reversed(rows):
        topic = str(row["topic"] or "General ML")
        created_at = str(row["created_at"] or "")

        user_content = str(row["user_message"] or "").strip()
        if user_content:
            messages.append(
                {
                    "role": "user",
                    "content": user_content,
                    "topic": topic,
                    "created_at": created_at,
                }
            )

        assistant_content = str(row["assistant_message"] or "").strip()
        if assistant_content:
            messages.append(
                {
                    "role": "assistant",
                    "content": assistant_content,
                    "topic": topic,
                    "created_at": created_at,
                    "correctness": float(row["correctness"]),
                }
            )

    return messages


def get_all_interactions() -> list[dict[str, Any]]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT
                i.id,
                i.mode,
                i.user_message,
                i.assistant_message,
                i.correctness,
                i.created_at,
                t.name AS topic
            FROM Interactions i
            LEFT JOIN Topics t ON t.id = i.topic_id
            ORDER BY i.id ASC
            """
        ).fetchall()

    return [
        {
            "id": int(row["id"]),
            "mode": str(row["mode"]),
            "topic": str(row["topic"] or "General ML"),
            "user_message": str(row["user_message"] or ""),
            "assistant_message": str(row["assistant_message"] or ""),
            "correctness": float(row["correctness"]),
            "created_at": str(row["created_at"] or ""),
        }
        for row in rows
    ]


def get_conversation_dump() -> dict[str, Any]:
    interactions = get_all_interactions()
    return {
        "generated_at": utc_now_iso(),
        "active_mode": get_active_mode(),
        "total_turns": len(interactions),
        "turns": interactions,
        "mastery": get_mastery_snapshot(),
    }


def format_conversation_dump_markdown(dump: dict[str, Any]) -> str:
    lines: list[str] = [
        "# ML Tutor Conversation Dump",
        "",
        f"- Generated At (UTC): {dump['generated_at']}",
        f"- Active Mode: {dump['active_mode']}",
        f"- Total Turns: {dump['total_turns']}",
        "",
        "## Mastery Snapshot",
        "",
    ]

    mastery_items = dump.get("mastery", [])
    if mastery_items:
        lines.append("| Topic | Mastery | Updated At |")
        lines.append("|---|---:|---|")
        for item in mastery_items:
            mastery_pct = float(item.get("mastery", 0.0)) * 100.0
            topic = str(item.get("topic", "General ML")).replace("|", "\\|")
            updated_at = str(item.get("updated_at", ""))
            lines.append(f"| {topic} | {mastery_pct:.2f}% | {updated_at} |")
    else:
        lines.append("_No mastery data._")

    lines.extend(["", "## Conversation Turns", ""])
    turns = dump.get("turns", [])
    if not turns:
        lines.append("_No conversation turns found._")
    else:
        for turn in turns:
            turn_id = int(turn.get("id", 0))
            mode = str(turn.get("mode", "practice"))
            topic = str(turn.get("topic", "General ML"))
            created_at = str(turn.get("created_at", ""))
            correctness = float(turn.get("correctness", 0.0))
            user_message = str(turn.get("user_message", "")).strip()
            assistant_message = str(turn.get("assistant_message", "")).strip()

            lines.extend(
                [
                    f"### Turn {turn_id}",
                    f"- Time (UTC): {created_at}",
                    f"- Mode: {mode}",
                    f"- Topic: {topic}",
                    f"- Correctness: {correctness:.3f}",
                    "",
                    "**User**",
                    user_message if user_message else "_(empty)_",
                    "",
                    "**Assistant**",
                    assistant_message if assistant_message else "_(empty)_",
                    "",
                ]
            )

    return "\n".join(lines).strip() + "\n"
