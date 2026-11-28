"""
Pairwise comparison generation.

Two strategies are supported:

  * "all_pairs" — round-robin. Every respondent sees every C(n, 2) pair.
    Use this when you have ≤ ~10 names and want maximum statistical power.

  * "balanced" — each respondent sees a random subset of `pairs_per_respondent`
    pairs, sampled to keep per-pair coverage roughly equal across the survey.
    Use this when you have many names (≥ ~12) and want to keep the survey short.

The output is a `Pair` (immutable) and a `SurveyPlan`, which contains the
canonical list of unique pairs (each with a stable `pair_id`) and a
per-respondent assignment of which pairs they should answer (and in what order).
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from itertools import combinations
from typing import Iterable, Sequence
import math
import random


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Pair:
    """A single head-to-head matchup. `name_a` and `name_b` are stored in the
    canonical (lexicographic) order to make pairs hashable / deduplicatable.
    The actual presentation order shown to a respondent is determined later."""
    pair_id: int
    name_a: str
    name_b: str

    def as_tuple(self) -> tuple[str, str]:
        return (self.name_a, self.name_b)


@dataclass
class RespondentAssignment:
    """The ordered list of pairs a single respondent will see, including the
    presentation order of each pair (which name appears 'left' vs 'right').
    `presented_pairs` is a list of (pair_id, left_name, right_name) tuples."""
    respondent_id: int
    presented_pairs: list[tuple[int, str, str]] = field(default_factory=list)


@dataclass
class SurveyPlan:
    names: list[str]
    pairs: list[Pair]                              # all unique pairs
    assignments: list[RespondentAssignment]        # may be empty for self-serve survey tools
    strategy: str
    pairs_per_respondent: int | None
    coverage: dict[int, int]                       # pair_id -> count of respondents seeing it
    expected_respondents: int


# ---------------------------------------------------------------------------
# Pair construction
# ---------------------------------------------------------------------------

def _canonical_pair(a: str, b: str) -> tuple[str, str]:
    """Return (name_a, name_b) in lexicographic order so a pair is order-independent."""
    return (a, b) if a < b else (b, a)


def build_unique_pairs(names: Sequence[str]) -> list[Pair]:
    """Build the canonical list of all C(n, 2) unique pairs with stable IDs."""
    if len(set(names)) != len(names):
        dupes = [n for n, c in Counter(names).items() if c > 1]
        raise ValueError(f"Duplicate names in input: {dupes!r}")
    if len(names) < 2:
        raise ValueError("Need at least 2 names to form pairs.")
    pairs: list[Pair] = []
    for pid, (a, b) in enumerate(combinations(sorted(names), 2)):
        pairs.append(Pair(pair_id=pid, name_a=a, name_b=b))
    return pairs


# ---------------------------------------------------------------------------
# Strategy: all-pairs (round robin)
# ---------------------------------------------------------------------------

def _assign_all_pairs(
    pairs: list[Pair],
    expected_respondents: int,
    randomize_within_pair: bool,
    shuffle_pair_order: bool,
    rng: random.Random,
) -> list[RespondentAssignment]:
    assignments: list[RespondentAssignment] = []
    for r in range(1, expected_respondents + 1):
        pair_order = list(pairs)
        if shuffle_pair_order:
            rng.shuffle(pair_order)
        presented: list[tuple[int, str, str]] = []
        for p in pair_order:
            left, right = p.name_a, p.name_b
            if randomize_within_pair and rng.random() < 0.5:
                left, right = right, left
            presented.append((p.pair_id, left, right))
        assignments.append(RespondentAssignment(respondent_id=r, presented_pairs=presented))
    return assignments


# ---------------------------------------------------------------------------
# Strategy: balanced incomplete block (greedy least-seen sampling)
# ---------------------------------------------------------------------------

def _assign_balanced(
    pairs: list[Pair],
    pairs_per_respondent: int,
    expected_respondents: int,
    randomize_within_pair: bool,
    shuffle_pair_order: bool,
    rng: random.Random,
) -> tuple[list[RespondentAssignment], dict[int, int]]:
    """
    Greedy balanced sampling: for each respondent, draw `pairs_per_respondent`
    pairs preferring those that have been shown to the fewest respondents so
    far. Ties are broken randomly. This converges to coverage that is
    approximately uniform across all pairs (it would be exactly uniform under
    a perfect resolvable BIBD when one exists, but those parameter combinations
    are rare in practice — this greedy heuristic is robust to any (n, k, r)).
    """
    if pairs_per_respondent > len(pairs):
        raise ValueError(
            f"pairs_per_respondent ({pairs_per_respondent}) cannot exceed total "
            f"unique pairs ({len(pairs)}). Reduce pairs_per_respondent or use 'all_pairs'."
        )

    coverage: dict[int, int] = {p.pair_id: 0 for p in pairs}
    assignments: list[RespondentAssignment] = []

    for r in range(1, expected_respondents + 1):
        # Group pair_ids by current coverage count, then sample preferring lower counts.
        by_count: dict[int, list[int]] = {}
        for pid, c in coverage.items():
            by_count.setdefault(c, []).append(pid)

        chosen: list[int] = []
        remaining = pairs_per_respondent
        for count in sorted(by_count.keys()):
            bucket = by_count[count]
            rng.shuffle(bucket)
            take = min(len(bucket), remaining)
            chosen.extend(bucket[:take])
            remaining -= take
            if remaining == 0:
                break

        for pid in chosen:
            coverage[pid] += 1

        if shuffle_pair_order:
            rng.shuffle(chosen)

        pair_lookup = {p.pair_id: p for p in pairs}
        presented: list[tuple[int, str, str]] = []
        for pid in chosen:
            p = pair_lookup[pid]
            left, right = p.name_a, p.name_b
            if randomize_within_pair and rng.random() < 0.5:
                left, right = right, left
            presented.append((pid, left, right))

        assignments.append(RespondentAssignment(respondent_id=r, presented_pairs=presented))

    return assignments, coverage


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------

def build_survey_plan(
    names: Sequence[str],
    *,
    strategy: str = "all_pairs",
    pairs_per_respondent: int | None = None,
    expected_respondents: int = 50,
    randomize_within_pair: bool = True,
    shuffle_pair_order: bool = True,
    seed: int | None = 42,
) -> SurveyPlan:
    """Build a survey plan: canonical pairs + per-respondent assignments + coverage."""
    rng = random.Random(seed)
    pairs = build_unique_pairs(names)

    if strategy == "all_pairs":
        assignments = _assign_all_pairs(
            pairs, expected_respondents, randomize_within_pair, shuffle_pair_order, rng
        )
        coverage = {p.pair_id: expected_respondents for p in pairs}
        eff_pairs_per_respondent = len(pairs)

    elif strategy == "balanced":
        if pairs_per_respondent is None:
            raise ValueError("pairs_per_respondent is required for strategy='balanced'.")
        assignments, coverage = _assign_balanced(
            pairs,
            pairs_per_respondent,
            expected_respondents,
            randomize_within_pair,
            shuffle_pair_order,
            rng,
        )
        eff_pairs_per_respondent = pairs_per_respondent

    else:
        raise ValueError(f"Unknown pairing strategy: {strategy!r}. Use 'all_pairs' or 'balanced'.")

    return SurveyPlan(
        names=list(names),
        pairs=pairs,
        assignments=assignments,
        strategy=strategy,
        pairs_per_respondent=eff_pairs_per_respondent,
        coverage=coverage,
        expected_respondents=expected_respondents,
    )


def coverage_summary(plan: SurveyPlan) -> dict:
    """Quick stats on per-pair coverage. Useful for sanity-checking before launch."""
    counts = list(plan.coverage.values())
    return {
        "n_pairs": len(counts),
        "min_coverage": min(counts) if counts else 0,
        "max_coverage": max(counts) if counts else 0,
        "mean_coverage": sum(counts) / len(counts) if counts else 0.0,
        "total_responses_expected": sum(counts),
    }
