import re
import string
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.metrics.pairwise import cosine_similarity

STOPWORDS = set(ENGLISH_STOP_WORDS) | {
    "laptop", "laptops", "please", "want", "need", "looking", "show", "give",
    "me", "find", "recommend", "suggest", "good", "best",
}

MIN_TFIDF_SCORE = 0.08

RAM_PATTERN = re.compile(r"(\d+)\s*gb\s*ram|\bram\s*(\d+)\s*gb|(\d+)\s*gb\b")
BUDGET_PATTERNS = [
    re.compile(r"under\s*(?:eur|€|\$|rs\.?)?\s*(\d+[,.]?\d*)"),
    re.compile(r"below\s*(?:eur|€|\$|rs\.?)?\s*(\d+[,.]?\d*)"),
    re.compile(r"less than\s*(?:eur|€|\$|rs\.?)?\s*(\d+[,.]?\d*)"),
    re.compile(r"max(?:imum)?\s*(?:budget|price)?\s*(?:of)?\s*(?:eur|€|\$|rs\.?)?\s*(\d+[,.]?\d*)"),
    re.compile(r"budget\s*(?:of|is|:)?\s*(?:eur|€|\$|rs\.?)?\s*(\d+[,.]?\d*)"),
    re.compile(r"(?:eur|€|\$|rs\.?)\s*(\d+[,.]?\d*)"),
]


def normalize_query(raw_query: str) -> str:
    if raw_query is None:
        return ""

    text = raw_query.lower().strip()
    text = re.sub(r"\s+", " ", text)

    keep = ".+-"
    remove_chars = "".join(c for c in string.punctuation if c not in keep)
    text = text.translate(str.maketrans("", "", remove_chars))
    return re.sub(r"\s+", " ", text).strip()


def extract_budget(norm_query: str):
    for pat in BUDGET_PATTERNS:
        m = pat.search(norm_query)
        if m:
            num = m.group(1).replace(",", "")
            try:
                return float(num)
            except ValueError:
                continue
    return None


def extract_ram_gb(norm_query: str):
    m = RAM_PATTERN.search(norm_query)
    if m:
        for g in m.groups():
            if g:
                return int(g)
    return None


class ShopSageRecommender:
    def __init__(self, csv_path: str | None = None, df: pd.DataFrame | None = None):
        if df is not None:
            self.df = df.copy().fillna("")
        elif csv_path is not None:
            self.df = pd.read_csv(csv_path).fillna("")
        else:
            raise ValueError("Either csv_path or df must be provided")

        if not self.df.empty and "price" in self.df.columns:
            self.df["price"] = pd.to_numeric(self.df["price"], errors="coerce").fillna(0.0)

        self._build_vocab()
        self._build_search_text()
        self._build_tfidf()

    def _build_vocab(self):
        if self.df.empty:
            self.known_brands = []
            self.known_categories = []
            self.known_os = []
            return
        self.known_brands = sorted(set(self.df["brand"].astype(str).str.lower()))
        self.known_categories = sorted(set(self.df["category"].astype(str).str.lower()))
        self.known_os = sorted(set(self.df["os"].astype(str).str.lower()))

    def _build_search_text(self):
        if self.df.empty:
            self.df["search_text"] = pd.Series(dtype=str)
            return
        cols = [
            "title", "brand", "category", "cpu", "gpu", "ram",
            "storage", "os", "screen_resolution", "description",
        ]

        def row_to_text(row):
            parts = [str(row[c]) for c in cols if c in row]
            return normalize_query(" ".join(parts))

        self.df["search_text"] = self.df.apply(row_to_text, axis=1)

    def _build_tfidf(self):
        if self.df.empty:
            self.vectorizer = None
            self.tfidf_matrix = None
            return
        self.vectorizer = TfidfVectorizer(stop_words="english")
        self.tfidf_matrix = self.vectorizer.fit_transform(self.df["search_text"])

    def _detect_filters(self, norm_query: str):
        filters = {
            "budget": extract_budget(norm_query),
            "ram_gb": extract_ram_gb(norm_query),
            "brand": None,
            "category": None,
            "os": None,
        }

        for b in self.known_brands:
            if b and b in norm_query:
                filters["brand"] = b
                break

        for c in self.known_categories:
            if c and c in norm_query:
                filters["category"] = c
                break

        for o in self.known_os:
            if o and o in norm_query:
                filters["os"] = o
                break

        return filters

    def _apply_hard_filters(self, df, filters):
        notes = []
        out = df.copy()
        if out.empty:
            return out, notes

        if filters["budget"] is not None:
            out = out[out["price"] <= filters["budget"]]
            notes.append(f"price <= {filters['budget']:.0f} EUR")

        if filters["brand"]:
            out = out[out["brand"].str.lower() == filters["brand"]]
            notes.append(f"brand = {filters['brand'].title()}")

        if filters["category"]:
            out = out[out["category"].str.lower() == filters["category"]]
            notes.append(f"category = {filters['category'].title()}")

        if filters["os"]:
            out = out[out["os"].str.lower() == filters["os"]]
            notes.append(f"OS = {filters['os'].title()}")

        if filters["ram_gb"] is not None:
            def ram_val(s):
                m = re.match(r"(\d+)", str(s))
                return int(m.group(1)) if m else None
            out = out[out["ram"].apply(ram_val) >= filters["ram_gb"]]
            notes.append(f"RAM >= {filters['ram_gb']}GB")

        return out, notes

    def baseline_search(self, raw_query: str, top_k: int = 5):
        norm_q = normalize_query(raw_query)
        filters = self._detect_filters(norm_q)
        candidates, filter_notes = self._apply_hard_filters(self.df, filters)

        q_tokens = {t for t in norm_q.split() if t not in STOPWORDS and len(t) > 2}

        def overlap_score(text):
            t_tokens = {t for t in text.split() if t not in STOPWORDS}
            return len(q_tokens & t_tokens)

        if candidates.empty:
            return self._build_response([], filters, filter_notes, raw_query, method="baseline (keyword)")

        scored = candidates.copy()
        scored["score"] = scored["search_text"].apply(overlap_score)
        scored = scored[scored["score"] > 0].sort_values("score", ascending=False)

        if scored.empty:
            if filter_notes:
                scored = candidates.sort_values("price").head(top_k)
                scored["score"] = 0
            else:
                return self._build_response([], filters, filter_notes, raw_query, method="baseline (keyword)")

        results = scored.head(top_k)
        return self._build_response(results, filters, filter_notes, raw_query, method="baseline (keyword)")

    def tfidf_search(self, raw_query: str, top_k: int = 5):
        norm_q = normalize_query(raw_query)
        filters = self._detect_filters(norm_q)
        candidates, filter_notes = self._apply_hard_filters(self.df, filters)

        if candidates.empty or self.vectorizer is None or self.tfidf_matrix is None:
            return self._build_response([], filters, filter_notes, raw_query, method="TF-IDF + cosine similarity")

        q_vec = self.vectorizer.transform([norm_q])
        sims = cosine_similarity(q_vec, self.tfidf_matrix).flatten()
        cand_idx = candidates.index
        cand_sims = pd.Series(sims[cand_idx], index=cand_idx)

        candidates = candidates.copy()
        candidates["score"] = cand_sims
        candidates = candidates.sort_values("score", ascending=False)

        best_score = candidates["score"].max()

        if best_score <= 0:
            if filter_notes:
                candidates = candidates.sort_values("price")
            else:
                return self._build_response([], filters, filter_notes, raw_query, method="TF-IDF + cosine similarity")
        elif not filter_notes and best_score < MIN_TFIDF_SCORE:
            return self._build_response([], filters, filter_notes, raw_query, method="TF-IDF + cosine similarity")

        results = candidates.head(top_k)
        return self._build_response(results, filters, filter_notes, raw_query, method="TF-IDF + cosine similarity")

    def _explain(self, row, norm_q, filter_notes):
        reasons = []

        if filter_notes:
            reasons.append("matches " + ", ".join(filter_notes))

        q_tokens = {t for t in norm_q.split() if t not in STOPWORDS and len(t) > 2}
        text_tokens = {t for t in str(row.get("search_text", "")).split() if t not in STOPWORDS}
        matched_terms = sorted(q_tokens & text_tokens)
        if matched_terms:
            shown = ", ".join(matched_terms[:6])
            reasons.append(f"query terms found in listing: {shown}")

        reasons.append(
            f"{row['brand']} {row['category']} | {row['cpu']} | {row['ram']} RAM | "
            f"{row['storage']} | {row['gpu']} | {row['screen_inches']}\" {row['screen_resolution']} | "
            f"{row['os']} | {row['weight']} | price: {row['price']:.0f} {row['currency']}"
        )

        if not matched_terms and not filter_notes:
            reasons.insert(0, "closest overall match found in catalog (no exact keyword/filter hit)")

        return "; ".join(reasons)

    def _build_response(self, results, filters, filter_notes, raw_query, method):
        norm_q = normalize_query(raw_query)

        response = {
            "raw_query": raw_query,
            "normalized_query": norm_q,
            "method": method,
            "filters_detected": filters,
            "filters_applied": filter_notes,
            "results": [],
            "message": "",
        }

        if results is None or len(results) == 0:
            response["message"] = (
                "Sorry, no laptops in the catalog match that request"
                + (f" (filters: {', '.join(filter_notes)})." if filter_notes else ".")
                + " Try relaxing the budget or attribute, or rephrase your query."
            )
            fallback = self.df.sort_values("price").head(3) if not self.df.empty else self.df
            response["fallback_options"] = [
                {
                    "product_id": r["product_id"],
                    "db_id": int(r["db_id"]) if str(r.get("db_id", "")).isdigit() else None,
                    "title": r["title"],
                    "price": r["price"],
                    "currency": r["currency"],
                    "reason": "closest available option by price (no match found for your query)",
                }
                for _, r in fallback.iterrows()
            ]
            return response

        for _, row in results.iterrows():
            entry = {
                "product_id": row["product_id"],
                "title": row["title"],
                "brand": row["brand"],
                "category": row["category"],
                "price": row["price"],
                "currency": row["currency"],
                "ram": row["ram"],
                "storage": row["storage"],
                "cpu": row["cpu"],
                "gpu": row["gpu"],
                "score": round(float(row.get("score", 0)), 4),
                "explanation": self._explain(row, norm_q, filter_notes),
            }
            if str(row.get("db_id", "")).isdigit():
                entry["db_id"] = int(row["db_id"])
            response["results"].append(entry)

        response["message"] = f"Found {len(response['results'])} matching laptop(s)."
        return response

    def recommend(self, raw_query: str, top_k: int = 5, method: str = "tfidf"):
        if method == "baseline":
            return self.baseline_search(raw_query, top_k=top_k)
        return self.tfidf_search(raw_query, top_k=top_k)

    def compare_methods(self, raw_query: str, top_k: int = 5):
        return {
            "baseline": self.baseline_search(raw_query, top_k=top_k),
            "tfidf": self.tfidf_search(raw_query, top_k=top_k),
        }
