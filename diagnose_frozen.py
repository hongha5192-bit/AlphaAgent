"""
Diagnose WHY mutation_01_01 stopped trading after June 2024.
Check predictions, tradability, and signal availability.
"""
import multiprocessing
multiprocessing.set_start_method('fork', force=True)

import os, warnings
warnings.filterwarnings('ignore')
os.environ['OMP_NUM_THREADS'] = '1'

ws = '/Users/hanguyen/AlphaAgent/QuantaAlpha-main/git_ignore_folder/RD-Agent_workspace/7179daecdc024a23b751c9ce08a55126'
os.chdir(ws)

import qlib
from qlib.config import REG_CN
qlib.init(provider_uri=os.path.expanduser("~/.qlib/qlib_data/vn_data"), region=REG_CN)

import pandas as pd
import numpy as np
from qlib.workflow import R

# Load predictions
experiments = R.list_experiments()
latest_recorder = None
for experiment in experiments:
    recorders = R.list_recorders(experiment_name=experiment)
    for recorder_id in recorders:
        if recorder_id is not None:
            recorder = R.get_recorder(recorder_id=recorder_id, experiment_name=experiment)
            end_time = recorder.info.get("end_time")
            if end_time is not None:
                if latest_recorder is None or end_time > latest_recorder.info["end_time"]:
                    latest_recorder = recorder

pred = latest_recorder.load_object("pred.pkl")
report = latest_recorder.load_object("portfolio_analysis/report_normal_1day.pkl")
report.index = pd.to_datetime(report.index)

pred_df = pred.reset_index()
pred_df.columns = ['datetime', 'instrument', 'score']
pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])

print("="*100)
print("PART 1: PREDICTION COVERAGE — When do predictions exist?")
print("="*100)

# Check prediction date range
pred_dates = sorted(pred_df['datetime'].unique())
print(f"Total prediction dates: {len(pred_dates)}")
print(f"Date range: {pred_dates[0]} to {pred_dates[-1]}")

# Monthly breakdown
pred_df['yearmonth'] = pred_df['datetime'].dt.to_period('M')
monthly = pred_df.groupby('yearmonth').agg(
    n_days=('datetime', 'nunique'),
    n_stocks=('instrument', 'nunique'),
    n_rows=('score', 'count'),
    nan_count=('score', lambda x: x.isna().sum()),
    mean_score=('score', 'mean'),
    std_score=('score', 'std'),
).reset_index()

print(f"\n{'Month':<10} {'Days':>5} {'Stocks':>7} {'Rows':>7} {'NaN':>5} {'Mean':>10} {'Std':>10}")
for _, row in monthly.iterrows():
    print(f"{str(row['yearmonth']):<10} {row['n_days']:>5} {row['n_stocks']:>7} {row['n_rows']:>7} {row['nan_count']:>5} {row['mean_score']:>10.6f} {row['std_score']:>10.6f}")

print("\n" + "="*100)
print("PART 2: PREDICTION QUALITY — Score distribution over time")
print("="*100)

# Check if scores become identical/NaN
for year in [2022, 2023, 2024, 2025]:
    yr = pred_df[pred_df['datetime'].dt.year == year]
    if len(yr) == 0:
        print(f"  {year}: NO PREDICTIONS!")
        continue

    # Daily spread: max - min score
    daily_stats = yr.groupby('datetime').agg(
        n_stocks=('score', 'count'),
        spread=('score', lambda x: x.max() - x.min()),
        nan_pct=('score', lambda x: x.isna().mean() * 100),
        top10_mean=('score', lambda x: x.nlargest(10).mean()),
        bot10_mean=('score', lambda x: x.nsmallest(10).mean()),
    )
    print(f"\n  {year} ({len(daily_stats)} days):")
    print(f"    Stocks/day: mean={daily_stats['n_stocks'].mean():.0f}, min={daily_stats['n_stocks'].min()}")
    print(f"    Score spread: mean={daily_stats['spread'].mean():.6f}, min={daily_stats['spread'].min():.6f}")
    print(f"    NaN%: mean={daily_stats['nan_pct'].mean():.1f}%, max={daily_stats['nan_pct'].max():.1f}%")
    print(f"    Top10 mean score: {daily_stats['top10_mean'].mean():.6f}")
    print(f"    Bot10 mean score: {daily_stats['bot10_mean'].mean():.6f}")

print("\n" + "="*100)
print("PART 3: CHECK AROUND THE FREEZE DATE (June-July 2024)")
print("="*100)

# Turnover from report
turnover_series = report['turnover']
last_trade_days = report[report['turnover'] > 0]
last_trade = last_trade_days.index[-1] if len(last_trade_days) > 0 else None
print(f"Last trade date: {last_trade}")

# Show predictions for the weeks around the freeze
freeze_window = pred_df[(pred_df['datetime'] >= '2024-06-01') & (pred_df['datetime'] <= '2024-07-31')]
daily_freeze = freeze_window.groupby('datetime').agg(
    n_stocks=('score', 'count'),
    nan_pct=('score', lambda x: x.isna().mean() * 100),
    spread=('score', lambda x: x.max() - x.min()),
    top1=('score', 'max'),
    bot1=('score', 'min'),
)

print(f"\nDaily prediction stats around freeze (June-July 2024):")
print(f"  {'Date':<12} {'N':>4} {'NaN%':>6} {'Spread':>10} {'Top1':>10} {'Bot1':>10} {'Turnover':>10}")
for dt, row in daily_freeze.iterrows():
    dt_ts = pd.Timestamp(dt)
    to = turnover_series.get(dt_ts, float('nan'))
    if pd.isna(to):
        to_str = "N/A"
    else:
        to_str = f"{to*100:.1f}%"
    print(f"  {dt_ts.strftime('%Y-%m-%d'):<12} {row['n_stocks']:>4} {row['nan_pct']:>5.1f}% {row['spread']:>10.6f} {row['top1']:>10.6f} {row['bot1']:>10.6f} {to_str:>10}")

print("\n" + "="*100)
print("PART 4: TOP-10 STABILITY — How often do the top-10 change?")
print("="*100)

# Track top-10 set day by day
dates_2024 = sorted(pred_df[pred_df['datetime'].dt.year == 2024]['datetime'].unique())
prev_top10 = None
changes = []
for dt in dates_2024:
    day = pred_df[pred_df['datetime'] == dt]
    top10 = set(day.nlargest(10, 'score')['instrument'].tolist())
    if prev_top10 is not None:
        new_in = len(top10 - prev_top10)
        changes.append({'date': dt, 'new_stocks': new_in})
    prev_top10 = top10

change_df = pd.DataFrame(changes)
change_df['date'] = pd.to_datetime(change_df['date'])

for month in range(1, 13):
    m = change_df[change_df['date'].dt.month == month]
    if len(m) == 0:
        continue
    mn = pd.Timestamp(f"2024-{month:02d}-01").strftime("%b")
    print(f"  {mn}: Avg new stocks in top-10: {m['new_stocks'].mean():.1f}, Max: {m['new_stocks'].max()}, Zero-change days: {(m['new_stocks']==0).sum()}/{len(m)}")

# Same for 2025
dates_2025 = sorted(pred_df[pred_df['datetime'].dt.year == 2025]['datetime'].unique())
if len(dates_2025) > 0:
    prev_top10 = None
    changes_25 = []
    for dt in dates_2025:
        day = pred_df[pred_df['datetime'] == dt]
        top10 = set(day.nlargest(10, 'score')['instrument'].tolist())
        if prev_top10 is not None:
            new_in = len(top10 - prev_top10)
            changes_25.append({'date': dt, 'new_stocks': new_in})
        prev_top10 = top10

    change_25_df = pd.DataFrame(changes_25)
    change_25_df['date'] = pd.to_datetime(change_25_df['date'])
    print(f"\n  2025 overall: Avg new stocks in top-10: {change_25_df['new_stocks'].mean():.1f}, Zero-change: {(change_25_df['new_stocks']==0).sum()}/{len(change_25_df)}")

print("\n" + "="*100)
print("PART 5: SIMULATE TOPKDROPOUT TO FIND EXACT FREEZE CAUSE")
print("="*100)

# Simulate the strategy step by step around the freeze point
test_dates = sorted(pred_df[pred_df['datetime'] >= '2024-05-01']['datetime'].unique())
holdings = []  # current instruments
hold_days = {}  # instrument -> days held

# First, build holdings from 2022 start
all_dates = sorted(pred_df[pred_df['datetime'] >= '2022-01-01']['datetime'].unique())
for dt in all_dates:
    day = pred_df[pred_df['datetime'] == dt].set_index('instrument')

    if len(holdings) == 0:
        top10 = day.nlargest(10, 'score').index.tolist()
        holdings = top10
        hold_days = {h: 1 for h in holdings}
        continue

    # Score current holdings
    valid = [h for h in holdings if h in day.index]
    ranked = day['score'].sort_values(ascending=False)

    # Combine: holdings + new candidates
    comb_scores = day.loc[[h for h in valid if h in day.index], 'score'].sort_values(ascending=False)
    new_candidates = ranked[~ranked.index.isin(valid)].head(2 + 10 - len(valid))

    # Bottom n_drop from current holdings
    if len(valid) > 0:
        hold_scores = day.loc[valid, 'score'].sort_values()
        # Check hold_thresh=2
        eligible_to_sell = [h for h in hold_scores.index if hold_days.get(h, 0) >= 2]
        ineligible = [h for h in hold_scores.index if hold_days.get(h, 0) < 2]

        if len(eligible_to_sell) > 0:
            eligible_scores = hold_scores.loc[eligible_to_sell]
            to_drop = eligible_scores.head(min(2, len(eligible_scores))).index.tolist()
        else:
            to_drop = []

        kept = [h for h in valid if h not in to_drop]
    else:
        kept = []
        to_drop = []

    # Fill remaining
    n_fill = 10 - len(kept)
    candidates = [s for s in ranked.index if s not in kept]
    new_picks = candidates[:n_fill]

    new_holdings = kept + new_picks

    # Update hold_days
    new_hold_days = {}
    for h in new_holdings:
        if h in hold_days and h in kept:
            new_hold_days[h] = hold_days[h] + 1
        else:
            new_hold_days[h] = 1

    # Report around freeze zone
    dt_ts = pd.Timestamp(dt)
    if dt_ts >= pd.Timestamp('2024-06-01') and dt_ts <= pd.Timestamp('2024-08-15'):
        n_dropped = len(to_drop)
        n_new = len(new_picks)
        n_ineligible = len([h for h in valid if hold_days.get(h, 0) < 2])
        print(f"  {dt_ts.strftime('%Y-%m-%d')}: Holdings={len(new_holdings)}, Dropped={n_dropped}, New={n_new}, "
              f"Ineligible(hold<2)={n_ineligible}, "
              f"MaxHoldDays={max(new_hold_days.values())}")

    holdings = new_holdings
    hold_days = new_hold_days

# Show final state
print(f"\n  Final holdings at end of simulation:")
for h in sorted(holdings):
    print(f"    {h}: held {hold_days.get(h, 0)} days")

print("\n" + "="*100)
print("PART 6: CHECK IF PREDICTIONS END BEFORE 2025")
print("="*100)

last_pred_date = pred_df['datetime'].max()
first_2025_pred = pred_df[pred_df['datetime'] >= '2025-01-01']
print(f"Last prediction date in pred.pkl: {last_pred_date}")
print(f"Predictions in 2025: {len(first_2025_pred)} rows, {first_2025_pred['datetime'].nunique()} days")

if len(first_2025_pred) > 0:
    print(f"  First 2025 prediction: {first_2025_pred['datetime'].min()}")
    print(f"  Last 2025 prediction: {first_2025_pred['datetime'].max()}")
else:
    print("  *** NO 2025 PREDICTIONS! ***")
    print("  This means the signal returns None for all of 2025 → zero trades!")

# Also check 2024 H2
h2_2024 = pred_df[(pred_df['datetime'] >= '2024-07-01') & (pred_df['datetime'] <= '2024-12-31')]
print(f"\n2024 H2 predictions: {len(h2_2024)} rows, {h2_2024['datetime'].nunique()} days")
if len(h2_2024) > 0:
    print(f"  First: {h2_2024['datetime'].min()}")
    print(f"  Last: {h2_2024['datetime'].max()}")
else:
    print("  *** NO 2024 H2 PREDICTIONS! ***")

print("\nDone.")
