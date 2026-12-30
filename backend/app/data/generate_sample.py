"""Generate a small synthetic PaySim-schema CSV for Phase 1 smoke testing.

This is NOT the official Kaggle PaySim dataset. It exists solely so the
validation, Parquet caching, and EDA pipeline can be verified locally before
downloading the real PaySim CSV from Kaggle.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd


def generate_synthetic_sample(output_path: Path, n_rows: int = 500, seed: int = 42) -> Path:
    rng = np.random.default_rng(seed)
    tx_types = ["PAYMENT", "TRANSFER", "CASH_OUT", "CASH_IN", "DEBIT"]
    probs = [0.35, 0.18, 0.25, 0.18, 0.04]

    accounts = [f"C{100000 + i}" for i in range(80)]
    merchants = [f"M{200000 + i}" for i in range(25)]

    rows = []
    for i in range(n_rows):
        step = int(rng.integers(1, 120))
        tx_type = str(rng.choice(tx_types, p=probs))
        amount = round(float(rng.lognormal(mean=7.5, sigma=1.2)), 2)
        orig = str(rng.choice(accounts))
        dest = str(rng.choice(merchants if tx_type == "PAYMENT" else accounts))
        if dest == orig:
            dest = accounts[(accounts.index(orig) + 1) % len(accounts)]

        old_orig = round(float(rng.uniform(amount * 0.5, amount * 4.0 + 1000)), 2)
        if tx_type == "CASH_IN":
            new_orig = round(old_orig + amount, 2)
        else:
            new_orig = round(max(0.0, old_orig - amount), 2)

        old_dest = round(float(rng.uniform(0.0, 50000.0)), 2)
        new_dest = (
            round(max(0.0, old_dest - amount), 2)
            if tx_type == "CASH_IN"
            else round(old_dest + amount, 2)
        )

        # Synthetic fraud pattern: full-balance drain on TRANSFER/CASH_OUT
        is_fraud = 0
        if tx_type in ("TRANSFER", "CASH_OUT") and i % 40 == 0:
            old_orig = amount
            new_orig = 0.0
            is_fraud = 1

        rows.append(
            {
                "step": step,
                "type": tx_type,
                "amount": amount,
                "nameOrig": orig,
                "oldbalanceOrg": old_orig,
                "newbalanceOrig": new_orig,
                "nameDest": dest,
                "oldbalanceDest": old_dest,
                "newbalanceDest": new_dest,
                "isFraud": is_fraud,
                "isFlaggedFraud": 1 if (tx_type == "TRANSFER" and amount > 200000) else 0,
            }
        )

    # Inject a small 3-hop cycle for graph smoke tests
    cycle_accts = ["C900001", "C900002", "C900003"]
    for idx in range(3):
        rows.append(
            {
                "step": 100 + idx,
                "type": "TRANSFER",
                "amount": 15000.0,
                "nameOrig": cycle_accts[idx],
                "oldbalanceOrg": 15000.0,
                "newbalanceOrig": 0.0,
                "nameDest": cycle_accts[(idx + 1) % 3],
                "oldbalanceDest": 0.0,
                "newbalanceDest": 15000.0,
                "isFraud": 1,
                "isFlaggedFraud": 0,
            }
        )

    df = pd.DataFrame(rows)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a synthetic PaySim-schema smoke CSV.")
    parser.add_argument(
        "--output",
        default=Path("data/raw/sample_paysim_smoke.csv"),
        type=Path,
        help="Output CSV path",
    )
    parser.add_argument("--rows", default=500, type=int, help="Base number of rows to generate")
    args = parser.parse_args()
    out = generate_synthetic_sample(args.output, n_rows=args.rows)
    print(f"Wrote synthetic smoke-test CSV to: {out}")


if __name__ == "__main__":
    main()
