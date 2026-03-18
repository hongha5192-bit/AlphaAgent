"""
Verify mutation_01_01 using ACTUAL Qlib predictions from recorder.
Proper TopkDropoutStrategy simulation + stock-level attribution.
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
from qlib.contrib.data.handler import DataHandlerLP

# 1) Load actual predictions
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
print(f"Loaded predictions: {pred.shape[0]} stock-days, {pred.index.get_level_values(1).nunique()} stocks")

# 2) Load close prices for return calculation
print("Loading close prices...")
ret_handler = DataHandlerLP(
    start_time="2021-12-01", end_time="2025-12-31", instruments="vn100",
    data_loader={
        "class": "qlib.contrib.data.loader.QlibDataLoader",
        "kwargs": {"config": {
            "feature": [["$close", "$open"], ["CLOSE", "OPEN"]],
            "label": [["$close"], ["CLOSE_LBL"]],
        }}
    },
    learn_processors=[], infer_processors=[],
)
raw = ret_handler.fetch(data_key="infer")
close_s = raw['CLOSE']
open_s = raw['OPEN']

close_df = close_s.reset_index()
close_df.columns = ['datetime', 'instrument', 'close']
close_df['datetime'] = pd.to_datetime(close_df['datetime'])

open_df = open_s.reset_index()
open_df.columns = ['datetime', 'instrument', 'open']
open_df['datetime'] = pd.to_datetime(open_df['datetime'])

prices = close_df.merge(open_df, on=['datetime', 'instrument'])
prices = prices.sort_values(['instrument', 'datetime'])
# Next-day open / today's open (actual holding return with deal_price=open)
# FORWARD return: if you hold stock on day T, your return is close(T+1)/close(T) - 1
prices['next_close'] = prices.groupby('instrument')['close'].shift(-1)
prices['fwd_ret'] = prices['next_close'] / prices['close'] - 1

# 3) Flatten predictions
pred_df = pred.reset_index()
pred_df.columns = ['datetime', 'instrument', 'score']
pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])

# Merge
merged = pred_df.merge(prices[['datetime', 'instrument', 'close', 'fwd_ret']],
                        on=['datetime', 'instrument'], how='left')

# 4) Simulate TopkDropoutStrategy (topk=10, n_drop=2, hold_thresh=2)
print("\nSimulating TopkDropoutStrategy (topk=10, n_drop=2)...")

test_dates = sorted(merged[merged['datetime'] >= '2022-01-01']['datetime'].unique())
holdings = []  # current portfolio: list of instruments
portfolio_history = []  # (date, instrument, weight, return)

for i, dt in enumerate(test_dates):
    day_data = merged[merged['datetime'] == dt].set_index('instrument')

    if len(holdings) == 0:
        # First day: pick top 10
        top10 = day_data.nlargest(10, 'score').index.tolist()
        holdings = top10
    else:
        # Score current holdings
        valid_holdings = [h for h in holdings if h in day_data.index]
        # Rank all stocks
        ranked = day_data['score'].sort_values(ascending=False)

        # Drop worst n_drop from current holdings
        if len(valid_holdings) > 0:
            hold_scores = day_data.loc[valid_holdings, 'score'].sort_values()
            n_drop = min(2, len(hold_scores))
            to_drop = hold_scores.head(n_drop).index.tolist()
            kept = [h for h in valid_holdings if h not in to_drop]
        else:
            kept = []
            to_drop = []

        # Fill remaining slots from top-ranked not already held
        n_fill = 10 - len(kept)
        candidates = [s for s in ranked.index if s not in kept]
        new_picks = candidates[:n_fill]

        holdings = kept + new_picks

    # Record holdings with equal weight
    weight = 1.0 / max(len(holdings), 1)
    for inst in holdings:
        if inst in day_data.index:
            ret = day_data.loc[inst, 'fwd_ret']  # forward return
            portfolio_history.append({
                'datetime': dt, 'instrument': inst,
                'weight': weight, 'ret': ret,
                'score': day_data.loc[inst, 'score'],
                'contribution': weight * ret if pd.notna(ret) else 0,
            })

hist_df = pd.DataFrame(portfolio_history)
hist_df['datetime'] = pd.to_datetime(hist_df['datetime'])
hist_df['year'] = hist_df['datetime'].dt.year

# 5) Verify portfolio return matches actual
print("\n" + "="*100)
print("VERIFICATION: Simulated vs Actual Portfolio Returns")
print("="*100)

# Load actual report
report = latest_recorder.load_object("portfolio_analysis/report_normal_1day.pkl")
report.index = pd.to_datetime(report.index)

for year in [2022, 2023, 2024, 2025]:
    # Simulated
    yr_sim = hist_df[hist_df['year'] == year]
    daily_sim = yr_sim.groupby('datetime')['contribution'].sum()
    sim_ret = (1 + daily_sim).prod() - 1

    # Actual
    yr_act = report[report.index.year == year]
    act_ret = (1 + yr_act['return']).prod() - 1
    bench = (1 + yr_act['bench']).prod() - 1

    print(f"  {year}: Simulated={sim_ret*100:+.1f}%  Actual={act_ret*100:+.1f}%  Bench={bench*100:+.1f}%  Delta={abs(sim_ret-act_ret)*100:.1f}%")

# 6) Stock attribution per year
print("\n" + "="*100)
print("STOCK ATTRIBUTION — mutation_01_01 (IR=2.114)")
print("="*100)

for year in [2022, 2023, 2024, 2025]:
    yr = hist_df[hist_df['year'] == year]
    stock = yr.groupby('instrument').agg(
        contrib=('contribution', 'sum'),
        days=('datetime', 'nunique'),
        avg_ret=('ret', 'mean'),
        win_rate=('ret', lambda x: (x > 0).sum() / max(len(x), 1) * 100),
    ).sort_values('contrib', ascending=False)

    total_days = yr['datetime'].nunique()
    daily_ret = yr.groupby('datetime')['contribution'].sum()
    port_ret = (1 + daily_ret).prod() - 1

    print(f"\n  --- {year} ({total_days}d, Port={port_ret*100:+.1f}%) ---")
    print(f"  TOP 5 CONTRIBUTORS:")
    print(f"    {'Stock':<12} {'Contrib':>9} {'Days':>6} {'%Port':>7} {'WinRate':>8} {'AvgRet':>9}")
    for s, r in stock.head(5).iterrows():
        pct_port = r['days'] / total_days * 100
        print(f"    {s:<12} {r['contrib']*10000:>+8.0f}bp {r['days']:>6} {pct_port:>6.1f}% {r['win_rate']:>7.0f}% {r['avg_ret']*100:>+8.3f}%")

    print(f"  BOTTOM 5 DETRACTORS:")
    for s, r in stock.tail(5).iloc[::-1].iterrows():
        pct_port = r['days'] / total_days * 100
        print(f"    {s:<12} {r['contrib']*10000:>+8.0f}bp {r['days']:>6} {pct_port:>6.1f}% {r['win_rate']:>7.0f}% {r['avg_ret']*100:>+8.3f}%")

    print(f"  Unique stocks held: {stock.shape[0]}")

# 7) Portfolio composition check
print("\n" + "="*100)
print("PORTFOLIO COMPOSITION CHECK")
print("="*100)

for year in [2022, 2023, 2024, 2025]:
    yr = hist_df[hist_df['year'] == year]
    daily_count = yr.groupby('datetime')['instrument'].nunique()
    daily_turnover = []
    yr_dates = sorted(yr['datetime'].unique())
    for j in range(1, len(yr_dates)):
        prev = set(yr[yr['datetime'] == yr_dates[j-1]]['instrument'])
        curr = set(yr[yr['datetime'] == yr_dates[j]]['instrument'])
        new = len(curr - prev)
        daily_turnover.append(new / 10.0)

    print(f"  {year}: Avg stocks/day={daily_count.mean():.1f}, Avg daily turnover={np.mean(daily_turnover)*100:.1f}%, Max={max(daily_turnover)*100:.0f}%")

# 8) 2025 monthly detail
print("\n" + "="*100)
print("2025 MONTHLY DETAIL")
print("="*100)

yr25 = hist_df[hist_df['year'] == 2025]
yr25_month = yr25.copy()
yr25_month['month'] = yr25_month['datetime'].dt.month

for month in range(1, 13):
    m = yr25_month[yr25_month['month'] == month]
    if len(m) == 0:
        continue
    daily_ret = m.groupby('datetime')['contribution'].sum()
    m_ret = (1 + daily_ret).prod() - 1
    m_stock = m.groupby('instrument')['contribution'].sum().sort_values(ascending=False)
    top3 = m_stock.head(3)
    bot3 = m_stock.tail(3).iloc[::-1]
    mn = pd.Timestamp(f"2025-{month:02d}-01").strftime("%b")
    print(f"  {mn} ({m['datetime'].nunique()}d) Port: {m_ret*100:+.1f}%")
    print(f"    Best:  {'  '.join(f'{s}({v*10000:+.0f}bp)' for s,v in top3.items())}")
    print(f"    Worst: {'  '.join(f'{s}({v*10000:+.0f}bp)' for s,v in bot3.items())}")

print("\nDone.")
