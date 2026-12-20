import csv
import random
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

PRODUCTS_CSV = ROOT_DIR / "data" / "processed" / "shopsage_products_clean.csv"
OUTPUT_CSV = ROOT_DIR / "data" / "processed" / "shopsage_reviews_synthetic.csv"

POSITIVE_OPENERS = [
    "Very happy with this {brand} {category}:",
    "Great everyday value on this {brand} machine:",
    "Really impressed after two weeks with this {category}:",
    "Solid pick for the price —",
    "Works reliably right out of the box:",
]

POSITIVE_ASPECTS = [
    "smooth performance during heavy multitasking and fast boot times.",
    "crisp screen display with bright IPS colours and clear text.",
    "dependable battery backup that easily lasts through lectures and travel.",
    "sturdy keyboard build quality and lightweight feel in a backpack.",
    "snappy processor speed with cool, quiet fan behaviour.",
    "vibrant full HD display and comfortable trackpad for long work sessions.",
]

NEUTRAL_OPENERS = [
    "Decent {brand} {category} overall, though",
    "Mixed experience so far:",
    "Fair for basic tasks, however",
    "Reasonable mid-range laptop —",
    "Meets basic expectations, yet",
]

NEUTRAL_ASPECTS = [
    "performance is fine for documents, while battery backup is only average.",
    "the screen display looks acceptable indoors, though brightness is modest.",
    "build quality feels okay for plastic, and processor speed is adequate.",
    "keyboard comfort is good, while charger speed and battery life are ordinary.",
    "multitasking works smoothly enough, though the fan gets noticeable under load.",
]

NEGATIVE_OPENERS = [
    "Disappointed with this {brand} {category}:",
    "Cannot recommend at this price —",
    "Returned after a few days because",
    "Frustrating experience:",
    "Expected much better reliability, but",
]

NEGATIVE_ASPECTS = [
    "slow laggy performance and frequent freeze issues when opening multiple tabs.",
    "weak battery drain that forces you to carry the charger everywhere.",
    "dim washed-out screen display with noticeable glare and dull colours.",
    "flimsy plastic build quality, loud fan noise, and uncomfortable heat.",
    "sluggish CPU speed and poor battery power management.",
]


def generate_synthetic_reviews(
    products_csv: Path = PRODUCTS_CSV,
    output_csv: Path = OUTPUT_CSV,
    seed: int = 42,
) -> int:
    """Generate reproducible, explicitly labelled synthetic reviews for demo/testing."""
    rng = random.Random(seed)

    with products_csv.open("r", encoding="utf-8-sig", newline="") as f:
        products = list(csv.DictReader(f))

    # Give 30 laptops 3-4 reviews (sufficient evidence) and 5 laptops 1-2 reviews (low evidence)
    selected_sufficient = products[:30]
    selected_low_evidence = products[30:35]

    rows: list[list[str]] = []

    def add_review(prod: dict[str, str], sentiment_choice: str) -> None:
        brand = prod.get("brand") or "Laptop"
        category = (prod.get("category") or "notebook").lower()

        if sentiment_choice == "positive":
            opener = rng.choice(POSITIVE_OPENERS).format(brand=brand, category=category)
            aspect = rng.choice(POSITIVE_ASPECTS)
            rating = rng.choice(["4.0", "4.5", "5.0"])
        elif sentiment_choice == "neutral":
            opener = rng.choice(NEUTRAL_OPENERS).format(brand=brand, category=category)
            aspect = rng.choice(NEUTRAL_ASPECTS)
            rating = "3.0"
        else:
            opener = rng.choice(NEGATIVE_OPENERS).format(brand=brand, category=category)
            aspect = rng.choice(NEGATIVE_ASPECTS)
            rating = rng.choice(["1.0", "1.5", "2.0"])

        text = f"{opener} {aspect}"
        rows.append([
            prod["product_id"],
            text,
            rating,
            "synthetic_demo",
        ])

    for prod in selected_sufficient:
        count = rng.choice([3, 4])
        choices = rng.choices(
            ["positive", "neutral", "negative"],
            weights=[0.55, 0.25, 0.20],
            k=count,
        )
        for choice in choices:
            add_review(prod, choice)

    for prod in selected_low_evidence:
        count = rng.choice([1, 2])
        for choice in rng.choices(["positive", "neutral", "negative"], k=count):
            add_review(prod, choice)

    output_csv.parent.mkdir(parents=True, exist_ok=True)
    with output_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["product_id", "review_text", "rating", "source"])
        writer.writerows(rows)

    return len(rows)


if __name__ == "__main__":
    total = generate_synthetic_reviews()
    print(f"Generated {total} labelled synthetic reviews at {OUTPUT_CSV}")
