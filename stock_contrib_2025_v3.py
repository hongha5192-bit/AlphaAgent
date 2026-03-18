"""
Key stock contributors to 2025 performance for mutation_01_00. v3.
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

# mutation_01_00 features + close price as extra feature
feats_with_close = [
    ["$close/Ref($close,30)-1", "$volume/Ref($volume,20)-1", "Mean($close,10)/Mean($close,50)", "$close/Ref($close,1)-1"],
    ["MOM30", "VOL_CHG20", "MA_RATIO", "DAILY_RET"]
]

feats_original = [
    ["$close/Ref($close,30)-1", "$volume/Ref($volume,20)-1", "Mean($close,10)/Mean($close,50)"],
    ["MOM30", "VOL_CHG20", "MA_RATIO"]
]

segments = {
    "train": ("2016-01-01", "2020-12-31"),
    "valid": ("2021-01-01", "2021-12-31"),
    "test":  ("2022-01-01", "2025-12-31"),
}

# Build handler with extra DAILY_RET feature (for attribution) but train on original 3 only
print("Building data handler (with daily return for attribution)...")
handler = DataHandlerLP(
    start_time="2016-01-01", end_time="2025-12-31", instruments="vn100",
    data_loader={
        "class": "qlib.contrib.data.loader.QlibDataLoader",
        "kwargs": {"config": {
            "feature": feats_with_close,
            "label": [["Ref($close, -2)/Ref($close, -1) - 1"], ["LABEL0"]],
        }}
    },
    learn_processors=[
        {"class": "Fillna", "kwargs": {"fields_group": "feature"}},
        {"class": "DropnaLabel"},
    ],
    infer_processors=[
        {"class": "Fillna", "kwargs": {"fields_group": "feature"}},
    ],
)

# Get raw (unprocessed) data for returns
raw_data = handler.fetch(data_key="infer")
print(f"Raw data shape: {raw_data.shape}, columns: {raw_data.columns.tolist()}")

# Extract daily returns from the 4th feature column
daily_ret_col = raw_data.columns[3]  # DAILY_RET
ret_series = raw_data[daily_ret_col]
print(f"Using return column: {daily_ret_col}")

# Now train model on original 3 features
print("\nTraining model on original 3 features...")
handler2 = DataHandlerLP(
    start_time="2016-01-01", end_time="2025-12-31", instruments="vn100",
    data_loader={
        "class": "qlib.contrib.data.loader.QlibDataLoader",
        "kwargs": {"config": {
            "feature": feats_original,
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
dataset = DatasetH(handler=handler2, segments=segments)
model = LGBModel(
    loss="mse", colsample_bytree=0.8879, learning_rate=0.1,
    subsample=0.8789, lambda_l1=205.6999, lambda_l2=580.9768,
    max_depth=4, num_leaves=210, num_threads=20
)
model.fit(dataset)
pred = model.predict(dataset)

# Build return DataFrame
ret_df = ret_series.reset_index()
ret_df.columns = ['datetime', 'instrument', 'ret']
ret_df['datetime'] = pd.to_datetime(ret_df['datetime'])

# Build prediction DataFrame
pred_df = pred.reset_index()
pred_df.columns = ['datetime', 'instrument', 'score']
pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])

# Filter 2025
pred_2025 = pred_df[(pred_df['datetime'] >= '2025-01-01') & (pred_df['datetime'] <= '2025-12-31')]
ret_2025 = ret_df[(ret_df['datetime'] >= '2025-01-01') & (ret_df['datetime'] <= '2025-12-31')]

# Merge
merged = pred_2025.merge(ret_2025, on=['datetime', 'instrument'], how='left')
print(f"\n2025: {len(merged)} rows, ret NaN: {merged['ret'].isna().sum()}, non-NaN: {merged['ret'].notna().sum()}")

# For each day, pick top-10
daily_picks = []
for dt, grp in merged.groupby('datetime'):
    top10 = grp.nlargest(10, 'score').copy()
    top10['weight'] = 1.0 / 10
    top10['contribution'] = top10['weight'] * top10['ret']
    daily_picks.append(top10)

picks_df = pd.concat(daily_picks, ignore_index=True)
picks_df['month'] = picks_df['datetime'].dt.month

# === A) Full year top/bottom ===
stock_contrib = picks_df.groupby('instrument').agg(
    total_contribution=('contribution', 'sum'),
    days_held=('datetime', 'nunique'),
    avg_daily_ret=('ret', 'mean'),
    win_days=('ret', lambda x: (x > 0).sum()),
).sort_values('total_contribution', ascending=False)

stock_contrib['contribution_bp'] = stock_contrib['total_contribution'] * 10000  # basis points
stock_contrib['win_rate'] = stock_contrib['win_days'] / stock_contrib['days_held'] * 100

total_port_ret = picks_df.groupby('datetime')['contribution'].sum()
cum_ret = (1 + total_port_ret).prod() - 1

print(f"\n{'='*80}")
print(f"2025 STOCK-LEVEL ATTRIBUTION — mutation_01_00 (IR=0.921)")
print(f"Portfolio cumulative return 2025: {cum_ret*100:+.1f}%")
print(f"{'='*80}")

print(f"\n--- TOP 15 CONTRIBUTORS ---")
print(f"  {'Stock':<12} {'Contribution':>11} {'Days':>6} {'Win Rate':>9} {'Avg Ret':>10}")
for stock, row in stock_contrib.head(15).iterrows():
    print(f"  {stock:<12} {row['contribution_bp']:>+10.0f}bp {row['days_held']:>6} {row['win_rate']:>8.0f}% {row['avg_daily_ret']*100:>+9.3f}%")

print(f"\n--- BOTTOM 15 CONTRIBUTORS ---")
for stock, row in stock_contrib.tail(15).iloc[::-1].iterrows():
    print(f"  {stock:<12} {row['contribution_bp']:>+10.0f}bp {row['days_held']:>6} {row['win_rate']:>8.0f}% {row['avg_daily_ret']*100:>+9.3f}%")

# === B) Monthly breakdown ===
print(f"\n{'='*80}")
print(f"MONTHLY BREAKDOWN — Top 3 & Bottom 3 contributors")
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
    days = m_data['datetime'].nunique()
    print(f"\n  {month_name} ({days}d) Port: {m_cum*100:+.1f}%")
    print(f"    Best:  {'  '.join(f'{s}({v*10000:+.0f}bp)' for s,v in top3.items())}")
    print(f"    Worst: {'  '.join(f'{s}({v*10000:+.0f}bp)' for s,v in bot3.items())}")

# === C) Quarterly ===
print(f"\n{'='*80}")
print(f"QUARTERLY TOP 5 & BOTTOM 3")
print(f"{'='*80}")

picks_df['quarter'] = picks_df['datetime'].dt.quarter
for q in [1, 2, 3, 4]:
    q_data = picks_df[picks_df['quarter'] == q]
    if len(q_data) == 0:
        continue
    q_ret = q_data.groupby('datetime')['contribution'].sum()
    q_cum = (1 + q_ret).prod() - 1
    q_stock = q_data.groupby('instrument').agg(
        contribution=('contribution', 'sum'),
        days=('datetime', 'nunique'),
        avg_ret=('ret', 'mean'),
    ).sort_values('contribution', ascending=False)
    print(f"\n  Q{q} ({q_data['datetime'].nunique()}d) Port: {q_cum*100:+.1f}%")
    print(f"  {'Stock':<12} {'Contribution':>11} {'Days':>6} {'Avg Ret':>10}")
    for stock, row in q_stock.head(5).iterrows():
        print(f"  {stock:<12} {row['contribution']*10000:>+10.0f}bp {row['days']:>6} {row['avg_ret']*100:>+9.3f}%")
    print(f"  ---")
    for stock, row in q_stock.tail(3).iloc[::-1].iterrows():
        print(f"  {stock:<12} {row['contribution']*10000:>+10.0f}bp {row['days']:>6} {row['avg_ret']*100:>+9.3f}%")

# === D) Big single-day movers ===
print(f"\n{'='*80}")
print(f"TOP 10 BEST & WORST SINGLE-DAY PICKS")
print(f"{'='*80}")

valid_picks = picks_df.dropna(subset=['contribution']).sort_values('contribution', ascending=False)
print(f"\n  Best:")
print(f"  {'Date':<12} {'Stock':<12} {'Ret':>8} {'Contribution':>13}")
for _, row in valid_picks.head(10).iterrows():
    print(f"  {row['datetime'].strftime('%Y-%m-%d'):<12} {row['instrument']:<12} {row['ret']*100:>+7.2f}% {row['contribution']*10000:>+11.0f}bp")
print(f"\n  Worst:")
for _, row in valid_picks.tail(10).iloc[::-1].iterrows():
    print(f"  {row['datetime'].strftime('%Y-%m-%d'):<12} {row['instrument']:<12} {row['ret']*100:>+7.2f}% {row['contribution']*10000:>+11.0f}bp")

print("\nDone.")
