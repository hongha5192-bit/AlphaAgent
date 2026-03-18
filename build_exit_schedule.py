"""
Build VN100 exit schedule and update vn100.txt with 5-day buffer for exiting stocks.

For each stock that exits VN100 at a quarter boundary (present in Q but absent in Q+1),
records the first trading day of Q+1 as the exit date. Then extends vn100.txt end dates
by 5 trading days so the Exchange can still trade exited stocks during the buffer window.

Outputs:
  - ~/.qlib/qlib_data/vn_data/instruments/vn100_exit_schedule.json
  - ~/.qlib/qlib_data/vn_data/instruments/vn100.txt (updated)
"""

import json
import os
from pathlib import Path

import pandas as pd

QUARTERLY_DIR = Path("/Users/hanguyen/AlphaAgent/Top100_quarterly")
CALENDAR_FILE = Path(os.path.expanduser("~/.qlib/qlib_data/vn_data/calendars/day.txt"))
VN100_FILE = Path(os.path.expanduser("~/.qlib/qlib_data/vn_data/instruments/vn100.txt"))
EXIT_SCHEDULE_FILE = Path(os.path.expanduser("~/.qlib/qlib_data/vn_data/instruments/vn100_exit_schedule.json"))
DATA_END_DATE = "2026-02-13"


def load_calendar():
    """Load trading calendar as sorted list of pd.Timestamp."""
    dates = pd.read_csv(CALENDAR_FILE, header=None, names=["date"])
    dates["date"] = pd.to_datetime(dates["date"])
    return sorted(dates["date"].tolist())


def get_trading_date_offset(calendar, date, offset):
    """Get the trading date that is `offset` trading days after `date`."""
    ts = pd.Timestamp(date)
    # Find index of first calendar date >= ts
    idx = None
    for i, d in enumerate(calendar):
        if d >= ts:
            idx = i
            break
    if idx is None:
        return None
    target_idx = idx + offset
    if target_idx < 0 or target_idx >= len(calendar):
        return None
    return calendar[target_idx]


def get_first_trading_day_on_or_after(calendar, date):
    """Get the first trading day on or after the given date."""
    ts = pd.Timestamp(date)
    for d in calendar:
        if d >= ts:
            return d
    return None


def load_quarterly_tickers():
    """Load tickers from each quarterly CSV. Returns dict: quarter_label -> set of tickers."""
    quarters = {}
    csv_files = sorted(QUARTERLY_DIR.glob("Top100_*.csv"))
    for f in csv_files:
        # Extract year and quarter from filename: Top100_2016_Q1.csv
        parts = f.stem.split("_")
        year = int(parts[1])
        q = int(parts[2][1])  # Q1 -> 1
        label = (year, q)
        df = pd.read_csv(f)
        tickers = set(df["Ticker"].unique())
        quarters[label] = tickers
    return quarters


def quarter_start_date(year, q):
    """Return the calendar date for start of a quarter."""
    month = {1: 1, 2: 4, 3: 7, 4: 10}[q]
    return pd.Timestamp(year, month, 1)


def next_quarter(year, q):
    """Return (year, q) for the next quarter."""
    if q == 4:
        return (year + 1, 1)
    return (year, q + 1)


def build_exit_schedule(quarters, calendar):
    """
    For each consecutive pair of quarters, find stocks that exit.
    Exit date = first trading day of the next quarter.
    """
    exit_schedule = {}  # ticker -> list of exit date strings
    sorted_labels = sorted(quarters.keys())

    for i in range(len(sorted_labels) - 1):
        cur_label = sorted_labels[i]
        next_label = sorted_labels[i + 1]
        cur_tickers = quarters[cur_label]
        next_tickers = quarters[next_label]

        exited = cur_tickers - next_tickers

        # First trading day of next quarter
        next_q_start = quarter_start_date(*next_label)
        first_td = get_first_trading_day_on_or_after(calendar, next_q_start)
        if first_td is None:
            continue

        exit_date_str = first_td.strftime("%Y-%m-%d")

        for ticker in exited:
            if ticker not in exit_schedule:
                exit_schedule[ticker] = []
            exit_schedule[ticker].append(exit_date_str)

    # Sort dates for each ticker
    for ticker in exit_schedule:
        exit_schedule[ticker] = sorted(exit_schedule[ticker])

    return exit_schedule


def update_vn100_txt(calendar, exit_schedule):
    """
    Read vn100.txt, extend end dates by 5 trading days for ranges where:
    - The end date is NOT the data end date (2026-02-13) — meaning the stock exits
    - The stock has an exit schedule entry near that end date

    We extend ALL ranges that don't end at DATA_END_DATE, since they represent
    a stock leaving the VN100 universe.
    """
    data_end = pd.Timestamp(DATA_END_DATE)

    # Build a set of all exit dates per ticker for quick lookup
    exit_dates_set = {}
    for ticker, dates in exit_schedule.items():
        exit_dates_set[ticker] = set(pd.Timestamp(d) for d in dates)

    lines = VN100_FILE.read_text().strip().split("\n")
    new_lines = []
    extended_count = 0

    for line in lines:
        if not line.strip():
            continue
        parts = line.strip().split("\t")
        if len(parts) != 3:
            new_lines.append(line)
            continue

        ticker, start_str, end_str = parts
        end_date = pd.Timestamp(end_str)

        # Only extend if this range doesn't end at the data end
        if end_date < data_end:
            # Extend by 5 trading days
            new_end = get_trading_date_offset(calendar, end_date, 5)
            if new_end is not None and new_end <= data_end:
                new_lines.append(f"{ticker}\t{start_str}\t{new_end.strftime('%Y-%m-%d')}")
                extended_count += 1
            else:
                # Can't extend (would go past data end), keep original
                new_lines.append(line)
        else:
            new_lines.append(line)

    print(f"Extended {extended_count} ranges by 5 trading days")

    # Write updated file
    VN100_FILE.write_text("\n".join(new_lines) + "\n")
    print(f"Updated {VN100_FILE}")


def main():
    print("Loading calendar...")
    calendar = load_calendar()
    print(f"  Calendar: {len(calendar)} trading days, {calendar[0].date()} to {calendar[-1].date()}")

    print("Loading quarterly tickers...")
    quarters = load_quarterly_tickers()
    print(f"  Loaded {len(quarters)} quarters")

    print("Building exit schedule...")
    exit_schedule = build_exit_schedule(quarters, calendar)
    total_exits = sum(len(v) for v in exit_schedule.values())
    print(f"  {len(exit_schedule)} stocks with exit events, {total_exits} total exit dates")

    # Show some examples
    for ticker in list(sorted(exit_schedule.keys()))[:5]:
        print(f"    {ticker}: {exit_schedule[ticker]}")
    if "PVT" in exit_schedule:
        print(f"    PVT: {exit_schedule['PVT']}")

    # Save exit schedule
    with open(EXIT_SCHEDULE_FILE, "w") as f:
        json.dump(exit_schedule, f, indent=2)
    print(f"Saved exit schedule to {EXIT_SCHEDULE_FILE}")

    print("Updating vn100.txt...")
    update_vn100_txt(calendar, exit_schedule)

    print("Done!")


if __name__ == "__main__":
    main()
