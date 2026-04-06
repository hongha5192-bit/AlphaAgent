"""
Collect and display all AlphaAgent mining results from log sessions.

Usage:
    python collect_results.py                          # show all sessions
    python collect_results.py --session <timestamp>   # specific session
    python collect_results.py --top 10                # top 10 by IC
    python collect_results.py --factor <name> --yearly # yearly breakdown
    python collect_results.py --factor <name> --stocks # top stock contributors
"""

import argparse
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd

LOG_DIR = Path("/home/dc_analyst/Ha/AlphaAgent/log")
DATA_PATH = Path("/home/dc_analyst/Ha/AlphaAgent/git_ignore_folder/factor_implementation_source_data/daily_pv.h5")


# ── Pickle loading ──────────────────────────────────────────────────────────

def load_pkl(path):
    try:
        with open(path, "rb") as f:
            return pickle.load(f)
    except Exception as e:
        return None


# ── Extract factor info from a session step ────────────────────────────────

def extract_factors_from_session(session_dir: Path) -> list[dict]:
    """Walk a session directory and extract all factor results."""
    factors = []
    for step_file in sorted(session_dir.glob("*_factor_backtest")):
        obj = load_pkl(step_file)
        if obj is None:
            continue
        # obj is an AlphaAgentLoop — extract trace
        trace = getattr(obj, "trace", None)
        if trace is None:
            continue
        prev_out = getattr(obj, "loop_prev_out", {})
        experiment = prev_out.get("factor_backtest")
        hypothesis = prev_out.get("factor_propose")
        if experiment is None:
            continue

        for i, task in enumerate(getattr(experiment, "sub_tasks", [])):
            result = None
            sub_results = getattr(experiment, "sub_results", {})
            if sub_results and i < len(sub_results):
                result = list(sub_results.values())[i] if isinstance(sub_results, dict) else sub_results[i]
            if result is None:
                result = getattr(experiment, "result", None)

            factor_info = {
                "session": session_dir.parent.name,
                "step": step_file.name,
                "factor_name": getattr(task, "factor_name", "unknown"),
                "factor_expression": getattr(task, "factor_expression", ""),
                "factor_description": getattr(task, "factor_description", ""),
                "hypothesis": str(hypothesis) if hypothesis else "",
                "result": result,
                "workspace": getattr(
                    experiment.sub_workspace_list[i] if hasattr(experiment, "sub_workspace_list") and i < len(experiment.sub_workspace_list) else None,
                    "workspace_path", None
                ),
            }

            # Parse result metrics
            if isinstance(result, pd.Series):
                factor_info.update({
                    "ic": float(result.get("IC", result.get("ic", 0))),
                    "icir": float(result.get("ICIR", result.get("icir", 0))),
                    "sharpe": float(result.get("1day.excess_return_with_cost.annualized_return", 0)
                                    / max(result.get("1day.excess_return_with_cost.std", 1e-8), 1e-8)
                                    * np.sqrt(252)),
                    "ann_return": float(result.get("1day.excess_return_with_cost.annualized_return", 0)),
                    "max_dd": float(result.get("1day.excess_return_with_cost.max_drawdown", 0)),
                })
            elif isinstance(result, dict):
                factor_info.update({
                    "ic": float(result.get("IC", result.get("ic", 0))),
                    "icir": float(result.get("ICIR", result.get("icir", 0))),
                    "sharpe": float(result.get("sharpe", 0)),
                    "ann_return": float(result.get("annualized_return", 0)),
                    "max_dd": float(result.get("max_drawdown", 0)),
                })
            else:
                factor_info.update({"ic": 0, "icir": 0, "sharpe": 0, "ann_return": 0, "max_dd": 0})

            factors.append(factor_info)

    return factors


def collect_all_sessions(session_filter=None) -> list[dict]:
    all_factors = []
    sessions = sorted(LOG_DIR.glob("*/"))
    for session in sessions:
        if session_filter and session_filter not in session.name:
            continue
        session_dir = session / "__session__"
        if not session_dir.exists():
            continue
        for loop_dir in sorted(session_dir.glob("*/")):
            factors = extract_factors_from_session(loop_dir)
            all_factors.extend(factors)
    return all_factors


# ── Display functions ───────────────────────────────────────────────────────

def show_all(factors, top_n=None):
    if not factors:
        print("No results found.")
        return
    df = pd.DataFrame(factors)[["session", "factor_name", "factor_expression", "ic", "icir", "ann_return", "max_dd"]]
    df = df.sort_values("ic", ascending=False)
    if top_n:
        df = df.head(top_n)

    print(f"\n{'='*100}")
    print(f"  {'#':<4} {'Factor':<35} {'IC':>7} {'ICIR':>7} {'AnnRet':>9} {'MaxDD':>9}  Expression")
    print(f"  {'-'*4} {'-'*35} {'-'*7} {'-'*7} {'-'*9} {'-'*9}  {'-'*30}")
    for i, row in df.iterrows():
        expr = (row["factor_expression"] or "")[:50]
        print(f"  {i+1:<4} {row['factor_name'][:35]:<35} {row['ic']:>+7.4f} {row['icir']:>+7.4f} "
              f"{row['ann_return']*100:>+8.1f}% {row['max_dd']*100:>+8.1f}%  {expr}")
    print(f"\nTotal: {len(df)} factors across {df['session'].nunique()} sessions")


def show_factor_detail(factors, factor_name):
    match = [f for f in factors if factor_name.lower() in f["factor_name"].lower()]
    if not match:
        print(f"Factor '{factor_name}' not found.")
        return
    f = max(match, key=lambda x: x.get("ic", 0))
    print(f"\n{'='*70}")
    print(f"  Factor:      {f['factor_name']}")
    print(f"  Expression:  {f['factor_expression']}")
    print(f"  Description: {f['factor_description'][:100]}")
    print(f"  Hypothesis:  {f['hypothesis'][:150]}")
    print(f"  IC:          {f.get('ic', 0):+.4f}")
    print(f"  ICIR:        {f.get('icir', 0):+.4f}")
    print(f"  Ann. Return: {f.get('ann_return', 0)*100:+.2f}%")
    print(f"  Max DD:      {f.get('max_dd', 0)*100:+.2f}%")
    print(f"  Workspace:   {f.get('workspace', 'N/A')}")
    return f


def yearly_breakdown(factor_expr: str, factor_name: str):
    """Compute yearly performance using the factor executor directly."""
    sys.path.insert(0, str(Path(__file__).parent / "AAE-VN"))
    from backtest.factor_executor import load_data, execute_expression

    load_data(str(DATA_PATH))
    YEARS = {
        "2022": ("2022-01-01", "2022-12-31"),
        "2023": ("2023-01-01", "2023-12-31"),
        "2024": ("2024-01-01", "2024-12-31"),
        "2025": ("2025-01-01", "2025-12-31"),
        "Full (2022-2025)": ("2022-01-01", "2025-12-31"),
    }
    print(f"\n  {'Year':<18} {'Ann.Return':>11} {'Sharpe':>8} {'MaxDD':>8} {'Vol':>8}")
    print(f"  {'-'*18} {'-'*11} {'-'*8} {'-'*8} {'-'*8}")
    for label, (s, e) in YEARS.items():
        r = execute_expression(factor_expr, str(DATA_PATH), start_date=s, end_date=e)
        if r["success"]:
            print(f"  {label:<18} {r['annualized_return']*100:>+10.1f}% "
                  f"{r['sharpe']:>+8.3f} {r['mdd']*100:>+7.1f}% {r['annualized_volatility']*100:>+7.1f}%")
        else:
            print(f"  {label:<18}  FAILED")


# ── Main ────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Collect and analyze AlphaAgent results")
    parser.add_argument("--session", default=None, help="Filter by session timestamp")
    parser.add_argument("--top", type=int, default=None, help="Show top N factors by IC")
    parser.add_argument("--factor", default=None, help="Show detail for a specific factor")
    parser.add_argument("--yearly", action="store_true", help="Show yearly breakdown for --factor")
    args = parser.parse_args()

    print("Scanning sessions...")
    factors = collect_all_sessions(args.session)

    if args.factor:
        f = show_factor_detail(factors, args.factor)
        if f and args.yearly and f.get("factor_expression"):
            yearly_breakdown(f["factor_expression"], f["factor_name"])
    else:
        show_all(factors, top_n=args.top)


if __name__ == "__main__":
    main()
