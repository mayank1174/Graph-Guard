# GraphGuard 🛡️

**AI-Powered Financial Fraud Detection & Investigation Platform**

GraphGuard helps fraud analysts detect suspicious financial transactions and coordinated account networks. Instead of checking transactions one by one, it analyzes **behavior + relationships** using four combined signals:

1. **Traditional ML (`T`)** — Logistic Regression, Random Forest, Isolation Forest, and optional XGBoost.
2. **Graph Neural Network (`G`)** — 2-layer **GraphSAGE** node encoder + transaction edge classifier (uses PyTorch Geometric `SAGEConv` when installed, with a pure-PyTorch fallback).
3. **Graph Analytics (`N`)** — NetworkX temporal directed graphs for degree, PageRank, betweenness centrality, communities, connected components, and short-cycle detection (`A → B → C → A`).
4. **Rule-Based Heuristics (`B`)** — Transparent domain rules (full balance drain, balance mismatch, rapid 6h velocity bursts, cycle participation, amount spikes) with plain-language explanations.

> **Important Data Disclaimer:** GraphGuard uses the **PaySim synthetic mobile-money dataset** ([Kaggle link](https://www.kaggle.com/datasets/ealaxi/paysim1)). It is **synthetic simulation data**, **not** real Indian UPI or banking data. Composite risk scores (`0–100`) are meant to assist **human review** and are **not** calibrated fraud probabilities unless explicitly calibrated and validated.

---

## Table of Contents

- [How to Run Locally (Quick Start)](#how-to-run-locally-quick-start)
- [First-Time Walkthrough](#first-time-walkthrough)
- [Where Data & Databases Are Stored](#where-data--databases-are-stored)
- [Running with Docker Compose](#running-with-docker-compose)
- [ML & GNN Pipeline (CLI Commands)](#ml--gnn-pipeline-cli-commands)
- [Dashboard Pages](#dashboard-pages)
- [Project Structure](#project-structure)
- [REST API Reference](#rest-api-reference)
- [Evaluation & Anti-Leakage Rules](#evaluation--anti-leakage-rules)
- [Running Automated Tests](#running-automated-tests)

---

## How to Run Locally (Quick Start)

### Prerequisites
- **Python 3.11+**
- **Node.js 18+** (npm included)

Open **two PowerShell terminals** inside the project root folder:

### Terminal 1 — Start the Backend API (`http://127.0.0.1:8000`)

```powershell
# (Optional first-time install if dependencies are missing)
pip install -r backend/requirements.txt
pip install fastapi uvicorn sqlalchemy python-multipart scikit-learn joblib networkx

$env:PYTHONPATH = "backend"
python -m uvicorn app.main:app --reload --port 8000
```

- **Swagger API Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/health`

### Terminal 2 — Start the Frontend Dashboard (`http://localhost:5173`)

```powershell
cd frontend
npm install
npm run dev
```

Open **`http://localhost:5173`** in your browser.

---

## First-Time Walkthrough

1. Open **`http://localhost:5173`** and click **Register** to create an analyst account (password min 8 characters).
2. Go to **Transactions** → click **Upload CSV** → choose `data/raw/sample_paysim_smoke.csv` *(or your own PaySim-schema CSV)*.
3. Check the dashboard:
   - **Overview** — KPI cards separating *Historical Labelled Fraud* from *Generated Suspicious Alerts*, plus volume chart.
   - **Network Graph** — search **`C900001`** (2 hops) to explore the injected 3-hop cycle interactively.
   - **Fraud Alerts** — review reasons and click **Open Investigation**.
   - **Investigations** — add analyst notes and update case status (`OPEN → IN_REVIEW → ESCALATED / RESOLVED / FALSE_POSITIVE`).
   - **Model Analytics** — inspect live metrics loaded directly from saved model manifests under `artifacts/`.

---

## Where Data & Databases Are Stored

| Mode | Storage | Location | What It Contains |
| :--- | :--- | :--- | :--- |
| **Localhost (Default)** | SQLite database | `./graphguard.db` | Users, datasets, jobs, accounts, transactions, alerts, investigations, notes, config, audit logs |
| **Localhost / CLI** | Raw CSVs | `data/raw/` | Uploaded / smoke-test / Kaggle PaySim CSV files |
| **Localhost / CLI** | Processed Parquet | `data/processed/` | Validated Parquet cache, quarantined rejected CSVs, EDA JSON summaries |
| **Localhost / CLI** | Split Features | `data/processed/features/` | Chronological `*_train.parquet`, `*_val.parquet`, `*_test.parquet`, feature manifest JSON |
| **Localhost / Docker** | ML Artifacts | `artifacts/ml/<run_id>/` | `logistic_regression.joblib`, `random_forest.joblib`, `isolation_forest.joblib`, `scaler.joblib`, `manifest.json` |
| **Localhost / Docker** | GNN Artifacts | `artifacts/gnn/<run_id>/` | `graphsage.pt`, `node_scaler.joblib`, `edge_scaler.joblib`, `manifest.json` |
| **Docker Compose** | PostgreSQL | Docker volume `pg_data` | Same relational tables as SQLite above |
| **Docker (Optional)** | Neo4j (`graph-db`) | Docker volume `neo4j_data` | Optional graph database profile |

> **Tip:** To use PostgreSQL locally instead of SQLite, copy `.env.example` to `.env` and set `DATABASE_URL`. Large data files and model artifacts are excluded from Git via `.gitignore`.

---

## Running with Docker Compose

```powershell
Copy-Item .env.example .env
# Edit .env and set a strong JWT_SECRET_KEY before deploying

# Core stack: PostgreSQL + FastAPI Backend + React Frontend (Nginx)
docker compose up --build

# Optional: include Neo4j graph database
docker compose --profile graph-db up --build
```

- **Web App:** `http://localhost:5173`
- **Backend API & Docs:** `http://localhost:8000/docs`
- **Optional Neo4j Browser:** `http://localhost:7474`

---

## ML & GNN Pipeline (CLI Commands)

Run these from the project root to generate real metrics on the full PaySim CSV (or a quick smoke test):

```powershell
$env:PYTHONPATH = "backend"

# 1. Generate a small synthetic smoke CSV (skip if using Kaggle PaySim CSV)
python -m app.data.generate_sample --output data/raw/sample_paysim_smoke.csv --rows 500

# 2. Validate CSV, drop isFlaggedFraud, cache clean Parquet, and emit EDA JSON
python -m app.data.prepare_paysim `
  --input data/raw/sample_paysim_smoke.csv `
  --output-dir data/processed

# 3. Engineer 28 leakage-free features & create chronological train/val/test splits
python -m app.ml.prepare_features `
  --input data/processed/sample_paysim_smoke_clean.parquet `
  --output-dir data/processed/features

# 4. Train traditional ML baselines (LogReg, Random Forest, Isolation Forest, optional XGBoost)
python -m app.ml.train `
  --train data/processed/features/sample_paysim_smoke_train.parquet `
  --val data/processed/features/sample_paysim_smoke_val.parquet `
  --test data/processed/features/sample_paysim_smoke_test.parquet

# 5. Train 2-layer GraphSAGE GNN edge classifier
python -m app.gnn.train `
  --train data/processed/features/sample_paysim_smoke_train.parquet `
  --val data/processed/features/sample_paysim_smoke_val.parquet `
  --test data/processed/features/sample_paysim_smoke_test.parquet
```

---

## Dashboard Pages

| Page | Route | Description |
| :--- | :--- | :--- |
| **Login / Register** | `/login`, `/register` | Secure scrypt + JWT authentication |
| **Overview** | `/` | KPI summary, transaction-type chart, recent suspicious alerts |
| **Transactions** | `/transactions` | CSV upload, search/filter table, detail modal with `T/G/N/B` score breakdown |
| **Network Graph** | `/network` | Interactive Cytoscape.js directed ego-graph (capped at 150 nodes) |
| **Fraud Alerts** | `/alerts` | Prioritized alert queue with plain-language reasons & case creation |
| **Investigations** | `/investigations` | Case management, analyst notes, status transitions, audit trail |
| **Model Analytics** | `/models` | Live PR-AUC, Precision, Recall, F1 & FPR loaded from `artifacts/` manifests |

---

## Project Structure

```text
graphguard/
├── backend/
│   ├── app/
│   │   ├── api/            # REST API routers
│   │   ├── core/           # Config, scrypt+JWT auth, SQLAlchemy DB session
│   │   ├── data/           # PaySim validator, Parquet/EDA CLI, smoke generator
│   │   ├── ml/             # Feature engineering, metrics, baseline train/predict
│   │   ├── graph/          # TemporalGraphBuilder, NetworkX metrics, ego-graph JSON
│   │   ├── gnn/            # Graph tensors, 2-layer GraphSAGE + Edge MLP
│   │   ├── hybrid/         # Rule engine, weighted T+G+N+B scorer, alert generator
│   │   ├── models/         # SQLAlchemy ORM models
│   │   ├── schemas/        # Pydantic v2 request/response schemas
│   │   ├── services/       # Full scoring & ingestion orchestration
│   │   └── main.py         # FastAPI app entrypoint
│   ├── tests/              # Automated pytest suite (Phases 1–7)
│   ├── Dockerfile
│   ├── requirements.txt
│   └── requirements-ml.txt
├── frontend/
│   ├── public/favicon.svg  # GraphGuard SVG favicon
│   ├── src/
│   │   ├── api/            # Axios client with JWT interceptor
│   │   ├── components/     # Layout & RiskBadge
│   │   ├── context/        # AuthContext
│   │   └── pages/          # All 7 React pages
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── artifacts/              # Saved model checkpoints & manifests (git-ignored)
├── data/                   # Raw CSVs & cached Parquet splits (git-ignored)
├── .env.example            # Environment variable template
└── docker-compose.yml      # Full-stack Docker setup (+ optional Neo4j profile)
```

---

## REST API Reference

| Group | Method & Endpoint | Description |
| :--- | :--- | :--- |
| **System** | `GET /health` | API health check |
| **Auth** | `POST /api/auth/register` | Create analyst account |
| | `POST /api/auth/login` | Sign in and receive JWT token |
| | `GET /api/auth/me` | Current user profile |
| **Jobs** | `GET /api/jobs/{job_id}` | Ingestion/scoring job status |
| **Transactions** | `POST /api/transactions/upload` | Upload & score PaySim CSV |
| | `GET /api/transactions` | Search, filter, sort & paginate transactions |
| | `GET /api/transactions/statistics` | Volume & type breakdown |
| | `GET /api/transactions/{transaction_id}` | Full detail + score breakdown |
| **Fraud & Rules** | `POST /api/fraud/predict` | Score a single transaction |
| | `GET /api/fraud/alerts` | List generated alerts |
| | `GET /api/fraud/alerts/{alert_id}` | Alert detail & explanations |
| | `GET /api/fraud/summary` | Alert counts by tier & status |
| | `GET / PUT /api/fraud/config` | View or update hybrid weights & thresholds |
| **Network** | `GET /api/accounts/{account_id}/graph` | Bounded Cytoscape.js ego-graph |
| | `GET /api/accounts/{account_id}/risk` | Account centrality & risk profile |
| | `GET /api/accounts/{account_id}/transactions` | Account history |
| **Investigations** | `POST /api/investigations` | Open case from an alert |
| | `GET /api/investigations` | List cases |
| | `GET / PATCH /api/investigations/{id}` | View or update case status/summary |
| | `POST /api/investigations/{id}/notes` | Append analyst note |
| **Analytics** | `GET /api/models/performance` | Raw manifests for saved model runs |
| | `GET /api/models/comparison` | Side-by-side model comparison table |
| | `GET /api/analytics/summary` | Overview dashboard KPIs |

---

## Evaluation & Anti-Leakage Rules

- **`isFraud`** is strictly separated and never used as a predictive feature.
- **`isFlaggedFraud`** is automatically dropped during validation to avoid target leakage.
- All rolling account features and graph snapshots are strictly causal (`step <= t_cutoff`) so future edges never leak into past predictions.
- Chronological train/val/test splits by `step` are used instead of random shuffling.
- Because fraud datasets are heavily imbalanced, **PR-AUC** is the primary ranking metric alongside Precision, Recall, F1, and False Positive Rate (**accuracy is not used as a primary metric**).

---

## Running Automated Tests

```powershell
$env:PYTHONPATH = "backend"
pytest backend/tests -v
```

All 20 unit and API integration tests cover validation, anti-leakage guarantees, ML baselines, temporal graph analytics, GraphSAGE training/reloading, hybrid risk scoring, and the full FastAPI workflow.

---

## Project Roadmap Status

- [x] Phase 1 – Setup, CSV Validation & EDA
- [x] Phase 2 – Leakage-Free Feature Engineering
- [x] Phase 3 – Traditional ML Baselines
- [x] Phase 4 – Temporal Graph Analytics (NetworkX)
- [x] Phase 5 – Graph Neural Network (GraphSAGE)
- [x] Phase 6 – Hybrid Risk Engine (`T + G + N + B`)
- [x] Phase 7 – FastAPI Backend & Database (PostgreSQL / SQLite)
- [x] Phase 8 – React + Tailwind + Cytoscape.js Frontend
- [x] Phase 9 – Full-Stack Integration
- [x] Phase 10 – Docker Compose, Nginx Proxy & Documentation
