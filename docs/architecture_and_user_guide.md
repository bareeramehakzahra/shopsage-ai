# ShopSage AI — Architecture & User Guide

## 1. System Architecture

```mermaid
flowchart TD
    UI["Jinja2 Storefront & Admin UI (HTML/CSS/JS)"] --> Routes["Flask Routes & API Blueprints"]
    Routes --> ProdSvc["product_service.py"]
    Routes --> RecSvc["recommendation_service.py"]
    Routes --> RevSvc["review_service.py"]
    Routes --> CartSvc["cart_service.py & interaction_service.py"]
    Routes --> AdminSvc["admin_service.py"]
    RecSvc --> RecML["ShopSageRecommender (TF-IDF + Cosine Similarity)"]
    RevSvc --> SentML["SentimentModelBundle (TF-IDF + Logistic Regression) & Aspect Analyzer"]
    ProdSvc --> DB["SQLite Database (database/shopsage.db)"]
    RecSvc --> DB
    RevSvc --> DB
    CartSvc --> DB
    AdminSvc --> DB
```

### Database Schema Summary ([database/schema.sql](file:///c:/Users/Administrator/shopsage-ai/database/schema.sql))
13 SQLite tables with `PRAGMA foreign_keys = ON`:
- **Catalogue:** `products`, `product_attributes`
- **Reviews & AI:** `reviews`, `review_predictions`, `model_metadata`
- **User Session & Checkout (Demo):** `user_preferences`, `feedback`, `cart_items`, `orders`, `order_items`
- **Administration:** `users` (hashed passwords via Werkzeug), `import_logs`, `admin_logs`

---

## 2. Local Setup & Run Instructions

1. **Create & activate virtual environment** (PowerShell):
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
2. **Configure `.env`** (copy `.env.example` to `.env` and set `SECRET_KEY`, `ADMIN_USERNAME`, `ADMIN_PASSWORD`).
3. **Seed products & reviews** (if starting from a clean database):
   ```powershell
   python scripts/import_products_csv.py
   python ml/sentiment/train_and_eval.py data/processed/shopsage_reviews_synthetic.csv
   python scripts/import_reviews_csv.py data/processed/shopsage_reviews_synthetic.csv
   ```
4. **Start the server:**
   ```powershell
   python run.py
   ```
5. **Run automated tests:**
   ```powershell
   python -m pytest -v
   ```

---

## 3. User Guide

### For Shoppers
- **Home (`/`):** Enter a natural-language request (e.g., `"gaming laptop under 1500 euros with 16gb ram"`) or choose a category shortcut.
- **Discover & AI Search (`/search`):** Filter by Brand, Category, Price range, Target Budget, Minimum RAM, and Primary Use Case; save or clear private session preferences; click `+ Cart` or `+ Compare`.
- **Product Detail (`/product/<id>`):** Inspect complete specifications, separate customer review insights, quantity selector, `Add to Cart`, `Buy Now`, and `Similar Options`.
- **Compare (`/comparison`):** Compare up to 3 laptops side by side (missing specs appear as `Not available`).
- **Review Intelligence (`/reviews`):** View sentiment distribution, aspect breakdown (`Performance`, `Display`, `Battery`, `Build Quality`), real excerpts, and low-evidence warnings; filter by laptop.
- **Cart, Demo Checkout & Orders (`/cart`, `/checkout`, `/orders`):** Adjust item quantities, review shipping (free >= EUR 1,000, otherwise EUR 25), and place simulated academic orders without entering card credentials.

### For Administrators
- **Sign In (`/admin/login`):** Uses `ADMIN_USERNAME` and `ADMIN_PASSWORD` seeded into `users` with hashed passwords.
- **Catalogue (`/admin/catalogue`):** Add new laptops, edit existing listings & attributes, search/filter records, and activate/deactivate products (automatically refreshes the live AI recommender).
- **CSV Import (`/admin/import`):** Upload UTF-8 CSVs with row-level validation and duplicate detection.
- **Quality, Feedback, Model & Logs (`/admin/quality`, `/admin/feedback`, `/admin/model`, `/admin/activity`):** Inspect field completeness, aggregate relevance signals, model metadata/limitations, and audit logs.
