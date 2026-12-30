"""REST API routes for authentication, ingestion, scoring, network, alerts, cases, and analytics."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import pandas as pd
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from app.models.entities import (
    Account,
    AuditLog,
    Dataset,
    FraudAlert,
    Investigation,
    InvestigationNote,
    ProcessingJob,
    SystemConfig,
    Transaction,
    User,
)
from app.schemas.api import (
    AddNoteRequest,
    CreateInvestigationRequest,
    FraudConfigUpdate,
    LoginRequest,
    RegisterRequest,
    SinglePredictRequest,
    TokenResponse,
    UpdateInvestigationRequest,
    UserResponse,
)
from app.services.scoring import (
    build_ego_graph_from_db,
    get_active_fraud_config,
    ingest_and_score_csv_bytes,
    load_model_manifests,
    score_transactions_df,
)

router = APIRouter(prefix="/api")
bearer_scheme = HTTPBearer(auto_error=False)

ALLOWED_CASE_STATUSES = {"OPEN", "IN_REVIEW", "ESCALATED", "RESOLVED", "FALSE_POSITIVE"}


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header.",
        )
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    user = db.get(User, payload.get("sub"))
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user no longer exists.",
        )
    return user


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


@router.post("/auth/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> UserResponse:
    email_norm = payload.email.strip().lower()
    existing = db.query(User).filter(User.email == email_norm).first()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists.",
        )
    user = User(
        email=email_norm,
        full_name=payload.full_name.strip(),
        password_hash=hash_password(payload.password),
        role="analyst",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserResponse(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        created_at=user.created_at,
    )


@router.post("/auth/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    email_norm = payload.email.strip().lower()
    user = db.query(User).filter(User.email == email_norm).first()
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )
    token = create_access_token(user.id, role=user.role)
    return TokenResponse(
        access_token=token,
        user=UserResponse(
            id=user.id,
            email=user.email,
            full_name=user.full_name,
            role=user.role,
            created_at=user.created_at,
        ),
    )


@router.get("/auth/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return UserResponse(
        id=current_user.id,
        email=current_user.email,
        full_name=current_user.full_name,
        role=current_user.role,
        created_at=current_user.created_at,
    )


# ---------------------------------------------------------------------------
# Jobs & Transactions
# ---------------------------------------------------------------------------


@router.get("/jobs/{job_id}")
def get_job_status(
    job_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    job = db.get(ProcessingJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return {
        "job_id": job.id,
        "dataset_id": job.dataset_id,
        "job_type": job.job_type,
        "status": job.status,
        "progress_meta": job.progress_meta,
        "error_message": job.error_message,
        "updated_at": job.updated_at.isoformat(),
    }


@router.post("/transactions/upload", status_code=status.HTTP_201_CREATED)
async def upload_transactions_csv(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    filename = file.filename or "upload.csv"
    if not filename.lower().endswith(".csv"):
        raise HTTPException(status_code=400, detail="Only .csv files are accepted.")

    content = await file.read()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if len(content) > max_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds {settings.max_upload_size_mb} MB upload limit.",
        )

    job = ProcessingJob(job_type="CSV_INGEST_AND_SCORE", status="PENDING")
    db.add(job)
    db.flush()

    try:
        result = ingest_and_score_csv_bytes(
            content,
            filename,
            db,
            actor_id=current_user.id,
            job_id=job.id,
        )
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=400, detail=f"Failed to process CSV: {exc}") from exc

    return {"job_id": job.id, **result}


@router.get("/transactions/statistics")
def transaction_statistics(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    total = db.query(func.count(Transaction.transaction_id)).scalar() or 0
    total_volume = db.query(func.coalesce(func.sum(Transaction.amount), 0.0)).scalar() or 0.0
    labelled_fraud = (
        db.query(func.count(Transaction.transaction_id))
        .filter(Transaction.is_fraud_label == 1)
        .scalar()
        or 0
    )
    by_type_rows = (
        db.query(Transaction.tx_type, func.count(Transaction.transaction_id), func.coalesce(func.sum(Transaction.amount), 0.0))
        .group_by(Transaction.tx_type)
        .all()
    )
    return {
        "dataset_notice": "Synthetic mobile-money data (PaySim schema). Not real Indian UPI or banking data.",
        "total_transactions": int(total),
        "total_volume": round(float(total_volume), 2),
        "historical_labelled_fraud_count": int(labelled_fraud),
        "by_type": [
            {"type": t, "count": int(c), "volume": round(float(v), 2)}
            for t, c, v in by_type_rows
        ],
    }


@router.get("/transactions")
def list_transactions(
    search: str | None = None,
    tx_type: str | None = None,
    risk_category: str | None = None,
    sort_by: str = Query(default="risk_score"),
    sort_dir: str = Query(default="desc"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    q = db.query(Transaction)
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(
            or_(
                Transaction.transaction_id.ilike(like),
                Transaction.sender_id.ilike(like),
                Transaction.receiver_id.ilike(like),
            )
        )
    if tx_type:
        q = q.filter(Transaction.tx_type == tx_type.upper())
    if risk_category:
        q = q.filter(Transaction.risk_category == risk_category)

    total = q.count()
    sort_col = {
        "risk_score": Transaction.risk_score,
        "amount": Transaction.amount,
        "step": Transaction.step,
    }.get(sort_by, Transaction.risk_score)
    q = q.order_by(sort_col.asc() if sort_dir.lower() == "asc" else sort_col.desc())
    rows = q.offset(offset).limit(limit).all()

    return {
        "total": int(total),
        "limit": limit,
        "offset": offset,
        "items": [
            {
                "transaction_id": r.transaction_id,
                "step": r.step,
                "tx_type": r.tx_type,
                "amount": r.amount,
                "sender_id": r.sender_id,
                "receiver_id": r.receiver_id,
                "risk_score": r.risk_score,
                "risk_category": r.risk_category,
                "detection_method": r.detection_method,
                "is_fraud_label": r.is_fraud_label,
            }
            for r in rows
        ],
    }


@router.get("/transactions/{transaction_id}")
def get_transaction(
    transaction_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    tx = db.get(Transaction, transaction_id)
    if tx is None:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return {
        "transaction_id": tx.transaction_id,
        "step": tx.step,
        "tx_type": tx.tx_type,
        "amount": tx.amount,
        "sender_id": tx.sender_id,
        "receiver_id": tx.receiver_id,
        "old_balance_orig": tx.old_balance_orig,
        "new_balance_orig": tx.new_balance_orig,
        "old_balance_dest": tx.old_balance_dest,
        "new_balance_dest": tx.new_balance_dest,
        "is_fraud_label": tx.is_fraud_label,
        "risk_score": tx.risk_score,
        "risk_category": tx.risk_category,
        "ml_score": tx.ml_score,
        "gnn_score": tx.gnn_score,
        "graph_score": tx.graph_score,
        "rule_score": tx.rule_score,
        "detection_method": tx.detection_method,
        "explanation_json": tx.explanation_json,
    }


# ---------------------------------------------------------------------------
# Fraud Detection, Alerts & Config
# ---------------------------------------------------------------------------


@router.post("/fraud/predict")
def predict_single_transaction(
    payload: SinglePredictRequest,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    df = pd.DataFrame([payload.model_dump()])
    scored_df, _ = score_transactions_df(df, db)
    row = scored_df.iloc[0]
    return {
        "risk_score": float(row["final_risk_score"]),
        "risk_category": str(row["risk_category"]),
        "detection_method": str(row["detection_method"]),
        "components": {
            "ml_score": float(row["ml_score"]),
            "gnn_score": float(row["gnn_score"]),
            "graph_score": float(row["graph_score"]),
            "rule_score": float(row["rule_score"]),
        },
        "explanation": row["explanation"],
        "is_calibrated_probability": False,
    }


@router.get("/fraud/config")
def get_fraud_config(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, float]:
    return get_active_fraud_config(db)


@router.put("/fraud/config")
def update_fraud_config(
    payload: FraudConfigUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, float]:
    if payload.threshold_medium >= payload.threshold_high:
        raise HTTPException(
            status_code=400,
            detail="threshold_medium must be strictly less than threshold_high.",
        )
    data = payload.model_dump()
    if sum([data["weight_ml"], data["weight_gnn"], data["weight_graph"], data["weight_rule"]]) <= 0:
        raise HTTPException(status_code=400, detail="At least one weight must be > 0.")

    row = db.get(SystemConfig, "hybrid_config")
    if row is None:
        row = SystemConfig(key="hybrid_config", value_json=data)
        db.add(row)
    else:
        row.value_json = data
        row.updated_at = datetime.now(timezone.utc)

    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="UPDATE_FRAUD_CONFIG",
            entity_type="system_config",
            entity_id="hybrid_config",
            metadata_json=data,
        )
    )
    db.commit()
    return data


@router.get("/fraud/alerts")
def list_alerts(
    risk_category: str | None = None,
    status_filter: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    q = db.query(FraudAlert)
    if risk_category:
        q = q.filter(FraudAlert.risk_category == risk_category)
    if status_filter:
        q = q.filter(FraudAlert.status == status_filter.upper())
    total = q.count()
    rows = q.order_by(FraudAlert.risk_score.desc()).offset(offset).limit(limit).all()
    return {
        "total": int(total),
        "items": [
            {
                "id": a.id,
                "transaction_id": a.transaction_id,
                "sender_account": a.sender_account,
                "receiver_account": a.receiver_account,
                "amount": a.amount,
                "risk_score": a.risk_score,
                "risk_category": a.risk_category,
                "detection_method": a.detection_method,
                "reasons": a.reasons_json or [],
                "status": a.status,
                "created_at": a.created_at.isoformat(),
            }
            for a in rows
        ],
    }


@router.get("/fraud/alerts/{alert_id}")
def get_alert(
    alert_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    alert = db.get(FraudAlert, alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    tx = db.get(Transaction, alert.transaction_id)
    return {
        "id": alert.id,
        "transaction_id": alert.transaction_id,
        "sender_account": alert.sender_account,
        "receiver_account": alert.receiver_account,
        "amount": alert.amount,
        "risk_score": alert.risk_score,
        "risk_category": alert.risk_category,
        "detection_method": alert.detection_method,
        "reasons": alert.reasons_json or [],
        "status": alert.status,
        "created_at": alert.created_at.isoformat(),
        "explanation_json": tx.explanation_json if tx else None,
    }


@router.get("/fraud/summary")
def fraud_summary(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    by_cat = dict(
        db.query(FraudAlert.risk_category, func.count(FraudAlert.id))
        .group_by(FraudAlert.risk_category)
        .all()
    )
    by_status = dict(
        db.query(FraudAlert.status, func.count(FraudAlert.id))
        .group_by(FraudAlert.status)
        .all()
    )
    total_alerts = db.query(func.count(FraudAlert.id)).scalar() or 0
    return {
        "total_generated_alerts": int(total_alerts),
        "by_risk_category": {k: int(v) for k, v in by_cat.items()},
        "by_status": {k: int(v) for k, v in by_status.items()},
    }


# ---------------------------------------------------------------------------
# Accounts & Network Graph
# ---------------------------------------------------------------------------


@router.get("/accounts/{account_id}/graph")
def account_graph(
    account_id: str,
    hops: int = Query(default=2, ge=1, le=3),
    max_nodes: int = Query(default=150, ge=5, le=300),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    return build_ego_graph_from_db(db, account_id, hops=hops, max_nodes=max_nodes)


@router.get("/accounts/{account_id}/risk")
def account_risk(
    account_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    acct = db.get(Account, account_id)
    if acct is None:
        raise HTTPException(status_code=404, detail="Account not found.")
    return {
        "account_id": acct.account_id,
        "latest_risk_score": acct.latest_risk_score,
        "degree": acct.degree,
        "in_degree": acct.in_degree,
        "out_degree": acct.out_degree,
        "pagerank": acct.pagerank,
        "betweenness": acct.betweenness,
        "community_id": acct.community_id,
        "cycle_count": acct.cycle_count,
        "total_sent": acct.total_sent,
        "total_received": acct.total_received,
    }


@router.get("/accounts/{account_id}/transactions")
def account_transactions(
    account_id: str,
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    rows = (
        db.query(Transaction)
        .filter(or_(Transaction.sender_id == account_id, Transaction.receiver_id == account_id))
        .order_by(Transaction.step.desc())
        .limit(limit)
        .all()
    )
    return {
        "account_id": account_id,
        "items": [
            {
                "transaction_id": r.transaction_id,
                "step": r.step,
                "tx_type": r.tx_type,
                "amount": r.amount,
                "sender_id": r.sender_id,
                "receiver_id": r.receiver_id,
                "risk_score": r.risk_score,
                "risk_category": r.risk_category,
            }
            for r in rows
        ],
    }


# ---------------------------------------------------------------------------
# Investigations
# ---------------------------------------------------------------------------


@router.post("/investigations", status_code=status.HTTP_201_CREATED)
def create_investigation(
    payload: CreateInvestigationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    alert = db.get(FraudAlert, payload.alert_id)
    if alert is None:
        raise HTTPException(status_code=404, detail="Referenced alert not found.")
    case = Investigation(
        alert_id=alert.id,
        assigned_to=current_user.id,
        case_status="OPEN",
        summary=payload.summary,
    )
    alert.status = "IN_REVIEW"
    db.add(case)
    db.flush()
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="CREATE_INVESTIGATION",
            entity_type="investigation",
            entity_id=case.id,
            metadata_json={"alert_id": alert.id},
        )
    )
    db.commit()
    return {
        "id": case.id,
        "alert_id": case.alert_id,
        "case_status": case.case_status,
        "summary": case.summary,
        "created_at": case.created_at.isoformat(),
    }


@router.get("/investigations")
def list_investigations(
    case_status: str | None = None,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    q = db.query(Investigation)
    if case_status:
        q = q.filter(Investigation.case_status == case_status.upper())
    rows = q.order_by(Investigation.updated_at.desc()).all()
    return {
        "total": len(rows),
        "items": [
            {
                "id": c.id,
                "alert_id": c.alert_id,
                "assigned_to": c.assigned_to,
                "case_status": c.case_status,
                "summary": c.summary,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in rows
        ],
    }


@router.get("/investigations/{investigation_id}")
def get_investigation(
    investigation_id: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    case = db.get(Investigation, investigation_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    return {
        "id": case.id,
        "alert_id": case.alert_id,
        "assigned_to": case.assigned_to,
        "case_status": case.case_status,
        "summary": case.summary,
        "updated_at": case.updated_at.isoformat(),
        "notes": [
            {
                "id": n.id,
                "author_id": n.author_id,
                "note_body": n.note_body,
                "created_at": n.created_at.isoformat(),
            }
            for n in case.notes
        ],
    }


@router.patch("/investigations/{investigation_id}")
def update_investigation(
    investigation_id: str,
    payload: UpdateInvestigationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    case = db.get(Investigation, investigation_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    if payload.case_status is not None:
        st = payload.case_status.upper()
        if st not in ALLOWED_CASE_STATUSES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid case_status. Allowed: {sorted(ALLOWED_CASE_STATUSES)}",
            )
        case.case_status = st
        alert = db.get(FraudAlert, case.alert_id)
        if alert is not None:
            alert.status = st
    if payload.summary is not None:
        case.summary = payload.summary
    case.updated_at = datetime.now(timezone.utc)
    db.add(
        AuditLog(
            actor_id=current_user.id,
            action="UPDATE_INVESTIGATION",
            entity_type="investigation",
            entity_id=case.id,
            metadata_json=payload.model_dump(exclude_none=True),
        )
    )
    db.commit()
    return {
        "id": case.id,
        "case_status": case.case_status,
        "summary": case.summary,
        "updated_at": case.updated_at.isoformat(),
    }


@router.post("/investigations/{investigation_id}/notes", status_code=status.HTTP_201_CREATED)
def add_investigation_note(
    investigation_id: str,
    payload: AddNoteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    case = db.get(Investigation, investigation_id)
    if case is None:
        raise HTTPException(status_code=404, detail="Investigation not found.")
    note = InvestigationNote(
        investigation_id=case.id,
        author_id=current_user.id,
        note_body=payload.note_body,
    )
    case.updated_at = datetime.now(timezone.utc)
    db.add(note)
    db.commit()
    db.refresh(note)
    return {
        "id": note.id,
        "investigation_id": note.investigation_id,
        "author_id": note.author_id,
        "note_body": note.note_body,
        "created_at": note.created_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Model Analytics & Dashboard Summary
# ---------------------------------------------------------------------------


@router.get("/models/performance")
def models_performance(_: User = Depends(get_current_user)) -> dict[str, Any]:
    manifests = load_model_manifests()
    return {"runs": manifests, "count": len(manifests)}


@router.get("/models/comparison")
def models_comparison(_: User = Depends(get_current_user)) -> dict[str, Any]:
    manifests = load_model_manifests()
    rows = []
    for m in manifests:
        if m.get("kind") == "ml":
            for model_name, meta in m.get("models", {}).items():
                rows.append(
                    {
                        "run_id": m["run_id"],
                        "model": model_name,
                        "kind": "ml",
                        "val_metrics": meta.get("val_metrics"),
                        "test_metrics": meta.get("test_metrics"),
                    }
                )
        elif m.get("kind") == "gnn":
            rows.append(
                {
                    "run_id": m["run_id"],
                    "model": m.get("model_architecture", "GraphSAGE"),
                    "kind": "gnn",
                    "val_metrics": m.get("val_metrics"),
                    "test_metrics": m.get("test_metrics"),
                }
            )
    return {"comparison": rows}


@router.get("/analytics/summary")
def analytics_summary(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
) -> dict[str, Any]:
    total_tx = db.query(func.count(Transaction.transaction_id)).scalar() or 0
    labelled_fraud = (
        db.query(func.count(Transaction.transaction_id))
        .filter(Transaction.is_fraud_label == 1)
        .scalar()
        or 0
    )
    total_alerts = db.query(func.count(FraudAlert.id)).scalar() or 0
    high_risk_accounts = (
        db.query(func.count(Account.account_id))
        .filter(Account.latest_risk_score >= 40.0)
        .scalar()
        or 0
    )
    open_cases = (
        db.query(func.count(Investigation.id))
        .filter(Investigation.case_status.in_(["OPEN", "IN_REVIEW", "ESCALATED"]))
        .scalar()
        or 0
    )
    return {
        "dataset_notice": "Synthetic mobile-money data (PaySim schema). Not real Indian UPI or banking data.",
        "total_transactions": int(total_tx),
        "historical_labelled_fraud_count": int(labelled_fraud),
        "current_suspicious_alerts": int(total_alerts),
        "high_risk_accounts": int(high_risk_accounts),
        "open_investigations": int(open_cases),
    }
