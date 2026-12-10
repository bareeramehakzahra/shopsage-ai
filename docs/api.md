# ShopSage AI — Backend API Documentation

Base URL (local): `http://127.0.0.1:5000`
All endpoints return JSON responses and standard HTTP status codes (`200`, `201`, `400`, `401`, `404`, `500`, `503`).

---

## 1. System & Health

### `GET /api/health`
Returns server status.
- **Response `200`:** `{"service": "ShopSage AI", "status": "running"}`

### `GET /api/system/info`
Returns supported categories, active product count, dataset sources, registered model metadata, and known system limitations.
- **Response `200`:** `{service, vertical, active_products, review_count, supported_categories, dataset_sources, models, limitations}`

---

## 2. Product Catalogue & Comparison

### `GET /api/products`
List active products with optional search, filtering, sorting, and pagination.
- **Query Params:**
  - `q` or `search` — normalised search string matching title, brand, or description
  - `category` — exact category filter (case-insensitive)
  - `brand` — exact brand filter (case-insensitive)
  - `min_price`, `max_price` — non-negative numbers
  - `sort` — `newest` (default), `price_asc`, `price_desc`, `rating_desc`
  - `page` (default `1`), `limit` (default `20`, max `100`)
- **Responses:** `200` `{items, total, page, limit}` | `400` on invalid params

### `GET /api/products/<id>`
Fetch a single active product with its `attributes` dictionary, `review_count`, and `avg_rating` (`null` if no reviews).
- **Responses:** `200` product object | `404` if not found

### `GET /api/products/compare?ids=1,2,3`
Compare 2 to 5 active products side by side. Missing attributes are returned as `null` rather than invented.
- **Responses:** `200` `{products, attribute_keys, specifications, missing_ids}` | `400` if fewer than 2 or invalid IDs | `404` if fewer than 2 active products found

### `GET /api/categories`
Returns distinct active `categories` and `brands`.
- **Response `200`:** `{"categories": [...], "brands": [...]}`

---

## 3. AI Recommendations

### `GET /api/recommendations` or `POST /api/recommendations`
Runs Zain's recommender (TF-IDF + Cosine Similarity or Baseline keyword search) with query normalisation, automatic budget/spec filter extraction, grounded explanations, and SQLite `db_id` mapping.
- **Query Params (`GET`) or JSON Body (`POST`):**
  - `q` or `query` *(required)* — natural-language shopping query
  - `top_k` *(optional, 1–20, default `5`)*
  - `method` *(optional, `tfidf` or `baseline`, default `tfidf`)*
  - `compare` *(optional, `true`/`false`, default `false`)* — returns both `baseline` and `tfidf` side by side
- **Responses:** `200` `{raw_query, normalized_query, method, filters_detected, filters_applied, results, message}` (plus `fallback_options` when no match) | `400` | `503`

---

## 4. Private Session Preferences & Relevance Feedback

Preferences are strictly isolated per Flask browser session (`shopsage_session_id`).

### `GET /api/preferences`
Returns saved preferences for the caller's session and the privacy disclosure notice.
- **Response `200`:** `{"preferences": {...}, "notice": "..."}`

### `POST /api/preferences`
Saves or updates preferences for the caller's session.
- **JSON Body (all fields optional):** `brand`, `category`, `use_case`, `ram`, `min_price`, `max_price`, `target_budget` (empty string removes a preference)
- **Responses:** `200` `{"preferences": {...}, "notice": "..."}` | `400`

### `DELETE /api/preferences`
Clears all saved preferences for the caller's session.
- **Response `200`:** `{"cleared": <count>, "preferences": {}}`

### `POST /api/feedback`
Records optional shopper relevance feedback on an active product.
- **JSON Body:** `{"product_id": 1, "feedback_type": "useful"}`
- **Allowed `feedback_type`:** `useful`, `not_useful`, `shortlist`, `not_shortlist`, `click`
- **Responses:** `201` created feedback row | `400` | `404`

---

## 5. Administrator APIs (Session Auth Required)

All `/api/admin/*` endpoints (except `/api/admin/login`) require an authenticated admin session cookie and return `401` otherwise.

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `POST` | `/api/admin/login` | Sign in with `{"username": "...", "password": "..."}` |
| `POST` | `/api/admin/logout` | Sign out and log audit event |
| `GET` | `/api/admin/me` | Return current logged-in admin profile |
| `GET` | `/api/admin/products` | List all products (active and inactive) |
| `POST` | `/api/admin/products` | Validate and create a new product (`201`) |
| `PUT` | `/api/admin/products/<id>` | Validate and update an existing product (`200`) |
| `DELETE` | `/api/admin/products/<id>` | Soft-deactivate a product (`is_active = 0`) |
| `POST` | `/api/admin/products/<id>/activate` | Reactivate a product (`is_active = 1`) |
| `POST` | `/api/admin/import` | Upload CSV (`multipart/form-data` `file` or JSON `csv_text`) with validation, duplicate detection, and rejection report |
| `GET` | `/api/admin/quality` | Dataset completeness %, missing fields/specs, category coverage, and import history |
| `GET` | `/api/admin/feedback` | Aggregate user feedback counts and top positively rated products |
| `GET` | `/api/admin/logs` | Recent administrative audit logs with username and timestamp |
