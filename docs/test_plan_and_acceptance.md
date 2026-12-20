# ShopSage AI — Test Plan, Bug Log & Final Acceptance Checklist

## 1. Automated Test Suite Summary

Run all tests via:
```powershell
.\venv\Scripts\python.exe -m pytest -v
```
**Latest Verified Run:** `15 passed in 23.32s` across 4 test modules:

| Test Module | Scope & SRS Requirements Verified | Cases |
| :--- | :--- | :---: |
| [test_cart_and_checkout.py](file:///c:/Users/Administrator/shopsage-ai/tests/test_cart_and_checkout.py) | Product detail page specs & controls (`FR-10`), cart CRUD & shipping rule, simulated demo checkout (`1.4`), order receipt & session isolation (`FR-17`) | 4 passed |
| [test_core_and_admin.py](file:///c:/Users/Administrator/shopsage-ai/tests/test_core_and_admin.py) | Home page vertical/limitations (`FR-01`), search fallback (`FR-34`), RAM/use-case preferences & isolation (`FR-14`, `FR-15`, `FR-17`), admin `401` guard, product edit preserving `Product Code`, live SQLite recommender sync (`FR-27`) | 3 passed |
| [test_reviews_and_sentiment.py](file:///c:/Users/Administrator/shopsage-ai/tests/test_reviews_and_sentiment.py) | Aspect detection (`FR-20`), empty-review insufficient-data state (`FR-23`), sentiment training/evaluation & live review APIs (`FR-18`–`FR-22`), synthetic data banner (`1.5`, `1.10`) | 4 passed |
| [test_robustness_and_eval.py](file:///c:/Users/Administrator/shopsage-ai/tests/test_robustness_and_eval.py) | 3-product comparison & `Not available` missing specs (`FR-11`, `FR-12`), recommendation error handling & noisy queries (`1.13`), admin CSV validation & duplicate detection (`FR-28`–`FR-32`), preprocessing & `TF-IDF > Baseline` eval check | 4 passed |

---

## 2. Bug & Resolution Log (Observed During Development)

| # | Issue Observed | Root Cause | Fix Applied |
| :---: | :--- | :--- | :--- |
| 1 | `TypeError: 'builtin_function_or_method' object is not iterable` on `/cart` and `/order/...` | Jinja2 dot lookup `cart.items` resolved to `dict.items()` method instead of key `'items'` | Switched templates (`cart.html`, `checkout.html`, `order_confirmation.html`) to bracket lookup `cart['items']` / `order['items']` |
| 2 | `update_product_admin` risked deleting `Product Code` on partial attribute edits | Old logic ran `DELETE FROM product_attributes` before inserting submitted keys | Updated `update_product_admin` to upsert individual attributes while preserving untouched ones |
| 3 | Admin product edits/additions did not update AI search until restart | `get_recommender()` cached CSV-loaded model once at startup | Connected `recommendation_service.py` to SQLite active products and invalidated cache on admin mutations |
| 4 | `clean_products_dataframe` raised `KeyError: 'currency'` on minimal DataFrames | Assumed optional `currency` column always existed | Added explicit column presence check before `.replace()` |

---

## 3. Suggested 9-Step Live Demo Sequence (SRS Section 1.14)

1. **Home (`/`):** Explain the Laptops & Accessories vertical, problem statement, and prototype limitations.
2. **Natural-Language Search (`/search`):** Query `"gaming laptop under 1500 euros with 16gb ram"` and inspect detected filters & explanations.
3. **Budget & Preferences:** Set Target Budget (`1200`), Minimum RAM (`16GB+`), save session preferences, and verify ranked budget notes.
4. **Product Detail (`/product/<id>`):** Inspect specs, separate review insights, and add to cart / comparison.
5. **Compare (`/comparison`):** Compare 3 laptops side by side (pointing out `Not available` where an attribute is missing).
6. **Review Intelligence (`/reviews`):** Show sentiment split, aspect themes, real/synthetic disclosure banner, and evidence excerpts.
7. **Failure / Low-Evidence Case:** Search `"Apple gaming laptop under 500 euros"` on `/search` to show fallback options, and view a 0-review or <3-review laptop on `/reviews` to show the uncertainty warning.
8. **Admin Portal (`/admin/login` → `/admin/catalogue`, `/admin/import`, `/admin/quality`):** Demonstrate CSV validation/duplicate rejection, product edit, data quality %, and activity logs.
9. **Model Metrics & Limitations (`/admin/model`):** Walk through `Baseline` vs `TF-IDF` (`NDCG@5: 0.7530 → 0.8170`), Sentiment Macro F1, and `Q06` weight-unit error analysis.

---

## 4. Usability Evaluation Sheet (Complete with 5 Test Users Before Submission)

Per **SRS Section 1.13**, ask **at least 5 representative users** to complete these tasks without assistance and record their results below:

- **Task 1:** Search for a laptop under a budget (e.g., `1000 EUR`).
- **Task 2:** Apply a RAM or brand filter and check budget fit.
- **Task 3:** Compare 3 laptops side by side.
- **Task 4:** Check review insights and identify whether evidence is sufficient or synthetic.
- **Task 5:** Add a laptop to the cart and complete the demo checkout.

| Participant | Tasks Completed (1–5) | Time Taken | Confusion / Feedback Noted | Change Made (if any) |
| :--- | :---: | :---: | :--- | :--- |
| User 1 | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| User 2 | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| User 3 | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| User 4 | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
| User 5 | _TBD_ | _TBD_ | _TBD_ | _TBD_ |
