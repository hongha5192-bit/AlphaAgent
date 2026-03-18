"""
Convert Vietnam Top-100 quarterly CSVs into Qlib binary format.

Source: Top100_quarterly/Top100_YYYY_QN.csv  (41 files, 221 tickers)
        + VNINDEX OHLCV CSV as benchmark
Target: ~/.qlib/qlib_data/vn_data/{calendars, instruments, features}

Binary format (matches Qlib dump_bin.py):
  Each .day.bin = np.hstack([start_index, values]).astype("<f").tofile(path)
  - start_index: integer position of stock's first date in calendars/day.txt
  - values: contiguous float32, one per calendar date from first to last
  - Missing dates within range → NaN (Qlib Fillna processor handles them)
"""

import glob
import os
from pathlib import Path

import numpy as np
import pandas as pd


# ── Configuration ────────────────────────────────────────────────────────────
CSV_DIR = Path(__file__).parent / "Top100_quarterly"
VNINDEX_CSV = Path(os.path.expanduser("~/CJModel(Final)/VNINDEX_OHLCV_with_features.csv"))
OUTPUT_DIR = Path(os.path.expanduser("~/.qlib/qlib_data/vn_data"))

FIELDS = ["open", "high", "low", "close", "volume", "net_foreign_val", "net_foreign_vol"]


def main():
    # ── 1. Read & combine all stock CSVs ─────────────────────────────────────
    csv_files = sorted(glob.glob(str(CSV_DIR / "Top100_*.csv")))
    print(f"Found {len(csv_files)} CSV files")

    dfs = []
    for f in csv_files:
        df = pd.read_csv(f, usecols=["Ticker", "Date", "Open", "High", "Low", "Close", "Volume",
                                      "NetForeignVal", "NetForeignVol"])
        dfs.append(df)

    all_data = pd.concat(dfs, ignore_index=True)
    all_data.columns = ["ticker", "date", "open", "high", "low", "close", "volume",
                         "net_foreign_val", "net_foreign_vol"]
    all_data["date"] = pd.to_datetime(all_data["date"])
    all_data = all_data.drop_duplicates(subset=["ticker", "date"])
    all_data = all_data.sort_values(["ticker", "date"]).reset_index(drop=True)

    # ── 1b. Read VNINDEX benchmark ──────────────────────────────────────────
    vnindex = pd.read_csv(VNINDEX_CSV, usecols=["Date", "Open", "High", "Low", "Close", "Volume"])
    vnindex["ticker"] = "VNINDEX"
    vnindex.columns = ["date", "open", "high", "low", "close", "volume", "ticker"]
    vnindex["date"] = pd.to_datetime(vnindex["date"])
    vnindex["net_foreign_val"] = np.nan
    vnindex["net_foreign_vol"] = np.nan
    vnindex = vnindex[["ticker", "date", "open", "high", "low", "close", "volume",
                        "net_foreign_val", "net_foreign_vol"]]

    all_data = pd.concat([all_data, vnindex], ignore_index=True)
    all_data = all_data.drop_duplicates(subset=["ticker", "date"])
    all_data = all_data.sort_values(["ticker", "date"]).reset_index(drop=True)

    tickers = sorted(all_data["ticker"].unique())
    print(f"Total rows: {len(all_data):,}, Unique tickers: {len(tickers)} (incl. VNINDEX benchmark)")

    # ── 2. Build calendar ────────────────────────────────────────────────────
    calendar_dates = sorted(all_data["date"].unique())
    calendar_list = [pd.Timestamp(d) for d in calendar_dates]
    date_to_idx = {d: i for i, d in enumerate(calendar_list)}

    cal_dir = OUTPUT_DIR / "calendars"
    cal_dir.mkdir(parents=True, exist_ok=True)
    cal_path = cal_dir / "day.txt"
    with open(cal_path, "w") as f:
        for d in calendar_list:
            f.write(d.strftime("%Y-%m-%d") + "\n")
    print(f"Calendar: {len(calendar_list)} trading days "
          f"({calendar_list[0].strftime('%Y-%m-%d')} → {calendar_list[-1].strftime('%Y-%m-%d')})")

    # ── 3. Build instruments ─────────────────────────────────────────────────
    inst_dir = OUTPUT_DIR / "instruments"
    inst_dir.mkdir(parents=True, exist_ok=True)
    inst_path = inst_dir / "vn100.txt"

    inst_lines = []
    for ticker in tickers:
        mask = all_data["ticker"] == ticker
        min_date = all_data.loc[mask, "date"].min().strftime("%Y-%m-%d")
        max_date = all_data.loc[mask, "date"].max().strftime("%Y-%m-%d")
        inst_lines.append(f"{ticker}\t{min_date}\t{max_date}")

    with open(inst_path, "w") as f:
        f.write("\n".join(inst_lines) + "\n")
    print(f"Instruments: {len(inst_lines)} tickers → {inst_path}")

    # ── 4. Dump binary features ──────────────────────────────────────────────
    feat_dir = OUTPUT_DIR / "features"
    feat_dir.mkdir(parents=True, exist_ok=True)

    for i, ticker in enumerate(tickers):
        stock_df = all_data.loc[all_data["ticker"] == ticker].copy()
        stock_df = stock_df.set_index("date").sort_index()

        start_idx = date_to_idx[stock_df.index.min()]
        end_idx = date_to_idx[stock_df.index.max()]

        # Reindex to full calendar slice (fills gaps with NaN)
        cal_slice = calendar_list[start_idx : end_idx + 1]
        stock_df = stock_df.reindex(cal_slice)

        ticker_dir = feat_dir / ticker
        ticker_dir.mkdir(parents=True, exist_ok=True)

        n_values = len(stock_df)

        for field in FIELDS:
            values = stock_df[field].values.astype(np.float32)
            bin_data = np.hstack([np.float32(start_idx), values])
            bin_data.astype("<f").tofile(str(ticker_dir / f"{field}.day.bin"))

        # factor.day.bin — all 1.0 (prices already adjusted)
        factor_values = np.ones(n_values, dtype=np.float32)
        bin_data = np.hstack([np.float32(start_idx), factor_values])
        bin_data.astype("<f").tofile(str(ticker_dir / "factor.day.bin"))

        if (i + 1) % 50 == 0 or (i + 1) == len(tickers):
            print(f"  [{i+1}/{len(tickers)}] {ticker}: offset={start_idx}, "
                  f"length={n_values}, nan_pct={stock_df['close'].isna().mean():.1%}")

    # ── 5. Summary ───────────────────────────────────────────────────────────
    print("\n── Summary ──")
    print(f"Output directory: {OUTPUT_DIR}")
    print(f"Calendar:    {len(calendar_list)} days")
    print(f"Instruments: {len(tickers)} tickers")
    print(f"Features:    {len(FIELDS) + 1} fields per ticker "
          f"({', '.join(FIELDS)}, factor)")
    print("Done.")


if __name__ == "__main__":
    main()
