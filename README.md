# GraphGuard

**AI-Powered Financial Fraud Detection Using Graph Analytics and Transaction Patterns**

> **Dataset Notice:** GraphGuard uses the **PaySim synthetic mobile-money dataset** (`https://www.kaggle.com/datasets/ealaxi/paysim1`). All data and analyses represent *synthetic mobile-money simulation records*, **not** real Indian UPI or banking data.

## Current Implementation Status

- [x] **Phase 1 – Project Setup & Dataset Exploration** (monorepo scaffold, strict CSV validator with quarantine report & `isFlaggedFraud` leakage removal, Parquet caching + EDA summary CLI, synthetic smoke-test generator, unit tests)
- [x] **Phase 2 – Leakage-Free Feature Engineering** (transaction features, strictly causal rolling account features, chronological train/val/test split, anti-leakage tests)
- [x] **Phase 3 – Traditional ML Baselines** (Logistic Regression, Random Forest, optional XGBoost, Isolation Forest, PR-AUC/F1/Recall/FPR metrics, versioned artifacts & attribution helper)
- [x] **Phase 4 – Temporal Graph Analytics** (NetworkX `TemporalGraphBuilder`, centrality, communities, bounded short-cycle detection, Cytoscape.js ego-graph serializer)
- [x] **Phase 5 – GNN** (2-layer GraphSAGE encoder + Edge Classifier MLP, automatic PyG `SAGEConv` with pure-PyTorch fallback, versioned checkpoints)
- [x] **Phase 6 – Hybrid Risk Engine** (`T + G + N + B` configurable scoring, rule explanations, graceful fallback without GNN, alert generator)
- [x] **Phase 7 – FastAPI Backend & PostgreSQL** (SQLAlchemy ORM with SQLite dev fallback, scrypt+JWT auth, all REST endpoints for upload/scoring/graph/alerts/investigations/analytics)
- [x] **Phase 8 – React + Tailwind + Cytoscape.js Frontend** (all 7 pages: Auth, Overview, Transactions+Upload, Network Graph, Fraud Alerts, Investigations, Model Analytics)
- [ ] **Phase 9 – Full-Stack Integration**
- [ ] **Phase 10 – Testing, Docker & Documentation**

## Quick Start (Phase 1)

```powershell
# 1. Create and activate virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Install Phase 1 dependencies
pip install -r backend/requirements.txt

# 3. Copy environment template
Copy-Item .env.example .env

# 4. Generate a tiny smoke-test CSV (or place real PaySim PS_20174392719_1491204439457_log.csv in data/raw/)
$env:PYTHONPATH = "backend"
python -m app.data.generate_sample --output data/raw/sample_paysim_smoke.csv --rows 500

# 5. Validate CSV, cache Parquet, and generate EDA summary JSON
python -m app.data.prepare_paysim --input data/raw/sample_paysim_smoke.csv --output-dir data/processed

# 6. Run Phase 1 tests
pytest backend/tests -v
```
