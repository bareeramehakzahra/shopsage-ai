from typing import Any

ASPECT_KEYWORDS: dict[str, dict[str, Any]] = {
    "performance": {
        "label": "Performance",
        "subtitle": "Speed, processor responsiveness, and multitasking",
        "keywords": ("fast", "speed", "smooth", "lag", "slow", "multitask", "cpu", "processor", "ram", "boot", "snappy", "responsive", "freeze"),
    },
    "display": {
        "label": "Display",
        "subtitle": "Screen clarity, brightness, and colour quality",
        "keywords": ("screen", "display", "bright", "brightness", "resolution", "hd", "4k", "colour", "color", "glare", "ips", "dim"),
    },
    "battery": {
        "label": "Battery",
        "subtitle": "Battery life and charging experience",
        "keywords": ("battery", "charge", "charging", "charger", "hours", "drain", "power", "backup"),
    },
    "build_quality": {
        "label": "Build Quality",
        "subtitle": "Materials, keyboard, weight, and durability",
        "keywords": ("build", "keyboard", "trackpad", "hinge", "weight", "lightweight", "heavy", "plastic", "aluminum", "aluminium", "sturdy", "durable", "port", "fan", "heat", "loud"),
    },
}


def detect_aspects(review_text: str) -> list[str]:
    """Return aspect keys mentioned in a review using transparent keyword matching."""
    text = (review_text or "").lower()
    matched = []
    for key, meta in ASPECT_KEYWORDS.items():
        if any(word in text for word in meta["keywords"]):
            matched.append(key)
    return matched


def summarize_aspects(reviews: list[dict[str, Any]], min_evidence: int = 3) -> list[dict[str, Any]]:
    """Aggregate aspect counts, positive percentages, and evidence excerpts from reviews."""
    buckets: dict[str, list[dict[str, Any]]] = {key: [] for key in ASPECT_KEYWORDS}

    for rev in reviews:
        for aspect_key in detect_aspects(rev.get("review_text", "")):
            buckets[aspect_key].append(rev)

    summaries: list[dict[str, Any]] = []
    for idx, (key, meta) in enumerate(ASPECT_KEYWORDS.items(), start=1):
        items = buckets[key]
        count = len(items)
        pos_count = sum(1 for r in items if r.get("sentiment") == "positive")
        positive_pct = round((pos_count / count) * 100) if count > 0 else None

        excerpts = [
            {
                "text": r["review_text"][:220],
                "sentiment": r.get("sentiment") or "unclassified",
                "rating": r.get("rating"),
                "source": r.get("source") or "Local dataset",
            }
            for r in items[:2]
        ]

        summaries.append({
            "index": f"0{idx}",
            "key": key,
            "label": meta["label"],
            "subtitle": meta["subtitle"],
            "mention_count": count,
            "positive_pct": positive_pct,
            "has_sufficient_evidence": count >= min_evidence,
            "excerpts": excerpts,
        })

    return summaries
