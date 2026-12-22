# ShopSage AI

**AI-Powered E-commerce Product Discovery, Grounded Recommendation, and Shopping Intelligence**  
*Aptech ACCP AI Diploma — Semester 2 Capstone Project (Batch AID-202511B+08B)*

ShopSage AI is a full-stack Flask + SQLite + scikit-learn web application built for the **Laptops & Accessories** vertical. It helps shoppers search with natural-language queries, compare laptops side by side, match results against a target budget, inspect review sentiment & aspect themes, test a simulated cart/checkout flow, and manage catalogue quality through a protected Admin Portal.

---

## Key Features

- **Natural-Language Search & AI Recommendations:** Query normalisation, automatic budget/RAM/brand/category/OS detection, Baseline keyword overlap vs. **TF-IDF + Cosine Similarity** ranking (`NDCG@5: 0.7530 → 0.8170`), grounded explanations, and honest closest-price fallback options for out-of-scope queries.
- **Review Sentiment & Aspect Intelligence:** **TF-IDF + Logistic Regression** vs. **Multinomial Naive Bayes** baseline (`ml/sentiment/`), aspect/theme breakdown (`Performance`, `Display`, `Battery`, `Build Quality`) with real excerpts, and low-evidence uncertainty warnings (`< 3` reviews or `< 50%` confidence).
- **Product Catalogue & Budget Filtering:** Filter 100 cleaned laptops by brand, category, processor, minimum RAM, use case, price range, and target budget fit; sort by relevance, price, or name.
- **Side-by-Side Comparison:** Compare up to 3 laptops using real attributes (missing values are marked `Not available` and never invented).
- **Private Session Preferences, Cart & Simulated Checkout:** Save/clear browser-session preferences, submit optional relevance feedback (`useful` / `not_useful` / `shortlist`), add items to cart, and complete a clearly labelled **simulated academic checkout** (no real payments or card details are processed or stored).
- **Protected Admin Portal:** Hashed-password admin login, catalogue add/edit/activate/deactivate (with automatic live recommender refresh), CSV upload with row-level validation & duplicate detection, dataset completeness report, aggregate feedback view, model info, and admin audit logs.

---

## Team & Ownership

| Student ID | Member | Branch | Responsibility |
| :--- | :--- | :--- | :--- |
| `Student1703529` | **Muhammad Zain** | `zain/ml-pipeline` | Dataset cleaning & preprocessing (`data/`, `ml/preprocessing/`), TF-IDF + Cosine Similarity recommender, Baseline vs. ML & Sentiment evaluation (`ml/evaluation/`, `ml/sentiment/`) |
| `Student1709684` | **Ali Jaan Shaikh** | `frontend/ali-ui` | Responsive Jinja2 templates (`app/templates/`), CSS/JS (`app/static/`), storefront, comparison, product, cart/checkout & admin UI design |
| `Student1720964` | **Bareera Mehak Zahra** | `barira/backend-apis` | Flask backend APIs, 13-table SQLite database & service layer, live ML integration, cart/checkout & admin portal wiring, automated pytest suite & documentation |

---

## Tech Stack

- **Backend:** Python 3, Flask, `flask-cors`, `python-dotenv`, `Werkzeug`
- **Database:** SQLite (`database/shopsage.db`, 13-table schema with `PRAGMA foreign_keys = ON`)
- **Frontend:** HTML5, CSS3, JavaScript, Jinja2 Templates
- **ML & Data:** Pandas, Scikit-learn (`TfidfVectorizer`, `cosine_similarity`, `LogisticRegression`, `MultinomialNB`), Joblib
- **Testing:** Pytest (16 automated tests passing)

---

## Repository Structure

```text
shopsage-ai/
├── app/
│   ├── __init__.py          # App factory, blueprints, cart badge context, first-run auto-seeding
│   ├── routes/              # pages.py, products.py, recommendations.py, reviews.py, interactions.py, cart.py, admin.py
│   ├── services/            # product, recommendation, review, interaction, cart, admin services
│   ├── templates/           # Storefront, cart/checkout, reviews & admin Jinja2 HTML templates
│   └── static/              # CSS, JS, and local fallback category images
├── config/
│   └── settings.py
├── database/
│   ├── schema.sql           # 13-table SQLite schema
│   └── db.py                # Connection helper, schema init, hashed admin seed
├── data/
│   └── processed/
│       ├── shopsage_products_clean.csv
│       └── shopsage_reviews_synthetic.csv
├── ml/
│   ├── preprocessing/       # prepare_data.py
│   ├── recommendation/      # recommender.py
│   ├── sentiment/           # sentiment_model.py, aspect_analyzer.py, train_and_eval.py
│   ├── evaluation/          # test_eval.py, eval_results.json
│   └── artifacts/           # sentiment_model.joblib
├── scripts/
│   ├── import_products_csv.py
│   ├── import_reviews_csv.py
│   └── generate_synthetic_reviews.py
├── tests/                   # Pytest suite (16 tests across 4 modules)
├── docs/                    # Final PDF documentation, screenshots, API, dataset, architecture, eval & test docs
├── .env.example
├── requirements.txt
└── run.py
```

---

## How to Download & Run on Any PC

> **Important:** Do **not** double-click `app/templates/index.html` directly in your browser. ShopSage AI is a Python Flask web application and must be started via `python run.py`.

### 1. Download the Project
**Option A — Using Git:**
```powershell
git clone https://github.com/bareeramehakzahra/shopsage-ai.git
cd shopsage-ai
```

**Option B — Download ZIP from GitHub:**
1. Click **Code → Download ZIP** on GitHub and extract the ZIP folder.
2. Open **PowerShell** inside the extracted `shopsage-ai` folder.

---

### 2. Create & Activate Virtual Environment (Windows PowerShell)
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

*If PowerShell says running scripts is disabled, run this once and activate again:*
```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
.\venv\Scripts\Activate.ps1
```

*(On macOS/Linux: `python3 -m venv venv && source venv/bin/activate`)*

---

### 3. Install Dependencies
```powershell
pip install -r requirements.txt
```

---

### 4. Optional: Configure `.env`
Copy `.env.example` to `.env` and set your own keys if desired:
```env
SECRET_KEY=change-this-secret-key
DATABASE_PATH=database/shopsage.db
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your-secure-password
```
*(If you skip creating `.env`, the app uses local development defaults and seeds the admin login as `admin` / `admin123`.)*

---

### 5. Start the Application
```powershell
python run.py
```

On the **first run**, `create_app()` automatically creates `database/shopsage.db` and imports all **100 laptops** and **108 labelled synthetic reviews** with sentiment predictions—no manual database import is required!

Open **`http://127.0.0.1:5000`** in your browser:
- **Storefront Home:** `http://127.0.0.1:5000/`
- **Discover & AI Search:** `http://127.0.0.1:5000/search`
- **Compare Laptops:** `http://127.0.0.1:5000/comparison`
- **Review Intelligence:** `http://127.0.0.1:5000/reviews`
- **Shopping Cart:** `http://127.0.0.1:5000/cart`
- **Simulated Checkout:** `http://127.0.0.1:5000/checkout`
- **Session Orders:** `http://127.0.0.1:5000/orders`
- **Admin Login:** `http://127.0.0.1:5000/admin/login`

---

## Useful Commands (Evaluation, Preprocessing & Tests)

- **Run all automated tests (16 tests):**
  ```powershell
  python -m pytest -v
  ```
- **Run recommender quantitative evaluation (`Precision@K`, `Recall@K`, `MAP@5`, `NDCG@5`):**
  ```powershell
  python ml/evaluation/test_eval.py
  ```
- **Train & evaluate sentiment classifier:**
  ```powershell
  python ml/sentiment/train_and_eval.py data/processed/shopsage_reviews_synthetic.csv
  ```
- **Run preprocessing & data quality audit:**
  ```powershell
  python ml/preprocessing/prepare_data.py
  ```
- **Manually re-import products or reviews (if needed):**
  ```powershell
  python scripts/import_products_csv.py
  python scripts/import_reviews_csv.py data/processed/shopsage_reviews_synthetic.csv
  ```

---

## Documentation

- **Final Printable Report (PDF with Live Screenshots):** [docs/ShopSage_AI_Final_Documentation.pdf](docs/ShopSage_AI_Final_Documentation.pdf)
- **REST API Reference:** [docs/api.md](docs/api.md)
- **Dataset Provenance & Data Dictionary:** [docs/dataset_and_provenance.md](docs/dataset_and_provenance.md)
- **System Architecture & User Guide:** [docs/architecture_and_user_guide.md](docs/architecture_and_user_guide.md)
- **Model Evaluation & Error Analysis Report:** [docs/model_evaluation_report.md](docs/model_evaluation_report.md)
- **Test Plan, Bug Log & Acceptance Sheet:** [docs/test_plan_and_acceptance.md](docs/test_plan_and_acceptance.md)

---

## Data Provenance & Known Limitations

- **Product Dataset:** Cleaned subset of 100 laptops derived from Kaggle (`laptop_price.csv` by Muhammet Varli). Prices and specifications are static snapshots and do not reflect live store inventory.
- **Product Images:** Verified Unsplash free-licence photos (`Unsplash License`) with automatic local category image fallbacks (`app/static/images/`) for offline demos.
- **Review Dataset:** `data/processed/shopsage_reviews_synthetic.csv` contains 108 unique **explicitly labelled synthetic demo reviews** (`source = synthetic_demo`, generated with `seed = 42`) per SRS Sections 1.5 & 1.10, and is clearly disclosed in the UI and API.
- **Decision Support Only:** ShopSage AI does not process real payments, store card details, verify seller authenticity, or invent missing specifications.
