"""
convert_google_forms.py — convert wide-format Google Forms responses to the
long-format CSV that analyze.py expects.

Google Forms exports one column per question; each column header is the
question text (e.g. "#7: Which name do you prefer for our company?") and
each cell contains the chosen name. We need to flatten this into a long
table with one row per (respondent, pair) decision.

Usage:
    python tools/convert_google_forms.py \
        --form-export form_responses.csv \
        --pairs outputs/survey/pairs.csv \
        --out data/responses.csv

If you used the Apps Script in the repo, the question titles will start with
'#<pair_id>:' which we use to recover the pair_id directly.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

import pandas as pd


PAIR_ID_RE = re.compile(r"^#(\d+):")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--form-export", required=True,
                    help="CSV exported from Google Forms (one column per question).")
    ap.add_argument("--pairs", required=True,
                    help="pairs.csv produced by generate_survey.py.")
    ap.add_argument("--out", default="data/responses.csv",
                    help="Where to write the long-format responses CSV.")
    ap.add_argument("--respondent-id-col", default=None,
                    help="Optional: name of the respondent ID column in the form export. "
                         "If omitted, we auto-detect 'Respondent ID' or use the row index.")
    args = ap.parse_args()

    form_df = pd.read_csv(args.form_export)
    pairs_df = pd.read_csv(args.pairs)

    pair_lookup = {int(row.pair_id): (row.name_a, row.name_b)
                   for row in pairs_df.itertuples(index=False)}

    # Identify respondent ID column
    if args.respondent_id_col and args.respondent_id_col in form_df.columns:
        rid_col = args.respondent_id_col
    elif "Respondent ID" in form_df.columns:
        rid_col = "Respondent ID"
    elif "Respondent ID (leave blank if you weren't given one)" in form_df.columns:
        rid_col = "Respondent ID (leave blank if you weren't given one)"
    else:
        rid_col = None

    # Identify question columns (those whose header begins with "#<digits>:")
    question_cols: list[tuple[str, int]] = []
    for col in form_df.columns:
        m = PAIR_ID_RE.match(str(col).strip())
        if m:
            question_cols.append((col, int(m.group(1))))

    if not question_cols:
        raise SystemExit(
            "Could not find any question columns matching '#<pair_id>: ...'. "
            "Did you build the form with the provided Apps Script? "
            "If you built it manually, edit this script to map your column "
            "headers to pair_ids."
        )

    long_rows = []
    for idx, row in form_df.iterrows():
        if rid_col is not None and pd.notna(row.get(rid_col)) and str(row[rid_col]).strip():
            respondent_id = str(row[rid_col]).strip()
        else:
            respondent_id = f"r-{idx + 1}"
        for col, pid in question_cols:
            winner = row[col]
            if pd.isna(winner) or str(winner).strip() == "":
                continue
            name_a, name_b = pair_lookup.get(pid, (None, None))
            if name_a is None:
                continue
            long_rows.append({
                "respondent_id": respondent_id,
                "pair_id": pid,
                "name_a": name_a,
                "name_b": name_b,
                "winner": str(winner).strip(),
            })

    out_df = pd.DataFrame(long_rows)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    out_df.to_csv(args.out, index=False)
    print(f"Wrote {len(out_df)} response rows from "
          f"{out_df['respondent_id'].nunique() if len(out_df) else 0} respondents "
          f"→ {args.out}")


if __name__ == "__main__":
    main()
