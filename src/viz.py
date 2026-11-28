"""
Visualizations for Bradley-Terry results.

We produce four canonical views, each in two formats:

  1. Rankings with 95% CIs   (horizontal dot/bar chart, sorted)
  2. Win probability matrix  (ordered heatmap)
  3. Model fit diagnostics   (predicted vs observed scatter + sample size bars)
  4. Head-to-head detail     (small multiples, top performers vs all opponents)

Static format: matplotlib PNG (great for slides, Notion, Linear).
Interactive format: Plotly HTML (great for exploration; hover, zoom, export).

Design philosophy (2026 best practices):
  - Honest scales; show uncertainty.
  - Order categories by the thing you care about (rank).
  - Strip chart junk; rely on whitespace.
  - One sequential or one diverging palette per chart, never rainbow.
  - Direct labels > legends.
  - Sans-serif, restrained color, soft gridlines.
"""
from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence

import matplotlib.pyplot as plt
import matplotlib.patheffects as path_effects
import numpy as np
import pandas as pd

from .model import FitResult, model_fit_diagnostics

# ---------------------------------------------------------------------------
# Shared design tokens
# ---------------------------------------------------------------------------

# Single-hue ramp + neutrals. Calm, modern, slide-friendly.
PRIMARY = "#1F4E79"
PRIMARY_SOFT = "#7BA7C7"
ACCENT = "#D97706"     # warm contrast for "below 50%" / reference
SUCCESS = "#15803D"
NEUTRAL = "#4B5563"
GRID = "#E5E7EB"
TEXT = "#111827"
SUBTLE = "#6B7280"
BG = "#FFFFFF"


def _apply_static_style() -> None:
    plt.rcParams.update(
        {
            "font.family": "sans-serif",
            "font.sans-serif": ["Inter", "Helvetica Neue", "Helvetica", "Arial", "DejaVu Sans"],
            "font.size": 11,
            "axes.titlesize": 14,
            "axes.titleweight": "bold",
            "axes.titlepad": 14,
            "axes.labelsize": 11,
            "axes.labelcolor": TEXT,
            "axes.edgecolor": GRID,
            "axes.linewidth": 0.8,
            "axes.facecolor": BG,
            "figure.facecolor": BG,
            "xtick.color": SUBTLE,
            "ytick.color": SUBTLE,
            "xtick.labelsize": 10,
            "ytick.labelsize": 10,
            "grid.color": GRID,
            "grid.linewidth": 0.7,
            "savefig.facecolor": BG,
            "savefig.edgecolor": "none",
            "savefig.bbox": "tight",
            "savefig.dpi": 200,
            "legend.frameon": False,
            "legend.fontsize": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
        }
    )


# ---------------------------------------------------------------------------
# Static (matplotlib) plots
# ---------------------------------------------------------------------------

def plot_rankings_static(result: FitResult, out_path: Path) -> Path:
    _apply_static_style()
    df = result.ranking_table()
    df = df.sort_values("rank", ascending=False)  # so rank 1 ends up at top in barh

    has_ci = "ci_lower" in df.columns and "ci_upper" in df.columns

    fig, ax = plt.subplots(figsize=(10, max(4.5, 0.55 * len(df) + 2.0)))
    y = np.arange(len(df))

    # Confidence interval line
    if has_ci:
        for i, (_, row) in enumerate(df.iterrows()):
            ax.plot([row["ci_lower"], row["ci_upper"]], [i, i],
                    color=PRIMARY_SOFT, linewidth=4, alpha=0.6, solid_capstyle="round")

    # Strength dot
    ax.scatter(df["strength"], y, s=110, color=PRIMARY, zorder=3,
               edgecolors="white", linewidths=1.5)

    # Y-tick labels combine rank + name so they never overlap
    rank_labels = [f"#{int(r):>2}  {n}" for r, n in zip(df["rank"], df["name"])]
    ax.set_yticks(y)
    ax.set_yticklabels(rank_labels, fontsize=11, color=TEXT,
                       fontfamily="monospace")
    ax.tick_params(axis="y", left=False)

    # Strength value to the right of each dot
    x_max = (df["ci_upper"].max() if has_ci else df["strength"].max())
    pad = x_max * 0.025
    for i, (_, row) in enumerate(df.iterrows()):
        right = row["ci_upper"] if has_ci else row["strength"]
        ax.text(right + pad, i, f'{row["strength"]:.2f}',
                ha="left", va="center", fontsize=10, color=TEXT)

    ax.set_xlabel("Bradley-Terry strength  (1.0 = average)", color=TEXT)
    ax.axvline(1.0, color=NEUTRAL, linewidth=0.8, linestyle="--", alpha=0.5)
    ax.text(1.0, len(df) - 0.4, " average", color=NEUTRAL,
            fontsize=9, alpha=0.7, ha="left", va="bottom")

    ax.spines["left"].set_visible(False)
    ax.grid(axis="x", alpha=0.7)
    ax.set_axisbelow(True)
    ax.set_ylim(-0.7, len(df) - 0.3)
    ax.set_xlim(0, x_max * 1.13)

    ax.set_title("Ranking by Bradley-Terry strength", loc="left",
                 fontsize=15, color=TEXT, pad=22)
    ax.text(0, 1.02,
            "Dot is the point estimate; bar is the 95% bootstrap interval."
            if has_ci else "Dot is the point estimate.",
            transform=ax.transAxes, fontsize=10, color=SUBTLE)

    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_win_matrix_static(result: FitResult, out_path: Path) -> Path:
    _apply_static_style()
    prob = result.win_probability_matrix()
    order = np.argsort(result.strengths)[::-1]
    p = prob[order][:, order]
    labels = [result.names[i] for i in order]

    fig, ax = plt.subplots(figsize=(0.55 * len(labels) + 4, 0.55 * len(labels) + 3.5))
    cmap = plt.get_cmap("RdBu_r")
    np.fill_diagonal(p, np.nan)
    im = ax.imshow(p, vmin=0, vmax=1, cmap=cmap, aspect="equal")

    ax.set_xticks(range(len(labels)))
    ax.set_yticks(range(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_yticklabels(labels)
    ax.tick_params(left=False, bottom=False)

    for i in range(len(labels)):
        for j in range(len(labels)):
            if i == j:
                continue
            v = p[i, j]
            txt_color = "white" if (v < 0.3 or v > 0.7) else TEXT
            ax.text(j, i, f"{v:.2f}", ha="center", va="center",
                    fontsize=8.5, color=txt_color)

    cbar = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.03)
    cbar.set_label("P(row beats column)", color=TEXT)
    cbar.outline.set_visible(False)

    fig.suptitle("Pairwise win probabilities",
                 x=0.05, y=0.98, ha="left", fontsize=15, color=TEXT, fontweight="bold")
    fig.text(0.05, 0.945,
             "Rows and columns are ordered by overall rank (strongest top-left).",
             ha="left", fontsize=10, color=SUBTLE)
    for s in ax.spines.values():
        s.set_visible(False)

    fig.tight_layout(rect=[0, 0, 1, 0.92])
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_diagnostics_static(result: FitResult, out_path: Path) -> Path:
    _apply_static_style()
    diag = model_fit_diagnostics(result)
    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))

    # Left: predicted vs observed
    ax = axes[0]
    obs = np.array(diag["observed_rates"])
    pred = np.array(diag["predicted_rates"])
    weights = np.array(diag["pair_weights"])
    sizes = 30 + (weights / weights.max()) * 250 if weights.size else 60
    ax.scatter(pred, obs, s=sizes, color=PRIMARY, alpha=0.55,
               edgecolors="white", linewidths=1)
    ax.plot([0, 1], [0, 1], "--", color=ACCENT, linewidth=1.5, alpha=0.8)
    ax.set_xlim(-0.02, 1.02)
    ax.set_ylim(-0.02, 1.02)
    ax.set_xlabel("Predicted P(i beats j)")
    ax.set_ylabel("Observed win rate")
    ax.grid(True, alpha=0.7)
    ax.set_axisbelow(True)
    corr = diag["weighted_correlation"]
    rmse = diag["weighted_rmse"]
    txt = f"weighted r = {corr:.3f}\nweighted RMSE = {rmse:.3f}"
    ax.text(0.04, 0.96, txt, transform=ax.transAxes, ha="left", va="top",
            fontsize=10, color=TEXT,
            bbox=dict(boxstyle="round,pad=0.4", facecolor="white",
                      edgecolor=GRID, linewidth=0.8))
    ax.set_title("Model fit: predicted vs. observed", loc="left", color=TEXT)

    # Right: comparisons per name
    ax = axes[1]
    df = result.ranking_table().sort_values("comparisons", ascending=True)
    y = np.arange(len(df))
    ax.barh(y, df["comparisons"], color=PRIMARY_SOFT, height=0.7,
            edgecolor="none")
    ax.set_yticks(y)
    ax.set_yticklabels(df["name"])
    ax.tick_params(axis="y", left=False)
    ax.set_xlabel("Total head-to-head comparisons")
    ax.grid(axis="x", alpha=0.7)
    ax.set_axisbelow(True)
    ax.spines["left"].set_visible(False)
    for i, v in enumerate(df["comparisons"]):
        ax.text(v + max(df["comparisons"]) * 0.01, i, str(int(v)),
                va="center", ha="left", fontsize=9.5, color=SUBTLE)
    ax.set_title("Sample size per name", loc="left", color=TEXT)

    fig.suptitle("Model diagnostics", fontsize=16, color=TEXT,
                 fontweight="bold", x=0.06, y=1.02, ha="left")
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


def plot_head_to_head_static(result: FitResult, out_path: Path, top_n: int = 6) -> Path:
    _apply_static_style()
    prob = result.win_probability_matrix()
    order = np.argsort(result.strengths)[::-1]
    top = order[: min(top_n, len(order))]

    n_cols = 3
    n_rows = int(np.ceil(len(top) / n_cols))
    fig, axes = plt.subplots(n_rows, n_cols, figsize=(13, 3.5 * n_rows))
    axes_flat = axes.flatten() if n_rows > 1 else axes if isinstance(axes, np.ndarray) else [axes]

    for i, name_idx in enumerate(top):
        ax = axes_flat[i]
        opponents_in_order = [j for j in order if j != name_idx]
        labels = [result.names[j] for j in opponents_in_order]
        win_probs = [prob[name_idx, j] for j in opponents_in_order]

        y = np.arange(len(labels))
        for yy, w in zip(y, win_probs):
            color = SUCCESS if w >= 0.5 else ACCENT
            ax.plot([0.5, w], [yy, yy], color=color, linewidth=2.5, alpha=0.7,
                    solid_capstyle="round")
        colors = [SUCCESS if w >= 0.5 else ACCENT for w in win_probs]
        ax.scatter(win_probs, y, s=70, c=colors, zorder=3,
                   edgecolors="white", linewidths=1.2)

        ax.axvline(0.5, color=NEUTRAL, linewidth=0.8, linestyle="--", alpha=0.5)
        ax.set_xlim(0, 1)
        ax.set_yticks(y)
        ax.set_yticklabels(labels, fontsize=9)
        ax.set_xlabel("P(win)")
        ax.tick_params(axis="y", left=False)
        ax.spines["left"].set_visible(False)
        ax.grid(axis="x", alpha=0.6)
        ax.set_axisbelow(True)
        ax.set_title(f"#{i+1} {result.names[name_idx]}", loc="left", color=TEXT,
                     fontsize=12)
        for yy, w in enumerate(win_probs):
            ax.text(w + 0.02 if w >= 0.5 else w - 0.02, yy,
                    f"{w:.2f}", ha="left" if w >= 0.5 else "right",
                    va="center", fontsize=8, color=SUBTLE)

    # Hide unused axes
    for j in range(len(top), len(axes_flat)):
        axes_flat[j].set_visible(False)

    fig.suptitle("Head-to-head: top names against the field",
                 fontsize=16, color=TEXT, fontweight="bold",
                 x=0.06, y=1.0, ha="left")
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)
    return out_path


# ---------------------------------------------------------------------------
# Interactive (Plotly) plots
# ---------------------------------------------------------------------------

def _plotly_layout_defaults():
    return dict(
        font=dict(family="Inter, Helvetica Neue, Helvetica, Arial, sans-serif",
                  color=TEXT, size=12),
        paper_bgcolor=BG,
        plot_bgcolor=BG,
        margin=dict(l=70, r=30, t=70, b=60),
        hoverlabel=dict(bgcolor="white", bordercolor=GRID, font=dict(color=TEXT)),
        xaxis=dict(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False,
                   linecolor=GRID, ticks=""),
        yaxis=dict(showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False,
                   linecolor=GRID, ticks=""),
    )


def _rankings_figure(result: FitResult):
    import plotly.graph_objects as go

    df = result.ranking_table().sort_values("rank", ascending=False)
    has_ci = "ci_lower" in df.columns and "ci_upper" in df.columns

    fig = go.Figure()

    if has_ci:
        # CI bar
        fig.add_trace(go.Scatter(
            x=df["ci_lower"].tolist() + df["ci_upper"][::-1].tolist(),
            y=df["name"].tolist() + df["name"][::-1].tolist(),
            mode="lines",
            line=dict(color="rgba(0,0,0,0)"),
            showlegend=False,
            hoverinfo="skip",
        ))
        for _, row in df.iterrows():
            fig.add_trace(go.Scatter(
                x=[row["ci_lower"], row["ci_upper"]],
                y=[row["name"], row["name"]],
                mode="lines",
                line=dict(color=PRIMARY_SOFT, width=6),
                opacity=0.7,
                showlegend=False,
                hoverinfo="skip",
            ))

    fig.add_trace(go.Scatter(
        x=df["strength"],
        y=df["name"],
        mode="markers+text",
        marker=dict(size=14, color=PRIMARY,
                    line=dict(color="white", width=1.5)),
        text=[f"{v:.2f}" for v in df["strength"]],
        textposition="top center",
        textfont=dict(color=TEXT, size=11),
        hovertemplate="<b>%{y}</b><br>" +
                      ("CI: [%{customdata[0]:.2f}, %{customdata[1]:.2f}]<br>" if has_ci else "") +
                      "Strength: %{x:.3f}<br>" +
                      "Wins: %{customdata[2]} / %{customdata[3]}<extra></extra>",
        customdata=np.column_stack([
            df["ci_lower"] if has_ci else np.zeros(len(df)),
            df["ci_upper"] if has_ci else np.zeros(len(df)),
            df["wins"],
            df["comparisons"],
        ]),
        showlegend=False,
    ))

    fig.add_vline(x=1.0, line_dash="dash", line_color=NEUTRAL, opacity=0.4)
    fig.update_layout(
        title=dict(text="<b>Ranking by Bradley-Terry strength</b><br>"
                        f"<span style='font-size:12px;color:{SUBTLE}'>"
                        + ("Dot = estimate; bar = 95% bootstrap interval."
                           if has_ci else "Dot = strength estimate.")
                        + "</span>",
                   x=0.02, xanchor="left"),
        xaxis_title="Bradley-Terry strength  (1.0 = average)",
        height=max(380, 38 * len(df) + 160),
        **_plotly_layout_defaults(),
    )
    fig.update_xaxes(zeroline=False)
    fig.update_yaxes(showgrid=False)
    return fig


def plot_rankings_interactive(result: FitResult, out_path: Path) -> Path:
    fig = _rankings_figure(result)
    fig.write_html(str(out_path), include_plotlyjs="cdn", full_html=True)
    return out_path


def _win_matrix_figure(result: FitResult):
    import plotly.graph_objects as go

    prob = result.win_probability_matrix()
    order = np.argsort(result.strengths)[::-1]
    p = prob[order][:, order]
    labels = [result.names[i] for i in order]

    z = p.copy()
    np.fill_diagonal(z, np.nan)

    fig = go.Figure(data=go.Heatmap(
        z=z,
        x=labels,
        y=labels,
        zmin=0,
        zmax=1,
        colorscale="RdBu_r",
        reversescale=False,
        colorbar=dict(title="P(row beats col)", outlinewidth=0, thickness=14),
        hovertemplate="<b>%{y}</b> beats <b>%{x}</b><br>P = %{z:.2f}<extra></extra>",
        text=[[f"{v:.2f}" if not np.isnan(v) else "" for v in row] for row in z],
        texttemplate="%{text}",
        textfont=dict(size=10),
    ))
    fig.update_layout(
        title=dict(text=f"<b>Pairwise win probabilities</b><br>"
                        f"<span style='font-size:12px;color:{SUBTLE}'>"
                        f"Strongest top-left.</span>",
                   x=0.02, xanchor="left"),
        height=80 + 36 * len(labels),
        width=200 + 60 * len(labels),
        **_plotly_layout_defaults(),
    )
    fig.update_xaxes(showgrid=False, side="bottom")
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def plot_win_matrix_interactive(result: FitResult, out_path: Path) -> Path:
    fig = _win_matrix_figure(result)
    fig.write_html(str(out_path), include_plotlyjs="cdn", full_html=True)
    return out_path


def _diagnostics_figure(result: FitResult):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    diag = model_fit_diagnostics(result)
    df = result.ranking_table().sort_values("comparisons", ascending=True)

    fig = make_subplots(
        rows=1, cols=2,
        subplot_titles=("Model fit: predicted vs. observed",
                        "Total comparisons per name"),
        column_widths=[0.55, 0.45],
        horizontal_spacing=0.12,
    )

    obs = np.array(diag["observed_rates"])
    pred = np.array(diag["predicted_rates"])
    weights = np.array(diag["pair_weights"])
    sizes = 8 + (weights / weights.max()) * 22 if weights.size else 10

    fig.add_trace(go.Scatter(
        x=pred, y=obs, mode="markers",
        marker=dict(size=sizes, color=PRIMARY, opacity=0.6,
                    line=dict(color="white", width=1)),
        hovertemplate="Predicted: %{x:.2f}<br>Observed: %{y:.2f}<br>n = %{customdata}<extra></extra>",
        customdata=weights,
        showlegend=False,
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=[0, 1], y=[0, 1], mode="lines",
        line=dict(color=ACCENT, dash="dash", width=2),
        hoverinfo="skip", showlegend=False,
    ), row=1, col=1)

    fig.add_trace(go.Bar(
        x=df["comparisons"], y=df["name"], orientation="h",
        marker=dict(color=PRIMARY_SOFT, line=dict(color="white", width=0)),
        text=[str(int(v)) for v in df["comparisons"]],
        textposition="outside",
        textfont=dict(color=SUBTLE, size=10),
        hovertemplate="<b>%{y}</b><br>%{x} comparisons<extra></extra>",
        showlegend=False,
    ), row=1, col=2)

    fig.update_xaxes(title_text="Predicted P(win)", range=[-0.02, 1.02], row=1, col=1,
                     gridcolor=GRID)
    fig.update_yaxes(title_text="Observed win rate", range=[-0.02, 1.02], row=1, col=1,
                     gridcolor=GRID)
    fig.update_xaxes(title_text="Comparisons", row=1, col=2, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, row=1, col=2)

    corr = diag["weighted_correlation"]
    rmse = diag["weighted_rmse"]
    fig.add_annotation(
        text=f"<b>weighted r</b> = {corr:.3f}<br><b>weighted RMSE</b> = {rmse:.3f}",
        xref="x domain", yref="y domain", x=0.04, y=0.96, showarrow=False,
        align="left", bgcolor="white", bordercolor=GRID, borderwidth=1, borderpad=6,
        font=dict(color=TEXT, size=11),
        row=1, col=1,
    )

    fig.update_layout(
        title=dict(text="<b>Model diagnostics</b>", x=0.02, xanchor="left"),
        height=520,
        **_plotly_layout_defaults(),
    )
    return fig


def plot_diagnostics_interactive(result: FitResult, out_path: Path) -> Path:
    fig = _diagnostics_figure(result)
    fig.write_html(str(out_path), include_plotlyjs="cdn", full_html=True)
    return out_path


def _head_to_head_figure(result: FitResult, top_n: int = 6):
    import plotly.graph_objects as go
    from plotly.subplots import make_subplots

    prob = result.win_probability_matrix()
    order = np.argsort(result.strengths)[::-1]
    top = order[: min(top_n, len(order))]

    n_cols = 3
    n_rows = int(np.ceil(len(top) / n_cols))
    titles = [f"#{i+1} {result.names[idx]}" for i, idx in enumerate(top)]

    fig = make_subplots(rows=n_rows, cols=n_cols, subplot_titles=titles,
                        horizontal_spacing=0.12, vertical_spacing=0.18)

    for i, name_idx in enumerate(top):
        r, c = i // n_cols + 1, i % n_cols + 1
        opp = [j for j in order if j != name_idx]
        labels = [result.names[j] for j in opp]
        win_probs = [prob[name_idx, j] for j in opp]
        colors = [SUCCESS if w >= 0.5 else ACCENT for w in win_probs]

        # Stems
        for w, lab, col in zip(win_probs, labels, colors):
            fig.add_trace(go.Scatter(
                x=[0.5, w], y=[lab, lab], mode="lines",
                line=dict(color=col, width=3),
                opacity=0.7, showlegend=False, hoverinfo="skip",
            ), row=r, col=c)
        # Dots
        fig.add_trace(go.Scatter(
            x=win_probs, y=labels, mode="markers",
            marker=dict(size=11, color=colors,
                        line=dict(color="white", width=1.5)),
            hovertemplate=f"<b>{result.names[name_idx]}</b> vs <b>%{{y}}</b><br>P(win) = %{{x:.2f}}<extra></extra>",
            showlegend=False,
        ), row=r, col=c)
        fig.add_vline(x=0.5, line_dash="dash", line_color=NEUTRAL, opacity=0.4,
                      row=r, col=c)
        fig.update_xaxes(range=[0, 1], title_text="P(win)" if r == n_rows else "",
                         row=r, col=c, gridcolor=GRID)
        fig.update_yaxes(showgrid=False, row=r, col=c)

    fig.update_layout(
        title=dict(text="<b>Head-to-head: top names against the field</b>",
                   x=0.02, xanchor="left"),
        height=280 * n_rows + 80,
        **_plotly_layout_defaults(),
    )
    return fig


def plot_head_to_head_interactive(result: FitResult, out_path: Path, top_n: int = 6) -> Path:
    fig = _head_to_head_figure(result, top_n=top_n)
    fig.write_html(str(out_path), include_plotlyjs="cdn", full_html=True)
    return out_path


# ---------------------------------------------------------------------------
# Combined HTML report
# ---------------------------------------------------------------------------

REPORT_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>{project} — Bradley-Terry Naming Analysis</title>
<script src="https://cdn.plot.ly/plotly-2.35.2.min.js" charset="utf-8"></script>
<style>
  :root {{
    --text:#111827; --subtle:#6B7280; --grid:#E5E7EB;
    --primary:#1F4E79; --primary-soft:#7BA7C7; --accent:#D97706;
    --bg:#FFFFFF; --panel:#FAFAFA;
  }}
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; padding: 0; background: var(--bg); color: var(--text);
    font-family: Inter, "Helvetica Neue", Helvetica, Arial, sans-serif; line-height: 1.6; }}
  .wrap {{ max-width: 1100px; margin: 0 auto; padding: 48px 32px 96px; }}
  h1 {{ font-size: 30px; margin: 0 0 6px; letter-spacing: -0.01em; }}
  h2 {{ font-size: 19px; margin: 36px 0 12px; letter-spacing: -0.005em; }}
  h3 {{ font-size: 16px; margin: 28px 0 8px; }}
  p.lede {{ color: var(--subtle); margin: 0 0 28px; font-size: 15px; }}

  .tabs {{ display: flex; gap: 4px; border-bottom: 1px solid var(--grid);
    margin-bottom: 28px; }}
  .tab {{ background: none; border: none; padding: 10px 18px; font-size: 14px;
    color: var(--subtle); cursor: pointer; border-bottom: 2px solid transparent;
    margin-bottom: -1px; font-family: inherit; transition: color 120ms; }}
  .tab:hover {{ color: var(--text); }}
  .tab.active {{ color: var(--primary); border-bottom-color: var(--primary);
    font-weight: 600; }}
  .tab-panel {{ display: none; }}
  .tab-panel.active {{ display: block; }}

  .meta {{ display: flex; gap: 24px; flex-wrap: wrap;
    background: var(--panel); border: 1px solid var(--grid);
    border-radius: 12px; padding: 18px 22px; margin-bottom: 24px; }}
  .meta div {{ font-size: 13px; }}
  .meta b {{ display: block; color: var(--subtle); font-weight: 500;
    text-transform: uppercase; letter-spacing: 0.06em; font-size: 11px; margin-bottom: 4px; }}
  .panel {{ border: 1px solid var(--grid); border-radius: 12px;
    padding: 12px; background: var(--bg); margin-bottom: 24px; }}
  table.rank {{ border-collapse: collapse; width: 100%; font-size: 14px; }}
  table.rank th {{ text-align: left; color: var(--subtle); font-weight: 500;
    text-transform: uppercase; font-size: 11px; letter-spacing: 0.06em;
    padding: 10px 12px; border-bottom: 1px solid var(--grid); }}
  table.rank td {{ padding: 10px 12px; border-bottom: 1px solid var(--grid); }}
  table.rank tr:last-child td {{ border-bottom: none; }}
  .rank-num {{ color: var(--subtle); width: 36px; }}
  .rank-name {{ font-weight: 600; }}
  .bar {{ height: 6px; background: var(--grid); border-radius: 4px;
    position: relative; overflow: hidden; min-width: 80px; }}
  .bar > span {{ display: block; height: 100%; background: var(--primary); }}

  /* Markdown content styling for the Report tab */
  .md-content {{ font-size: 15px; }}
  .md-content h1 {{ font-size: 28px; margin-top: 0; }}
  .md-content h2 {{ font-size: 19px; margin-top: 36px; padding-top: 6px; }}
  .md-content h3 {{ font-size: 16px; margin-top: 24px; }}
  .md-content p {{ margin: 0 0 14px; }}
  .md-content ul, .md-content ol {{ margin: 0 0 14px; padding-left: 24px; }}
  .md-content li {{ margin-bottom: 6px; }}
  .md-content code {{ font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    background: var(--panel); padding: 2px 6px; border-radius: 4px; font-size: 0.9em; }}
  .md-content blockquote {{ border-left: 3px solid var(--primary-soft); padding: 4px 16px;
    margin: 0 0 14px; color: var(--text); background: var(--panel);
    border-radius: 0 6px 6px 0; }}
  .md-content blockquote p {{ margin: 8px 0; font-style: italic; }}
  .md-content table {{ border-collapse: collapse; width: 100%; font-size: 13px;
    margin: 0 0 14px; }}
  .md-content th, .md-content td {{ padding: 8px 12px; border-bottom: 1px solid var(--grid);
    text-align: left; }}
  .md-content th {{ color: var(--subtle); font-weight: 500; text-transform: uppercase;
    letter-spacing: 0.04em; font-size: 11px; }}
  .md-content hr {{ border: none; border-top: 1px solid var(--grid); margin: 32px 0; }}
  .md-content em {{ color: var(--text); }}

  footer {{ color: var(--subtle); font-size: 12px; margin-top: 48px; padding-top: 24px;
    border-top: 1px solid var(--grid); }}
</style>
</head>
<body>
<div class="wrap">
  <h1>{project}</h1>
  <p class="lede">Bradley-Terry analysis of pairwise naming survey, generated {date}.</p>

  <nav class="tabs" role="tablist">
    <button class="tab active" data-tab="report" role="tab" aria-selected="true">Report</button>
    <button class="tab" data-tab="dashboard" role="tab" aria-selected="false">Dashboard</button>
  </nav>

  <section id="report" class="tab-panel active" role="tabpanel">
    <div class="md-content">
{report_html}
    </div>
  </section>

  <section id="dashboard" class="tab-panel" role="tabpanel">
    <div class="meta">
      <div><b>Names compared</b>{n_names}</div>
      <div><b>Respondents</b>{n_respondents}</div>
      <div><b>Total responses</b>{n_responses}</div>
      <div><b>Pairing strategy</b>{strategy}</div>
      <div><b>Model fit (weighted r)</b>{fit_r:.3f}</div>
      <div><b>Bootstrap iterations</b>{n_bootstrap}</div>
    </div>

    <h2>Power ranking</h2>
    <div class="panel">
    <table class="rank">
      <thead>
        <tr><th></th><th>Name</th><th>Strength</th><th>95% CI</th><th>Record</th><th></th></tr>
      </thead>
      <tbody>
        {rank_rows}
      </tbody>
    </table>
    </div>

    <h2>Rankings with confidence intervals</h2>
    <div class="panel">{rankings_chart}</div>

    <h2>Pairwise win probabilities</h2>
    <div class="panel">{win_matrix_chart}</div>

    <h2>Model diagnostics</h2>
    <div class="panel">{diagnostics_chart}</div>

    <h2>Head-to-head detail</h2>
    <div class="panel">{head_to_head_chart}</div>
  </section>

  <footer>
    Generated using the tectonic-founder-toolkit.
  </footer>
</div>

<script>
  // Tab switching. Plotly charts in the hidden tab are rendered with the
  // wrong width on first load, so we resize them when the dashboard tab
  // becomes visible.
  (function () {{
    const tabs = document.querySelectorAll('.tab');
    const panels = document.querySelectorAll('.tab-panel');
    let dashboardSized = false;

    function activate(tabId) {{
      tabs.forEach(t => {{
        const on = t.dataset.tab === tabId;
        t.classList.toggle('active', on);
        t.setAttribute('aria-selected', on ? 'true' : 'false');
      }});
      panels.forEach(p => p.classList.toggle('active', p.id === tabId));

      if (tabId === 'dashboard') {{
        // First time the dashboard is shown, resize all Plotly graphs
        // to match their now-visible container width.
        if (window.Plotly) {{
          document.querySelectorAll('#dashboard .plotly-graph-div').forEach(div => {{
            try {{ Plotly.Plots.resize(div); }} catch (e) {{}}
          }});
        }}
        dashboardSized = true;
      }}
    }}

    tabs.forEach(t => t.addEventListener('click', () => activate(t.dataset.tab)));
  }})();
</script>
</body>
</html>
"""


def _render_markdown_to_html(md_path: Path | None, fallback_html: str = "") -> str:
    """Render a markdown file to HTML for embedding in the Report tab.

    Strips the first H1 header (the report has its own title in the wrapper)
    so we don't show the project name twice. Returns fallback_html if the
    markdown file is missing.
    """
    if md_path is None or not md_path.exists():
        return fallback_html
    try:
        import markdown as md_mod
    except ImportError:
        return ('<p><em>Install <code>markdown</code> to embed the decision '
                'memo here, or open <code>' + str(md_path) + '</code> directly.</em></p>')

    text = md_path.read_text(encoding="utf-8")
    # Drop the first H1 (the wrapper already shows the project name)
    lines = text.splitlines()
    skip_until = 0
    for i, line in enumerate(lines):
        if line.startswith("# "):
            skip_until = i + 1
            break
    text = "\n".join(lines[skip_until:]).lstrip()

    return md_mod.markdown(
        text,
        extensions=["tables", "fenced_code", "sane_lists"],
        output_format="html5",
    )


def _figure_to_div(fig, div_id: str) -> str:
    """Convert a Plotly figure to a self-contained <div>+<script> fragment
    that can be embedded inline. Plotly.js is loaded once at the top of
    the report (via CDN), so we omit it here."""
    return fig.to_html(
        include_plotlyjs=False,
        full_html=False,
        div_id=div_id,
        config={"displaylogo": False, "responsive": True},
    )


def render_html_report(
    result: FitResult,
    out_dir: Path,
    *,
    project_name: str,
    strategy: str,
    n_bootstrap: int,
    date_str: str,
    n_respondents: int | None = None,
    decision_memo_path: Path | None = None,
) -> Path:
    """Write a self-contained tabbed HTML report.

    The output is a single file:
      - Tab 1 ('Report'): rendered content of `decision_memo_path` (markdown)
      - Tab 2 ('Dashboard'): power-ranking table + four inline Plotly charts

    The file references plotly.js via CDN once but otherwise contains
    everything needed (no iframes, no sibling .html files required). It can
    be emailed as a single attachment.
    """
    diag = model_fit_diagnostics(result)
    df = result.ranking_table()
    has_ci = "ci_lower" in df.columns and "ci_upper" in df.columns
    max_strength = max(df["strength"].max(), (df["ci_upper"].max() if has_ci else 0))

    # Power-ranking table rows
    rank_rows = []
    for _, row in df.iterrows():
        ci_str = (f'[{row["ci_lower"]:.2f}, {row["ci_upper"]:.2f}]'
                  if has_ci else "—")
        bar_pct = 100.0 * row["strength"] / max_strength if max_strength else 0
        rank_rows.append(
            f'<tr><td class="rank-num">#{int(row["rank"])}</td>'
            f'<td class="rank-name">{row["name"]}</td>'
            f'<td>{row["strength"]:.2f}</td>'
            f'<td>{ci_str}</td>'
            f'<td>{int(row["wins"])}-{int(row["losses"])}</td>'
            f'<td><div class="bar"><span style="width:{bar_pct:.1f}%"></span></div></td>'
            f'</tr>'
        )

    n_responses = int(result.win_matrix.sum())
    n_resp_display = str(n_respondents) if n_respondents is not None else "see source CSV"

    # Inline Plotly chart fragments
    rankings_chart = _figure_to_div(_rankings_figure(result), "chart-rankings")
    win_matrix_chart = _figure_to_div(_win_matrix_figure(result), "chart-winmatrix")
    diagnostics_chart = _figure_to_div(_diagnostics_figure(result), "chart-diagnostics")
    head_to_head_chart = _figure_to_div(_head_to_head_figure(result), "chart-headtohead")

    # Rendered markdown for the Report tab
    fallback = ('<p><em>No decision memo found. Generate one at '
                '<code>audit/decision_memo.md</code> and re-run analyze.py '
                'to embed it here.</em></p>')
    report_html = _render_markdown_to_html(decision_memo_path, fallback_html=fallback)

    html = REPORT_TEMPLATE.format(
        project=project_name,
        date=date_str,
        n_names=len(result.names),
        n_respondents=n_resp_display,
        n_responses=n_responses,
        strategy=strategy,
        fit_r=diag["weighted_correlation"] if not np.isnan(diag["weighted_correlation"]) else 0.0,
        n_bootstrap=n_bootstrap,
        rank_rows="\n      ".join(rank_rows),
        report_html=report_html,
        rankings_chart=rankings_chart,
        win_matrix_chart=win_matrix_chart,
        diagnostics_chart=diagnostics_chart,
        head_to_head_chart=head_to_head_chart,
    )
    out_path = out_dir / "report.html"
    out_path.write_text(html, encoding="utf-8")
    return out_path
