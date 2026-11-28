"""
Generate synthetic responses to test the toolkit end-to-end.
Uses 'true' Bradley-Terry strengths and simulates respondents according to the
balanced pairing assignment from generate_survey.py.

Usage:
    python tools/generate_synthetic_responses.py --out data/responses.csv
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

import numpy as np
import yaml

sys.path.insert(0, str(Path(__file__).parent.parent))
from src.pairing import build_survey_plan  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--out", default="data/responses.csv")
    ap.add_argument("--n-respondents", type=int, default=None)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    names_path = Path(cfg["names"]["file"])
    names = [l.strip() for l in names_path.read_text().splitlines()
             if l.strip() and not l.strip().startswith("#")]

    n_resp = args.n_respondents or cfg["pairing"].get("expected_respondents", 50)

    # Assign true strengths drawn from a log-normal so the spread is realistic.
    rng = np.random.default_rng(args.seed)
    log_strengths = rng.normal(loc=0.0, scale=0.6, size=len(names))
    strengths = np.exp(log_strengths)
    strengths = strengths * len(strengths) / strengths.sum()
    name_to_strength = dict(zip(names, strengths))
    print("True strengths (sorted):")
    for n, s in sorted(name_to_strength.items(), key=lambda kv: -kv[1]):
        print(f"  {n:<14} {s:.3f}")

    plan = build_survey_plan(
        names,
        strategy=cfg["pairing"]["strategy"],
        pairs_per_respondent=cfg["pairing"].get("pairs_per_respondent"),
        expected_respondents=n_resp,
        randomize_within_pair=True,
        shuffle_pair_order=True,
        seed=args.seed,
    )

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with open(args.out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["respondent_id", "pair_id", "name_a", "name_b", "winner"])
        for assignment in plan.assignments:
            rid = f"r-{assignment.respondent_id:03d}"
            for pid, left, right in assignment.presented_pairs:
                pa = name_to_strength[left]
                pb = name_to_strength[right]
                p_left_wins = pa / (pa + pb)
                winner = left if rng.random() < p_left_wins else right
                w.writerow([rid, pid, left, right, winner])

    print(f"\nWrote synthetic responses → {args.out}")


if __name__ == "__main__":
    main()
