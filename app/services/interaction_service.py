from typing import Any
from database.db import get_connection

ALLOWED_PREFERENCE_TYPES = {
    "brand",
    "category",
    "use_case",
    "ram",
    "min_price",
    "max_price",
    "target_budget",
}

ALLOWED_FEEDBACK_TYPES = {
    "useful",
    "not_useful",
    "shortlist",
    "not_shortlist",
    "click",
}


def get_preferences(session_id: str) -> dict[str, str]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT preference_type, preference_value
            FROM user_preferences
            WHERE session_id = ?
            ORDER BY preference_type ASC
            """,
            (session_id,),
        ).fetchall()
    return {row["preference_type"]: row["preference_value"] for row in rows}


def save_preferences(session_id: str, prefs: dict[str, Any]) -> dict[str, str]:
    with get_connection() as conn:
        for pref_type, raw_val in prefs.items():
            if pref_type not in ALLOWED_PREFERENCE_TYPES:
                continue
            value = "" if raw_val is None else str(raw_val).strip()
            existing = conn.execute(
                """
                SELECT id FROM user_preferences
                WHERE session_id = ? AND preference_type = ?
                """,
                (session_id, pref_type),
            ).fetchone()

            if not value:
                if existing is not None:
                    conn.execute(
                        "DELETE FROM user_preferences WHERE id = ?",
                        (existing["id"],),
                    )
                continue

            if existing is None:
                conn.execute(
                    """
                    INSERT INTO user_preferences (session_id, preference_type, preference_value)
                    VALUES (?, ?, ?)
                    """,
                    (session_id, pref_type, value),
                )
            else:
                conn.execute(
                    """
                    UPDATE user_preferences
                    SET preference_value = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (value, existing["id"]),
                )
        conn.commit()
    return get_preferences(session_id)


def clear_preferences(session_id: str) -> int:
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM user_preferences WHERE session_id = ?",
            (session_id,),
        )
        conn.commit()
        return cursor.rowcount


def record_feedback(session_id: str, product_id: int, feedback_type: str) -> dict[str, Any] | None:
    with get_connection() as conn:
        product = conn.execute(
            "SELECT id FROM products WHERE id = ? AND is_active = 1",
            (product_id,),
        ).fetchone()
        if product is None:
            return None

        cursor = conn.execute(
            """
            INSERT INTO feedback (session_id, product_id, feedback_type)
            VALUES (?, ?, ?)
            """,
            (session_id, product_id, feedback_type),
        )
        row = conn.execute(
            """
            SELECT id, product_id, feedback_type, created_at
            FROM feedback
            WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        conn.commit()
    return dict(row)


def get_feedback_summary() -> dict[str, Any]:
    with get_connection() as conn:
        totals = conn.execute(
            """
            SELECT feedback_type, COUNT(*) AS count
            FROM feedback
            GROUP BY feedback_type
            ORDER BY count DESC
            """
        ).fetchall()

        top_products = conn.execute(
            """
            SELECT p.id, p.title, p.brand, COUNT(f.id) AS feedback_count
            FROM feedback f
            JOIN products p ON p.id = f.product_id
            WHERE f.feedback_type IN ('useful', 'shortlist')
            GROUP BY p.id
            ORDER BY feedback_count DESC
            LIMIT 10
            """
        ).fetchall()

        total_count = conn.execute("SELECT COUNT(*) FROM feedback").fetchone()[0]

    return {
        "total": total_count,
        "by_type": {row["feedback_type"]: row["count"] for row in totals},
        "top_products": [dict(row) for row in top_products],
    }
