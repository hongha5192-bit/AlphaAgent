"""
Key stock contributors to 2025 performance for mutation_01_00.
Calculates actual return contribution per stock.
"""
import multiprocessing
multiprocessing.set_start_method('fork', force=True)

import os, warnings
warnings.filterwarnings('ignore')
os.environ['OMP_NUM_THREADS'] = '1'

import qlib
from qlib.config import REG_CN
qlib.init(provider_uri=os.path.expanduser("~/.qlib/qlib_data/vn_data"), region=REG_CN)

import pandas as pd
import numpy as np
from qlib.contrib.model.gbdt import LGBModel
from qlib.data.dataset import DatasetH
from qlib.contrib.data.handler import DataHandlerLP
from qlib.data import D

# mutation_01_00 features
feats = [
    ["$close/Ref($close,30)-1", "$volume/Ref($volume,20)-1", "Mean($close,10)/Mean($close,50)"],
    ["MOM30", "VOL_CHG20", "MA_RATIO"]
]

segments = {
    "train": ("2016-01-01", "2020-12-31"),
    "valid": ("2021-01-01", "2021-12-31"),
    "test":  ("2022-01-01", "2025-12-31"),
}

print("Training model...")
handler = DataHandlerLP(
    start_time="2016-01-01", end_time="2025-12-31", instruments="vn100",
    data_loader={
        "class": "qlib.contrib.data.loader.QlibDataLoader",
        "kwargs": {"config": {
            "feature": feats,
            "label": [["Ref($close, -2)/Ref($close, -1) - 1"], ["LABEL0"]],
        }}
    },
    learn_processors=[
        {"class": "Fillna", "kwargs": {"fields_group": "feature"}},
        {"class": "DropnaLabel"},
        {"class": "CSZScoreNorm", "kwargs": {"fields_group": "feature"}},
        {"class": "CSZScoreNorm", "kwargs": {"fields_group": "label"}},
    ],
    infer_processors=[
        {"class": "Fillna", "kwargs": {"fields_group": "feature"}},
        {"class": "CSZScoreNorm", "kwargs": {"fields_group": "feature"}},
        {"class": "CSZScoreNorm", "kwargs": {"fields_group": "label"}},
    ],
)
dataset = DatasetH(handler=handler, segments=segments)
model = LGBModel(
    loss="mse", colsample_bytree=0.8879, learning_rate=0.1,
    subsample=0.8789, lambda_l1=205.6999, lambda_l2=580.9768,
    max_depth=4, num_leaves=210, num_threads=20
)
model.fit(dataset)
pred = model.predict(dataset)

# Get actual open-to-open returns (deal_price=open in config)
# The strategy buys at open, so return = next_open / current_open - 1
print("Loading price data...")
instruments = D.instruments("vn100")
close_df = D.features(instruments, ["$close"], start_time="2024-12-01", end_time="2025-12-31")
close_df = close_df.reset_index()
close_df.columns = ['datetime', 'instrument', 'close']

open_df = D.features(instruments, ["$open"], start_time="2024-12-01", end_time="2025-12-31")
open_df = open_df.reset_index()
open_df.columns = ['datetime', 'instrument', 'open']

# Merge
price_df = close_df.merge(open_df, on=['datetime', 'instrument'])

# Calculate daily close-to-close return (simplification)
price_df = price_df.sort_values(['instrument', 'datetime'])
price_df['ret'] = price_df.groupby('instrument')['close'].pct_change()

# Flatten predictions
pred_df = pred.reset_index()
pred_df.columns = ['datetime', 'instrument', 'score']
pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])

# Filter 2025
pred_2025 = pred_df[(pred_df['datetime'] >= '2025-01-01') & (pred_df['datetime'] <= '2025-12-31')]
price_2025 = price_df[(price_df['datetime'] >= '2025-01-01') & (price_df['datetime'] <= '2025-12-31')]

# Merge predictions with returns
merged = pred_2025.merge(price_2025[['datetime', 'instrument', 'ret', 'close']], on=['datetime', 'instrument'], how='left')

print(f"2025 data: {len(merged)} stock-days, {merged['instrument'].nunique()} stocks")

# For each day, pick top-10
daily_picks = []
for dt, grp in merged.groupby('datetime'):
    top10 = grp.nlargest(10, 'score')
    top10 = top10.copy()
    top10['weight'] = 1.0 / 10  # equal weight
    top10['contribution'] = top10['weight'] * top10['ret']
    daily_picks.append(top10)

picks_df = pd.concat(daily_picks, ignore_index=True)
picks_df['month'] = picks_df['datetime'].dt.month

print(f"\n{'='*80}")
print(f"2025 STOCK-LEVEL RETURN CONTRIBUTIONS (mutation_01_00)")
print(f"{'='*80}")

# === A) Top/Bottom contributors for full year ===
stock_contrib = picks_df.groupby('instrument').agg(
    total_contribution=('contribution', 'sum'),
    days_held=('datetime', 'nunique'),
    avg_daily_ret=('ret', 'mean'),
    total_ret=('ret', 'sum'),
).sort_values('total_contribution', ascending=False)

stock_contrib['contribution_pct'] = stock_contrib['total_contribution'] * 100

print(f"\n--- TOP 15 CONTRIBUTORS (full year 2025) ---")
print(f"  {'Stock':<12} {'Contribution':>13} {'Days Held':>10} {'Avg Daily Ret':>14}")
for stock, row in stock_contrib.head(15).iterrows():
    print(f"  {stock:<12} {row['contribution_pct']:>+12.2f}% {row['days_held']:>10} {row['avg_daily_ret']*100:>+13.3f}%")

print(f"\n--- BOTTOM 15 CONTRIBUTORS (full year 2025) ---")
print(f"  {'Stock':<12} {'Contribution':>13} {'Days Held':>10} {'Avg Daily Ret':>14}")
for stock, row in stock_contrib.tail(15).iloc[::-1].iterrows():
    print(f"  {stock:<12} {row['contribution_pct']:>+12.2f}% {row['days_held']:>10} {row['avg_daily_ret']*100:>+13.3f}%")

# Total portfolio return
total_port_ret = picks_df.groupby('datetime')['contribution'].sum()
cum_ret = (1 + total_port_ret).prod() - 1
print(f"\n  Portfolio cumulative return 2025: {cum_ret*100:+.1f}%")
print(f"  Sum of all stock contributions: {stock_contrib['contribution_pct'].sum():+.2f}%")

# === B) Monthly breakdown with top contributor ===
print(f"\n{'='*80}")
print(f"MONTHLY BREAKDOWN — Top 3 contributors & Top 3 detractors per month")
print(f"{'='*80}")

for month in range(1, 13):
    m_data = picks_df[picks_df['month'] == month]
    if len(m_data) == 0:
        continue

    m_ret = m_data.groupby('datetime')['contribution'].sum()
    m_cum = (1 + m_ret).prod() - 1

    m_stock = m_data.groupby('instrument')['contribution'].sum().sort_values(ascending=False)

    top3 = m_stock.head(3)
    bot3 = m_stock.tail(3).iloc[::-1]

    month_name = pd.Timestamp(f"2025-{month:02d}-01").strftime("%b")
    trading_days = m_data['datetime'].nunique()

    print(f"\n  {month_name} 2025 ({trading_days}d) — Port return: {m_cum*100:+.1f}%")

    top_str = "  ".join(f"{s}({v*100:+.2f}%)" for s, v in top3.items())
    bot_str = "  ".join(f"{s}({v*100:+.2f}%)" for s, v in bot3.items())
    print(f"    Best:  {top_str}")
    print(f"    Worst: {bot_str}")

# === C) Quarterly aggregation ===
print(f"\n{'='*80}")
print(f"QUARTERLY TOP 5 CONTRIBUTORS")
print(f"{'='*80}")

picks_df['quarter'] = picks_df['datetime'].dt.quarter
for q in [1, 2, 3, 4]:
    q_data = picks_df[picks_df['quarter'] == q]
    if len(q_data) == 0:
        continue

    q_ret = q_data.groupby('datetime')['contribution'].sum()
    q_cum = (1 + q_ret).prod() - 1
    q_days = q_data['datetime'].nunique()

    q_stock = q_data.groupby('instrument').agg(
        contribution=('contribution', 'sum'),
        days=('datetime', 'nunique'),
        avg_ret=('ret', 'mean'),
    ).sort_values('contribution', ascending=False)

    print(f"\n  Q{q} 2025 ({q_days}d) — Port return: {q_cum*100:+.1f}%")
    print(f"  {'Stock':<12} {'Contribution':>13} {'Days':>6} {'Avg Ret':>10}")
    for stock, row in q_stock.head(5).iterrows():
        print(f"  {stock:<12} {row['contribution']*100:>+12.2f}% {row['days']:>6} {row['avg_ret']*100:>+9.3f}%")
    print(f"  ---")
    for stock, row in q_stock.tail(3).iloc[::-1].iterrows():
        print(f"  {stock:<12} {row['contribution']*100:>+12.2f}% {row['days']:>6} {row['avg_ret']*100:>+9.3f}%")

# === D) Big single-day movers ===
print(f"\n{'='*80}")
print(f"TOP 10 SINGLE-DAY STOCK CONTRIBUTIONS (best & worst)")
print(f"{'='*80}")

picks_df_sorted = picks_df.sort_values('contribution', ascending=False)
print(f"\n  Best single-day picks:")
print(f"  {'Date':<12} {'Stock':<12} {'Ret':>8} {'Contribution':>13}")
for _, row in picks_df_sorted.head(10).iterrows():
    print(f"  {row['datetime'].strftime('%Y-%m-%d'):<12} {row['instrument']:<12} {row['ret']*100:>+7.2f}% {row['contribution']*100:>+12.3f}%")

print(f"\n  Worst single-day picks:")
for _, row in picks_df_sorted.tail(10).iloc[::-1].iterrows():
    print(f"  {row['datetime'].strftime('%Y-%m-%d'):<12} {row['instrument']:<12} {row['ret']*100:>+7.2f}% {row['contribution']*100:>+12.3f}%")

print("\nDone.")
