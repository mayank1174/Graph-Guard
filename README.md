# GraphGuard

**AI-Powered Financial Fraud Detection Using Graph Analytics and Transaction Patterns**

> **Dataset Notice:** GraphGuard uses the **PaySim synthetic mobile-money dataset** (`https://www.kaggle.com/datasets/ealaxi/paysim1`). All data, smoke tests, and analyses represent *synthetic mobile-money simulation records*, **not** real Indian UPI or banking data. Composite risk scores (`0–100`) are **not** calibrated fraud probabilities unless explicitly calibrated and validated.

## Implementation Status (Phases 1–10)

- [x] **Phase 1 – Project Setup & Dataset Exploration** — Monorepo scaffold, strict PaySim CSV validator (drops `isFlaggedFraud`, quarantines invalid rows), Parquet caching + EDA JSON CLI, synthetic smoke generator.
- [x] **Phase 2 – Leakage-Free Feature Engineering** — 16 transaction features + 12 strictly causal rolling account features + chronological `step`-based train/val/test split + anti-leakage tests.
- [x] **Phase 3 – Traditional ML Baselines** — Logistic Regression, Random Forest, Isolation Forest, optional XGBoost, PR-AUC/F1/Recall/FPR evaluation, versioned artifacts + local attribution helper.
- [x] **Phase 4 – Temporal Graph Analytics** — NetworkX `TemporalGraphBuilder` (`step <= t_cutoff`), centrality, communities, WCC sizes, bounded short-cycle detection, Cytoscape.js ego-graph serializer.
- [x] **Phase 5 – Graph Neural Network (GraphSAGE)** — 2-layer GraphSAGE encoder + Edge Classifier MLP (auto-uses PyG `SAGEConv` when installed, with pure-PyTorch fallback), versioned checkpoints.
- [x] **Phase 6 – Hybrid Risk Engine** — Configurable `T + G + N + B` composite scorer (`0–100`), domain rules with plain-language reasons, graceful fallback when GNN is absent, alert generator.
- [x] **Phase 7 – FastAPI Backend & Database** — SQLAlchemy 2.0 ORM (PostgreSQL in Docker/prod, SQLite fallback locally), scrypt + HS256 JWT auth, REST endpoints for upload, scoring, graph, alerts, investigations, notes, config, and analytics.
- [x] **Phase 8 – React + Tailwind + Cytoscape.js Frontend** — All 7 pages (Auth, Overview, Transactions+Upload, Interactive Network Graph, Fraud Alerts, Investigation Centre, Model Analytics).
- [x] **Phase 9 – Full-Stack Integration** — End-to-end API proxy, live model comparison from persisted manifests, complete upload → alert → investigation → notes → audit flow.
- [x] **Phase 10 – Containerisation & Documentation** — Backend & Frontend Dockerfiles, Nginx reverse proxy, `docker-compose.yml` (PostgreSQL + Backend + Frontend + optional Neo4j `graph-db` profile).

## Architecture Overview

```text
graphguard/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI REST routers (/api/auth, /transactions, /fraud, /accounts, /investigations, /models, /analytics)
│   │   ├── core/           # Config, scrypt+JWT security, SQLAlchemy DB session
│   │   ├── data/           # PaySim CSV validator, Parquet/EDA CLI, smoke generator
│   │   ├── ml/             # Leakage-free features, metrics, train/predict baselines
│   │   ├── graph/          # TemporalGraphBuilder, NetworkX metrics, Cytoscape ego-graph
│   │   ├── gnn/            # Graph tensors, 2-layer GraphSAGE + Edge MLP, train/predict
│   │   ├── hybrid/         # Domain rule engine, weighted T+G+N+B scorer, alerts
│   │   ├── models/         # SQLAlchemy ORM schema
│   │   ├── schemas/        # Pydantic v2 schemas
│   │   ├── services/       # Full pipeline orchestration & DB persistence
│   │   └── main.py         # FastAPI app factory
│   ├── tests/              # pytest suite covering Phases 1-7
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-ml.txt
├── frontend/
│   ├── src/
│   │   ├── api/            # Axios JWT client
│   │   ├── components/     # Layout & RiskBadge
│   │   ├── context/        # AuthContext
│   │   └── pages/          # 7 dashboard pages
│   ├── Dockerfile
│   └── nginx.conf
├── artifacts/              # Versioned model checkpoints (git-ignored)
├── data/                   # Raw CSVs & cached Parquet splits (git-ignored)
└── docker-compose.yml
```

## Quick Start — Local Development

### 1. Backend API

```powershell
$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --reload --port 8000
```

Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 2. Frontend Dashboard

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`, register an analyst account, and upload a PaySim-schema CSV (e.g., `data/raw/sample_paysim_smoke.csv`).

### 3. ML / GNN CLI Pipeline

```powershell
$env:PYTHONPATH = "backend"

# Generate small smoke CSV (or place Kaggle PaySim CSV in data/raw/)
python -m app.data.generate_sample --output data/raw/sample_paysim_smoke.csv --rows 500

# Phase 1: Validate CSV & cache clean Parquet + EDA summary
python -m app.data.prepare_paysim --input data/raw/sample_paysim_smoke.csv --output-dir data/processed

# Phase 2: Build leakage-free features & chronological train/val/test splits
python -m app.ml.prepare_features --input data/processed/sample_paysim_smoke_clean.parquet --output-dir data/processed/features

# Phase 3: Train traditional ML baselines
python -m app.ml.train `
  --train data/processed/features/sample_paysim_smoke_train.parquet `
  --val data/processed/features/sample_paysim_smoke_val.parquet `
  --test data/processed/features/sample_paysim_smoke_test.parquet

# Phase 5: Train 2-layer GraphSAGE GNN
python -m app.gnn.train `
  --train data/processed/features/sample_paysim_smoke_train.parquet `
  --val data/processed/features/sample_paysim_smoke_val.parquet `
  --test data/processed/features/sample_paysim_smoke_test.parquet
```

### 4. Run Automated Tests

```powershell
$env:PYTHONPATH = "backend"
pytest backend/tests -v
```

## Quick Start — Docker Compose

```powershell
Copy-Item .env.example .env
# Edit .env and set a strong JWT_SECRET_KEY before deploying
docker compose up --build

# Optional: include Neo4j graph database container
docker compose --profile graph-db up --build
```

- Web UI: `http://localhost:5173`
- API & Docs: `http://localhost:8000/docs`
- Optional Neo4j Browser: `http://localhost:7474`

## Key API Endpoints

| Group | Endpoints |
| :--- | :--- |
| System | `GET /health` |
| Auth | `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me` |
| Ingestion & Jobs | `POST /api/transactions/upload`, `GET /api/jobs/{job_id}` |
| Transactions | `GET /api/transactions`, `GET /api/transactions/statistics`, `GET /api/transactions/{transaction_id}` |
| Fraud & Config | `POST /api/fraud/predict`, `GET /api/fraud/alerts`, `GET /api/fraud/alerts/{alert_id}`, `GET /api/fraud/summary`, `GET/PUT /api/fraud/config` |
| Accounts & Graph | `GET /api/accounts/{account_id}/graph`, `GET /api/accounts/{account_id}/risk`, `GET /api/accounts/{account_id}/transactions` |
| Investigations | `POST /api/investigations`, `GET /api/investigations`, `GET /api/investigations/{id}`, `PATCH /api/investigations/{id}`, `POST /api/investigations/{id}/notes` |
| Models & Analytics | `GET /api/models/performance`, `GET /api/models/comparison`, `GET /api/analytics/summary` |

## Anti-Leakage & Evaluation Policy

- `isFraud` is never used as an input feature.
- `isFlaggedFraud` is dropped automatically during validation to prevent target leakage.
- All account rolling features and graph snapshots are strictly causal (`step <= t_cutoff`).
- Primary evaluation metric is **PR-AUC** alongside Precision, Recall, F1, and FPR (accuracy is not used as a primary metric).
