# ShopSense AI — Personalized Retail Recommendation Studio

A standalone **Reflex (Python)** application under `avenger_framework` demonstrating an **AI-Enhanced Personalized Retail Product Recommendation Generator** priced in **INR (₹)** and backed by shared `core` components (`core.vector_db`, `core.llm`, `core.privacy`, `core.audit`, `core.reporting`).

## Capabilities
- **Storefront & Embedded AI Assistant (`INR ₹`):** Metallic silver & sapphire blue storefront with live INR pricing, discount/stock badges, top-right **Profile** category preferences (`Welcome back · Picked for you` / `Curated for you`), **Product View** Q&A, and a scrollable **AI Shopping Assistant**.
- **Inventory & Promos API Console:** Flip any SKU to **Out of Stock** (`qty = 0`), update discounts, launch category-wide flash promos, sync live products from `DummyJSON API` (auto-converted to **INR**), or upload real **CSV / JSON / ZIP** retail catalogs.
- **Marketing Uplift:** Live CTR, AI-assisted cart conversion vs. standard browsing, INR cart value, customer feedback (`retail_feedback`), Recharts funnel/category analytics, and downloadable **Uplift PDF Report**.

## Running Locally
From `d:\ai_workspace\avenger_framework\retail_recommender_studio`:
```powershell
`..\.venv\Scripts\reflex.exe run --frontend-port 8505 --backend-port 8506
```
Or double-click `run.bat`.
