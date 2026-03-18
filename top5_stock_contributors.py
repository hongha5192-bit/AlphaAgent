"""
Stock-level contributors for top 5 QA strategies.
Uses actual backtest daily returns + prediction-based top-10 to attribute.
"""
import multiprocessing
multiprocessing.set_start_method('fork', force=True)

import os, sys, warnings, pickle, glob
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

# Top 5 strategies with their Qlib-expression features
strategies = {
    "mutation_01_01": [
        ["($close-$low)/($high-$low+1e-8)", "($close-$open)/($open+1e-8)*($volume/Mean($volume,20))"],
        ["CRI", "SIGN_VOL"]
    ],
    "mutation_03_00": [
        ["Std($high-$low,20)", "$volume/Ref($volume,1)-1", "Sum(($close/Ref($close,1)-1)*$volume,10)/Sum($volume,10)"],
        ["RANGE_STD", "VOL_SPIKE", "FLOW_IMB"]
    ],
    "mutation_13_01": [
        ["Mean(Ref($close/Ref($close,1)-1,1),3)", "Sum(Ref($close/Ref($close,1)-1,1),3)", "Ref($close/Ref($close,1)-1,1)-Ref(Ref($close/Ref($close,1)-1,1),2)"],
        ["LAG_AVG3", "LAG_SUM3", "LAG_DELTA2"]
    ],
    "mutation_19_00": [
        ["Count($close>$open,5)-Count($close<$open,5)", "Sum(If($close>$open,$volume,0),5)-Sum(If($close<$open,$volume,0),5)"],
        ["SESS_DIR", "VOL_SESS_IMB"]
    ],
    "mutation_11_00": [
        ["Sum($close/Ref($close,1)-1,3)", "$high/$low-1", "$volume/Mean($volume,5)"],
        ["CUM_RET3", "RANGE", "VOL_R5"]
    ],
}

segments = {
    "train": ("2016-01-01", "2020-12-31"),
    "valid": ("2021-01-01", "2021-12-31"),
    "test":  ("2022-01-01", "2025-12-31"),
}

# Load actual backtest returns from chart pkls
sess = '/Users/hanguyen/AlphaAgent/QuantaAlpha-main/log/2026-02-23_12-02-39-891662'

# First, build a return handler (get close prices for all stocks)
print("Loading close prices for return calculation...")
ret_handler = DataHandlerLP(
    start_time="2016-01-01", end_time="2025-12-31", instruments="vn100",
    data_loader={
        "class": "qlib.contrib.data.loader.QlibDataLoader",
        "kwargs": {"config": {
            "feature": [["$close"], ["CLOSE"]],
            "label": [["$close"], ["CLOSE_LBL"]],
        }}
    },
    learn_processors=[],
    infer_processors=[],
)
raw_prices = ret_handler.fetch(data_key="infer")
close_series = raw_prices['CLOSE']
close_df = close_series.reset_index()
close_df.columns = ['datetime', 'instrument', 'close']
close_df['datetime'] = pd.to_datetime(close_df['datetime'])
close_df = close_df.sort_values(['instrument', 'datetime'])
close_df['ret'] = close_df.groupby('instrument')['close'].pct_change()
print(f"Price data: {len(close_df)} rows, {close_df['instrument'].nunique()} stocks")

for name, feats in strategies.items():
    print(f"\n{'='*100}")
    print(f"STRATEGY: {name}")
    print(f"{'='*100}")

    # Get actual portfolio return from chart pkl
    chart_pkls = glob.glob(os.path.join(sess, name, 'ef/Quantitative Backtesting Chart/*/*.pkl'))
    if chart_pkls:
        with open(chart_pkls[0], 'rb') as f:
            report = pickle.load(f)
        report.index = pd.to_datetime(report.index)
        cost_ret = report['return'] - report['turnover'] * 0.0026
        for year in [2022, 2023, 2024, 2025]:
            mask = report.index.year == year
            yr_port = (1 + cost_ret[mask]).prod() - 1
            yr_bench = (1 + report['bench'][mask]).prod() - 1
            print(f"  {year}: Port(cost)={yr_port*100:+.1f}%  Bench={yr_bench*100:+.1f}%  Excess={(yr_port-yr_bench)*100:+.1f}%")

    try:
        # Train model
        handler = DataHandlerLP(
            start_time="2016-01-01", end_time="2025-12-31", instruments="vn100",
            data_loader={
                "class": "qlib.contrib.data.loader.QlibDataLoader",
                "kwargs": {"config": {
                    "feature": feats,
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
        dataset = DatasetH(handler=handler, segments=segments)
        model = LGBModel(
            loss="mse", colsample_bytree=0.8879, learning_rate=0.1,
            subsample=0.8789, lambda_l1=205.6999, lambda_l2=580.9768,
            max_depth=4, num_leaves=210, num_threads=20
        )
        model.fit(dataset)
        pred = model.predict(dataset)

        # Flatten predictions
        pred_df = pred.reset_index()
        pred_df.columns = ['datetime', 'instrument', 'score']
        pred_df['datetime'] = pd.to_datetime(pred_df['datetime'])

        # Merge with returns
        merged = pred_df.merge(close_df[['datetime', 'instrument', 'ret']], on=['datetime', 'instrument'], how='left')

        # Process each year
        for year in [2022, 2023, 2024, 2025]:
            yr_data = merged[(merged['datetime'].dt.year == year)]
            if len(yr_data) == 0:
                continue

            # For each day, pick top-10
            daily_picks = []
            for dt, grp in yr_data.groupby('datetime'):
                top10 = grp.nlargest(10, 'score').copy()
                top10['weight'] = 1.0 / 10
                top10['contribution'] = top10['weight'] * top10['ret']
                daily_picks.append(top10)

            picks = pd.concat(daily_picks, ignore_index=True)

            # Top 5 contributors and bottom 3 detractors
            stock_contrib = picks.groupby('instrument').agg(
                contrib=('contribution', 'sum'),
                days=('datetime', 'nunique'),
                avg_ret=('ret', 'mean'),
                win_rate=('ret', lambda x: (x > 0).sum() / len(x) * 100),
            ).sort_values('contrib', ascending=False)

            top5_stocks = stock_contrib.head(5)
            bot3_stocks = stock_contrib.tail(3).iloc[::-1]

            print(f"\n  --- {year} ---")
            print(f"  TOP 5 CONTRIBUTORS:")
            print(f"    {'Stock':<12} {'Contrib':>9} {'Days':>6} {'WinRate':>8} {'AvgRet':>9}")
            for stock, row in top5_stocks.iterrows():
                print(f"    {stock:<12} {row['contrib']*10000:>+8.0f}bp {row['days']:>6} {row['win_rate']:>7.0f}% {row['avg_ret']*100:>+8.3f}%")

            print(f"  BOTTOM 3 DETRACTORS:")
            for stock, row in bot3_stocks.iterrows():
                print(f"    {stock:<12} {row['contrib']*10000:>+8.0f}bp {row['days']:>6} {row['win_rate']:>7.0f}% {row['avg_ret']*100:>+8.3f}%")

    except Exception as e:
        import traceback
        print(f"  ERROR: {e}")
        traceback.print_exc()

print("\nDone.")
