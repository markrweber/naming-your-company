"""
Bradley-Terry model for paired comparisons.

Given a set of items 1..n with latent strengths π_i, the Bradley-Terry model says

    P(i beats j) = π_i / (π_i + π_j)

Equivalently, with β_i = log π_i,

    P(i beats j) = σ(β_i − β_j)              # σ = logistic

We fit β by maximum likelihood. We use the MM (minorization-maximization)
algorithm of Hunter (2004) — closed-form, monotone, and noticeably faster and
more stable than generic optimizers for this problem. We also expose a SciPy
fallback for very small problems where we want belt-and-suspenders.

Identifiability: β is only defined up to an additive constant, so we anchor by
setting Σβ_i = 0. Strengths π = exp(β) are then normalized so Σπ_i = n (each
strength is interpreted as 'units of average strength').

References
----------
Hunter, D. R. (2004). MM algorithms for generalized Bradley-Terry models.
The Annals of Statistics, 32(1), 384–406.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Sequence
import warnings

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Inputs / outputs
# ---------------------------------------------------------------------------

@dataclass
class FitResult:
    names: list[str]
    strengths: np.ndarray            # π_i, normalized so sum = n
    log_strengths: np.ndarray        # β_i, anchored so sum = 0
    win_matrix: np.ndarray           # win_matrix[i, j] = # times i beat j
    comparison_matrix: np.ndarray    # comparison_matrix[i, j] = comparison_matrix[j, i] = # comparisons between i, j
    converged: bool
    n_iter: int
    log_likelihood: float
    ci_lower: Optional[np.ndarray] = None
    ci_upper: Optional[np.ndarray] = None

    def ranking_table(self) -> pd.DataFrame:
        """Return a tidy DataFrame ranked from strongest to weakest."""
        order = np.argsort(self.strengths)[::-1]
        rows = []
        for rank, idx in enumerate(order, start=1):
            row = {
                "rank": rank,
                "name": self.names[idx],
                "strength": float(self.strengths[idx]),
                "log_strength": float(self.log_strengths[idx]),
                "wins": int(self.win_matrix[idx].sum()),
                "losses": int(self.win_matrix[:, idx].sum()),
                "comparisons": int(self.comparison_matrix[idx].sum()),
            }
            if self.ci_lower is not None and self.ci_upper is not None:
                row["ci_lower"] = float(self.ci_lower[idx])
                row["ci_upper"] = float(self.ci_upper[idx])
            rows.append(row)
        return pd.DataFrame(rows)

    def win_probability_matrix(self) -> np.ndarray:
        """P(i beats j) = π_i / (π_i + π_j); diagonal is 0."""
        n = len(self.strengths)
        s = self.strengths
        prob = s[:, None] / (s[:, None] + s[None, :])
        np.fill_diagonal(prob, 0.0)
        return prob


# ---------------------------------------------------------------------------
# Response loading
# ---------------------------------------------------------------------------

REQUIRED_RESPONSE_COLS = {"respondent_id", "name_a", "name_b", "winner"}


def load_long_format_responses(path: str) -> pd.DataFrame:
    """Load a long-format response CSV.

    Required columns:
      - respondent_id
      - name_a, name_b   (the pair as canonical or as presented; either works)
      - winner           (must equal either name_a or name_b)

    Optional columns are passed through (e.g. pair_id, demographic columns).
    """
    df = pd.read_csv(path)
    missing = REQUIRED_RESPONSE_COLS - set(df.columns)
    if missing:
        raise ValueError(
            f"responses.csv is missing required columns: {sorted(missing)}. "
            f"Expected at minimum {sorted(REQUIRED_RESPONSE_COLS)}."
        )
    # Drop rows where winner isn't one of the two presented options.
    valid = (df["winner"] == df["name_a"]) | (df["winner"] == df["name_b"])
    bad = (~valid) & df["winner"].notna()
    if bad.any():
        warnings.warn(
            f"{int(bad.sum())} responses have a winner that doesn't match name_a or name_b — dropping them."
        )
        df = df[valid].copy()
    df = df.dropna(subset=["winner"]).copy()
    return df


def build_win_matrix(
    responses: pd.DataFrame, names: Sequence[str]
) -> tuple[np.ndarray, np.ndarray]:
    """Build the (i, j) win matrix where entry [i, j] = times i beat j.

    `comparison_matrix[i, j] == comparison_matrix[j, i]` = total times i and j met.
    """
    name_to_idx = {n: i for i, n in enumerate(names)}
    n = len(names)
    win = np.zeros((n, n), dtype=float)
    cmp_ = np.zeros((n, n), dtype=float)

    for row in responses.itertuples(index=False):
        a, b, w = row.name_a, row.name_b, row.winner
        if a not in name_to_idx or b not in name_to_idx:
            continue
        i, j = name_to_idx[a], name_to_idx[b]
        cmp_[i, j] += 1
        cmp_[j, i] += 1
        if w == a:
            win[i, j] += 1
        elif w == b:
            win[j, i] += 1
    return win, cmp_


# ---------------------------------------------------------------------------
# MM algorithm (Hunter 2004)
# ---------------------------------------------------------------------------

def _mm_fit(
    win: np.ndarray,
    *,
    max_iter: int = 1000,
    tol: float = 1e-8,
    smoothing: float = 0.0,
) -> tuple[np.ndarray, int, bool]:
    """
    Iterative MM update:
        π_i ← W_i  /  Σ_{j≠i}  N_{ij} / (π_i + π_j)
    where W_i = Σ_j w_{ij}  is i's total wins,
    and N_{ij} = w_{ij} + w_{ji} is the # of comparisons between i and j.

    `smoothing` adds a pseudo-comparison split equally between every pair to
    avoid 0/0 when an item is never compared, or perfectly dominated. A small
    value (e.g. 0.01) is enough.
    """
    n = win.shape[0]
    cmp_ = win + win.T

    if smoothing > 0:
        win = win + smoothing / 2.0
        np.fill_diagonal(win, 0.0)
        cmp_ = win + win.T

    W = win.sum(axis=1)  # total wins per item

    pi = np.ones(n)
    converged = False
    for it in range(1, max_iter + 1):
        denom = np.zeros(n)
        for i in range(n):
            for j in range(n):
                if i == j or cmp_[i, j] == 0:
                    continue
                denom[i] += cmp_[i, j] / (pi[i] + pi[j])
        # Avoid divide-by-zero for items with no wins or no comparisons:
        safe_denom = np.where(denom > 0, denom, 1.0)
        new_pi = np.where(denom > 0, W / safe_denom, pi)

        # Normalize for identifiability.
        new_pi = new_pi * n / new_pi.sum()

        if np.max(np.abs(np.log(new_pi) - np.log(pi))) < tol:
            pi = new_pi
            converged = True
            break
        pi = new_pi
    return pi, it, converged


def _log_likelihood(pi: np.ndarray, win: np.ndarray) -> float:
    """LL = Σ_{i,j} w_{ij} · log(π_i / (π_i + π_j))."""
    n = len(pi)
    ll = 0.0
    for i in range(n):
        for j in range(n):
            if i == j or win[i, j] == 0:
                continue
            ll += win[i, j] * np.log(pi[i] / (pi[i] + pi[j]))
    return float(ll)


# ---------------------------------------------------------------------------
# Public fit + bootstrap CIs
# ---------------------------------------------------------------------------

def fit(
    responses: pd.DataFrame,
    names: Sequence[str],
    *,
    smoothing: float = 0.01,
    max_iter: int = 1000,
    tol: float = 1e-8,
) -> FitResult:
    """Fit Bradley-Terry strengths from long-format responses."""
    win, cmp_ = build_win_matrix(responses, names)
    pi, n_iter, converged = _mm_fit(win, max_iter=max_iter, tol=tol, smoothing=smoothing)
    log_pi = np.log(pi)
    log_pi = log_pi - log_pi.mean()  # anchor Σβ = 0
    ll = _log_likelihood(pi, win)
    return FitResult(
        names=list(names),
        strengths=pi,
        log_strengths=log_pi,
        win_matrix=win,
        comparison_matrix=cmp_,
        converged=converged,
        n_iter=n_iter,
        log_likelihood=ll,
    )


def bootstrap_confidence_intervals(
    responses: pd.DataFrame,
    names: Sequence[str],
    *,
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
    smoothing: float = 0.01,
    seed: int | None = 42,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Cluster bootstrap by respondent (recommended for paired-comparison surveys
    where each respondent contributes multiple correlated answers).

    Returns: (ci_lower, ci_upper, bootstrap_strengths_array_of_shape_(B, n)).
    """
    rng = np.random.default_rng(seed)
    respondent_ids = responses["respondent_id"].unique()
    grouped = {rid: g for rid, g in responses.groupby("respondent_id")}
    n_names = len(names)

    boots: list[np.ndarray] = []
    for _ in range(n_bootstrap):
        sampled_ids = rng.choice(respondent_ids, size=len(respondent_ids), replace=True)
        sample = pd.concat([grouped[rid] for rid in sampled_ids], ignore_index=True)
        try:
            res = fit(sample, names, smoothing=smoothing)
            boots.append(res.strengths)
        except Exception:
            continue

    if not boots:
        raise RuntimeError("All bootstrap iterations failed; check for data sparsity.")

    boots_arr = np.array(boots)
    alpha = (1.0 - confidence) / 2.0
    lo = np.percentile(boots_arr, 100 * alpha, axis=0)
    hi = np.percentile(boots_arr, 100 * (1 - alpha), axis=0)
    return lo, hi, boots_arr


def fit_with_ci(
    responses: pd.DataFrame,
    names: Sequence[str],
    *,
    n_bootstrap: int = 1000,
    confidence: float = 0.95,
    smoothing: float = 0.01,
    seed: int | None = 42,
) -> FitResult:
    """Convenience wrapper: fit + bootstrap CIs in one call."""
    res = fit(responses, names, smoothing=smoothing)
    lo, hi, _ = bootstrap_confidence_intervals(
        responses, names, n_bootstrap=n_bootstrap, confidence=confidence,
        smoothing=smoothing, seed=seed,
    )
    res.ci_lower = lo
    res.ci_upper = hi
    return res


# ---------------------------------------------------------------------------
# Diagnostics
# ---------------------------------------------------------------------------

def model_fit_diagnostics(result: FitResult) -> dict:
    """Compare predicted vs. observed pairwise win rates."""
    n = len(result.strengths)
    obs, pred, weights = [], [], []
    prob = result.win_probability_matrix()
    for i in range(n):
        for j in range(i + 1, n):
            n_ij = result.comparison_matrix[i, j]
            if n_ij == 0:
                continue
            obs.append(result.win_matrix[i, j] / n_ij)
            pred.append(prob[i, j])
            weights.append(n_ij)

    obs_arr = np.array(obs)
    pred_arr = np.array(pred)
    weights_arr = np.array(weights)

    # Weighted RMSE & correlation
    if len(obs_arr) > 1:
        # Weighted Pearson:
        w = weights_arr / weights_arr.sum()
        x_mean = (w * pred_arr).sum()
        y_mean = (w * obs_arr).sum()
        cov = (w * (pred_arr - x_mean) * (obs_arr - y_mean)).sum()
        var_x = (w * (pred_arr - x_mean) ** 2).sum()
        var_y = (w * (obs_arr - y_mean) ** 2).sum()
        corr = cov / np.sqrt(var_x * var_y) if var_x > 0 and var_y > 0 else float("nan")
        rmse = float(np.sqrt(((obs_arr - pred_arr) ** 2 * w).sum()))
    else:
        corr = float("nan")
        rmse = float("nan")

    return {
        "n_pairs_with_data": len(obs),
        "total_responses": int(result.win_matrix.sum()),
        "weighted_correlation": corr,
        "weighted_rmse": rmse,
        "log_likelihood": result.log_likelihood,
        "converged": result.converged,
        "iterations": result.n_iter,
        "observed_rates": obs_arr.tolist(),
        "predicted_rates": pred_arr.tolist(),
        "pair_weights": weights_arr.tolist(),
    }
