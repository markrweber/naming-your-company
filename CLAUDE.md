# CLAUDE.md

Project-specific guidance for Claude Code, Cursor's agent, or any other AI
collaborator working in this repo. Read this first.

## What this project is

A toolkit that helps a startup founder pick a company name with
statistical rigor:

1. Brainstorm 60–80 candidates with an LLM (`prompts/name_generation_prompt.md`)
2. Generate a pairwise survey (`generate_survey.py`)
3. Distribute the survey, collect responses
4. Fit a Bradley-Terry model and produce visualizations (`analyze.py`)

The intended user is a founder, not a developer — keep CLI ergonomics simple
and error messages plain-English.

## Tech stack

- Python ≥ 3.10
- Dependency manager: **uv** (preferred) — `uv sync` installs from
  `pyproject.toml`. Legacy `requirements.txt` is kept in sync as a fallback.
- Numerical: numpy, scipy, pandas
- Visualization: matplotlib (static), plotly (interactive)
- Config: PyYAML
- Survey HTML uses zero JS dependencies (vanilla, single file).

## Repo layout

```
README.md                         ← user-facing docs
config.yaml                       ← single source of truth for a run
names.txt                         ← candidate names, one per line
pyproject.toml / uv.lock          ← dependencies (uv-managed)
generate_survey.py                ← CLI: emits survey artifacts
analyze.py                        ← CLI: fits BT, renders plots, builds report
src/
  pairing.py                      ← all-pairs + balanced-incomplete pair generation
  model.py                        ← MM-algorithm BT fit + cluster bootstrap CIs
  viz.py                          ← matplotlib + plotly + HTML rollup report
prompts/name_generation_prompt.md ← LLM prompt operationalizing naming first principles
tools/
  check_domains.py                ← domain availability + pricing check
  convert_google_forms.py         ← wide-format Google Forms CSV → long format
  generate_synthetic_responses.py ← simulate responses for end-to-end testing
data/
  responses.csv                   ← (synthetic by default; replace with real)
  responses.example.csv           ← shape reference
outputs/                          ← gitignored; written by the two CLIs
```

## Conventions

- **Public CLIs are `generate_survey.py` and `analyze.py` only.** Everything
  in `src/` is library code; everything in `tools/` is a developer helper.
- **Long-format response CSV is the canonical interchange:** columns
  `respondent_id, name_a, name_b, winner` (extra pass-through columns OK).
- **Outputs always go under `outputs/`** (gitignored). Never write outside it
  unless the user explicitly asks.
- **No new top-level files** without a strong reason. The repo is meant to be
  copied/forked; clutter has a cost.
- Type hints encouraged; `from __future__ import annotations` at the top of
  every src file.
- Plot styling is centralized in `src/viz.py` (`_apply_static_style()` and
  `_plotly_layout_defaults()`). When adding a new plot, reuse those.
- Plots come in pairs (static PNG + interactive HTML). Don't add one without
  the other.

## Common operations

```bash
# Install deps (modern path)
uv sync

# Install deps (legacy path)
pip install -r requirements.txt

# Generate survey artifacts (uses config.yaml + names.txt)
uv run python generate_survey.py

# Run analysis on data/responses.csv
uv run python analyze.py

# Generate synthetic responses for end-to-end testing
uv run python tools/generate_synthetic_responses.py

# Check domain availability for current names.txt across .ai, .com, .io
uv run python tools/check_domains.py
```

## What's tricky / non-obvious

- **`config.yaml` is the user's main interface.** Keep it well-commented; new
  options need a docstring inline.
- **Bradley-Terry identifiability:** strengths are normalized so Σπ_i = n
  (each strength = "in units of average strength"). Don't change this without
  updating the README math.
- **Bootstrap is clustered by respondent**, not by individual decision. This
  matters because within-respondent answers are correlated. If you change
  this, you'll get artificially narrow CIs.
- **Pairing strategies:**
  - `all_pairs` = every respondent sees every C(n,2) pair (round-robin).
  - `balanced` = greedy least-seen sampling (a practical BIBD; not a strict
    one — strict resolvable BIBDs only exist for narrow parameter combos).
- **Plot label collisions** are an ongoing concern with variable-length names.
  Test `plot_rankings_static` with both very short ("Yo") and long ("Halcyon")
  names when changing it.
- **Smoothing parameter** (default 0.01) prevents degenerate fits when an
  item is never compared or perfectly dominated. Don't remove it.

## What NOT to change without asking

- The long-format response CSV schema (downstream tools depend on it).
- The four canonical plots (rankings / win matrix / diagnostics / head-to-head).
  Add new plots; don't replace these.
- The HTML survey's CSV export format (it's the primary distribution path).
- License (MIT).

## Style for AI-generated changes

- Match existing module-docstring style (3–10 lines explaining intent + key
  references for non-trivial math).
- When adding numpy code, prefer vectorized operations but only if it doesn't
  hurt readability; `for i in range(n): for j in range(n)` is fine for the BT
  inner loops since n is tiny.
- Keep error messages founder-friendly. `"responses.csv missing column 'winner'"`
  is good; `"KeyError: 'winner'"` is not.

## Testing

There isn't a formal test suite (yet). The end-to-end smoke test is:

```bash
uv run python tools/generate_synthetic_responses.py
uv run python analyze.py
# Open outputs/analysis/interactive/report.html and eyeball.
```

If you change the model or pairing logic, run the smoke test and confirm
the recovered ranking matches the printed "True strengths" within reason
(top-3 should always be exact; lower ranks may shuffle within their CIs).
