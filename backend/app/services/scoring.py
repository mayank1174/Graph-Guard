"""Orchestration service connecting Phases 1-6 with SQLAlchemy persistence."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any
import uuid

import pandas as pd
from sqlalchemy.orm import Session

from app.data.validator import validate_paysim_dataframe
from app.gnn.predict import GNNFraudPredictor
from app.graph.builder import TemporalGraphBuilder
from app.graph.features import compute_graph_risk_features, extract_ego_graph_json
from app.hybrid.engine import (
    HybridRiskEngine,
    HybridThresholds,
    HybridWeights,
    generate_alerts,
)
from app.ml.features import build_feature_matrix
from app.ml.predict import MLModelPredictor
from app.models.entities import (
    Account,
    AuditLog,
    Dataset,
    FraudAlert,
    ProcessingJob,
    SystemConfig,
    Transaction,
)

DEFAULT_FRAUD_CONFIG: dict[str, float] = {
    "weight_ml": 0.35,
    "weight_gnn": 0.30,
    "weight_graph": 0.15,
    "weight_rule": 0.20,
    "threshold_medium": 40.0,
    "threshold_high": 70.0,
}


def get_active_fraud_config(db: Session) -> dict[str, float]:
    row = db.get(SystemConfig, "hybrid_config")
    if row is None or not isinstance(row.value_json, dict):
        return dict(DEFAULT_FRAUD_CONFIG)
    merged = dict(DEFAULT_FRAUD_CONFIG)
    merged.update({k: float(v) for k, v in row.value_json.items() if k in merged})
    return merged


def _find_latest_run_dir(base_dir: Path) -> Path | None:
    if not base_dir.exists():
        return None
    candidates = [
        p for p in base_dir.iterdir() if p.is_dir() and (p / "manifest.json").exists()
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def load_hybrid_engine(db: Session) -> HybridRiskEngine:
    cfg = get_active_fraud_config(db)
    return HybridRiskEngine(
        weights=HybridWeights(
            ml=cfg["weight_ml"],
            gnn=cfg["weight_gnn"],
            graph=cfg["weight_graph"],
            rule=cfg["weight_rule"],
        ),
        thresholds=HybridThresholds(
            medium=cfg["threshold_medium"],
            high=cfg["threshold_high"],
        ),
    )


def score_transactions_df(
    df: pd.DataFrame,
    db: Session,
    *,
    ml_run_dir: Path | None = None,
    gnn_run_dir: Path | None = None,
) -> tuple[pd.DataFrame, dict[str, dict[str, Any]]]:
    """Run Phases 2-6 scoring pipeline on a validated PaySim DataFrame."""
    featured_df, _ = build_feature_matrix(df)
    featured_df, node_metrics = compute_graph_risk_features(featured_df)

    ml_dir = ml_run_dir or _find_latest_run_dir(Path("artifacts/ml"))
    gnn_dir = gnn_run_dir or _find_latest_run_dir(Path("artifacts/gnn"))

    ml_scores = None
    if ml_dir is not None:
        try:
            ml_scores = MLModelPredictor(ml_dir).predict_scores(featured_df)
        except Exception:
            ml_scores = None

    gnn_scores = None
    if gnn_dir is not None:
        try:
            gnn_scores = GNNFraudPredictor(gnn_dir).predict_scores(featured_df)
        except Exception:
            gnn_scores = None

    engine = load_hybrid_engine(db)
    scored_df = engine.score_dataframe(
        featured_df,
        ml_scores=ml_scores,
        gnn_scores=gnn_scores,
    )
    return scored_df, node_metrics


def ingest_and_score_csv_bytes(
    csv_bytes: bytes,
    filename: str,
    db: Session,
    *,
    actor_id: str | None = None,
    dataset_id: str | None = None,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Validate uploaded CSV bytes, score via hybrid pipeline, and persist to DB."""
    from io import BytesIO

    raw_df = pd.read_csv(BytesIO(csv_bytes))
    valid_df, _, report = validate_paysim_dataframe(raw_df)
    report_dict = report.to_dict()

    ds = db.get(Dataset, dataset_id) if dataset_id else None
    if ds is None:
        ds = Dataset(
            uploaded_by=actor_id,
            filename=filename,
            total_rows=report.total_rows,
            valid_rows=report.valid_rows,
            rejected_rows=report.rejected_rows,
            is_synthetic=True,
            validation_report=report_dict,
            status="PROCESSING",
        )
        db.add(ds)
        db.flush()
    else:
        ds.total_rows = report.total_rows
        ds.valid_rows = report.valid_rows
        ds.rejected_rows = report.rejected_rows
        ds.validation_report = report_dict

    job = db.get(ProcessingJob, job_id) if job_id else None
    if job is not None:
        job.dataset_id = ds.id
        job.status = "PROCESSING"
        job.updated_at = datetime.now(timezone.utc)
        db.flush()

    if valid_df.empty:
        ds.status = "REJECTED"
        if job is not None:
            job.status = "COMPLETED"
            job.progress_meta = {"valid_rows": 0, "rejected_rows": report.rejected_rows, "alerts": 0}
        db.commit()
        return {"dataset_id": ds.id, "validation": report_dict, "alerts_generated": 0}

    valid_df = valid_df.copy()
    valid_df["transaction_id"] = [f"TX_{uuid.uuid4().hex[:12].upper()}" for _ in range(len(valid_df))]

    scored_df, node_metrics = score_transactions_df(valid_df, db)

    # Upsert accounts
    for acct_id, metrics in node_metrics.items():
        acct = db.get(Account, acct_id)
        if acct is None:
            acct = Account(account_id=acct_id)
            db.add(acct)
        acct.total_tx_count = int(metrics.get("degree", 0))
        acct.total_sent = float(metrics.get("total_sent", 0.0))
        acct.total_received = float(metrics.get("total_received", 0.0))
        acct.degree = int(metrics.get("degree", 0))
        acct.in_degree = int(metrics.get("in_degree", 0))
        acct.out_degree = int(metrics.get("out_degree", 0))
        acct.pagerank = float(metrics.get("pagerank", 0.0))
        acct.betweenness = float(metrics.get("betweenness", 0.0))
        acct.community_id = str(metrics.get("community_id", ""))
        acct.cycle_count = int(metrics.get("cycle_count", 0))
        acct.latest_risk_score = round(float(metrics.get("structural_risk_score", 0.0)) * 100.0, 2)
        acct.updated_at = datetime.now(timezone.utc)

    db.flush()

    # Insert transactions
    for _, row in scored_df.iterrows():
        label_val = int(row["isFraud"]) if "isFraud" in scored_df.columns else None
        tx = Transaction(
            transaction_id=str(row["transaction_id"]),
            dataset_id=ds.id,
            step=int(row["step"]),
            tx_type=str(row["type"]),
            amount=float(row["amount"]),
            sender_id=str(row["nameOrig"]),
            receiver_id=str(row["nameDest"]),
            old_balance_orig=float(row["oldbalanceOrg"]),
            new_balance_orig=float(row["newbalanceOrig"]),
            old_balance_dest=float(row["oldbalanceDest"]),
            new_balance_dest=float(row["newbalanceDest"]),
            is_fraud_label=label_val,
            risk_score=float(row["final_risk_score"]),
            risk_category=str(row["risk_category"]),
            ml_score=float(row["ml_score"]),
            gnn_score=float(row["gnn_score"]),
            graph_score=float(row["graph_score"]),
            rule_score=float(row["rule_score"]),
            detection_method=str(row["detection_method"]),
            explanation_json=row["explanation"],
        )
        db.add(tx)

    db.flush()

    # Generate & insert alerts for Medium/High risk
    alert_dicts = generate_alerts(scored_df, min_risk_category="Medium Risk")
    for ad in alert_dicts:
        db.add(
            FraudAlert(
                transaction_id=ad["transaction_id"],
                sender_account=ad["sender_account"],
                receiver_account=ad["receiver_account"],
                amount=ad["amount"],
                risk_score=ad["risk_score"],
                risk_category=ad["risk_category"],
                detection_method=ad["detection_method"],
                reasons_json=ad["reasons"],
                status=ad["status"],
            )
        )

    ds.status = "COMPLETED"
    if job is not None:
        job.status = "COMPLETED"
        job.progress_meta = {
            "valid_rows": int(len(scored_df)),
            "rejected_rows": report.rejected_rows,
            "alerts_generated": len(alert_dicts),
        }
        job.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            actor_id=actor_id,
            action="UPLOAD_DATASET",
            entity_type="dataset",
            entity_id=ds.id,
            metadata_json={"filename": filename, "valid_rows": len(scored_df), "alerts": len(alert_dicts)},
        )
    )
    db.commit()

    return {
        "dataset_id": ds.id,
        "validation": report_dict,
        "scored_rows": len(scored_df),
        "alerts_generated": len(alert_dicts),
    }


def build_ego_graph_from_db(
    db: Session,
    account_id: str,
    *,
    hops: int = 2,
    max_nodes: int = 150,
    max_edges_scan: int = 10_000,
) -> dict[str, Any]:
    """Reconstruct a bounded temporal graph from stored transactions for Cytoscape.js."""
    rows = db.query(Transaction).order_by(Transaction.step.asc()).limit(max_edges_scan).all()
    if not rows:
        return {
            "center_account": account_id,
            "hops": hops,
            "truncated": False,
            "node_count": 0,
            "edge_count": 0,
            "elements": {"nodes": [], "edges": []},
        }

    df = pd.DataFrame(
        [
            {
                "step": r.step,
                "type": r.tx_type,
                "amount": r.amount,
                "nameOrig": r.sender_id,
                "nameDest": r.receiver_id,
            }
            for r in rows
        ]
    )
    graph = TemporalGraphBuilder.build(df)
    accts = {a.account_id: a for a in db.query(Account).all()}
    node_metrics = {
        aid: {
            "degree": a.degree,
            "cycle_count": a.cycle_count,
            "community_id": a.community_id,
            "structural_risk_score": round(a.latest_risk_score / 100.0, 4),
        }
        for aid, a in accts.items()
    }
    return extract_ego_graph_json(
        graph,
        account_id,
        hops=hops,
        max_nodes=max_nodes,
        node_metrics=node_metrics,
    )


def load_model_manifests() -> list[dict[str, Any]]:
    """Read real persisted ML & GNN run manifests from ``artifacts/`` (never fabricated)."""
    manifests: list[dict[str, Any]] = []
    for kind, base in (("ml", Path("artifacts/ml")), ("gnn", Path("artifacts/gnn"))):
        if not base.exists():
            continue
        for p in sorted(base.iterdir()):
            mfile = p / "manifest.json"
            if p.is_dir() and mfile.exists():
                data = json.loads(mfile.read_text(encoding="utf-8"))
                data["kind"] = kind
                manifests.append(data)
    return manifests
