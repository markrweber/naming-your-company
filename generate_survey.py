"""
generate_survey.py — produce pairwise survey artifacts in multiple formats.

Usage:
    python generate_survey.py                  # uses config.yaml + names.txt
    python generate_survey.py --config alt.yaml --names alt.txt

Outputs (under config.survey.output_dir):
    pairs.csv                  — canonical pair list (pair_id, name_a, name_b)
    pairs.json                 — same as JSON
    google_forms.csv           — one row per question; pair with the Apps Script below
    google_forms_apps_script.gs — paste into Apps Script editor to auto-build the form
    qualtrics.txt              — Qualtrics "Advanced Format" import file
    survey.html                — zero-dependency standalone HTML survey
    coverage_report.txt        — quick stats; warns if any pair under-covered
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml

# Make `src` importable when run from repo root
sys.path.insert(0, str(Path(__file__).parent))
from src.pairing import build_survey_plan, coverage_summary  # noqa: E402


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def load_names(path: Path) -> list[str]:
    names: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        names.append(line)
    if len(names) < 2:
        raise SystemExit(f"Need at least 2 names in {path}; found {len(names)}.")
    return names


def load_config(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Output writers
# ---------------------------------------------------------------------------

def write_pairs_csv(plan, out: Path) -> None:
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pair_id", "name_a", "name_b"])
        for p in plan.pairs:
            w.writerow([p.pair_id, p.name_a, p.name_b])


def write_pairs_json(plan, out: Path) -> None:
    payload = {
        "names": plan.names,
        "strategy": plan.strategy,
        "pairs_per_respondent": plan.pairs_per_respondent,
        "expected_respondents": plan.expected_respondents,
        "pairs": [
            {"pair_id": p.pair_id, "name_a": p.name_a, "name_b": p.name_b}
            for p in plan.pairs
        ],
    }
    out.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def write_google_forms_csv(plan, out: Path) -> None:
    """
    One row per question. Designed to be read by the Apps Script below to
    auto-create a Google Form. Keeping it generic so founders can also paste
    rows by hand if they prefer.
    """
    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["pair_id", "question_text", "choice_a", "choice_b"])
        for p in plan.pairs:
            w.writerow([
                p.pair_id,
                f"Which name do you prefer for our company?",
                p.name_a,
                p.name_b,
            ])


GOOGLE_APPS_SCRIPT = '''/**
 * Auto-build a pairwise naming survey in Google Forms from a Google Sheet.
 *
 * SETUP:
 *   1. Open Google Drive → upload `google_forms.csv` and import into a new Google Sheet.
 *   2. From that Sheet: Extensions → Apps Script.
 *   3. Replace the default code with this file's contents.
 *   4. (Optional) edit FORM_TITLE and FORM_DESCRIPTION below.
 *   5. Click Run → buildPairwiseForm. Authorize when prompted.
 *   6. Open the resulting form (link is logged in Apps Script's execution log).
 *   7. Distribute. When responses come in, export them to Google Sheets and run
 *      `tools/convert_google_forms.py` (provided in the repo) to convert to the
 *      long-format CSV that analyze.py expects.
 */
const FORM_TITLE = "Help us pick our company name";
const FORM_DESCRIPTION = "Quick gut-feel preferences. There are no wrong answers.";
const SHUFFLE_QUESTIONS = true;

function buildPairwiseForm() {
  const sheet = SpreadsheetApp.getActiveSpreadsheet().getSheets()[0];
  const data = sheet.getDataRange().getValues();
  const header = data[0].map(String);
  const rows = data.slice(1);

  const idIdx = header.indexOf("pair_id");
  const qIdx = header.indexOf("question_text");
  const aIdx = header.indexOf("choice_a");
  const bIdx = header.indexOf("choice_b");
  if (idIdx === -1 || aIdx === -1 || bIdx === -1) {
    throw new Error("Expected columns: pair_id, question_text, choice_a, choice_b");
  }

  const form = FormApp.create(FORM_TITLE).setDescription(FORM_DESCRIPTION);
  form.setShowLinkToRespondAgain(false);

  // Optional: ask for a respondent_id so wide→long conversion is robust.
  form.addTextItem()
    .setTitle("Respondent ID (leave blank if you weren't given one)")
    .setRequired(false);

  rows.forEach(function(r) {
    const item = form.addMultipleChoiceItem();
    item.setTitle(`#${r[idIdx]}: ${r[qIdx]}`)
        .setRequired(true)
        .setChoices([
          item.createChoice(String(r[aIdx])),
          item.createChoice(String(r[bIdx])),
        ]);
  });

  if (SHUFFLE_QUESTIONS) {
    form.setShuffleQuestions(true);
  }

  Logger.log("Form URL (responder): " + form.getPublishedUrl());
  Logger.log("Form URL (editor):    " + form.getEditUrl());
}
'''


def write_google_apps_script(out: Path) -> None:
    out.write_text(GOOGLE_APPS_SCRIPT, encoding="utf-8")


def write_typeform_txt(plan, project_name: str, tagline: str, out: Path) -> None:
    """Typeform-friendly paste format.

    Typeform doesn't have a single canonical CSV-import spec, so this file is
    designed to be useful for three import paths:

      1. PASTE INTO TYPEFORM'S "CREATE WITH AI" — copy the entire file and
         paste it as the prompt. The AI creator parses the question list and
         builds the multiple-choice survey.
      2. MANUAL ENTRY — use the question list as a checklist. Add a
         multiple-choice question in Typeform for each numbered item.
      3. API CREATION — use developer.typeform.com endpoints; parse the
         twin `pairs.json` file as the question source.
    """
    lines: list[str] = []
    lines.append(f"# Pairwise Naming Survey — {project_name}")
    lines.append("")
    lines.append("## How to import into Typeform")
    lines.append("")
    lines.append("**Option A — Typeform AI creator (fastest):**")
    lines.append("Open Typeform, click 'Create with AI', and paste the")
    lines.append("'Survey specification' block below as your prompt.")
    lines.append("")
    lines.append("**Option B — Manual entry:**")
    lines.append("Create a new typeform with a Welcome screen, an optional")
    lines.append("Short Text question for respondent name/role, then add a")
    lines.append("multiple-choice question for each numbered question below.")
    lines.append("")
    lines.append("**Option C — API:**")
    lines.append("Use developer.typeform.com endpoints; parse `pairs.json`")
    lines.append("(generated alongside this file) as the question source.")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## Survey specification (paste this into Typeform AI)")
    lines.append("")
    lines.append(f"Title: {project_name} — Help us pick our company name")
    lines.append(f"Description: {tagline}")
    lines.append("")
    lines.append("Add a Welcome screen with the description above.")
    lines.append("")
    lines.append("Add ONE optional Short Text question first:")
    lines.append('  Question: "Your name or initials (optional)"')
    lines.append("  Required: No")
    lines.append("")
    lines.append(f"Then add {len(plan.pairs)} forced-choice questions. Every")
    lines.append('question has the same prompt: "Which name do you prefer for')
    lines.append('our company?". The two options come from the question list below.')
    lines.append("")
    lines.append("## Question type — Picture Choice (recommended) or Multiple Choice")
    lines.append("")
    lines.append("Picture Choice presents each name as a wordmark image — closer to how")
    lines.append("the name will actually appear on a website / slide / business card,")
    lines.append("and gives respondents a more grounded gut reaction. Multiple Choice")
    lines.append("is faster to set up but reads more like a quiz.")
    lines.append("")
    lines.append("### If using Picture Choice — IMPORTANT methodological note")
    lines.append("")
    lines.append("Use visually identical treatments for every wordmark. Same font,")
    lines.append("same weight, same color, same background, same dimensions. If one")
    lines.append("name gets a sleeker treatment than another, you're measuring")
    lines.append("typography preference, not name preference. Treat the images like")
    lines.append("scientific stimuli — control everything except the variable you")
    lines.append("care about (the name itself).")
    lines.append("")
    lines.append("Recipe (Canva / Figma, ~10 minutes):")
    lines.append("  1. Make a template at 1200x800 px.")
    lines.append("  2. Pure white background. Name centered in a neutral typeface")
    lines.append("     such as Inter Bold 96pt, color #111827.")
    lines.append("  3. No icons, no swatches, no decoration.")
    example = plan.names[0]
    example_count = sum(1 for p in plan.pairs if example in (p.name_a, p.name_b))
    lines.append(f"  4. Make one image per name ({len(plan.names)} in all): swap the")
    lines.append("     name text, export as PNG.")
    lines.append("")
    lines.append("Each image is reused across the questions it appears in (e.g., the")
    lines.append(f"{example} wordmark shows up in {example_count} questions — every pair")
    lines.append(f"that includes {example}).")
    lines.append("")
    lines.append("## Settings (apply to ALL forced-choice questions)")
    lines.append("")
    lines.append(f"  - Group all {len(plan.pairs)} questions in a Question Group with 'Randomize'")
    lines.append("    enabled — this shuffles question order per respondent.")
    lines.append("  - On EACH question, enable 'Randomize choices' so the two")
    lines.append("    options swap left/right (or top/bottom) per respondent. This")
    lines.append("    works for both Picture Choice and Multiple Choice.")
    lines.append("  - Required: YES")
    lines.append("  - Allow only one answer per question: YES")
    lines.append("")
    lines.append("Note: Group randomization requires Typeform Plus plan or above. If")
    lines.append("you're on Basic, either upgrade for one billing cycle, or use the")
    lines.append("included standalone HTML survey (`survey.html`) which randomizes")
    lines.append("both question order and within-pair order automatically.")
    lines.append("")
    lines.append("Question list:")
    for i, p in enumerate(plan.pairs, 1):
        lines.append(f"  Q{i}: {p.name_a}  /  {p.name_b}")
    lines.append("")
    lines.append("---")
    lines.append("")
    lines.append("## After collecting responses")
    lines.append("")
    lines.append("Export results from Typeform as CSV (Results > Download > CSV).")
    lines.append("Typeform's CSV is wide-format (one column per question), so you")
    lines.append("will need to convert to the long format `analyze.py` expects:")
    lines.append("  columns: respondent_id, name_a, name_b, winner")
    lines.append("")
    lines.append("Adapt `tools/convert_google_forms.py` for Typeform — same logic,")
    lines.append("just different column-header pattern.")

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_qualtrics_txt(plan, out: Path) -> None:
    """Qualtrics 'Advanced Format' import file. Paste into Survey → Tools →
    Import survey → 'Import from a TXT file'."""
    lines: list[str] = []
    lines.append("[[AdvancedFormat]]")
    lines.append("")
    lines.append("[[Block:Pairwise Naming]]")
    lines.append("")
    for p in plan.pairs:
        lines.append("[[Question:MC:SingleAnswer]]")
        lines.append(f"[[ID:Q{p.pair_id}]]")
        lines.append(f"#{p.pair_id}: Which name do you prefer for our company?")
        lines.append("[[Choices]]")
        lines.append(p.name_a)
        lines.append(p.name_b)
        lines.append("")
    out.write_text("\n".join(lines), encoding="utf-8")


# ---------------------------------------------------------------------------
# Standalone HTML survey
# ---------------------------------------------------------------------------

HTML_SURVEY_TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>__PROJECT__ — naming survey</title>
<style>
  :root {
    --bg:#FAFAFA; --panel:#FFFFFF; --text:#111827; --subtle:#6B7280;
    --grid:#E5E7EB; --primary:#1F4E79; --primary-soft:#E8F0F8; --accent:#D97706;
  }
  *{box-sizing:border-box}
  html,body{margin:0;padding:0;background:var(--bg);color:var(--text);
    font-family:Inter,"Helvetica Neue",Helvetica,Arial,sans-serif;line-height:1.55}
  .wrap{max-width:680px;margin:0 auto;padding:48px 24px 96px}
  h1{font-size:26px;margin:0 0 4px;letter-spacing:-0.01em}
  p.lede{color:var(--subtle);margin:0 0 24px}
  .panel{background:var(--panel);border:1px solid var(--grid);border-radius:14px;
    padding:32px;margin-bottom:18px;box-shadow:0 1px 2px rgba(0,0,0,0.02)}
  .progress{height:6px;background:var(--grid);border-radius:6px;overflow:hidden;
    margin-bottom:24px}
  .progress > span{display:block;height:100%;background:var(--primary);
    transition:width 220ms ease}
  .pair{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:14px}
  .choice{padding:24px 20px;background:var(--panel);border:1.5px solid var(--grid);
    border-radius:12px;font-size:18px;font-weight:600;cursor:pointer;text-align:center;
    transition:border-color 120ms,background 120ms,transform 80ms;
    user-select:none}
  .choice:hover{border-color:var(--primary);background:var(--primary-soft)}
  .choice:active{transform:translateY(1px)}
  .qmeta{color:var(--subtle);font-size:13px;margin-bottom:8px;text-transform:uppercase;
    letter-spacing:0.06em}
  .qtext{font-size:18px;font-weight:500;margin:6px 0 4px}
  .row{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
  .ghost-btn{background:transparent;border:none;color:var(--subtle);cursor:pointer;
    font-size:13px;padding:6px 10px;border-radius:6px}
  .ghost-btn:hover{background:var(--grid)}
  .id-input{padding:10px 14px;border:1px solid var(--grid);border-radius:10px;
    font-size:14px;width:100%;font-family:inherit}
  .field{margin-bottom:14px}
  .field label{display:block;font-size:13px;color:var(--subtle);margin-bottom:6px;
    text-transform:uppercase;letter-spacing:0.06em}
  .primary-btn{background:var(--primary);color:white;border:none;border-radius:10px;
    padding:12px 22px;font-size:15px;font-weight:600;cursor:pointer}
  .primary-btn:hover{background:#16365B}
  .done h2{margin-top:0}
  textarea{width:100%;min-height:280px;font-family:ui-monospace,SFMono-Regular,Menlo,
    Consolas,monospace;font-size:12px;border:1px solid var(--grid);border-radius:10px;
    padding:12px;background:var(--bg)}
  .actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:14px}
  footer{color:var(--subtle);font-size:12px;margin-top:32px;text-align:center}
</style>
</head>
<body>
<div class="wrap">
  <h1>__PROJECT__</h1>
  <p class="lede">__TAGLINE__</p>

  <div id="intro" class="panel">
    <div class="field">
      <label>Your name or initials (optional)</label>
      <input id="name-input" class="id-input" placeholder="e.g. AC" />
    </div>
    <div class="field">
      <label>Role / relationship to the founder (optional)</label>
      <input id="role-input" class="id-input"
        placeholder="e.g. potential customer, investor, friend, target persona" />
    </div>
    <p style="color:var(--subtle);font-size:14px;margin:8px 0 18px">
      You'll see __NPAIRS__ side-by-side comparisons. Pick whichever name you'd be
      more excited to see on a website. Trust your gut — there are no wrong answers.
    </p>
    <button id="start-btn" class="primary-btn">Start</button>
  </div>

  <div id="survey" class="panel" style="display:none">
    <div class="progress"><span id="progress-bar" style="width:0"></span></div>
    <div class="qmeta" id="qmeta">Question 1 of __NPAIRS__</div>
    <div class="qtext">Which name do you prefer for the company?</div>
    <div class="pair">
      <div id="choice-a" class="choice"></div>
      <div id="choice-b" class="choice"></div>
    </div>
    <div class="row" style="margin-top:24px">
      <button id="back-btn" class="ghost-btn">← Back</button>
      <button id="skip-btn" class="ghost-btn">Skip →</button>
    </div>
  </div>

  <div id="done" class="panel done" style="display:none">
    <h2>Thank you!</h2>
    <p>Click <b>Download CSV</b> and email the file back to the founder.</p>
    <div class="actions">
      <button id="download-btn" class="primary-btn">Download CSV</button>
      <button id="copy-btn" class="ghost-btn">Copy CSV</button>
      <button id="restart-btn" class="ghost-btn">Restart</button>
    </div>
    <p style="color:var(--subtle);font-size:13px;margin-top:18px">
      Preview of your responses (you don't need to read this — just download):</p>
    <textarea id="csv-out" readonly></textarea>
  </div>

  <footer>
    Powered by the tectonic-founder-toolkit.
  </footer>
</div>

<script>
const PROJECT = "__PROJECT__";
const PAIRS = __PAIRS_JSON__;            // [{pair_id, name_a, name_b}, ...]
const RESPONDENT_ID = "r-" + Math.random().toString(36).slice(2, 10);
const RANDOMIZE_WITHIN = __RANDOMIZE_WITHIN__;
const SHUFFLE_ORDER    = __SHUFFLE_ORDER__;

function shuffle(arr) {
  for (let i = arr.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

let questions = PAIRS.slice();
if (SHUFFLE_ORDER) shuffle(questions);
// Balanced strategy: each respondent answers a random subset of __NPAIRS__ pairs
// (all_pairs sets __NPAIRS__ to the full count, so this is a no-op there).
questions = questions.slice(0, __NPAIRS__);
questions = questions.map(p => {
  let l = p.name_a, r = p.name_b;
  if (RANDOMIZE_WITHIN && Math.random() < 0.5) { [l, r] = [r, l]; }
  return { pair_id: p.pair_id, left: l, right: r, name_a: p.name_a, name_b: p.name_b };
});

const responses = new Array(questions.length).fill(null);  // winner string per question
let qIdx = 0;
let userName = "";
let userRole = "";

const $ = id => document.getElementById(id);

$("start-btn").addEventListener("click", () => {
  userName = $("name-input").value.trim();
  userRole = $("role-input").value.trim();
  $("intro").style.display = "none";
  $("survey").style.display = "block";
  renderQuestion();
});

function renderQuestion() {
  if (qIdx >= questions.length) { finish(); return; }
  const q = questions[qIdx];
  $("qmeta").textContent = `Question ${qIdx + 1} of ${questions.length}`;
  $("choice-a").textContent = q.left;
  $("choice-b").textContent = q.right;
  $("progress-bar").style.width = `${(qIdx / questions.length) * 100}%`;
  $("back-btn").style.visibility = qIdx > 0 ? "visible" : "hidden";
}

$("choice-a").addEventListener("click", () => choose("left"));
$("choice-b").addEventListener("click", () => choose("right"));

document.addEventListener("keydown", (e) => {
  if ($("survey").style.display === "none") return;
  if (e.key === "ArrowLeft" || e.key === "1") choose("left");
  else if (e.key === "ArrowRight" || e.key === "2") choose("right");
  else if (e.key === "Backspace" && qIdx > 0) { qIdx--; renderQuestion(); }
});

function choose(side) {
  const q = questions[qIdx];
  responses[qIdx] = side === "left" ? q.left : q.right;
  qIdx++;
  renderQuestion();
}

$("skip-btn").addEventListener("click", () => {
  responses[qIdx] = null;
  qIdx++;
  renderQuestion();
});
$("back-btn").addEventListener("click", () => {
  if (qIdx > 0) { qIdx--; renderQuestion(); }
});

function csvEscape(s) {
  if (s == null) return "";
  s = String(s);
  if (s.includes(",") || s.includes("\"") || s.includes("\n")) {
    return '"' + s.replace(/"/g, '""') + '"';
  }
  return s;
}

function buildCsv() {
  const header = ["respondent_id","name","role","pair_id","name_a","name_b","winner"];
  const rows = [header.join(",")];
  for (let i = 0; i < questions.length; i++) {
    const q = questions[i];
    const winner = responses[i];
    if (winner == null) continue;
    rows.push([
      RESPONDENT_ID, userName, userRole,
      q.pair_id, q.name_a, q.name_b, winner
    ].map(csvEscape).join(","));
  }
  return rows.join("\n");
}

function finish() {
  $("survey").style.display = "none";
  $("done").style.display = "block";
  const csv = buildCsv();
  $("csv-out").value = csv;
}

$("download-btn").addEventListener("click", () => {
  const csv = buildCsv();
  const blob = new Blob([csv], {type: "text/csv;charset=utf-8"});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `responses_${RESPONDENT_ID}.csv`;
  a.click();
  URL.revokeObjectURL(url);
});
$("copy-btn").addEventListener("click", () => {
  navigator.clipboard.writeText($("csv-out").value);
  $("copy-btn").textContent = "Copied!";
  setTimeout(() => $("copy-btn").textContent = "Copy CSV", 1200);
});
$("restart-btn").addEventListener("click", () => location.reload());
</script>
</body>
</html>
"""


def write_html_survey(plan, project_name: str, tagline: str,
                      randomize_within: bool, shuffle_order: bool,
                      out: Path) -> None:
    pairs_for_js = [
        {"pair_id": p.pair_id, "name_a": p.name_a, "name_b": p.name_b}
        for p in plan.pairs
    ]
    html = (HTML_SURVEY_TEMPLATE
            .replace("__PROJECT__", project_name)
            .replace("__TAGLINE__", tagline)
            .replace("__NPAIRS__", str(len(plan.pairs) if plan.strategy == "all_pairs"
                                       else plan.pairs_per_respondent))
            .replace("__PAIRS_JSON__", json.dumps(pairs_for_js))
            .replace("__RANDOMIZE_WITHIN__", "true" if randomize_within else "false")
            .replace("__SHUFFLE_ORDER__", "true" if shuffle_order else "false"))
    out.write_text(html, encoding="utf-8")


# ---------------------------------------------------------------------------
# Coverage report
# ---------------------------------------------------------------------------

def write_coverage_report(plan, cfg: dict, out: Path) -> None:
    summary = coverage_summary(plan)
    min_cov = cfg.get("pairing", {}).get("min_coverage", 5)
    expected_n = cfg.get("pairing", {}).get("expected_respondents", 50)
    lines = [
        f"Naming Survey Coverage Report — generated {datetime.now().isoformat(timespec='seconds')}",
        "=" * 72,
        f"Names:                    {len(plan.names)}",
        f"Total unique pairs:       {summary['n_pairs']}",
        f"Pairing strategy:         {plan.strategy}",
        f"Pairs per respondent:     {plan.pairs_per_respondent}",
        f"Expected respondents:     {expected_n}",
        "",
        f"Per-pair coverage stats (across the planned {expected_n} respondents):",
        f"  min:   {summary['min_coverage']}",
        f"  mean:  {summary['mean_coverage']:.1f}",
        f"  max:   {summary['max_coverage']}",
        "",
        f"Total expected responses: {summary['total_responses_expected']}",
        "",
    ]
    if summary["min_coverage"] < min_cov:
        lines.append(
            f"⚠  Minimum coverage ({summary['min_coverage']}) is below your "
            f"min_coverage threshold ({min_cov}). Either increase "
            f"`pairs_per_respondent` or `expected_respondents` in config.yaml, "
            f"or accept wider confidence intervals on rarely-seen pairs."
        )
    else:
        lines.append("✓  All pairs meet the minimum coverage threshold.")

    if expected_n < 50:
        lines.append(
            f"⚠  Expected respondents ({expected_n}) is below the rule-of-thumb "
            f"of 50+ for stable Bradley-Terry estimates."
        )

    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.yaml", help="Path to config YAML.")
    ap.add_argument("--names", default=None, help="Override names file path.")
    args = ap.parse_args()

    cfg = load_config(Path(args.config))
    names_path = Path(args.names or cfg["names"]["file"])
    names = load_names(names_path)

    project = cfg["project"]["name"]
    tagline = cfg["project"]["tagline"]
    pairing_cfg = cfg["pairing"]
    survey_cfg = cfg["survey"]

    plan = build_survey_plan(
        names,
        strategy=pairing_cfg["strategy"],
        pairs_per_respondent=pairing_cfg.get("pairs_per_respondent"),
        expected_respondents=pairing_cfg.get("expected_respondents", 50),
        randomize_within_pair=pairing_cfg.get("randomize_within_pair", True),
        shuffle_pair_order=pairing_cfg.get("shuffle_pair_order", True),
    )

    out_dir = Path(survey_cfg["output_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    formats = survey_cfg.get("formats", {})

    written: list[Path] = []
    if formats.get("pairs_csv", True):
        p = out_dir / "pairs.csv"
        write_pairs_csv(plan, p); written.append(p)
    if formats.get("pairs_json", True):
        p = out_dir / "pairs.json"
        write_pairs_json(plan, p); written.append(p)
    if formats.get("google_forms_csv", True):
        p = out_dir / "google_forms.csv"
        write_google_forms_csv(plan, p); written.append(p)
        p2 = out_dir / "google_forms_apps_script.gs"
        write_google_apps_script(p2); written.append(p2)
    if formats.get("qualtrics_txt", True):
        p = out_dir / "qualtrics.txt"
        write_qualtrics_txt(plan, p); written.append(p)
    if formats.get("typeform_txt", True):
        p = out_dir / "typeform.txt"
        write_typeform_txt(plan, project, tagline, p); written.append(p)
    if formats.get("standalone_html", True):
        p = out_dir / "survey.html"
        write_html_survey(plan, project, tagline,
                          pairing_cfg.get("randomize_within_pair", True),
                          pairing_cfg.get("shuffle_pair_order", True), p)
        written.append(p)

    cov_path = out_dir / "coverage_report.txt"
    write_coverage_report(plan, cfg, cov_path)
    written.append(cov_path)

    print("Generated survey artifacts:")
    for p in written:
        print(f"  - {p}")
    print()
    print(f"Strategy: {plan.strategy}  |  pairs/respondent: {plan.pairs_per_respondent}  |  "
          f"unique pairs: {len(plan.pairs)}  |  expected respondents: {plan.expected_respondents}")
    print(f"See {cov_path} for coverage diagnostics.")


if __name__ == "__main__":
    main()
