# ShopSage AI — AI/ML Model Evaluation Report

## 1. Recommendation Model (`ml/recommendation/recommender.py`)

### Data Flow & Feature Choices
- **Source:** Active SQLite `products` and `product_attributes` (or `shopsage_products_clean.csv` for standalone offline evaluation).
- **Search Document Representation:** Concatenates `title`, `brand`, `category`, `cpu`, `gpu`, `ram`, `storage`, `os`, `screen_resolution`, and `description`, normalised for case and punctuation (`normalize_query`).
- **Hard Filter Extraction (`_detect_filters`):** Automatically extracts numeric `budget`, minimum `ram_gb`, `brand`, `category`, and `os` from natural-language queries before scoring candidates.
- **Baseline vs. Final Model:**
  - **Baseline:** Token overlap count (`baseline_search`) ignoring English stopwords and short tokens.
  - **Final Model:** `TfidfVectorizer(stop_words="english")` + `cosine_similarity` (`tfidf_search`) with `MIN_TFIDF_SCORE = 0.08` and cheapest-3 `fallback_options` when no item matches.

### Quantitative Evaluation Results ([ml/evaluation/test_eval.py](file:///c:/Users/Administrator/shopsage-ai/ml/evaluation/test_eval.py))
Evaluated on **10 objective benchmark queries** over all **100 laptops** (`relevant_ids` derived directly from catalogue spec rules):

| Method | Precision@3 | Recall@3 | Precision@5 | Recall@5 | MAP@5 | NDCG@5 | Avg Query Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Baseline (Keyword)** | `0.7000` | `0.5552` | `0.5400` | `0.6331` | `0.7383` | `0.7530` | `30.05 ms` |
| **TF-IDF + Cosine** | **`0.7667`** | **`0.5614`** | **`0.6000`** | **`0.6411`** | **`0.8067`** | **`0.8170`** | `55.92 ms` |

- **Performance Requirement Check:** Both methods run in ~30–56 ms per query, well within the 3,000 ms SRS target.

### Error Analysis (Strong & Poor Cases)
- **Strong Performance (`Q04`: `"windows 10 laptop with full hd display"`):**
  TF-IDF achieves `P@5 = 1.00`, `NDCG@5 = 1.00` (vs. Baseline `P@5 = 0.60`, `NDCG@5 = 0.53`) because TF-IDF weights `"full"` + `"hd"` + `"display"` appropriately across listings instead of treating every overlapping word equally.
- **Poor / Failure Case 1 (`Q06`: `"lightweight laptop under 1.3 kg with 8gb ram"`):**
  Both Baseline and TF-IDF scored `0.00` (`returned = 0`). **Root cause:** `extract_budget` matched `"under 1.3"` as `price <= 1.3 EUR` (misinterpreting weight `"1.3 kg"` as a currency budget). *Mitigation path:* require currency context or exclude `kg` / `inch` units from `BUDGET_PATTERNS`.
- **Poor Case 2 (`Q05`: `"intel core i7 laptop with nvidia graphics"`):**
  TF-IDF scored `P@5 = 0.20` (Baseline `0.00`). **Root cause:** generic unigram tokens `"intel"`, `"core"`, `"graphics"` match non-i7 laptops with `"Intel HD Graphics"` when `ngram_range=(1,1)` is used without phrase weighting or CPU/GPU hard filters.

---

## 2. Review Sentiment & Aspect Models (`ml/sentiment/`)

### Model Selection & Data Splitting
- **Baseline:** `TfidfVectorizer(ngram_range=(1, 2), max_features=5000, stop_words="english")` + `MultinomialNB`.
- **Final Classifier:** `TfidfVectorizer(ngram_range=(1, 2), max_features=5000, stop_words="english")` + `LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42)`.
- **Data Splitting:** Product-aware `GroupShuffleSplit` on `product_id` (`train = 59`, `test = 17` unique reviews after deduplication) to prevent reviews for the same laptop from leaking across train/test sets.

### Measured Sentiment Metrics ([ml/sentiment/train_and_eval.py](file:///c:/Users/Administrator/shopsage-ai/ml/sentiment/train_and_eval.py))
Evaluated on `data/processed/shopsage_reviews_synthetic.csv` (`synthetic_demo`):
- **Baseline (`tfidf_multinomial_nb`) Macro F1:** `1.0`
- **Final (`tfidf_logistic_regression`) Macro F1:** `1.0`
- **Labels:** `['negative', 'neutral', 'positive']`
- **Confusion Matrix:** `[[6, 0, 0], [0, 5, 0], [0, 0, 6]]`

> **Important Evaluation Caveat:** The `1.0` Macro F1 reflects clean, template-structured synthetic demo reviews (`synthetic_demo`). When connected to noisy, sarcastic, or mixed real customer reviews, Macro F1 is expected to be lower and should be re-evaluated with `train_and_eval.py`.

### Aspect / Theme Extraction & Safeguards
- [aspect_analyzer.py](file:///c:/Users/Administrator/shopsage-ai/ml/sentiment/aspect_analyzer.py) groups reviews into 4 laptop themes (`Performance`, `Display`, `Battery`, `Build Quality`) using transparent keyword lists and links up to 2 representative review excerpts per theme.
- **Safeguards (`FR-23`):** Summaries flag low evidence when `< 3` reviews exist, flag predictions with probability `< 0.50`, and show `INSUFFICIENT REVIEW DATA` (with `0` reviews) rather than fabricating summary percentages when no reviews exist.

---

## 3. Known Limitations
1. Static catalogue snapshot prices and specs; no live merchant stock or real payment gateway.
2. Unigram TF-IDF recommender cannot parse weight units (`under 1.3 kg`) separately from budget without unit-aware regex rules.
3. Current review table holds labelled synthetic demo reviews (`108` rows across 35 laptops) until an external real-world review dataset is supplied.
