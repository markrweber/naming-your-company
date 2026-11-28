"""
check_domains.py — domain availability + reference-pricing check.

Generates a Markdown report showing which candidate domains are likely
available across a configurable set of TLDs. Uses three signals (in order):

  1. DNS resolution (fast first pass — if it resolves, definitely registered).
  2. System `whois` command (authoritative when available — preinstalled on
     macOS; `apt install whois` on Linux).
  3. python-whois library (Python fallback when the system command isn't
     available; install via `uv pip install python-whois`).

Pricing is shown as "typical retail" reference ranges per TLD. Premium /
keyword-priced domains (e.g., short, single-word .ai or .com) are NOT
detected by this script — when a domain shows "available" but the actual
purchase page quotes hundreds or thousands of dollars, that's a premium
listing and you'll see the real price at checkout.

Usage:
    uv run python tools/check_domains.py
    uv run python tools/check_domains.py --tlds ai,com,io,co
    uv run python tools/check_domains.py --names names.txt --out audit/domains.md
"""
from __future__ import annotations

import argparse
import re
import socket
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path

# Default TLDs to check. Add or remove to taste.
DEFAULT_TLDS = ["ai", "com", "io"]

# Typical retail registration prices for new (non-premium) domains, early 2026.
# These are *reference* values from public registrar pricing pages; actual
# prices vary by registrar (Namecheap vs GoDaddy vs Cloudflare vs Porkbun) and
# can spike to hundreds or thousands of dollars for premium / keyword domains.
TYPICAL_PRICES = {
    "ai":   "$60-100/yr (premium $200+)",
    "com":  "$10-15/yr",
    "io":   "$30-60/yr",
    "co":   "$25-35/yr",
    "dev":  "$12-20/yr",
    "tech": "$10-50/yr",
    "app":  "$15-25/yr",
    "xyz":  "$1-15/yr",
    "net":  "$10-15/yr",
    "org":  "$10-20/yr",
}

# Phrases in WHOIS output that indicate the domain is unregistered.
AVAILABLE_PHRASES = [
    "no match for",
    "not found",
    "no entries found",
    "domain not found",
    "is available",
    "no data found",
    "status: free",
    "status: available",
    "no object found",
    "not registered",
]

# Phrases that indicate the domain *is* registered.
TAKEN_PHRASES = [
    "creation date:",
    "created:",
    "registrar:",
    "registrant",
    "updated date:",
    "registry expir",
    "name server:",
    "domain status:",
]


# ---------------------------------------------------------------------------
# Domain candidate generation
# ---------------------------------------------------------------------------

def slug(s: str) -> str:
    """'Juniper Compute' → 'junipercompute'; lowercase, alphanumeric only."""
    return re.sub(r"[^a-z0-9]", "", s.lower())


def variants(name: str) -> list[str]:
    """Return candidate domain stems for a single name.

    For 'Juniper Compute' → ['juniper', 'junipercompute'].
    For 'Velora AI'      → ['velora', 'veloraai'].
    For 'Quillmark AI'   → ['quillmark', 'quillmarkai'].
    """
    base = slug(name)
    words = re.split(r"\s+", name.strip())
    primary = slug(words[0])
    if primary != base:
        return [primary, base]
    return [base]


# ---------------------------------------------------------------------------
# Availability checks
# ---------------------------------------------------------------------------

def check_dns(domain: str) -> bool:
    """Fast: if DNS resolves, the domain is definitely registered.
    Returns True (resolves) or False (no A record — could be either way)."""
    try:
        socket.gethostbyname(domain)
        return True
    except socket.gaierror:
        return False


def check_whois_cmd(domain: str, timeout: float = 12.0) -> str | None:
    """System `whois` command. Returns 'taken' | 'available' | 'unknown',
    or None if the command isn't available on this system."""
    try:
        result = subprocess.run(
            ["whois", domain],
            capture_output=True, text=True, timeout=timeout,
        )
    except FileNotFoundError:
        return None  # whois not installed
    except subprocess.TimeoutExpired:
        return "unknown"

    out = (result.stdout + " " + result.stderr).lower()
    if not out.strip():
        return "unknown"

    if any(p in out for p in AVAILABLE_PHRASES):
        return "available"
    if any(p in out for p in TAKEN_PHRASES):
        return "taken"
    return "unknown"


def check_whois_python(domain: str) -> str:
    """python-whois fallback. Returns 'taken' | 'available' | 'unknown'."""
    try:
        import whois  # pip install python-whois
    except ImportError:
        return "unknown"

    try:
        r = whois.whois(domain)
    except Exception:
        return "unknown"

    # Strict: require positive evidence the domain has a registrar/creation date.
    # Empty results often mean the WHOIS lookup itself failed silently, which
    # we should NOT interpret as "available."
    has_registrar = bool(getattr(r, "registrar", None))
    has_creation = bool(getattr(r, "creation_date", None))
    has_status = bool(getattr(r, "status", None))
    has_servers = bool(getattr(r, "name_servers", None))

    positive_signals = sum([has_registrar, has_creation, has_status, has_servers])
    if positive_signals >= 1:
        return "taken"

    # No positive signals — could be available or could be lookup failure.
    # Look for explicit "available" keyword in the raw text if accessible.
    text = getattr(r, "text", "") or ""
    text_lower = text.lower() if isinstance(text, str) else ""
    if any(p in text_lower for p in AVAILABLE_PHRASES):
        return "available"

    return "unknown"


def check_domain(domain: str) -> str:
    """DNS → system whois → python-whois fallback.
    Returns 'taken' | 'available' | 'unknown'."""
    if check_dns(domain):
        return "taken"

    cmd_result = check_whois_cmd(domain)
    if cmd_result is not None and cmd_result != "unknown":
        return cmd_result

    py_result = check_whois_python(domain)
    if py_result != "unknown":
        return py_result

    # Both inconclusive
    return cmd_result or py_result or "unknown"


# ---------------------------------------------------------------------------
# Report rendering
# ---------------------------------------------------------------------------

STATUS_LABEL = {
    "taken":     "taken",
    "available": "available",
    "unknown":   "unknown",
}


def render_markdown(
    names: list[str],
    tlds: list[str],
    results: dict[str, str],
) -> str:
    lines: list[str] = []
    lines.append("# Domain Availability Report")
    lines.append("")
    lines.append(
        f"_Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} via "
        f"`tools/check_domains.py`._"
    )
    lines.append("")
    lines.append(
        "**How to read.** *taken* = registered (DNS resolves OR WHOIS shows a "
        "registrant). *available* = no registration found at run time. "
        "*unknown* = WHOIS returned ambiguous output; check manually."
    )
    lines.append("")
    lines.append(
        "**Important caveat.** This script does not detect *premium* listings. "
        "Some domains may show `available` here but cost hundreds or thousands "
        "at the registrar (especially short `.ai` / `.com` keyword domains). "
        "Always verify the live price at your registrar before committing."
    )
    lines.append("")
    lines.append("## Summary table")
    lines.append("")

    # Wide summary: one row per name, one column per TLD x variant
    # Build header
    header_cols = ["Name"]
    for v_pos in ["primary", "compound"]:
        for tld in tlds:
            header_cols.append(f"`{v_pos}.{tld}`")
    # We don't know the actual variants until we see each name. Use simpler layout:
    # one row per (name, variant); group by name.

    # Simpler per-name detail tables
    lines.append("Per-candidate breakdown is below. Skip to your top choices.")
    lines.append("")

    typical_price_block = "**Typical retail prices** (reference, early 2026):\n\n"
    typical_price_block += "| TLD | Typical price |\n|---|---|\n"
    for tld in tlds:
        typical_price_block += f"| .{tld} | {TYPICAL_PRICES.get(tld, '—')} |\n"
    lines.append(typical_price_block)
    lines.append("")

    # Per-name section
    for name in names:
        lines.append(f"## {name}")
        lines.append("")
        lines.append("| Domain | Status | Typical price |")
        lines.append("|---|---|---|")
        vs = variants(name)
        for v in vs:
            for tld in tlds:
                full = f"{v}.{tld}"
                status = results.get(full, "unknown")
                label = STATUS_LABEL[status]
                price = TYPICAL_PRICES.get(tld, "—")
                lines.append(f"| `{full}` | {label} | {price} |")
        lines.append("")

    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def load_names(path: Path) -> list[str]:
    names: list[str] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            names.append(line)
    return names


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--names", default="names.txt",
                    help="Path to names.txt (one candidate per line).")
    ap.add_argument("--tlds", default=",".join(DEFAULT_TLDS),
                    help="Comma-separated TLDs to check (e.g. 'ai,com,io').")
    ap.add_argument("--out", default="audit/domains.md",
                    help="Output Markdown file path.")
    ap.add_argument("--max-workers", type=int, default=6,
                    help="Parallel WHOIS checks. WHOIS servers rate-limit, "
                         "so don't push this much higher than 8.")
    args = ap.parse_args()

    tlds = [t.strip().lstrip(".") for t in args.tlds.split(",") if t.strip()]
    names = load_names(Path(args.names))
    if not names:
        raise SystemExit(f"No names found in {args.names}.")

    # Build the full list of (full_domain) checks
    full_domains: list[str] = []
    for name in names:
        for v in variants(name):
            for tld in tlds:
                full_domains.append(f"{v}.{tld}")
    # Deduplicate (e.g. if 'Juniper' alone == base)
    seen: set[str] = set()
    full_domains = [d for d in full_domains if not (d in seen or seen.add(d))]

    print(f"Checking {len(full_domains)} domains across {len(tlds)} TLDs...")
    results: dict[str, str] = {}
    with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
        futures = {pool.submit(check_domain, d): d for d in full_domains}
        for f in as_completed(futures):
            d = futures[f]
            try:
                results[d] = f.result()
            except Exception:
                results[d] = "unknown"
            print(f"  {d:<32} {results[d]}")

    # Write report
    report = render_markdown(names, tlds, results)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report, encoding="utf-8")

    # Summary stats
    counts = {"available": 0, "taken": 0, "unknown": 0}
    for s in results.values():
        counts[s] += 1
    print()
    print(f"Wrote {out}")
    print(f"  available: {counts['available']}")
    print(f"  taken:     {counts['taken']}")
    print(f"  unknown:   {counts['unknown']}")


if __name__ == "__main__":
    main()
