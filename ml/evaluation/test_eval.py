import json
import math
import re
import sys
import time
from pathlib import Path
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.recommendation.recommender import ShopSageRecommender

CSV_PATH = str(ROOT_DIR / "data" / "processed" / "shopsage_products_clean.csv")
RESULTS_JSON_PATH = Path(__file__).resolve().parent / "eval_results.json"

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


def _ram_gb(val: str) -> int:
    m = re.match(r"(\d+)", str(val))
    return int(m.group(1)) if m else 0


def _weight_kg(val: str) -> float:
    m = re.match(r"([\d.]+)", str(val))
    return float(m.group(1)) if m else 999.0


def build_relevance_benchmark(df: pd.DataFrame) -> list[dict]:
    """Derive objective ground-truth product IDs per query from explicit catalog rules."""
    specs = [
        (
            "Q01",
            "laptop under 500 euros",
            "price <= 500 EUR",
            lambda r: float(r["price"]) <= 500.0,
        ),
        (
            "Q02",
            "gaming laptop under 1500 euros with 16gb ram",
            "category=Gaming, price<=1500, RAM>=16GB",
            lambda r: r["category"].lower() == "gaming" and float(r["price"]) <= 1500.0 and _ram_gb(r["ram"]) >= 16,
        ),
        (
            "Q03",
            "Dell ultrabook with SSD storage",
            "brand=Dell, category=Ultrabook, SSD in storage",
            lambda r: r["brand"].lower() == "dell" and r["category"].lower() == "ultrabook" and "ssd" in r["storage"].lower(),
        ),
        (
            "Q04",
            "windows 10 laptop with full hd display",
            "OS=Windows 10, Full HD in resolution",
            lambda r: r["os"].lower() == "windows 10" and "full hd" in r["screen_resolution"].lower(),
        ),
        (
            "Q05",
            "intel core i7 laptop with nvidia graphics",
            "Core i7 in CPU, Nvidia in GPU",
            lambda r: "core i7" in r["cpu"].lower() and "nvidia" in r["gpu"].lower(),
        ),
        (
            "Q06",
            "lightweight laptop under 1.3 kg with 8gb ram",
            "weight <= 1.3kg, RAM >= 8GB",
            lambda r: _weight_kg(r["weight"]) <= 1.3 and _ram_gb(r["ram"]) >= 8,
        ),
        (
            "Q07",
            "Apple MacBook with Retina display",
            "brand=Apple, Retina in resolution",
            lambda r: r["brand"].lower() == "apple" and "retina" in r["screen_resolution"].lower(),
        ),
        (
            "Q08",
            "Linux notebook under 800 euros",
            "OS=Linux, category=Notebook, price<=800",
            lambda r: r["os"].lower() == "linux" and r["category"].lower() == "notebook" and float(r["price"]) <= 800.0,
        ),
        (
            "Q09",
            "2 in 1 convertible touchscreen laptop with 16gb ram",
            "category=2 in 1 Convertible, Touchscreen, RAM>=16GB",
            lambda r: r["category"].lower() == "2 in 1 convertible" and "touchscreen" in r["screen_resolution"].lower() and _ram_gb(r["ram"]) >= 16,
        ),
        (
            "Q10",
            "workstation with nvidia quadro graphics",
            "category=Workstation, Quadro in GPU",
            lambda r: r["category"].lower() == "workstation" and "quadro" in r["gpu"].lower(),
        ),
    ]

    benchmark = []
    for qid, query, rule_desc, pred in specs:
        relevant_ids = {
            row["product_id"]
            for _, row in df.iterrows()
            if pred(row)
        }
        benchmark.append({
            "id": qid,
            "query": query,
            "rule": rule_desc,
            "relevant_ids": sorted(relevant_ids),
        })
    return benchmark


def precision_at_k(predicted: list[str], relevant: set[str], k: int) -> float:
    top = predicted[:k]
    if not top:
        return 0.0
    hits = sum(1 for pid in top if pid in relevant)
    return hits / k


def recall_at_k(predicted: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    top = predicted[:k]
    hits = sum(1 for pid in top if pid in relevant)
    return hits / len(relevant)


def average_precision_at_k(predicted: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    hits = 0
    sum_prec = 0.0
    for idx, pid in enumerate(predicted[:k], start=1):
        if pid in relevant:
            hits += 1
            sum_prec += hits / idx
    denom = min(len(relevant), k)
    return sum_prec / denom if denom > 0 else 0.0


def ndcg_at_k(predicted: list[str], relevant: set[str], k: int) -> float:
    if not relevant:
        return 0.0
    dcg = 0.0
    for idx, pid in enumerate(predicted[:k], start=1):
        if pid in relevant:
            dcg += 1.0 / math.log2(idx + 1)
    ideal_hits = min(len(relevant), k)
    idcg = sum(1.0 / math.log2(idx + 1) for idx in range(1, ideal_hits + 1))
    return dcg / idcg if idcg > 0 else 0.0


def evaluate_recommender(csv_path: str = CSV_PATH, save_json: bool = True) -> dict:
    rec = ShopSageRecommender(csv_path)
    benchmark = build_relevance_benchmark(rec.df)

    summary = {}
    for method in ("baseline", "tfidf"):
        per_query = []
        latencies_ms = []
        for item in benchmark:
            relevant = set(item["relevant_ids"])
            t0 = time.perf_counter()
            resp = rec.recommend(item["query"], top_k=5, method=method)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            latencies_ms.append(elapsed_ms)

            preds = [r["product_id"] for r in resp["results"]]
            per_query.append({
                "id": item["id"],
                "query": item["query"],
                "relevant_count": len(relevant),
                "returned_count": len(preds),
                "p_at_3": round(precision_at_k(preds, relevant, 3), 4),
                "r_at_3": round(recall_at_k(preds, relevant, 3), 4),
                "p_at_5": round(precision_at_k(preds, relevant, 5), 4),
                "r_at_5": round(recall_at_k(preds, relevant, 5), 4),
                "map_at_5": round(average_precision_at_k(preds, relevant, 5), 4),
                "ndcg_at_5": round(ndcg_at_k(preds, relevant, 5), 4),
                "latency_ms": round(elapsed_ms, 2),
            })

        n = len(per_query)
        summary[method] = {
            "queries": n,
            "precision_at_3": round(sum(q["p_at_3"] for q in per_query) / n, 4),
            "recall_at_3": round(sum(q["r_at_3"] for q in per_query) / n, 4),
            "precision_at_5": round(sum(q["p_at_5"] for q in per_query) / n, 4),
            "recall_at_5": round(sum(q["r_at_5"] for q in per_query) / n, 4),
            "map_at_5": round(sum(q["map_at_5"] for q in per_query) / n, 4),
            "ndcg_at_5": round(sum(q["ndcg_at_5"] for q in per_query) / n, 4),
            "avg_latency_ms": round(sum(latencies_ms) / n, 2),
            "per_query": per_query,
        }

    edge_checks = []
    for edge_q in (
        "can you place an order and pay with my credit card",
        "Apple gaming laptop under 500 euros",
    ):
        resp = rec.recommend(edge_q, top_k=3, method="tfidf")
        edge_checks.append({
            "query": edge_q,
            "results_count": len(resp["results"]),
            "fallback_count": len(resp.get("fallback_options", [])),
            "message": resp["message"],
        })

    output = {
        "catalog_size": len(rec.df),
        "benchmark_queries": len(benchmark),
        "methods": summary,
        "edge_checks": edge_checks,
    }
    if save_json:
        RESULTS_JSON_PATH.write_text(json.dumps(output, indent=2), encoding="utf-8")
    return output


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
    results = evaluate_recommender(CSV_PATH, save_json=True)
    print(f"Evaluated {results['benchmark_queries']} benchmark queries on {results['catalog_size']} laptops:")
    for method_name, stats in results["methods"].items():
        print(
            f"\n[{method_name.upper()}] "
            f"P@3={stats['precision_at_3']:.4f} | R@3={stats['recall_at_3']:.4f} | "
            f"P@5={stats['precision_at_5']:.4f} | R@5={stats['recall_at_5']:.4f} | "
            f"MAP@5={stats['map_at_5']:.4f} | NDCG@5={stats['ndcg_at_5']:.4f} | "
            f"Avg Latency={stats['avg_latency_ms']} ms"
        )
        for q in stats["per_query"]:
            print(
                f"  {q['id']} (rel={q['relevant_count']:2d}, ret={q['returned_count']}): "
                f"P@5={q['p_at_5']:.2f} R@5={q['r_at_5']:.2f} NDCG@5={q['ndcg_at_5']:.2f} | {q['query']}"
            )

    print("\nEdge / Out-of-Scope Checks (TF-IDF):")
    for ec in results["edge_checks"]:
        print(f"  - '{ec['query']}' -> results={ec['results_count']}, fallbacks={ec['fallback_count']} | {ec['message']}")


if __name__ == "__main__":
    run()
