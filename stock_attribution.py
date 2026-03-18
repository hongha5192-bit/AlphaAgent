#!/usr/bin/env python
"""
Stock-level P&L attribution for AlphaAgent backtest results.

Loads positions_normal_1day.pkl from any workspace, computes per-stock daily
contribution to portfolio return, and prints top/bottom contributors by period.

Usage:
    # Point to any workspace's positions pkl:
    python stock_attribution.py <path_to_positions_normal_1day.pkl>

    # With optional period grouping (default: yearly):
    python stock_attribution.py <path> --period quarterly
    python stock_attribution.py <path> --period monthly
    python stock_attribution.py <path> --period full

    # Export to CSV:
    python stock_attribution.py <path> --export attribution_results.csv

    # Show top N (default 5):
    python stock_attribution.py <path> --topn 10
"""
import argparse
import pickle
import sys
from pathlib import Path

import numpy as np
import pandas as pd


def load_positions(pkl_path: str) -> dict:
    """Load positions dict from pkl file."""
    with open(pkl_path, "rb") as f:
        positions = pickle.load(f)
    return positions


def build_weight_matrix(positions: dict) -> pd.DataFrame:
    """Convert positions dict to (dates x stocks) weight DataFrame."""
    stock_weight = []
    index = []
    for date in sorted(positions.keys()):
        pos = positions[date]
        weights = {}
        if hasattr(pos, "get_stock_weight_dict"):
            weights = pos.get_stock_weight_dict(only_stock=True)
        elif hasattr(pos, "position"):
            d = pos.position
            total = d.get("now_account_value", 1.0)
            for k, v in d.items():
                if isinstance(v, dict) and "amount" in v and "price" in v:
                    weights[k] = v["amount"] * v["price"] / total if total else 0.0
        elif isinstance(pos, dict):
            total = pos.get("now_account_value", 1.0)
            for k, v in pos.items():
                if isinstance(v, dict) and "amount" in v and "price" in v:
                    weights[k] = v["amount"] * v["price"] / total if total else 0.0
        index.append(date)
        stock_weight.append(weights)
    return pd.DataFrame(stock_weight, index=index).fillna(0.0)


def build_return_matrix(positions: dict) -> pd.DataFrame:
    """Compute daily stock returns from position prices (close-to-close)."""
    price_data = []
    index = []
    for date in sorted(positions.keys()):
        pos = positions[date]
        prices = {}
        if hasattr(pos, "position"):
            d = pos.position
        elif isinstance(pos, dict):
            d = pos
        else:
            d = {}
        for k, v in d.items():
            if isinstance(v, dict) and "price" in v:
                prices[k] = v["price"]
        index.append(date)
        price_data.append(prices)

    price_df = pd.DataFrame(price_data, index=index)
    return_df = price_df.pct_change()
    return return_df


def compute_attribution(positions: dict) -> pd.DataFrame:
    """
    Compute daily stock-level P&L contribution.

    contribution_{t, stock} = weight_{t-1, stock} x return_{t, stock}

    Returns DataFrame with (dates x stocks), values = daily contribution to
    portfolio return from each stock.
    """
    weight_df = build_weight_matrix(positions)
    return_df = build_return_matrix(positions)

    # Align columns
    all_stocks = sorted(set(weight_df.columns) | set(return_df.columns))
    weight_df = weight_df.reindex(columns=all_stocks, fill_value=0.0)
    return_df = return_df.reindex(columns=all_stocks, fill_value=0.0)

    # contribution_t = weight_{t-1} * return_t
    contribution = weight_df.shift(1) * return_df
    contribution = contribution.iloc[1:]  # drop first row (NaN from shift)
    return contribution


def summarize_by_period(contribution: pd.DataFrame, period: str) -> list:
    """
    Group contribution by period and return list of (period_label, summary_df).
    summary_df columns: [total_contrib, avg_daily_contrib, days_held]
    """
    if period == "full":
        groups = [("Full Period", contribution)]
    elif period == "yearly":
        groups = [(str(year), grp) for year, grp in contribution.groupby(contribution.index.year)]
    elif period == "quarterly":
        groups = []
        for (year, qtr), grp in contribution.groupby([contribution.index.year, contribution.index.quarter]):
            groups.append((f"{year}-Q{qtr}", grp))
    elif period == "monthly":
        groups = []
        for (year, month), grp in contribution.groupby([contribution.index.year, contribution.index.month]):
            groups.append((f"{year}-{month:02d}", grp))
    else:
        raise ValueError(f"Unknown period: {period}")

    results = []
    for label, grp in groups:
        total = grp.sum()
        active = total[grp.abs().sum() > 0]
        if len(active) == 0:
            continue
        days_held = (grp.abs() > 0).sum()
        avg_daily = total / days_held.replace(0, np.nan)
        summary = pd.DataFrame({
            "total_contrib": active,
            "avg_daily_contrib": avg_daily[active.index],
            "days_held": days_held[active.index].astype(int),
        }).sort_values("total_contrib", ascending=False)
        results.append((label, summary))
    return results


def print_report(summaries: list, topn: int = 5):
    """Print formatted attribution report."""
    for label, summary in summaries:
        n_stocks = len(summary)
        total_pnl = summary["total_contrib"].sum()
        winners = (summary["total_contrib"] > 0).sum()
        losers = (summary["total_contrib"] < 0).sum()

        print(f"\n{'='*70}")
        print(f"  {label}  |  {n_stocks} stocks  |  P&L: {total_pnl:+.4%}  |  W/L: {winners}/{losers}")
        print(f"{'='*70}")

        top = summary.head(topn)
        print(f"\n  Top {min(topn, len(top))} contributors:")
        print(f"  {'Stock':<10} {'Total':>12} {'Avg/Day':>12} {'Days':>6}")
        print(f"  {'-'*42}")
        for stock, row in top.iterrows():
            print(f"  {stock:<10} {row['total_contrib']:>+11.4%} {row['avg_daily_contrib']:>+11.6%} {int(row['days_held']):>5d}")

        bottom = summary.tail(topn).iloc[::-1]
        print(f"\n  Bottom {min(topn, len(bottom))} contributors:")
        print(f"  {'Stock':<10} {'Total':>12} {'Avg/Day':>12} {'Days':>6}")
        print(f"  {'-'*42}")
        for stock, row in bottom.iterrows():
            print(f"  {stock:<10} {row['total_contrib']:>+11.4%} {row['avg_daily_contrib']:>+11.6%} {int(row['days_held']):>5d}")


def main():
    parser = argparse.ArgumentParser(description="Stock-level P&L attribution for AlphaAgent backtests")
    parser.add_argument("positions_pkl", help="Path to positions_normal_1day.pkl")
    parser.add_argument("--period", default="yearly", choices=["full", "yearly", "quarterly", "monthly"])
    parser.add_argument("--topn", type=int, default=5, help="Number of top/bottom stocks to show")
    parser.add_argument("--export", type=str, default=None, help="Export full daily attribution to CSV")
    args = parser.parse_args()

    pkl_path = Path(args.positions_pkl).expanduser()
    if not pkl_path.exists():
        print(f"Error: {pkl_path} not found", file=sys.stderr)
        sys.exit(1)

    print(f"Loading positions from: {pkl_path.name}")
    positions = load_positions(pkl_path)
    dates = sorted(positions.keys())
    print(f"  {len(dates)} trading days: {dates[0].strftime('%Y-%m-%d')} to {dates[-1].strftime('%Y-%m-%d')}")

    print("Computing stock-level attribution...")
    contribution = compute_attribution(positions)

    ever_held = (contribution.abs() > 0).any()
    print(f"  {ever_held.sum()} unique stocks held across the period")

    summaries = summarize_by_period(contribution, args.period)
    print_report(summaries, args.topn)

    if args.export:
        export_path = Path(args.export)
        contribution.to_csv(export_path)
        print(f"\nDaily attribution exported to: {export_path}")

        all_summaries = []
        for label, summary in summaries:
            s = summary.copy()
            s["period"] = label
            all_summaries.append(s)
        if all_summaries:
            summary_path = export_path.with_stem(export_path.stem + "_summary")
            pd.concat(all_summaries).to_csv(summary_path)
            print(f"Period summaries exported to: {summary_path}")


if __name__ == "__main__":
    main()
