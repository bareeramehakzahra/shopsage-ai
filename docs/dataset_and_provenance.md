# ShopSage AI — Dataset Provenance, Data Dictionary & Quality Summary

## 1. Dataset Source Register & Provenance

| Dataset | File | Source & Licence | Scope & Status |
| :--- | :--- | :--- | :--- |
| **Cleaned Laptop Catalogue** | [shopsage_products_clean.csv](file:///c:/Users/Administrator/shopsage-ai/data/processed/shopsage_products_clean.csv) | Derived from Kaggle `laptop_price.csv` (Muhammet Varli), snapshot `2026-11-28` | 100 active laptops across 6 categories (`Notebook`, `Gaming`, `Ultrabook`, `2 in 1 Convertible`, `Workstation`, `Netbook`) |
| **Product Images** | Product `image` URLs + `app/static/images/*.jpg` | Unsplash free-licence photos (`Unsplash License`) with local category fallbacks | Automatic local fallback if offline or external URL fails |
| **Demo Review Dataset** | [shopsage_reviews_synthetic.csv](file:///c:/Users/Administrator/shopsage-ai/data/processed/shopsage_reviews_synthetic.csv) | Reproducibly generated synthetic reviews (`seed = 42`, `source = synthetic_demo`) | 110 generated rows -> 108 unique clean rows imported into SQLite across 35 laptops; explicitly labelled as synthetic in UI and API (`SRS 1.5 & 1.10`) |

> **Transparency Note:** Prices and hardware specifications are static snapshots and do not reflect live store inventory or real-time pricing. Synthetic reviews are clearly labelled `synthetic_demo` and must never be represented as genuine customer reviews.

---

## 2. Data Dictionary

### A) Product Catalogue (`shopsage_products_clean.csv` → `products` & `product_attributes`)

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `product_id` | String | Optional | Unique catalogue code (e.g., `LAP-001`–`LAP-100`), stored as `Product Code` attribute |
| `source_laptop_id` | Integer | Optional | Row identifier from original Kaggle source dataset |
| `title` | String | Yes | Product model title |
| `brand` | String | Optional | Manufacturer (`Lenovo`, `Dell`, `Asus`, `HP`, `Acer`, `Toshiba`, `MSI`, `Apple`, `Mediacom`, `LG`, `Samsung`) |
| `category` | String | Yes | One of 6 supported laptop categories |
| `price` | Float | Yes | Non-negative listed price (`EUR`) |
| `currency` | String | Yes | Currency code (`EUR` default) |
| `ram` | String | Optional | Memory capacity (e.g., `8GB`, `16GB`) |
| `storage` | String | Optional | Drive configuration (e.g., `256GB SSD`, `1TB HDD`) |
| `cpu` | String | Optional | Processor model and clock speed |
| `gpu` | String | Optional | Integrated or discrete graphics processor |
| `screen_inches` | Float | Optional | Display diagonal size in inches |
| `screen_resolution` | String | Optional | Panel & resolution (e.g., `IPS Panel Full HD 1920x1080`) |
| `os` | String | Optional | Preinstalled operating system (`Windows 10`, `Linux`, `Chrome OS`, `macOS`, `No OS`, etc.) |
| `weight` | String | Optional | Device weight (e.g., `1.26kg`) |
| `description` | String | Optional | Human-readable product summary |
| `data_source` | String | Optional | Disclosed dataset provenance string |
| `last_updated` | Date | Optional | Snapshot date (`YYYY-MM-DD`) |
| `image` | URL | Optional | Product image URL (falls back to category image if blank/broken) |

### B) Review Dataset (`shopsage_reviews_synthetic.csv` → `reviews` & `review_predictions`)

| Column | Type | Required | Description |
| :--- | :--- | :---: | :--- |
| `product_id` | String/Int | Yes | Matches `Product Code` (`LAP-001`, etc.) or SQLite `products.id` |
| `review_text` | String | Yes | Customer or synthetic review text |
| `rating` | Float | Yes | Star rating between `1.0` and `5.0` |
| `source` | String | Yes | Provenance label (`synthetic_demo` for generated demo reviews) |

---

## 3. Preprocessing & Data Quality Summary

Audited via [ml/preprocessing/prepare_data.py](file:///c:/Users/Administrator/shopsage-ai/ml/preprocessing/prepare_data.py):
- **Products (`100` rows):** `0` missing required fields, `0` exact duplicates:
  - `Notebook`: 55 | `Gaming`: 16 | `Ultrabook`: 15 | `2 in 1 Convertible`: 10 | `Workstation`: 2 | `Netbook`: 2
- **Synthetic Reviews (`110` raw rows → `108` imported):** `2` exact per-product duplicates removed during cleaning/import:
  - Class distribution: `positive` (52), `negative` (29), `neutral` (27) across 35 laptops (30 with 3–4 reviews, 5 with 1–2 reviews to exercise low-evidence warnings, and 65 with 0 reviews).
