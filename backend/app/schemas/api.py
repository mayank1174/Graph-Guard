"""Pydantic v2 API schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class RegisterRequest(BaseModel):
    email: str = Field(min_length=5, max_length=255)
    full_name: str = Field(min_length=2, max_length=255)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserResponse"


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    role: str
    created_at: datetime


class SinglePredictRequest(BaseModel):
    step: int = Field(ge=0)
    type: str
    amount: float = Field(gt=0)
    nameOrig: str = Field(min_length=1)
    oldbalanceOrg: float = Field(ge=0)
    newbalanceOrig: float = Field(ge=0)
    nameDest: str = Field(min_length=1)
    oldbalanceDest: float = Field(ge=0)
    newbalanceDest: float = Field(ge=0)


class FraudConfigUpdate(BaseModel):
    weight_ml: float = Field(ge=0.0, le=1.0, default=0.35)
    weight_gnn: float = Field(ge=0.0, le=1.0, default=0.30)
    weight_graph: float = Field(ge=0.0, le=1.0, default=0.15)
    weight_rule: float = Field(ge=0.0, le=1.0, default=0.20)
    threshold_medium: float = Field(ge=0.0, le=100.0, default=40.0)
    threshold_high: float = Field(ge=0.0, le=100.0, default=70.0)


class CreateInvestigationRequest(BaseModel):
    alert_id: str
    summary: str | None = None


class UpdateInvestigationRequest(BaseModel):
    case_status: str | None = Field(
        default=None,
        description="OPEN, IN_REVIEW, ESCALATED, RESOLVED, or FALSE_POSITIVE",
    )
    summary: str | None = None


class AddNoteRequest(BaseModel):
    note_body: str = Field(min_length=1, max_length=5000)


class TransactionSummaryResponse(BaseModel):
    transaction_id: str
    step: int
    tx_type: str
    amount: float
    sender_id: str
    receiver_id: str
    risk_score: float
    risk_category: str
    detection_method: str
    is_fraud_label: int | None = None
    explanation_json: dict[str, Any] | None = None
