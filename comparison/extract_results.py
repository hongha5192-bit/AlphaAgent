#!/usr/bin/env python3
"""
Extract and compare backtest metrics from AlphaAgent and QuantaAlpha logs.

Usage:
    python extract_results.py aa_log.log qa_log.log [--name comp1]

Parses Qlib backtest output from both systems' log files and produces:
  - Console: side-by-side comparison table
  - CSV: comparison/results/{name}_results.csv
  - PNG: comparison/results/{name}_convergence.png
"""

import argparse
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

# ── Metric extraction ────────────────────────────────────────────────────────

# Qlib metric patterns (both systems use identical Qlib output)
METRIC_PATTERNS = {
    "AR": re.compile(
        r"1day\.excess_return_without_cost\.annualized_return\s+([-\d.]+)"
    ),
    "IR": re.compile(
        r"1day\.excess_return_without_cost\.information_ratio\s+([-\d.]+)"
    ),
    "MDD": re.compile(
        r"1day\.excess_return_without_cost\.max_drawdown\s+([-\d.]+)"
    ),
    "IC": re.compile(r"(?:^|\s)IC\s+([-\d.]+)"),
    "Rank_IC": re.compile(r"Rank IC\s+([-\d.]+)"),
    "ICIR": re.compile(r"ICIR\s+([-\d.]+)"),
}

# Loop boundary: tqdm progress bar with loop_index
LOOP_PATTERN = re.compile(r"loop_index=(\d+)")


def parse_log(log_path: str) -> list[dict]:
    """Parse a log file and extract per-loop backtest metrics.

    Returns a list of dicts, one per backtest result found:
        [{"loop": 0, "AR": 0.12, "IR": 0.8, "MDD": -0.15, ...}, ...]
    """
    text = Path(log_path).read_text(errors="replace")
    lines = text.splitlines()

    results = []
    current_loop = 0
    current_metrics = {}

    for line in lines:
        # Track loop index from progress bar
        loop_match = LOOP_PATTERN.search(line)
        if loop_match:
            new_loop = int(loop_match.group(1))
            if new_loop != current_loop:
                # Save accumulated metrics for previous loop
                if current_metrics:
                    current_metrics["loop"] = current_loop
                    results.append(current_metrics)
                    current_metrics = {}
                current_loop = new_loop

        # Extract metrics
        for name, pattern in METRIC_PATTERNS.items():
            match = pattern.search(line)
            if match:
                value = float(match.group(1))
                # Keep the LAST occurrence per loop (final backtest result)
                current_metrics[name] = value

    # Save last loop
    if current_metrics:
        current_metrics["loop"] = current_loop
        results.append(current_metrics)

    return results


def deduplicate_loops(results: list[dict]) -> list[dict]:
    """Keep only the last result per loop index (handles repeated backtests)."""
    by_loop = {}
    for r in results:
        by_loop[r["loop"]] = r
    return [by_loop[k] for k in sorted(by_loop.keys())]


def best_so_far(results: list[dict], metric: str, higher_better: bool = True) -> list:
    """Compute best-so-far series for a metric."""
    bsf = []
    best = None
    for r in results:
        val = r.get(metric)
        if val is None:
            bsf.append(best)
            continue
        if best is None:
            best = val
        elif higher_better and val > best:
            best = val
        elif not higher_better and val < best:
            best = val
        bsf.append(best)
    return bsf


# ── Output ───────────────────────────────────────────────────────────────────

def print_comparison(aa_results: list[dict], qa_results: list[dict]):
    """Print side-by-side comparison table."""
    print("\n" + "=" * 72)
    print("AlphaAgent vs QuantaAlpha — Per-Loop Results")
    print("=" * 72)

    metrics = ["AR", "IR", "MDD", "IC"]

    # AlphaAgent
    print("\n--- AlphaAgent ---")
    if aa_results:
        header = f"{'Loop':>5}"
        for m in metrics:
            header += f"  {m:>10}"
        print(header)
        print("-" * len(header))
        for r in aa_results:
            row = f"{r['loop']:>5}"
            for m in metrics:
                val = r.get(m)
                row += f"  {val:>10.4f}" if val is not None else f"  {'N/A':>10}"
            print(row)
    else:
        print("  No results found.")

    # QuantaAlpha
    print("\n--- QuantaAlpha ---")
    if qa_results:
        header = f"{'Loop':>5}"
        for m in metrics:
            header += f"  {m:>10}"
        print(header)
        print("-" * len(header))
        for r in qa_results:
            row = f"{r['loop']:>5}"
            for m in metrics:
                val = r.get(m)
                row += f"  {val:>10.4f}" if val is not None else f"  {'N/A':>10}"
            print(row)
    else:
        print("  No results found.")

    # Best comparison
    print("\n" + "=" * 72)
    print("Best Results Comparison")
    print("=" * 72)
    header = f"{'Metric':>10}  {'AlphaAgent':>12}  {'QuantaAlpha':>12}  {'Winner':>12}"
    print(header)
    print("-" * len(header))

    comparisons = [
        ("AR", True),
        ("IR", True),
        ("MDD", False),   # less negative = better
        ("IC", True),
    ]

    for metric, higher_better in comparisons:
        aa_vals = [r[metric] for r in aa_results if metric in r]
        qa_vals = [r[metric] for r in qa_results if metric in r]

        if higher_better:
            aa_best = max(aa_vals) if aa_vals else None
            qa_best = max(qa_vals) if qa_vals else None
        else:
            # For MDD, "best" means closest to 0 (least negative)
            aa_best = max(aa_vals) if aa_vals else None
            qa_best = max(qa_vals) if qa_vals else None

        aa_str = f"{aa_best:.4f}" if aa_best is not None else "N/A"
        qa_str = f"{qa_best:.4f}" if qa_best is not None else "N/A"

        if aa_best is not None and qa_best is not None:
            if higher_better:
                winner = "AlphaAgent" if aa_best > qa_best else "QuantaAlpha" if qa_best > aa_best else "Tie"
            else:
                winner = "AlphaAgent" if aa_best > qa_best else "QuantaAlpha" if qa_best > aa_best else "Tie"
        else:
            winner = "N/A"

        print(f"{metric:>10}  {aa_str:>12}  {qa_str:>12}  {winner:>12}")

    print("=" * 72)


def save_csv(aa_results: list[dict], qa_results: list[dict], path: str):
    """Save all per-loop results to CSV."""
    rows = []
    for r in aa_results:
        row = {"system": "AlphaAgent"}
        row.update(r)
        rows.append(row)
    for r in qa_results:
        row = {"system": "QuantaAlpha"}
        row.update(r)
        rows.append(row)

    df = pd.DataFrame(rows)
    cols = ["system", "loop", "AR", "IR", "MDD", "IC", "Rank_IC", "ICIR"]
    cols = [c for c in cols if c in df.columns]
    df = df[cols]
    df.to_csv(path, index=False)
    print(f"CSV saved: {path}")


def save_convergence_plot(
    aa_results: list[dict], qa_results: list[dict], path: str
):
    """Save best-so-far convergence plot (IR and AR)."""
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not available, skipping plot.")
        return

    fig, axes = plt.subplots(1, 3, figsize=(15, 5))

    plot_configs = [
        ("IR", True, "Information Ratio"),
        ("AR", True, "Annualized Return"),
        ("MDD", False, "Max Drawdown"),
    ]

    for ax, (metric, higher_better, title) in zip(axes, plot_configs):
        if aa_results:
            aa_bsf = best_so_far(aa_results, metric, higher_better)
            aa_loops = [r["loop"] for r in aa_results]
            aa_valid = [(l, v) for l, v in zip(aa_loops, aa_bsf) if v is not None]
            if aa_valid:
                ax.plot(
                    [x[0] for x in aa_valid],
                    [x[1] for x in aa_valid],
                    "b-o",
                    label="AlphaAgent",
                    markersize=4,
                )

        if qa_results:
            qa_bsf = best_so_far(qa_results, metric, higher_better)
            qa_loops = [r["loop"] for r in qa_results]
            qa_valid = [(l, v) for l, v in zip(qa_loops, qa_bsf) if v is not None]
            if qa_valid:
                ax.plot(
                    [x[0] for x in qa_valid],
                    [x[1] for x in qa_valid],
                    "r-s",
                    label="QuantaAlpha",
                    markersize=4,
                )

        ax.set_xlabel("Loop")
        ax.set_ylabel(metric)
        ax.set_title(f"Best-so-far {title}")
        ax.legend()
        ax.grid(True, alpha=0.3)

    plt.tight_layout()
    plt.savefig(path, dpi=150)
    plt.close()
    print(f"Plot saved: {path}")


# ── Main ─────────────────────────────────────────────────────────────────────


def main():
    parser = argparse.ArgumentParser(
        description="Extract and compare AlphaAgent vs QuantaAlpha results"
    )
    parser.add_argument("aa_log", help="AlphaAgent log file path")
    parser.add_argument("qa_log", help="QuantaAlpha log file path")
    parser.add_argument(
        "--name",
        default="comparison",
        help="Comparison name (used for output filenames)",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Output directory (default: comparison/results/)",
    )
    args = parser.parse_args()

    # Parse logs
    print(f"Parsing AlphaAgent log: {args.aa_log}")
    aa_raw = parse_log(args.aa_log)
    aa_results = deduplicate_loops(aa_raw)
    print(f"  Found {len(aa_results)} loop results")

    print(f"Parsing QuantaAlpha log: {args.qa_log}")
    qa_raw = parse_log(args.qa_log)
    qa_results = deduplicate_loops(qa_raw)
    print(f"  Found {len(qa_results)} loop results")

    if not aa_results and not qa_results:
        print("\nNo results found in either log. Check log file paths.")
        sys.exit(1)

    # Print comparison
    print_comparison(aa_results, qa_results)

    # Save outputs
    out_dir = Path(args.output_dir) if args.output_dir else Path(__file__).parent / "results"
    out_dir.mkdir(parents=True, exist_ok=True)

    csv_path = out_dir / f"{args.name}_results.csv"
    save_csv(aa_results, qa_results, str(csv_path))

    png_path = out_dir / f"{args.name}_convergence.png"
    save_convergence_plot(aa_results, qa_results, str(png_path))


if __name__ == "__main__":
    main()
