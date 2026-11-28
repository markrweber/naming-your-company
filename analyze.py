"""
analyze.py — fit Bradley-Terry, generate static + interactive plots and HTML report.

Usage:
    python analyze.py                                   # uses config.yaml + names.txt
    python analyze.py --responses path/to/responses.csv
    python analyze.py --config alt.yaml --names alt.txt --responses data/r.csv

Inputs:
    names.txt              — same file used by generate_survey.py
    data/responses.csv     — long-format CSV with columns:
                             respondent_id, name_a, name_b, winner
                             (extra columns like pair_id, name, role are passed through)

Outputs (under config.analysis.output_dir):
    ranking.csv                    — final ranking with strengths and CIs
    win_probability_matrix.csv     — full pairwise P(i beats j) matrix
    diagnostics.json               — fit statistics
    static/01_rankings.png         — modern matplotlib ranking
    static/02_win_matrix.png       — heatmap
    static/03_diagnostics.png      — fit + sample size
    static/04_head_to_head.png     — small multiples
    interactive/*.html             — Plotly equivalents
    report.html                    — single-file rollup that embeds the interactive plots
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).parent))
from src.model import (   # noqa: E402
    fit_with_ci,
    load_long_format_responses,
    model_fit_diagnostics,
)
from src.viz import (     # noqa: E402
    plot_diagnostics_interactive,
    plot_diagnostics_static,
    plot_head_to_head_interactive,
    plot_head_to_head_static,
    plot_rankings_interactive,
    plot_rankings_static,
    plot_win_matrix_interactive,
    plot_win_matrix_static,
    render_html_report,
)


def load_names(path: Path) -> list[str]:
    names: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml")
    ap.add_argument("--names", default=None)
    ap.add_argument("--responses", default=None,
                    help="Path to long-format responses CSV. Default: data/responses.csv")
    args = ap.parse_args()

    cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    names_path = Path(args.names or cfg["names"]["file"])
    names = load_names(names_path)
    if len(names) < 2:
        raise SystemExit(f"Need at least 2 names in {names_path}; found {len(names)}.")

    responses_path = Path(args.responses or "data/responses.csv")
    if not responses_path.exists():
        raise SystemExit(
            f"Responses file not found: {responses_path}\n"
            f"Collect survey responses, save them as a long-format CSV with columns "
            f"(respondent_id, name_a, name_b, winner), and pass --responses path/to/file.csv."
        )

    print(f"Loading responses from {responses_path}...")
    responses = load_long_format_responses(str(responses_path))
    n_respondents = responses["respondent_id"].nunique()
    n_responses = len(responses)
    print(f"  {n_responses} responses from {n_respondents} respondents.")

    # Filter to known names (in case respondents see names that have since been removed)
    name_set = set(names)
    valid = responses["name_a"].isin(name_set) & responses["name_b"].isin(name_set)
    if (~valid).any():
        n_drop = int((~valid).sum())
        print(f"  Dropping {n_drop} responses involving names not in names.txt.")
        responses = responses[valid].copy()

    analysis_cfg = cfg.get("analysis", {})
    out_dir = Path(analysis_cfg.get("output_dir", "outputs/analysis"))
    static_dir = out_dir / "static"
    interactive_dir = out_dir / "interactive"
    out_dir.mkdir(parents=True, exist_ok=True)
    static_dir.mkdir(parents=True, exist_ok=True)
    interactive_dir.mkdir(parents=True, exist_ok=True)

    n_bootstrap = int(analysis_cfg.get("bootstrap_iterations", 1000))
    seed = analysis_cfg.get("random_seed", 42)

    print(f"Fitting Bradley-Terry model with {n_bootstrap} bootstrap iterations...")
    result = fit_with_ci(responses, names,
                         n_bootstrap=n_bootstrap, seed=seed)

    if not result.converged:
        print(f"  ⚠  MM algorithm hit max iterations ({result.n_iter}). "
              f"Results may still be reasonable; consider increasing data density.")
    else:
        print(f"  Converged in {result.n_iter} iterations.")

    # Ranking CSV
    ranking_df = result.ranking_table()
    ranking_path = out_dir / "ranking.csv"
    ranking_df.to_csv(ranking_path, index=False)
    print(f"  Wrote {ranking_path}")

    # Win prob matrix
    prob_matrix = result.win_probability_matrix()
    prob_df = pd.DataFrame(prob_matrix, index=names, columns=names)
    prob_path = out_dir / "win_probability_matrix.csv"
    prob_df.to_csv(prob_path)
    print(f"  Wrote {prob_path}")

    # Diagnostics
    diag = model_fit_diagnostics(result)
    diag_clean = {k: v for k, v in diag.items() if k not in
                  ("observed_rates", "predicted_rates", "pair_weights")}
    diag_path = out_dir / "diagnostics.json"
    diag_path.write_text(json.dumps(diag_clean, indent=2), encoding="utf-8")
    print(f"  Wrote {diag_path}")

    # Static plots
    if analysis_cfg.get("static_plots", True):
        print("Rendering static plots (matplotlib)...")
        plot_rankings_static(result, static_dir / "01_rankings.png")
        plot_win_matrix_static(result, static_dir / "02_win_matrix.png")
        plot_diagnostics_static(result, static_dir / "03_diagnostics.png")
        plot_head_to_head_static(result, static_dir / "04_head_to_head.png")
        print(f"  Wrote {static_dir}/01..04 PNGs")

    # Interactive plots
    if analysis_cfg.get("interactive_plots", True):
        print("Rendering interactive plots (plotly)...")
        plot_rankings_interactive(result, interactive_dir / "rankings_interactive.html")
        plot_win_matrix_interactive(result, interactive_dir / "win_matrix_interactive.html")
        plot_diagnostics_interactive(result, interactive_dir / "diagnostics_interactive.html")
        plot_head_to_head_interactive(result, interactive_dir / "head_to_head_interactive.html")
        # Build the self-contained tabbed rollup report (single HTML file
        # with embedded markdown memo + inline Plotly charts).
        memo_candidates = [
            Path("audit/decision_memo.md"),
            Path("audit/report.md"),
        ]
        decision_memo_path = next((p for p in memo_candidates if p.exists()), None)
        render_html_report(
            result, interactive_dir,
            project_name=cfg["project"]["name"],
            strategy=cfg.get("pairing", {}).get("strategy", "—"),
            n_bootstrap=n_bootstrap,
            date_str=datetime.now().strftime("%B %d, %Y"),
            n_respondents=n_respondents,
            decision_memo_path=decision_memo_path,
        )
        print(f"  Wrote {interactive_dir}/*.html (open report.html for the rollup)")

    # Summary to stdout
    print()
    print("=" * 60)
    print("POWER RANKING")
    print("=" * 60)
    for _, row in ranking_df.iterrows():
        ci_str = ""
        if "ci_lower" in row and "ci_upper" in row:
            ci_str = f"  CI=[{row['ci_lower']:.2f}, {row['ci_upper']:.2f}]"
        print(f"  #{int(row['rank']):>2}  {row['name']:<18}  "
              f"strength={row['strength']:.3f}{ci_str}  "
              f"({int(row['wins'])}-{int(row['losses'])})")
    print("=" * 60)
    print(f"Weighted Pearson r (predicted vs observed): {diag['weighted_correlation']:.3f}")
    print(f"Weighted RMSE: {diag['weighted_rmse']:.3f}")
    print(f"Open {interactive_dir / 'report.html'} for the full interactive report.")


if __name__ == "__main__":
    main()
