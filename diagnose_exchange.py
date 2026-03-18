"""
Diagnose exchange data: check $change field, tradability, limit flags.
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
from qlib.data import D

# 1) Check what fields exist in VN data
print("="*100)
print("PART 1: Available fields in VN data")
print("="*100)

# Try to load common fields
test_fields = ['$open', '$close', '$high', '$low', '$volume', '$change', '$factor', '$vwap',
               '$net_foreign_val', '$net_foreign_vol', '$return']

for field in test_fields:
    try:
        data = D.features(['ACB'], [field], start_time='2024-06-01', end_time='2024-07-31')
        n_valid = data[field].notna().sum()
        print(f"  {field:<25}: EXISTS, {n_valid}/{len(data)} valid values, sample={data[field].dropna().iloc[:3].tolist()}")
    except Exception as e:
        print(f"  {field:<25}: NOT FOUND ({str(e)[:60]})")

# 2) Check $change specifically
print("\n" + "="*100)
print("PART 2: $change field investigation")
print("="*100)

try:
    change = D.features(D.instruments('vn100'), ['$change'], start_time='2024-06-01', end_time='2024-07-31')
    print(f"  Shape: {change.shape}")
    print(f"  NaN%: {change.isna().mean().iloc[0]*100:.1f}%")
    print(f"  Sample:\n{change.head(10)}")
except Exception as e:
    print(f"  $change NOT AVAILABLE: {e}")
    print("\n  *** THIS IS LIKELY THE ROOT CAUSE! ***")
    print("  Without $change, the exchange cannot compute limit_buy/limit_sell flags.")
    print("  The exchange will mark ALL stocks as at-limit, preventing all trades.")

# 3) Check what the exchange actually does when $change is missing
print("\n" + "="*100)
print("PART 3: Exchange initialization")
print("="*100)

# Read the exchange.py to understand _update_limit behavior
try:
    from qlib.backtest.exchange import Exchange
    import inspect

    # Check _update_limit method
    source = inspect.getsource(Exchange._update_limit)
    # Find the key parts
    print("  Exchange._update_limit source (key parts):")
    for line in source.split('\n'):
        if any(kw in line for kw in ['change', 'limit', 'suspend', 'factor', 'nan']):
            print(f"    {line.strip()}")
except Exception as e:
    print(f"  Could not inspect Exchange: {e}")

# 4) Simulate what the exchange sees
print("\n" + "="*100)
print("PART 4: Exchange quote data for key stocks")
print("="*100)

# Load what the exchange would load
try:
    stocks = D.instruments('vn100')
    stock_list = D.list_instruments(instruments='vn100', start_time='2024-06-01', end_time='2024-07-31')

    # The exchange loads: $close, $open, $high, $low, $volume, $factor, $change
    fields = ['$close', '$open', '$volume', '$factor']
    data = D.features(stocks, fields, start_time='2024-06-28', end_time='2024-07-05')

    print(f"  Available stocks: {len(stock_list)}")
    print(f"  Data shape: {data.shape}")
    print(f"  NaN per column:")
    for col in data.columns:
        print(f"    {col}: {data[col].isna().sum()}/{len(data)} ({data[col].isna().mean()*100:.1f}%)")

    # Show specific stocks around freeze date
    print(f"\n  Sample stocks on 2024-06-28 (last trade date):")
    date_data = data.xs('2024-06-28', level=0, drop_level=False) if '2024-06-28' in data.index.get_level_values(0).astype(str) else pd.DataFrame()
    if len(date_data) > 0:
        print(date_data.head(10))
    else:
        # Try with Timestamp
        try:
            date_data = data.loc[pd.Timestamp('2024-06-28')]
            print(date_data.head(10))
        except:
            print("  Could not filter by date")
            print(f"  Index level 0 dtype: {data.index.get_level_values(0).dtype}")
            print(f"  Index level 0 sample: {data.index.get_level_values(0)[:3]}")
except Exception as e:
    import traceback
    print(f"  ERROR: {e}")
    traceback.print_exc()

# 5) Check the actual Exchange code for how it handles missing $change
print("\n" + "="*100)
print("PART 5: Exchange _update_limit full logic")
print("="*100)

try:
    source = inspect.getsource(Exchange._update_limit)
    print(source)
except Exception as e:
    print(f"  Could not get source: {e}")

# 6) Also check how Exchange.__init__ builds quote_df
print("\n" + "="*100)
print("PART 6: Exchange __init__ quote building")
print("="*100)

try:
    source = inspect.getsource(Exchange.__init__)
    # Print lines related to quote_df construction
    for i, line in enumerate(source.split('\n')):
        if any(kw in line for kw in ['quote', '$close', '$change', 'factor', 'limit', 'features']):
            print(f"  L{i}: {line.rstrip()}")
except Exception as e:
    print(f"  Could not get source: {e}")

print("\nDone.")
