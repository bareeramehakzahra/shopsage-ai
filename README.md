# ShopSage AI

**AI-Powered E-commerce Product Discovery and Shopping Intelligence**
*Aptech ACCP AI Diploma — Semester 2 Capstone Project*

ShopSage AI is a full-stack web application built for the **Laptops & Accessories** vertical. It helps shoppers search with natural-language queries, compare laptops side by side, match results against a target budget, and manage catalogue data quality through a protected admin portal.

---

## Key Features

- **Natural-Language Search & AI Recommendations:** Query normalisation, automatic budget/RAM/brand/category/OS detection, Baseline keyword retrieval vs. TF-IDF + Cosine Similarity ranking, grounded explanations, and out-of-scope fallback options.
- **Product Catalogue & Filtering:** Filter 100 cleaned laptops by brand, category, processor, price range, and target budget fit; sort by relevance, price, or name.
- **Side-by-Side Comparison:** Compare up to 3 laptops using real attributes (missing values are marked `Not available` and never invented).
- **Private Session Preferences & Feedback:** Save/clear browser-session preferences (isolated per user) and submit optional `useful` / `not_useful` / `shortlist` relevance feedback.
- **Protected Admin Portal:** Hashed-password admin login, catalogue add/edit/deactivate, CSV upload with row-level validation & duplicate detection, dataset completeness report, aggregate feedback view, model info, and admin audit logs.

---

## Team & Ownership

| Member | Branch | Responsibility |
| :--- | :--- | :--- |
| **Barira** | `barira/backend-apis` | Flask backend APIs, SQLite database & service layer, ML integration, admin portal wiring, testing & deployment |
| **Ali** | `frontend/ali-ui` | Responsive Jinja2 templates (`app/templates/`), CSS/JS (`app/static/`), storefront & admin UI design |
| **Zain** | `zain/ml-pipeline` | Dataset cleaning (`data/`), TF-IDF + Cosine Similarity recommender, baseline vs. ML evaluation (`ml/`) |

---

## Tech Stack

- **Backend:** Python 3, Flask, `flask-cors`, `python-dotenv`, `Werkzeug`
- **Database:** SQLite (`database/shopsage.db`, 10-table schema with `PRAGMA foreign_keys = ON`)
- **Frontend:** HTML5, CSS3, JavaScript, Jinja2 Templates
- **ML & Data:** Pandas, Scikit-learn (`TfidfVectorizer`, `cosine_similarity`)
- **Testing:** Pytest

---

## Repository Structure

```text
shopsage-ai/
├── app/
│   ├── __init__.py
│   ├── routes/          # pages.py, products.py, recommendations.py, interactions.py, admin.py
│   ├── services/        # product_service.py, recommendation_service.py, interaction_service.py, admin_service.py
│   ├── templates/       # Customer & admin Jinja2 HTML templates
│   └── static/          # CSS, JS, and fallback category images
├── config/
│   └── settings.py
├── database/
│   ├── schema.sql       # 10-table SQLite schema
│   └── db.py            # Connection helper, schema init, hashed admin seed
├── data/
│   └── processed/shopsage_products_clean.csv
├── ml/
│   ├── recommendation/recommender.py
│   └── evaluation/test_eval.py
├── scripts/
│   └── import_products_csv.py
├── docs/
│   └── api.md
├── tests/
├── .env.example
├── requirements.txt
└── run.py
```

---

## Local Setup & Run Instructions

### 1. Clone & Create Virtual Environment
```powershell
git clone https://github.com/bareeramehakzahra/shopsage-ai.git
cd shopsage-ai
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 2. Configure Environment Variables
Copy `.env.example` to `.env` and set your local values:
```env
SECRET_KEY=change-this-secret-key
DATABASE_PATH=database/shopsage.db
ADMIN_USERNAME=admin
ADMIN_PASSWORD=your-secure-password
```

### 3. Initialise Database & Import Dataset
```powershell
python scripts/import_products_csv.py
```
This creates `database/shopsage.db`, seeds the hashed admin account from `.env`, and imports all 100 laptops from `data/processed/shopsage_products_clean.csv`.

### 4. Start the Application
```powershell
python run.py
```
Open **`http://127.0.0.1:5000`** in your browser:
- **Storefront:** `http://127.0.0.1:5000/`
- **Discover & AI Search:** `http://127.0.0.1:5000/search`
- **Compare:** `http://127.0.0.1:5000/comparison`
- **Admin Login:** `http://127.0.0.1:5000/admin/login` *(use `ADMIN_USERNAME` and `ADMIN_PASSWORD` from `.env`)*

### 5. Run ML Evaluation
```powershell
python ml/evaluation/test_eval.py
```

---

## API Documentation

See [docs/api.md](docs/api.md) for the complete reference of all public and admin JSON API endpoints.

---

## Data Provenance & Known Limitations

- **Product Dataset:** Cleaned subset of 100 laptops derived from Kaggle (`laptop_price.csv` by Muhammet Varli). Prices and specifications are static snapshots and do not reflect live store inventory.
- **Product Images:** Verified Unsplash free-licence photos (`Unsplash License`) with automatic local category image fallbacks for offline demos.
- **Decision Support Only:** ShopSage AI does not process real payments, store card details, verify seller authenticity, or invent missing specifications.
- **Review Intelligence:** Live review sentiment analysis requires a connected review dataset; `/reviews` clearly marks demo preview figures until the sentiment dataset is integrated.
