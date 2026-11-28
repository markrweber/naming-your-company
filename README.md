# Naming Your Company — a pairwise-survey + Bradley-Terry toolkit

What's in a name? Quite a bit! You need to love it, but you need others to
love it too (your customers most of all). This toolkit helps you balance the
art and the science of picking a company name based on branding principles
and statistical signals. The approach is (1) generate a slate of candidates,
(2) run a short pairwise-comparison survey, (3) fit a Bradley-Terry model,
(4) get a power-ranked, confidence-interval-bracketed shortlist, (5) agonize
over your final decision (the data is informative, not deterministic).

The survey generation and analysis run locally in Python with one config file
(`config.yaml`) plus your list of names (`names.txt`). Distributing the survey
happens wherever your respondents are — the standalone HTML file, Google
Forms, Qualtrics, or Typeform — and the interactive report loads Plotly from
a CDN, so viewing it needs an internet connection.

## The underrated byproduct: buzz and connection

Beyond the statistical rigor, the survey itself is a quiet superpower for
launch. Every person you ask is now a small early stakeholder. Months or years
later, when the company shows up in their feed — TechCrunch headline, a
podcast, a friend's tweet — they'll remember: *"I helped them pick that name."*
That sense of having been there at the start travels. The same survey that
gives you a defensible naming decision also seeds your earliest network of
quiet champions. Think carefully about who you ask; you're not just gathering
data, you're inviting people in.

---

## Get your own copy (keep it private)

Click **Use this template → Create a new repository** at the top of this page
and set the new repo to **Private**. Don't fork: a fork of a public repo is
always public, and your candidate names and survey responses are
confidential until you announce. Your private copy is where your
`names.txt`, `config.yaml`, and `data/responses.csv` live.

## Start here if you only have five minutes

[`docs/Naming_Your_Company_Primer.pdf`](docs/Naming_Your_Company_Primer.pdf) is a
five-page primer: the naming principles, how the survey and statistics work,
what the survey and report look like, and the run instructions.

## What's in this repo

```
.
├── README.md                          ← you are here
├── CLAUDE.md                          ← context file for Claude Code / AI agents
├── config.yaml                        ← edit this before running anything
├── names.txt                          ← your candidate names, one per line
├── pyproject.toml                     ← managed by uv (modern Python tooling)
├── requirements.txt                   ← legacy pip fallback (kept in sync)
├── prompts/
│   └── name_generation_prompt.md      ← LLM prompt to brainstorm candidates
├── generate_survey.py                 ← step 1: build the survey artifacts
├── analyze.py                         ← step 3: fit the model + render plots
├── tools/
│   ├── check_domains.py               ← domain availability + pricing check
│   ├── convert_google_forms.py        ← convert Google Forms CSV → long format
│   └── generate_synthetic_responses.py ← simulate responses for end-to-end testing
├── src/
│   ├── pairing.py                     ← pair-generation strategies
│   ├── model.py                       ← Bradley-Terry MM fit + bootstrap CIs
│   └── viz.py                         ← matplotlib + Plotly visualizations
└── data/
    └── responses.example.csv          ← shape of the input analyze.py expects
```

After you run `generate_survey.py` and `analyze.py`, two more directories appear:

```
outputs/
├── survey/                            ← survey artifacts (HTML, CSVs, etc.)
└── analysis/
    ├── ranking.csv
    ├── win_probability_matrix.csv
    ├── diagnostics.json
    ├── static/                        ← matplotlib PNGs (slide-ready)
    └── interactive/
        ├── *.html                     ← Plotly views
        └── report.html                ← the rollup
```

---

## Quickstart (10 minutes, end to end)

This project uses [uv](https://docs.astral.sh/uv/) for dependency management.
If you don't have it: `brew install uv` (Mac) or
`curl -LsSf https://astral.sh/uv/install.sh | sh` (Linux/WSL).

```bash
# 0. Setup — uv handles the virtual env for you.
uv sync

# 1. Brainstorm candidates with an LLM (paste prompts/name_generation_prompt.md
#    into Claude/ChatGPT, fill in the placeholders). Trim to 8-15 finalists,
#    drop them in names.txt.

# 2. Edit config.yaml (project name, pairing strategy, expected respondents).

# 3. (Optional) check domain availability for your shortlist.
uv run python tools/check_domains.py
# → audit/domains.md  (per-candidate availability + typical pricing per TLD)

# 4. Generate the survey artifacts.
uv run python generate_survey.py
# → outputs/survey/survey.html (open it locally to test)
# → outputs/survey/google_forms.csv + apps_script (paste into Google Forms)
# → outputs/survey/qualtrics.txt (import into Qualtrics)
# → outputs/survey/pairs.csv / pairs.json (canonical reference)

# 5. Distribute the survey. Aim for at least 50 respondents who match your
#    target customer/user persona. (More on this below.)

# 6. Save responses as data/responses.csv (long format). If you used Google
#    Forms with the bundled Apps Script:
uv run python tools/convert_google_forms.py \
  --form-export <google_forms_export>.csv \
  --pairs outputs/survey/pairs.csv \
  --out data/responses.csv

#    The standalone HTML survey already exports in the right format —
#    just concat the per-respondent CSVs.

# 7. Fit the model and render the report.
uv run python analyze.py
# → outputs/analysis/ranking.csv
# → outputs/analysis/static/01_rankings.png ... 04_head_to_head.png
# → outputs/analysis/interactive/report.html  ← share this
```

**Don't have uv?** The legacy path still works:
`python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt`,
then drop the `uv run` prefix from the commands above.

---

## Step-by-step

### Step 1 — Brainstorm candidates

Before you generate anything, list a handful of company names you admire
(not your own) and write down what you like about each. That list is your
brief — it tells you, and your AI co-pilot, what "good" sounds like to you.
Paste it into the prompt's reference-companies field.

Open `prompts/name_generation_prompt.md`, fill in the `{{ DOUBLE_BRACES }}`,
and paste the whole thing into your favorite frontier LLM. The prompt is
opinionated — it asks the model to apply five first principles to every
candidate and produce ~80 options across 8 brainstorming strategies, then
self-shortlist to a top 12.

Don't anchor on the third name you thought of in the shower. The point of the
prompt is to make you ruthless.

### Step 2 — Configure

Open `config.yaml` and edit:

- `project.name` and `project.tagline` — appear in the survey header.
- `pairing.strategy` — `all_pairs` for ≤ 10 names, `balanced` for more.
- `pairing.pairs_per_respondent` — only used for `balanced`. Aim for
  10–15 pairs per respondent (≈ 2–3 minutes of attention).
- `pairing.expected_respondents` — your honest estimate of how many people
  will finish. The generator uses this to plan coverage.

Drop your finalists into `names.txt` (one per line; `#` starts a comment).

### Step 3 — Generate the survey

```bash
python generate_survey.py
```

This writes everything under `outputs/survey/`:

| File | Purpose |
|---|---|
| `survey.html` | Zero-dependency standalone survey. Email it; respondents click through pairs in the browser; at the end they download a CSV and email it back to you. |
| `google_forms.csv` + `google_forms_apps_script.gs` | Upload the CSV to a Google Sheet, paste the Apps Script into Sheets → Extensions → Apps Script, run `buildPairwiseForm`, and Google Forms creates the survey for you. |
| `qualtrics.txt` | Qualtrics "Advanced Format" import. Survey → Tools → Import → from TXT. |
| `pairs.csv` / `pairs.json` | Canonical pair list for any custom integration. |
| `coverage_report.txt` | Sanity check: warns if any pair will be seen by fewer than `min_coverage` respondents. |

The standalone HTML survey is the lowest-friction path and the one we recommend
unless you specifically need Google Forms / Qualtrics analytics or branching
logic.

### Step 4 — Run the survey

Distribute the link or attach the HTML file. See "Survey design best practices"
below for how to recruit.

### Step 5 — Collect responses into `data/responses.csv`

`analyze.py` expects long-format CSV with these columns:

```
respondent_id, name_a, name_b, winner
```

Optional pass-through columns (e.g. `pair_id`, `name`, `role`) are fine.
`winner` must equal either `name_a` or `name_b`. Each row is one decision.

Per source:
- **Standalone HTML**: each respondent downloads a CSV; just concatenate.
- **Google Forms**: run `python tools/convert_google_forms.py --form-export <gf.csv> --pairs outputs/survey/pairs.csv`.
- **Qualtrics**: export "data + text" CSV; map columns yourself or adapt the converter.

### Step 6 — Analyze

```bash
python analyze.py
```

Outputs `outputs/analysis/`:
- `ranking.csv` — final power ranking with strengths and 95% bootstrap CIs.
- `win_probability_matrix.csv` — full pairwise P(i beats j).
- `diagnostics.json` — fit statistics.
- `static/01..04` — matplotlib PNGs.
- `interactive/*.html` — Plotly views.
- `interactive/report.html` — single-page rollup. **Share this.**

---

## First principles of branding and naming

Names are language assets you'll use thousands of times — at standups, on
podcasts, in voicemails, on conference badges, in journalist quotes, in
domains, in trademark filings. Begin with the end in mind.

We judge candidates against five principles. The full rubric lives in
`prompts/name_generation_prompt.md`; here's the short form:

1. **Memorable.** Distinctive and sticky. Beware clichés — `-ly`, `-ai`,
   `-ify`, `-mind`, `-gpt`, `-bot`, `Neural-/Cognitive-/Intelli-` prefixes
   blur together in a crowded field. Not disqualifying, but a name that leans
   on one has to earn its keep some other way.
2. **Accessible.** Sayable and spellable without explanation. A stranger
   repeats it after hearing it once; a journalist on a phone call can type
   it; 1–3 syllables; no special characters or mid-word capitals; nothing
   awkward in Spanish, Mandarin, French, German, Arabic, Hindi, Portuguese,
   or Japanese.
3. **Extendable.** Reflects the value proposition without boxing you in.
   Brandable, not descriptive — strong brands start abstract enough to grow
   into.
4. **Available.** A clean `.ai` or `.com` (equally good today for an AI
   company), and ideally clear of trademark conflicts in your category.
   Trademark clearance is advisable rather than disqualifying — plenty of
   companies coexist with distant-category namesakes — but check before you
   commit.
5. **Searchable.** The new SEO is being retrievable inside an LLM.
   Real-word names ("Bridge", "Data", "Build") collide with generic queries;
   invented words, borrowings, and compounds hold the result. Search the
   candidate in ChatGPT, Perplexity, and Google AI Mode — if the top results
   aren't you, you have a problem.

Why pairwise comparisons? **Forced choice between two names is the
highest-signal, lowest-effort thing you can ask a respondent.** Asking "rate
this name 1–7" returns mostly noise — anchoring effects, scale-use bias, and
people defaulting to 4. A binary choice between two names returns a clean
preference signal that aggregates beautifully under Bradley-Terry.

---

## Survey design best practices

You're a technical audience, so the priors here are the standard
psychology-of-survey-design priors translated into ML-team language. The
common-sense version: **respondents are not iid; the model only generalizes to
the population you sampled from; sample size matters but representativeness
matters more.**

### Who you survey matters more than how many

The model gives you a ranking among your respondents. If your respondents
aren't your target customers, the ranking is irrelevant. Some specific
patterns to avoid:

- **Friend-and-family bias.** People who love you will pick whatever name they
  think you secretly want. Hide your preference, ideally don't even tell them
  the names are yours.
- **Founder-bubble bias.** SF tech Twitter rates names differently than your
  actual buyer. If you sell to enterprise security teams and you survey other
  founders, you'll over-weight clever / contrarian names.
- **Co-worker bias.** Your existing team is the worst sample — they're
  already attached to working names you've used in conversation.

**Aim for a respondent pool whose demographics roughly match your target
buyer or end-user persona.** Industry, role, company-size band, sophistication
level, and geography are usually the dimensions that matter; age and gender
sometimes do but less often for B2B.

If you can capture a demographic column on the survey (age band, role,
industry), do so — `analyze.py` doesn't slice by demographics out of the box,
but the pass-through columns let you do this trivially in pandas.

### Sample size

| Names | Strategy | Pairs/respondent | Min respondents (rough rule) |
|---|---|---|---|
| ≤ 6  | all_pairs | 15 | 30 |
| 7–10 | all_pairs | 21–45 | 50 |
| 11–15 | balanced | 12 | 75 |
| 16–25 | balanced | 12–15 | 100+ |

The "50+" rule of thumb is the practical floor for stable Bradley-Terry
estimates with reasonable bootstrap CIs. The number of unique pairs scales
quadratically with the candidate count; with the `balanced` strategy each
respondent sees a subset, so you need more respondents to get equal coverage
per pair. The `coverage_report.txt` will tell you when you're under-covering.

### Bias controls baked into the toolkit

The generator and HTML survey already do these for you:

- **Order randomization within a pair.** Which name appears on the left vs.
  right is randomized per respondent, so you can't pick up a position bias.
- **Question-order randomization.** Pair order is randomized per respondent.
- **Forced choice, not Likert.** No 7-point scales, no "neutral" option.
- **No 'I don't know'.** A skip exists in the HTML survey but it's
  intentionally undersold — ambivalence is signal too, and the model handles
  uneven coverage cleanly.

### Bias controls you have to do yourself

- **Don't show your preference.** Don't put your favorite first. Don't tell
  people which names you generated yourself vs. brainstormed with the LLM.
  Don't react in front of them while they answer.
- **Recruit from the right pool.** Cold lists of target-persona contacts on
  Linkedin > a tweet > friends + family. Pay people if you can; a $5 Amazon
  card on a 2-minute survey gets you better-quality attention.
- **Run two waves.** A pilot of ~10 close advisors will surface bugs in your
  candidate list (typos, things that read different than they sound). The
  full N=50+ wave is for the actual decision.
- **Pre-register your decision rule.** Before looking at results, write down:
  "We'll pick from the top 3 names whose 95% CIs do not overlap with #5." This
  prevents post-hoc rationalization.

### Common biases to be aware of

- **Acquiescence bias** (yes-saying): not relevant here because both options
  are positively framed.
- **Order/anchor effects**: handled by randomization above.
- **Familiarity bias**: respondents prefer names they've heard before. If
  you've been using a working name in public, drop it from the candidate list
  to avoid contaminating the test.
- **Coolness bias**: people on tech Twitter rate names differently than buyers.
  See "Founder-bubble bias" above.
- **Survivorship bias** in the candidates: if your LLM brainstorm is anchored
  on your existing favorite, every candidate will be a variation on it. Use
  the full prompt's 8 brainstorming strategies to force diversity.

---

## The Bradley-Terry model — what it is, in one page

You're an applied AI researcher; you don't need a tutorial. But your
respondents and co-founders might.

**The setup.** You have N items (company names) and a bunch of pairwise
comparisons (i, j, winner). You want a single 1-D ranking that best explains
the pairwise outcomes.

**The model.** Each item has a latent strength π_i > 0. The probability that
item i beats item j is

```
P(i beats j) = π_i / (π_i + π_j)
```

Equivalently, with β_i = log π_i,

```
P(i beats j) = σ(β_i − β_j)
```

— a logistic regression on the difference of two scalar parameters. The β_i
are only identified up to an additive constant; we anchor by setting Σβ_i = 0.

**Fitting.** We use the MM (minorization-maximization) algorithm of
[Hunter (2004)][hunter04]. It has a closed-form update,

```
π_i  ←  W_i  /  Σ_{j≠i}  N_{ij} / (π_i + π_j)
```

where `W_i` is i's total wins and `N_{ij}` is the total comparisons between i
and j. It is monotone in the log-likelihood, fast, and stable.

**Confidence intervals.** Cluster bootstrap by respondent. We resample
respondents (not individual decisions) with replacement and refit, because
within-respondent decisions are correlated. Default 1,000 iterations, 95%
percentile intervals.

**Smoothing.** A small (0.01) pseudo-count is added to each pair to prevent
degenerate fits when an item is never compared or perfectly dominated. This
is a standard trick and has negligible effect on identifiable parameters.

**Ties.** The toolkit doesn't currently model ties; the survey UI is a
forced choice. If you ever extend to a "no preference" button, switch to the
[Davidson (1970)][davidson70] extension.

[hunter04]: https://projecteuclid.org/journals/annals-of-statistics/volume-32/issue-1/MM-algorithms-for-generalized-Bradley-Terry-models/10.1214/aos/1079120141.full
[davidson70]: https://www.jstor.org/stable/2284029

### How to read the outputs

- **`ranking.csv`** — `strength` is normalized so 1.0 = average. A name with
  strength 1.5 is "1.5× as preferred" as the average. **Look at the CIs, not
  just the point estimates.** If two CIs overlap heavily, those two names are
  not statistically distinguishable.
- **`win_probability_matrix.csv`** — read row-wise: P(row beats column).
  Useful for the "would my second-choice beat my third-choice" gut check.
- **`diagnostics.json`**:
  - `weighted_correlation` between predicted and observed pairwise win rates.
    Above 0.85 = the model fits very well; below 0.7 = something weird is
    going on (small sample, intransitivities, etc.).
  - `weighted_rmse`: lower is better; ≤ 0.10 is excellent for ~50 respondents.
- **`static/01_rankings.png`** — slide-ready bar/dot plot with CIs. This is
  usually the right plot for an investor or co-founder.
- **`interactive/report.html`** — the rollup. Embed in Notion or share as a
  link.

### Decision rule (suggested)

1. Look at the ranking with CIs.
2. If the top name's CI doesn't overlap with the second name's CI: pick the
   top name. You're done.
3. If they overlap heavily: you have a tie. Pick on qualitative grounds —
   trademark availability, domain availability, gut. Don't run more rounds
   hoping the noise resolves.
4. If your top 3 all overlap: you don't have a winner; you have a small
   shortlist. Treat the survey as a screen, not a verdict.

---

## Iterating on this toolkit

This is meant as a starting point, not a finished product. Plausible extensions:

- Slice rankings by respondent demographic (target persona vs. friends+family).
- Add a Davidson tie-handling extension and a "no preference" option.
- Hook up a real-time dashboard (Plotly Dash) instead of static HTML.
- Replace the bootstrap with Bayesian Bradley-Terry (e.g., a Stan or Pyro
  model) and report posterior intervals.

PRs welcome.

---

## License

MIT. Copy it, change it, ship it. (Use the template rather than forking,
so your names stay private.)
