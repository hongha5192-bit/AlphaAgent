"""
Identify the 10 frozen stocks in mutation_01_01's 2025 portfolio.
Check when turnover stopped and which stocks were locked in.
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

# Load report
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

report = latest_recorder.load_object("portfolio_analysis/report_normal_1day.pkl")
report.index = pd.to_datetime(report.index)
pred = latest_recorder.load_object("pred.pkl")

print("="*100)
print("PART 1: TURNOVER TIMELINE — When did trading stop?")
print("="*100)

for year in [2022, 2023, 2024, 2025]:
    yr = report[report.index.year == year]
    total_to = yr['turnover'].sum()
    nonzero_to = (yr['turnover'] > 0).sum()
    print(f"  {year}: Total turnover={total_to:.4f}, Days with turnover>0: {nonzero_to}/{len(yr)}, Mean={yr['turnover'].mean()*100:.2f}%")

# Find the exact date when turnover last occurred
all_trade_days = report[report['turnover'] > 0]
if len(all_trade_days) > 0:
    last_trade = all_trade_days.index[-1]
    first_trade = all_trade_days.index[0]
    print(f"\n  First trade: {first_trade.strftime('%Y-%m-%d')}")
    print(f"  Last trade:  {last_trade.strftime('%Y-%m-%d')}")
    print(f"  Days since last trade to end: {(report.index[-1] - last_trade).days}")

    # Show last few trades
    print(f"\n  Last 10 trading days with turnover:")
    for dt in all_trade_days.index[-10:]:
        row = report.loc[dt]
        print(f"    {dt.strftime('%Y-%m-%d')}: turnover={row['turnover']*100:.1f}%, return={row['return']*100:+.2f}%")

print("\n" + "="*100)
print("PART 2: IDENTIFY THE 10 FROZEN STOCKS")
print("="*100)

# The frozen stocks are whatever was held when turnover stopped.
# Use predictions to find what the top-10 was on the last trading day.

pred_df = pred.reset_index()
pred_df.columns = ['datetime', 'instrument', 'score']
pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])

# Find what the portfolio should have been at the start of 2025
# The actual portfolio was frozen since the last trade day

# Get account value breakdown from the report
# On a frozen day, value = sum of stock positions, account = value + cash
# Cash is ~0, so all money is in stocks

# Load prices to identify which stocks would give 3.48x return in 2025
print("\nLoading prices to identify the 10 stocks...")
price_handler = DataHandlerLP(
    start_time="2024-12-01", end_time="2025-12-31", instruments="vn100",
    data_loader={
        "class": "qlib.contrib.data.loader.QlibDataLoader",
        "kwargs": {"config": {
            "feature": [["$close", "$open"], ["CLOSE", "OPEN"]],
            "label": [["$close"], ["LBL"]],
        }}
    },
    learn_processors=[], infer_processors=[],
)
raw = price_handler.fetch(data_key="infer")
close_s = raw['CLOSE'].reset_index()
close_s.columns = ['datetime', 'instrument', 'close']
close_s['datetime'] = pd.to_datetime(close_s['datetime'])

# Get last trade date
last_trade_date = all_trade_days.index[-1]
print(f"Last trade date: {last_trade_date.strftime('%Y-%m-%d')}")

# Top-10 by prediction score on last trade date
last_pred = pred_df[pred_df['datetime'] == last_trade_date].nlargest(10, 'score')
print(f"\nTop-10 prediction scores on {last_trade_date.strftime('%Y-%m-%d')}:")
for _, row in last_pred.iterrows():
    print(f"  {row['instrument']:<12} score={row['score']:+.6f}")

# Actually, with n_drop=2, the portfolio doesn't just hold top-10.
# It's path-dependent. But if no trades happened after last_trade_date,
# we need to figure out the actual holdings.

# Let's simulate the TopkDropout backwards from the known frozen state.
# Or better: use the annual return of each potential stock to match the portfolio return.

# Get 2025 return for each stock
first_2025 = close_s[close_s['datetime'] >= '2025-01-01'].groupby('instrument').first()
last_2025 = close_s[close_s['datetime'] <= '2025-12-31'].groupby('instrument').last()
stock_2025_ret = (last_2025['close'] / first_2025['close'] - 1).dropna()
stock_2025_ret = stock_2025_ret.sort_values(ascending=False)

# Portfolio return = 249.5% (3.495x)
# If equal-weight 10 stocks, avg stock return = 249.5%
# But with compounding, it's more complex. Let's check which combination of 10 stocks gives ~3.48x

# The frozen portfolio's return should match
# Let's try: top-10 from last trade date predictions
frozen_stocks = last_pred['instrument'].tolist()
frozen_rets = stock_2025_ret.reindex(frozen_stocks).dropna()
avg_frozen = frozen_rets.mean()
print(f"\n--- Candidate frozen portfolio (top-10 from last trade date) ---")
print(f"  {'Stock':<12} {'2025 Return':>12}")
for s in frozen_stocks:
    if s in stock_2025_ret:
        print(f"  {s:<12} {stock_2025_ret[s]*100:>+11.1f}%")
    else:
        print(f"  {s:<12} {'N/A':>12}")
print(f"  Equal-weight avg return: {avg_frozen*100:+.1f}%")
print(f"  Expected portfolio return: ~{avg_frozen*100:+.1f}%")
print(f"  Actual portfolio return 2025: +249.5%")

# Maybe the stocks were held from even earlier. Let's check a wider set.
# Better approach: find 10 stocks whose equal-weight 2025 return = ~249.5%
print(f"\n--- Top 20 stocks by 2025 return ---")
print(f"  {'Stock':<12} {'2025 Return':>12}")
for s, r in stock_2025_ret.head(20).items():
    print(f"  {s:<12} {r*100:>+11.1f}%")

# Try different date ranges for "freeze date"
print(f"\n--- Testing different freeze dates ---")
# Get the top-10 predictions for each day near the end of 2024
for test_date_str in ['2024-09-30', '2024-10-31', '2024-11-29', '2024-12-02', '2024-12-16', '2024-12-30']:
    test_pred = pred_df[pred_df['datetime'] == test_date_str]
    if len(test_pred) == 0:
        # Find closest date
        close_dates = pred_df[pred_df['datetime'] <= test_date_str]['datetime'].unique()
        if len(close_dates) > 0:
            test_date_str = str(close_dates[-1].date())
            test_pred = pred_df[pred_df['datetime'] == test_date_str]

    if len(test_pred) == 0:
        continue

    top10 = test_pred.nlargest(10, 'score')
    stocks = top10['instrument'].tolist()
    rets = stock_2025_ret.reindex(stocks).dropna()
    if len(rets) > 0:
        avg = rets.mean()
        print(f"  {test_date_str}: top10={stocks[:3]}... avg 2025 ret={avg*100:+.1f}%")

# Check all years for turnover pattern
print(f"\n" + "="*100)
print("PART 3: FULL TURNOVER TIMELINE (monthly)")
print("="*100)

for year in [2022, 2023, 2024, 2025]:
    yr = report[report.index.year == year]
    for month in sorted(yr.index.month.unique()):
        m = yr[yr.index.month == month]
        nonzero = (m['turnover'] > 0).sum()
        total = m['turnover'].sum()
        mn = pd.Timestamp(f"{year}-{month:02d}-01").strftime("%Y-%b")
        port = (1 + m['return']).prod() - 1
        print(f"  {mn}: {nonzero:>3}/{len(m):>2} trade days, turnover_sum={total*100:>6.1f}%, port={port*100:>+6.1f}%")

print("\nDone.")
