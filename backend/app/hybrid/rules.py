"""Configurable domain rule-based detection signals (B component)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd


@dataclass(frozen=True)
class RuleConfig:
    """Thresholds and weights for transparent rule-based risk detection."""

    velocity_threshold_6h: int = 3
    high_amount_threshold: float = 200_000.0
    amount_ratio_threshold: float = 5.0
    balance_error_tolerance: float = 1.0

    w_full_drain: float = 0.40
    w_balance_error: float = 0.25
    w_velocity: float = 0.20
    w_cycle: float = 0.30
    w_high_amount: float = 0.15


def evaluate_row_rules(
    row: pd.Series | dict[str, Any],
    *,
    config: RuleConfig | None = None,
) -> tuple[float, list[dict[str, Any]]]:
    """Evaluate domain fraud heuristics for one transaction row.

    Returns:
        (rule_score in [0, 1], triggered_rules list)
    """
    cfg = config or RuleConfig()
    triggered: list[dict[str, Any]] = []
    score = 0.0

    tx_type = str(row.get("type", "")).upper()
    amount = float(row.get("amount", 0.0) or 0.0)
    old_orig = float(row.get("oldbalanceOrg", 0.0) or 0.0)
    new_orig = float(row.get("newbalanceOrig", 0.0) or 0.0)

    # 1. Full balance drain on TRANSFER or CASH_OUT
    if tx_type in ("TRANSFER", "CASH_OUT") and old_orig > 0.0 and new_orig == 0.0:
        score += cfg.w_full_drain
        triggered.append(
            {
                "code": "FULL_BALANCE_DRAIN",
                "weight": cfg.w_full_drain,
                "reason": f"{tx_type} drained sender balance from {old_orig:.2f} to 0.00.",
            }
        )

    # 2. Balance-accounting mismatch
    if "orig_balance_error" in row:
        bal_err = float(row.get("orig_balance_error", 0.0) or 0.0)
    else:
        expected = (old_orig + amount) if tx_type == "CASH_IN" else (old_orig - amount)
        bal_err = expected - new_orig
    if abs(bal_err) > cfg.balance_error_tolerance:
        score += cfg.w_balance_error
        triggered.append(
            {
                "code": "BALANCE_ERROR_ANOMALY",
                "weight": cfg.w_balance_error,
                "reason": f"Sender balance mismatch of {bal_err:.2f} exceeds tolerance.",
            }
        )

    # 3. Rapid velocity burst in prior 6h window
    vel_6h = int(row.get("orig_tx_count_last_6h", 0) or 0)
    if vel_6h >= cfg.velocity_threshold_6h:
        score += cfg.w_velocity
        triggered.append(
            {
                "code": "RAPID_VELOCITY_BURST",
                "weight": cfg.w_velocity,
                "reason": f"Sender initiated {vel_6h} transactions in the prior 6 hours.",
            }
        )

    # 4. Short directed cycle participation (mule/layering indicator)
    orig_cyc = int(row.get("orig_cycle_count", 0) or 0)
    dest_cyc = int(row.get("dest_cycle_count", 0) or 0)
    if orig_cyc > 0 or dest_cyc > 0:
        score += cfg.w_cycle
        triggered.append(
            {
                "code": "SHORT_CYCLE_RELAY",
                "weight": cfg.w_cycle,
                "reason": (
                    f"Account participates in directed cycle(s) "
                    f"(sender={orig_cyc}, receiver={dest_cyc})."
                ),
            }
        )

    # 5. Unusually large amount or spike over account's historical average
    amt_ratio = float(row.get("orig_amount_vs_mean_ratio", 1.0) or 1.0)
    if amount >= cfg.high_amount_threshold or amt_ratio >= cfg.amount_ratio_threshold:
        score += cfg.w_high_amount
        triggered.append(
            {
                "code": "HIGH_AMOUNT_OUTLIER",
                "weight": cfg.w_high_amount,
                "reason": (
                    f"Transaction amount {amount:.2f} flagged "
                    f"(ratio vs. prior mean: {amt_ratio:.2f}x)."
                ),
            }
        )

    return float(min(max(score, 0.0), 1.0)), triggered
