"""
Deep verification of mutation_01_01 2025 returns.
Check daily account, extreme days, position concentration, and re-run backtest.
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
from qlib.backtest import backtest as qlib_backtest

# Load actual predictions + report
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

print("="*100)
print("PART 1: DAILY ACCOUNT SANITY CHECK (2025)")
print("="*100)

r25 = report[report.index.year == 2025]
print(f"2025: {len(r25)} trading days")
print(f"Account start: {r25['account'].iloc[0]:,.0f}")
print(f"Account end:   {r25['account'].iloc[-1]:,.0f}")
print(f"Account ratio: {r25['account'].iloc[-1] / r25['account'].iloc[0]:.3f}x")

# Verify cumulative return = account ratio
cum_ret = (1 + r25['return']).prod()
print(f"Cum product of (1+ret): {cum_ret:.3f}x")
print(f"Match: {'YES' if abs(cum_ret - r25['account'].iloc[-1]/r25['account'].iloc[0]) < 0.01 else 'NO'}")

# Check cash ratio — how much is invested vs sitting in cash
print(f"\nCash ratio (cash/account):")
r25_cash = r25['cash'] / r25['account']
print(f"  Mean: {r25_cash.mean()*100:.1f}%")
print(f"  Max:  {r25_cash.max()*100:.1f}%")
print(f"  Min:  {r25_cash.min()*100:.1f}%")

# Value ratio (invested / account)
r25_invested = r25['value'] / r25['account']
print(f"Invested ratio (value/account):")
print(f"  Mean: {r25_invested.mean()*100:.1f}%")
print(f"  Min:  {r25_invested.min()*100:.1f}%")

print("\n" + "="*100)
print("PART 2: EXTREME DAILY RETURNS (2025)")
print("="*100)

r25_sorted = r25['return'].sort_values(ascending=False)
print("\nTop 10 best days:")
print(f"  {'Date':<12} {'Return':>8} {'Account':>18} {'Turnover':>10} {'Bench':>8}")
for dt in r25_sorted.head(10).index:
    row = r25.loc[dt]
    print(f"  {dt.strftime('%Y-%m-%d'):<12} {row['return']*100:>+7.2f}% {row['account']:>17,.0f} {row['turnover']*100:>9.1f}% {row['bench']*100:>+7.2f}%")

print("\nTop 10 worst days:")
for dt in r25_sorted.tail(10).index:
    row = r25.loc[dt]
    print(f"  {dt.strftime('%Y-%m-%d'):<12} {row['return']*100:>+7.2f}% {row['account']:>17,.0f} {row['turnover']*100:>9.1f}% {row['bench']*100:>+7.2f}%")

print("\n" + "="*100)
print("PART 3: TURNOVER ANALYSIS (2025)")
print("="*100)

print(f"  Mean daily turnover: {r25['turnover'].mean()*100:.1f}%")
print(f"  Median: {r25['turnover'].median()*100:.1f}%")
print(f"  Max: {r25['turnover'].max()*100:.1f}%")
print(f"  Days with 0 turnover: {(r25['turnover'] == 0).sum()}")
print(f"  Days with >50% turnover: {(r25['turnover'] > 0.5).sum()}")

# Total cost
print(f"  Total cost: {r25['total_cost'].iloc[-1]:,.0f}")
print(f"  Cost = 0 confirms zero-cost config")

print("\n" + "="*100)
print("PART 4: MONTHLY ACCOUNT GROWTH (2025)")
print("="*100)

for month in range(1, 13):
    m = r25[r25.index.month == month]
    if len(m) == 0:
        continue
    m_ret = (1 + m['return']).prod() - 1
    m_bench = (1 + m['bench']).prod() - 1
    start_acc = m['account'].iloc[0]
    end_acc = m['account'].iloc[-1]
    mn = pd.Timestamp(f"2025-{month:02d}-01").strftime("%b")
    print(f"  {mn}: Port={m_ret*100:>+7.1f}%  Bench={m_bench*100:>+7.1f}%  Account: {start_acc/1e9:.1f}B -> {end_acc/1e9:.1f}B  Turnover={m['turnover'].mean()*100:.1f}%")

print("\n" + "="*100)
print("PART 5: RE-RUN BACKTEST WITH SAME PREDICTIONS")
print("="*100)

# Re-run with Qlib's actual backtest engine using same predictions
try:
    strategy_config = {
        "class": "TopkDropoutStrategy",
        "module_path": "qlib.contrib.strategy",
        "kwargs": {
            "signal": pred,
            "topk": 10,
            "n_drop": 2,
            "hold_thresh": 2,
        },
    }
    executor_config = {
        "class": "SimulatorExecutor",
        "module_path": "qlib.backtest.executor",
        "kwargs": {
            "time_per_step": "day",
            "generate_portfolio_metrics": True,
        },
    }

    port_metric, ind_metric = qlib_backtest(
        start_time="2025-01-01",
        end_time="2025-12-31",
        strategy=strategy_config,
        executor=executor_config,
        account=10_000_000_000,
        benchmark="VNINDEX",
        exchange_kwargs={
            "limit_threshold": 0.07,
            "deal_price": "open",
            "open_cost": 0,
            "close_cost": 0,
            "min_cost": 0,
        },
    )

    rerun = port_metric.get("1day", pd.DataFrame())
    rerun.index = pd.to_datetime(rerun.index)
    rerun_ret = (1 + rerun['return']).prod() - 1
    rerun_bench = (1 + rerun['bench']).prod() - 1

    print(f"  Re-run 2025: Port={rerun_ret*100:+.1f}%  Bench={rerun_bench*100:+.1f}%")
    print(f"  Original 2025: Port={(1+r25['return']).prod()-1:.1f}%")
    print(f"  Match: {'YES' if abs(rerun_ret - ((1+r25['return']).prod()-1)) < 0.05 else 'NO (MISMATCH!)'}")

    # Check ind_metric for stock-level data
    print(f"\n  ind_metric type: {type(ind_metric).__name__}")
    if isinstance(ind_metric, dict):
        print(f"  ind_metric keys: {list(ind_metric.keys())[:5]}")
        for k, v in ind_metric.items():
            if isinstance(v, pd.DataFrame):
                print(f"    {k}: shape={v.shape}, cols={v.columns.tolist()[:8]}")
                print(f"    sample:\n{v.head(3)}")

    # Also re-run with costs
    port_c, _ = qlib_backtest(
        start_time="2025-01-01",
        end_time="2025-12-31",
        strategy=strategy_config,
        executor=executor_config,
        account=10_000_000_000,
        benchmark="VNINDEX",
        exchange_kwargs={
            "limit_threshold": 0.07,
            "deal_price": "open",
            "open_cost": 0.0013,
            "close_cost": 0.0013,
            "min_cost": 0,
        },
    )
    rerun_c = port_c.get("1day", pd.DataFrame())
    rerun_c.index = pd.to_datetime(rerun_c.index)
    rerun_c_ret = (1 + rerun_c['return']).prod() - 1
    print(f"\n  Re-run 2025 WITH COSTS (0.13%+0.13%): Port={rerun_c_ret*100:+.1f}%")

except Exception as e:
    import traceback
    print(f"  ERROR: {e}")
    traceback.print_exc()

print("\n" + "="*100)
print("PART 6: PREDICTION SCORE DISTRIBUTION (2025)")
print("="*100)

pred_df = pred.reset_index()
pred_df.columns = ['datetime', 'instrument', 'score']
pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])
p25 = pred_df[pred_df['datetime'].dt.year == 2025]

print(f"  2025 predictions: {len(p25)} stock-days")
print(f"  Score stats: mean={p25['score'].mean():.6f}, std={p25['score'].std():.6f}")
print(f"  Score range: [{p25['score'].min():.6f}, {p25['score'].max():.6f}]")

# Top-10 vs bottom-10 score spread
daily_spread = []
for dt, grp in p25.groupby('datetime'):
    sorted_scores = grp['score'].sort_values(ascending=False)
    top10_mean = sorted_scores.head(10).mean()
    bot10_mean = sorted_scores.tail(10).mean()
    spread = top10_mean - bot10_mean
    daily_spread.append({'date': dt, 'spread': spread, 'top10': top10_mean, 'bot10': bot10_mean})

spread_df = pd.DataFrame(daily_spread)
print(f"  Top10-Bot10 score spread: mean={spread_df['spread'].mean():.6f}, std={spread_df['spread'].std():.6f}")

print("\nDone.")
