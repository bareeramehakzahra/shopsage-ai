from typing import Any
from database.db import get_connection
from ml.sentiment.aspect_analyzer import summarize_aspects
from ml.sentiment.sentiment_model import MIN_CONFIDENCE_THRESHOLD, rating_to_sentiment

MIN_REVIEWS_FOR_SUMMARY = 3


def get_review_summary(product_id: int | None = None) -> dict[str, Any]:
    """Build live review sentiment and aspect summaries from SQLite reviews."""
    conditions = ["p.is_active = 1"]
    params: list[Any] = []
    product_title: str | None = None

    if product_id is not None:
        conditions.append("r.product_id = ?")
        params.append(product_id)

    where_clause = " AND ".join(conditions)

    with get_connection() as conn:
        if product_id is not None:
            p_row = conn.execute(
                "SELECT id, title FROM products WHERE id = ? AND is_active = 1",
                (product_id,),
            ).fetchone()
            if p_row is not None:
                product_title = p_row["title"]

        rows = conn.execute(
            f"""
            SELECT
                r.id,
                r.product_id,
                p.title AS product_title,
                r.review_text,
                r.rating,
                r.source,
                r.created_at,
                rp.sentiment,
                rp.confidence
            FROM reviews r
            JOIN products p ON p.id = r.product_id
            LEFT JOIN review_predictions rp ON rp.review_id = r.id
            WHERE {where_clause}
            ORDER BY r.id DESC
            """,
            params,
        ).fetchall()

    reviews: list[dict[str, Any]] = []
    sentiment_counts = {"positive": 0, "neutral": 0, "negative": 0}
    low_confidence_count = 0
    ratings: list[float] = []
    sources: set[str] = set()

    for row in rows:
        item = dict(row)
        sentiment = (item.get("sentiment") or "").lower()
        if sentiment not in sentiment_counts:
            sentiment = rating_to_sentiment(float(item["rating"]))
            item["sentiment"] = sentiment

        confidence = item.get("confidence")
        is_low_conf = confidence is not None and float(confidence) < MIN_CONFIDENCE_THRESHOLD
        if is_low_conf:
            low_confidence_count += 1

        item["is_low_confidence"] = is_low_conf
        sentiment_counts[sentiment] += 1
        ratings.append(float(item["rating"]))
        if item.get("source"):
            sources.add(str(item["source"]))
        reviews.append(item)

    review_count = len(reviews)
    avg_rating = round(sum(ratings) / review_count, 2) if review_count > 0 else None
    has_sufficient_data = review_count >= MIN_REVIEWS_FOR_SUMMARY

    if review_count == 0:
        sentiment_percentages = {"positive": 0, "neutral": 0, "negative": 0}
        uncertainty_message = (
            "No customer reviews are available yet. Review summaries and sentiment scores "
            "are not shown until verified reviews are imported."
        )
    elif not has_sufficient_data:
        sentiment_percentages = {
            k: round((v / review_count) * 100) for k, v in sentiment_counts.items()
        }
        uncertainty_message = (
            f"Limited evidence: only {review_count} review(s) available (minimum {MIN_REVIEWS_FOR_SUMMARY} "
            "recommended for a reliable summary). Treat these figures cautiously."
        )
    elif low_confidence_count > 0:
        sentiment_percentages = {
            k: round((v / review_count) * 100) for k, v in sentiment_counts.items()
        }
        uncertainty_message = (
            f"{low_confidence_count} of {review_count} review prediction(s) have low model "
            f"confidence (< {int(MIN_CONFIDENCE_THRESHOLD * 100)}%)."
        )
    else:
        sentiment_percentages = {
            k: round((v / review_count) * 100) for k, v in sentiment_counts.items()
        }
        uncertainty_message = ""

    aspects = summarize_aspects(reviews, min_evidence=MIN_REVIEWS_FOR_SUMMARY) if review_count > 0 else []

    excerpts: list[dict[str, Any]] = []
    if review_count > 0:
        seen_ids: set[int] = set()
        for target_sentiment in ("positive", "neutral", "negative"):
            match = next((r for r in reviews if r["sentiment"] == target_sentiment), None)
            if match and match["id"] not in seen_ids:
                excerpts.append(match)
                seen_ids.add(match["id"])
        for rev in reviews:
            if len(excerpts) >= 3:
                break
            if rev["id"] not in seen_ids:
                excerpts.append(rev)
                seen_ids.add(rev["id"])

    return {
        "product_id": product_id,
        "product_title": product_title,
        "review_count": review_count,
        "min_reviews_required": MIN_REVIEWS_FOR_SUMMARY,
        "has_sufficient_data": has_sufficient_data,
        "has_synthetic_data": any("synthetic" in s.lower() for s in sources),
        "avg_rating": avg_rating,
        "low_confidence_count": low_confidence_count,
        "uncertainty_message": uncertainty_message,
        "data_sources": sorted(sources),
        "sentiment_counts": sentiment_counts,
        "sentiment_percentages": sentiment_percentages,
        "aspects": aspects,
        "excerpts": excerpts,
    }


def list_reviewed_products() -> list[dict[str, Any]]:
    """Return active products that currently have at least one stored review."""
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT p.id, p.title, COUNT(r.id) AS review_count
            FROM products p
            JOIN reviews r ON r.product_id = p.id
            WHERE p.is_active = 1
            GROUP BY p.id
            ORDER BY review_count DESC, p.title ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]
