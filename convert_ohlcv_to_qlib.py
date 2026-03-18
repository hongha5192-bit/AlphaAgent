"""
Convert vn100_all_ohlcv.csv to Qlib binary format.
1. Update calendar (add new trading dates)
2. Extend/create binary feature files for all tickers
3. Update vn100.txt instruments file
"""
import numpy as np
import pandas as pd
import os
import shutil
from datetime import datetime

QLIB_DIR = os.path.expanduser("~/.qlib/qlib_data/vn_data")
CAL_PATH = os.path.join(QLIB_DIR, "calendars", "day.txt")
FEAT_DIR = os.path.join(QLIB_DIR, "features")
INST_PATH = os.path.join(QLIB_DIR, "instruments", "vn100.txt")
CSV_PATH = "/Users/hanguyen/AlphaAgent/vn100_all_ohlcv.csv"

# Field mapping: CSV column → Qlib bin file name
FIELD_MAP = {
    'Open': 'open',
    'High': 'high',
    'Low': 'low',
    'Close': 'close',
    'Volume': 'volume',
    'NetForeignVal': 'net_foreign_val',
    'NetForeignVol': 'net_foreign_vol',
}

def main():
    # =========================================================================
    # STEP 0: Backup
    # =========================================================================
    backup_dir = os.path.join(QLIB_DIR, "backup_before_fix")
    if not os.path.exists(backup_dir):
        os.makedirs(backup_dir)
        shutil.copy2(CAL_PATH, os.path.join(backup_dir, "day.txt"))
        shutil.copy2(INST_PATH, os.path.join(backup_dir, "vn100.txt"))
        print(f"Backed up calendar and instruments to {backup_dir}")
    else:
        print(f"Backup already exists at {backup_dir}, skipping")

    # =========================================================================
    # STEP 1: Load CSV
    # =========================================================================
    print("\n=== STEP 1: Loading CSV ===")
    df = pd.read_csv(CSV_PATH)
    df['Date'] = pd.to_datetime(df['Date'])
    df = df.sort_values(['Ticker', 'Date'])
    print(f"CSV: {len(df)} rows, {df.Ticker.nunique()} tickers, {df.Date.min().date()} → {df.Date.max().date()}")

    # =========================================================================
    # STEP 2: Update calendar
    # =========================================================================
    print("\n=== STEP 2: Updating calendar ===")
    cal_lines = open(CAL_PATH).read().strip().split('\n')
    cal_dates = [pd.Timestamp(d) for d in cal_lines]
    cal_set = set(cal_dates)
    print(f"Existing calendar: {len(cal_dates)} days, {cal_dates[0].date()} → {cal_dates[-1].date()}")

    # Find new trading dates from CSV
    csv_dates = sorted(df['Date'].unique())
    new_dates = [d for d in csv_dates if pd.Timestamp(d) not in cal_set]
    print(f"New dates to add: {len(new_dates)}")
    for d in new_dates:
        print(f"  {pd.Timestamp(d).date()}")

    # Merge and sort
    all_cal_dates = sorted(set(cal_dates) | set(pd.Timestamp(d) for d in new_dates))
    cal_date_to_idx = {d: i for i, d in enumerate(all_cal_dates)}
    print(f"Updated calendar: {len(all_cal_dates)} days, {all_cal_dates[0].date()} → {all_cal_dates[-1].date()}")

    # Write updated calendar
    with open(CAL_PATH, 'w') as f:
        for d in all_cal_dates:
            f.write(d.strftime('%Y-%m-%d') + '\n')
    print(f"Calendar written: {CAL_PATH}")

    # =========================================================================
    # STEP 3: Extend binary files for all tickers
    # =========================================================================
    print("\n=== STEP 3: Converting binary files ===")
    n_cal = len(all_cal_dates)
    tickers = sorted(df['Ticker'].unique())

    stats = {'created': 0, 'extended': 0, 'unchanged': 0, 'errors': []}

    for ticker in tickers:
        ticker_dir = os.path.join(FEAT_DIR, ticker)
        ticker_df = df[df['Ticker'] == ticker].set_index('Date').sort_index()

        # Map CSV dates to new calendar indices
        csv_cal_indices = {}
        for date in ticker_df.index:
            ts = pd.Timestamp(date)
            if ts in cal_date_to_idx:
                csv_cal_indices[date] = cal_date_to_idx[ts]

        if len(csv_cal_indices) == 0:
            stats['errors'].append(f"{ticker}: no dates match calendar")
            continue

        # Determine the full range for this ticker
        csv_start_idx = min(csv_cal_indices.values())
        csv_end_idx = max(csv_cal_indices.values())

        if not os.path.exists(ticker_dir):
            os.makedirs(ticker_dir)

        for csv_col, bin_name in FIELD_MAP.items():
            bin_path = os.path.join(ticker_dir, f"{bin_name}.day.bin")

            if os.path.exists(bin_path):
                # Read existing binary
                old_data = np.fromfile(bin_path, dtype='<f4')
                old_start_idx = int(old_data[0])
                old_values = old_data[1:]
                old_end_idx = old_start_idx + len(old_values) - 1

                # Merge: take the union of old and new date ranges
                new_start_idx = min(old_start_idx, csv_start_idx)
                new_end_idx = max(old_end_idx, csv_end_idx)
            else:
                # No existing file — create from scratch
                old_start_idx = None
                old_values = None
                new_start_idx = csv_start_idx
                new_end_idx = csv_end_idx

            # Build the full array
            n_values = new_end_idx - new_start_idx + 1
            merged = np.full(n_values, np.nan, dtype=np.float32)

            # Fill in old values first
            if old_values is not None:
                offset = old_start_idx - new_start_idx
                merged[offset:offset + len(old_values)] = old_values

            # Overwrite/fill with CSV values
            for date, cal_idx in csv_cal_indices.items():
                arr_idx = cal_idx - new_start_idx
                val = ticker_df.loc[date, csv_col]
                if not pd.isna(val):
                    merged[arr_idx] = np.float32(val)

            # Write binary: [start_index, values...]
            output = np.empty(1 + n_values, dtype='<f4')
            output[0] = np.float32(new_start_idx)
            output[1:] = merged
            output.tofile(bin_path)

        # Handle factor.day.bin — set 1.0 for all dates
        factor_path = os.path.join(ticker_dir, "factor.day.bin")
        if os.path.exists(factor_path):
            old_data = np.fromfile(factor_path, dtype='<f4')
            old_start_idx_f = int(old_data[0])
            old_values_f = old_data[1:]
            old_end_idx_f = old_start_idx_f + len(old_values_f) - 1

            final_start = min(old_start_idx_f, csv_start_idx)
            final_end = max(old_end_idx_f, csv_end_idx)
            n_f = final_end - final_start + 1
            factor_arr = np.ones(n_f, dtype=np.float32)

            # Preserve existing factor values
            offset_f = old_start_idx_f - final_start
            factor_arr[offset_f:offset_f + len(old_values_f)] = old_values_f

            output_f = np.empty(1 + n_f, dtype='<f4')
            output_f[0] = np.float32(final_start)
            output_f[1:] = factor_arr
            output_f.tofile(factor_path)
        else:
            # Create factor file: all 1.0
            n_f = csv_end_idx - csv_start_idx + 1
            factor_arr = np.ones(n_f, dtype=np.float32)
            output_f = np.empty(1 + n_f, dtype='<f4')
            output_f[0] = np.float32(csv_start_idx)
            output_f[1:] = factor_arr
            output_f.tofile(factor_path)

        # Determine if created or extended
        if old_values is None:
            stats['created'] += 1
        elif csv_end_idx > old_end_idx or csv_start_idx < old_start_idx:
            stats['extended'] += 1
        else:
            stats['unchanged'] += 1

    print(f"Created: {stats['created']}, Extended: {stats['extended']}, Unchanged: {stats['unchanged']}")
    if stats['errors']:
        print(f"Errors: {stats['errors']}")

    # =========================================================================
    # STEP 4: Update instruments file (vn100.txt)
    # =========================================================================
    print("\n=== STEP 4: Updating instruments file ===")
    inst_lines = open(INST_PATH).read().strip().split('\n')
    inst_data = []
    for line in inst_lines:
        parts = line.strip().split('\t')
        inst_data.append({'ticker': parts[0], 'start': parts[1], 'end': parts[2]})

    inst_df = pd.DataFrame(inst_data)
    inst_df['end'] = pd.to_datetime(inst_df['end'])

    # For each ticker in the CSV, extend the end date to match data coverage
    updated_count = 0
    last_cal_date = all_cal_dates[-1]

    for ticker in tickers:
        ticker_df_t = df[df['Ticker'] == ticker]
        data_last_date = ticker_df_t['Date'].max()
        # Snap to last calendar date if CSV goes beyond
        effective_end = min(pd.Timestamp(data_last_date), last_cal_date)

        mask = inst_df['ticker'] == ticker
        if mask.sum() > 0:
            current_end = inst_df.loc[mask, 'end'].iloc[0]
            if effective_end > current_end:
                inst_df.loc[mask, 'end'] = effective_end
                updated_count += 1
        # else: ticker not in instruments file (shouldn't happen)

    # Write updated instruments file
    with open(INST_PATH, 'w') as f:
        for _, row in inst_df.iterrows():
            end_str = row['end'].strftime('%Y-%m-%d') if isinstance(row['end'], pd.Timestamp) else row['end']
            f.write(f"{row['ticker']}\t{row['start']}\t{end_str}\n")

    print(f"Updated {updated_count} instruments end dates")
    print(f"Instruments file written: {INST_PATH}")

    # =========================================================================
    # STEP 5: Verification
    # =========================================================================
    print("\n=== STEP 5: Verification ===")
    # Check PVT was extended
    pvt_close = np.fromfile(os.path.join(FEAT_DIR, "PVT", "close.day.bin"), dtype='<f4')
    pvt_start = int(pvt_close[0])
    pvt_vals = pvt_close[1:]
    pvt_valid = np.where(~np.isnan(pvt_vals))[0]
    pvt_last = pvt_start + pvt_valid[-1]
    print(f"PVT close: start={all_cal_dates[pvt_start].date()}, "
          f"end={all_cal_dates[pvt_last].date()}, "
          f"last_price={pvt_vals[pvt_valid[-1]]:.1f}, "
          f"n_values={len(pvt_vals)}")

    # Check MML
    mml_close = np.fromfile(os.path.join(FEAT_DIR, "MML", "close.day.bin"), dtype='<f4')
    mml_start = int(mml_close[0])
    mml_vals = mml_close[1:]
    mml_valid = np.where(~np.isnan(mml_vals))[0]
    mml_last = mml_start + mml_valid[-1]
    print(f"MML close: start={all_cal_dates[mml_start].date()}, "
          f"end={all_cal_dates[mml_last].date()}, "
          f"last_price={mml_vals[mml_valid[-1]]:.1f}, "
          f"n_values={len(mml_vals)}")

    # Check instruments
    new_inst = open(INST_PATH).read().strip().split('\n')
    for line in new_inst:
        parts = line.strip().split('\t')
        if parts[0] == 'PVT':
            print(f"PVT instruments: {parts[1]} → {parts[2]}")
        if parts[0] == 'MML':
            print(f"MML instruments: {parts[1]} → {parts[2]}")

    print("\nDone!")


if __name__ == "__main__":
    main()
