from io import BytesIO
from pathlib import Path
import sys

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import build_engine, get_db, init_db
from app.data.generate_sample import generate_synthetic_sample
from app.main import create_app


def _make_client(tmp_path: Path) -> TestClient:
    db_path = tmp_path / "test_graphguard.db"
    engine = build_engine(f"sqlite:///{db_path}")
    init_db(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)

    app = create_app()

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def test_full_api_workflow(tmp_path: Path):
    client = _make_client(tmp_path)

    # 1. Health check
    assert client.get("/health").status_code == 200

    # 2. Protected route rejects unauthenticated access
    assert client.get("/api/analytics/summary").status_code == 401

    # 3. Register + Login + /me
    reg = client.post(
        "/api/auth/register",
        json={
            "email": "analyst@graphguard.dev",
            "full_name": "Test Analyst",
            "password": "StrongPassword123!",
        },
    )
    assert reg.status_code == 201

    login = client.post(
        "/api/auth/login",
        json={"email": "analyst@graphguard.dev", "password": "StrongPassword123!"},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "analyst@graphguard.dev"

    # 4. Upload synthetic smoke CSV
    csv_path = tmp_path / "upload.csv"
    generate_synthetic_sample(csv_path, n_rows=80, seed=5)
    with csv_path.open("rb") as fh:
        up = client.post(
            "/api/transactions/upload",
            headers=headers,
            files={"file": ("upload.csv", fh, "text/csv")},
        )
    assert up.status_code == 201
    up_data = up.json()
    assert up_data["scored_rows"] > 0
    assert up_data["job_id"]

    # 5. Job status, transactions & stats
    job = client.get(f"/api/jobs/{up_data['job_id']}", headers=headers)
    assert job.status_code == 200
    assert job.json()["status"] == "COMPLETED"

    tx_list = client.get("/api/transactions?limit=10", headers=headers)
    assert tx_list.status_code == 200
    assert tx_list.json()["total"] > 0

    stats = client.get("/api/transactions/statistics", headers=headers)
    assert stats.status_code == 200
    assert "synthetic" in stats.json()["dataset_notice"].lower()

    # 6. Single-transaction prediction
    pred = client.post(
        "/api/fraud/predict",
        headers=headers,
        json={
            "step": 50,
            "type": "TRANSFER",
            "amount": 250000.0,
            "nameOrig": "C900001",
            "oldbalanceOrg": 250000.0,
            "newbalanceOrig": 0.0,
            "nameDest": "C900002",
            "oldbalanceDest": 0.0,
            "newbalanceDest": 250000.0,
        },
    )
    assert pred.status_code == 200
    assert pred.json()["is_calibrated_probability"] is False
    assert 0.0 <= pred.json()["risk_score"] <= 100.0

    # 7. Config update validation
    bad_cfg = client.put(
        "/api/fraud/config",
        headers=headers,
        json={"threshold_medium": 80.0, "threshold_high": 40.0},
    )
    assert bad_cfg.status_code == 400

    # 8. Account ego-graph for injected cycle node C900001
    ego = client.get("/api/accounts/C900001/graph?hops=2", headers=headers)
    assert ego.status_code == 200
    assert ego.json()["node_count"] >= 3

    # 9. Alerts & Investigation lifecycle
    alerts = client.get("/api/fraud/alerts", headers=headers)
    assert alerts.status_code == 200
    if alerts.json()["total"] > 0:
        alert_id = alerts.json()["items"][0]["id"]
        case = client.post(
            "/api/investigations",
            headers=headers,
            json={"alert_id": alert_id, "summary": "Reviewing cycle pattern."},
        )
        assert case.status_code == 201
        case_id = case.json()["id"]

        note = client.post(
            f"/api/investigations/{case_id}/notes",
            headers=headers,
            json={"note_body": "Verified sender drained balance to zero."},
        )
        assert note.status_code == 201

        upd = client.patch(
            f"/api/investigations/{case_id}",
            headers=headers,
            json={"case_status": "RESOLVED"},
        )
        assert upd.status_code == 200
        assert upd.json()["case_status"] == "RESOLVED"

    # 10. Model analytics & dashboard summary
    summary = client.get("/api/analytics/summary", headers=headers)
    assert summary.status_code == 200
    assert summary.json()["total_transactions"] == up_data["scored_rows"]

    comp = client.get("/api/models/comparison", headers=headers)
    assert comp.status_code == 200
