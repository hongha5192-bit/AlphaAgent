"""
Check if frozen portfolio stocks dropped out of vn100 universe.
Root cause theory: stocks leave vn100 → no exchange data → suspended → can't sell → cash=0 → can't buy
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
from qlib.data import D
from qlib.workflow import R

# Load actual predictions and report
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
print("PART 1: VN100 UNIVERSE CHANGES")
print("="*100)

# Check vn100 instruments file
instruments_path = os.path.expanduser("~/.qlib/qlib_data/vn_data/instruments/vn100.txt")
try:
    inst_df = pd.read_csv(instruments_path, sep='\t', header=None, names=['instrument', 'start', 'end'])
    inst_df['start'] = pd.to_datetime(inst_df['start'])
    inst_df['end'] = pd.to_datetime(inst_df['end'])
    print(f"vn100 instruments file: {len(inst_df)} entries")
    print(f"Unique instruments: {inst_df['instrument'].nunique()}")
    print(f"Date range: {inst_df['start'].min()} to {inst_df['end'].max()}")
    print(f"\nSample entries:")
    print(inst_df.head(10).to_string())
except Exception as e:
    print(f"  Error: {e}")

# Check which stocks are in vn100 at different dates
print("\n" + "="*100)
print("PART 2: VN100 MEMBERSHIP AT KEY DATES")
print("="*100)

check_dates = ['2024-06-01', '2024-07-01', '2024-10-01', '2025-01-01', '2025-07-01']
for date_str in check_dates:
    date = pd.Timestamp(date_str)
    members = inst_df[(inst_df['start'] <= date) & (inst_df['end'] >= date)]['instrument'].tolist()
    print(f"  {date_str}: {len(members)} stocks in vn100")

print("\n" + "="*100)
print("PART 3: SIMULATE ACTUAL TOPKDROPOUT WITH UNIVERSE CHECK")
print("="*100)

# Run full simulation checking which stocks are in vn100
all_dates = sorted(pred_df[pred_df['datetime'] >= '2022-01-01']['datetime'].unique())
holdings = []
hold_days = {}
portfolio_log = []

for i, dt in enumerate(all_dates):
    dt_ts = pd.Timestamp(dt)
    day = pred_df[pred_df['datetime'] == dt].set_index('instrument')

    # Check which held stocks are in vn100 on this date
    vn100_members = set(inst_df[(inst_df['start'] <= dt_ts) & (inst_df['end'] >= dt_ts)]['instrument'].tolist())

    if len(holdings) == 0:
        top10 = day.nlargest(10, 'score').index.tolist()
        holdings = top10
        hold_days = {h: 1 for h in holdings}
        continue

    # Check tradability: stock must be in vn100 universe
    held_in_universe = [h for h in holdings if h in vn100_members]
    held_out_of_universe = [h for h in holdings if h not in vn100_members]

    # Score current holdings that have predictions
    ranked = day['score'].sort_values(ascending=False)

    # Score held stocks (only those with predictions)
    scored_holdings = [h for h in holdings if h in day.index]
    unscored_holdings = [h for h in holdings if h not in day.index]

    # TopkDropout logic:
    # 1. "last" = current stocks reindexed by score (NaN for missing)
    last_idx = day['score'].reindex(holdings).sort_values(ascending=False).index
    # 2. "today" = top candidates not in holdings
    today = ranked[~ranked.index.isin(last_idx)].head(2 + 10 - len(last_idx)).index.tolist()
    # 3. Combined ranking
    comb = day['score'].reindex(last_idx.union(pd.Index(today))).sort_values(ascending=False).index
    # 4. Sell = bottom 2 of combined that are in current holdings
    sell_set = set(last_idx[last_idx.isin(comb[-2:])])
    # 5. Buy = top of today
    buy_list = today[:len(sell_set) + 10 - len(last_idx)]

    # NOW apply exchange checks:
    # Sell: stock must be in universe AND in sell_set AND hold >= 2 days
    actual_sells = []
    for code in holdings:
        if code not in vn100_members:  # Not tradable (suspended)
            continue
        if code in sell_set:
            if hold_days.get(code, 0) >= 2:  # hold_thresh=2
                actual_sells.append(code)

    # Cash = sum of sell proceeds (simplified: assume sells free up cash)
    # If no sells → no cash → can't buy
    has_cash = len(actual_sells) > 0

    # Buy: stock must be in universe
    actual_buys = []
    if has_cash:
        for code in buy_list:
            if code in vn100_members:
                actual_buys.append(code)

    # Update holdings
    new_holdings = [h for h in holdings if h not in actual_sells] + actual_buys
    new_hold_days = {}
    for h in new_holdings:
        if h in hold_days and h not in actual_buys:
            new_hold_days[h] = hold_days[h] + 1
        else:
            new_hold_days[h] = 1

    # Log around freeze zone
    if dt_ts >= pd.Timestamp('2024-05-01') and dt_ts <= pd.Timestamp('2024-08-31'):
        portfolio_log.append({
            'date': dt_ts,
            'n_holdings': len(new_holdings),
            'n_in_universe': len(held_in_universe),
            'n_out_universe': len(held_out_of_universe),
            'n_unscored': len(unscored_holdings),
            'n_sells': len(actual_sells),
            'n_buys': len(actual_buys),
            'has_cash': has_cash,
        })
        if len(held_out_of_universe) > 0 or len(actual_sells) + len(actual_buys) == 0:
            print(f"  {dt_ts.strftime('%Y-%m-%d')}: Holdings={len(new_holdings)}, "
                  f"InUniverse={len(held_in_universe)}/{len(holdings)}, "
                  f"OutUniverse={held_out_of_universe}, "
                  f"Unscored={unscored_holdings}, "
                  f"Sells={len(actual_sells)}, Buys={len(actual_buys)}")

    holdings = new_holdings
    hold_days = new_hold_days

# Summary
log_df = pd.DataFrame(portfolio_log)
if len(log_df) > 0:
    print(f"\n  Summary (May-Aug 2024):")
    print(f"    Days with 0 trades: {((log_df['n_sells']==0) & (log_df['n_buys']==0)).sum()}/{len(log_df)}")
    print(f"    Days with out-of-universe holdings: {(log_df['n_out_universe']>0).sum()}/{len(log_df)}")
    print(f"    Max out-of-universe: {log_df['n_out_universe'].max()}")

print(f"\n  Final holdings: {holdings}")
print(f"  Final hold_days: {hold_days}")

# Check which of these are in vn100 at end
end_date = pd.Timestamp('2025-12-31')
vn100_end = set(inst_df[(inst_df['start'] <= end_date) & (inst_df['end'] >= end_date)]['instrument'].tolist())
for h in holdings:
    in_vn = h in vn100_end
    in_pred = h in pred_df[pred_df['datetime'] == pred_df['datetime'].max()]['instrument'].values
    print(f"    {h}: in_vn100={in_vn}, in_pred={in_pred}, held={hold_days.get(h,0)} days")

print("\n" + "="*100)
print("PART 4: TIMELINE OF WHEN HELD STOCKS LEFT VN100")
print("="*100)

# Track when each held stock's vn100 membership ends
# Start from the freeze point holdings
all_dates_from_freeze = sorted(pred_df[pred_df['datetime'] >= '2024-06-01']['datetime'].unique())
freeze_holdings = None
freeze_date = None

# Re-run from start to get exact holdings at freeze point
holdings2 = []
hold_days2 = {}
all_dates2 = sorted(pred_df[pred_df['datetime'] >= '2022-01-01']['datetime'].unique())

for dt in all_dates2:
    day = pred_df[pred_df['datetime'] == dt].set_index('instrument')
    dt_ts = pd.Timestamp(dt)
    vn100_now = set(inst_df[(inst_df['start'] <= dt_ts) & (inst_df['end'] >= dt_ts)]['instrument'].tolist())

    if len(holdings2) == 0:
        holdings2 = day.nlargest(10, 'score').index.tolist()
        hold_days2 = {h: 1 for h in holdings2}
        continue

    ranked = day['score'].sort_values(ascending=False)
    last_idx = day['score'].reindex(holdings2).sort_values(ascending=False).index
    today = ranked[~ranked.index.isin(last_idx)].head(2 + 10 - len(last_idx)).index.tolist()
    comb = day['score'].reindex(last_idx.union(pd.Index(today))).sort_values(ascending=False).index
    sell_set = set(last_idx[last_idx.isin(comb[-2:])])
    buy_list = today[:len(sell_set) + 10 - len(last_idx)]

    actual_sells = []
    for code in holdings2:
        if code not in vn100_now:
            continue
        if code in sell_set and hold_days2.get(code, 0) >= 2:
            actual_sells.append(code)

    actual_buys = [c for c in buy_list if c in vn100_now] if len(actual_sells) > 0 else []

    new_h = [h for h in holdings2 if h not in actual_sells] + actual_buys
    new_hd = {}
    for h in new_h:
        if h in hold_days2 and h not in actual_buys:
            new_hd[h] = hold_days2[h] + 1
        else:
            new_hd[h] = 1

    holdings2 = new_h
    hold_days2 = new_hd

    # Save state at freeze point
    if dt_ts == pd.Timestamp('2024-06-28'):
        freeze_holdings = holdings2.copy()
        freeze_date = dt_ts
        print(f"  Holdings at freeze point ({dt_ts.strftime('%Y-%m-%d')}):")
        for h in freeze_holdings:
            # Find when this stock leaves vn100
            stock_entries = inst_df[inst_df['instrument'] == h]
            last_end = stock_entries['end'].max() if len(stock_entries) > 0 else 'never found'
            print(f"    {h}: held {hold_days2[h]} days, vn100 until {last_end}")

# Check if the freeze stocks are actually in the EXCHANGE data
print("\n" + "="*100)
print("PART 5: CHECK $CLOSE DATA FOR FROZEN STOCKS")
print("="*100)

if freeze_holdings:
    for h in freeze_holdings:
        try:
            close = D.features([h], ['$close'], start_time='2024-06-01', end_time='2025-01-31')
            n_total = len(close)
            n_valid = close['$close'].notna().sum()
            # Check specifically around the freeze
            close_jul = close.loc[close.index.get_level_values(0) >= '2024-07-01']
            n_jul = close_jul['$close'].notna().sum()
            print(f"  {h}: Jun-Jan total={n_total}, valid={n_valid}, Jul+ valid={n_jul}")
        except Exception as e:
            print(f"  {h}: ERROR - {e}")

print("\nDone.")
