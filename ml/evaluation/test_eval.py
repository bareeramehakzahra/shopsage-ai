import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.recommendation.recommender import ShopSageRecommender

CSV_PATH = str(ROOT_DIR / "data" / "processed" / "shopsage_products_clean.csv")

TEST_QUERIES = [
    "laptop under 800 euros",
    "gaming laptop under 1500 euros with 16gb ram",
    "Dell ultrabook with SSD storage",
    "windows 10 laptop with full hd display",
    "laptop with fingerprint sensor and backlit keyboard",
    "can you place an order and pay with my credit card",
    "intel core i7 laptop with nvidia graphics",
    "Apple gaming laptop under 500 euros",
]


def format_response(response: dict) -> str:
    lines = [
        f"\nQuery (raw):        {response['raw_query']}",
        f"Query (normalized): {response['normalized_query']}",
        f"Method:             {response['method']}",
    ]
    if response["filters_applied"]:
        lines.append(f"Filters applied:    {', '.join(response['filters_applied'])}")
    lines.append(f"Message:            {response['message']}")

    if response["results"]:
        for i, r in enumerate(response["results"], 1):
            lines.append(
                f"\n  {i}. [{r['product_id']}] {r['title']}\n"
                f"     Price: {r['price']} {r['currency']}  |  Score: {r['score']}\n"
                f"     Reason: {r['explanation']}"
            )
    elif "fallback_options" in response:
        lines.append("\n  Closest available options (fallback):")
        for i, r in enumerate(response["fallback_options"], 1):
            lines.append(f"  {i}. [{r['product_id']}] {r['title']} - {r['price']} {r['currency']}")

    return "\n".join(lines)


def run():
    rec = ShopSageRecommender(CSV_PATH)

    for i, q in enumerate(TEST_QUERIES, 1):
        print("\n" + "#" * 70)
        print(f"# TEST {i}: {q}")
        print("#" * 70)

        result = rec.compare_methods(q, top_k=3)

        print("\n--- BASELINE (keyword) ---")
        print(format_response(result["baseline"]))

        print("\n--- ML (TF-IDF + cosine similarity) ---")
        print(format_response(result["tfidf"]))


if __name__ == "__main__":
    run()
