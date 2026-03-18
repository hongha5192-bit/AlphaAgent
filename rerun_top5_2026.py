"""
Rerun top 5 QA strategies with test period extended to 2026-02-13.
"""
import multiprocessing
multiprocessing.set_start_method('fork', force=True)

import os, sys, warnings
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
from qlib.contrib.strategy import TopkDropoutStrategy
from qlib.backtest import backtest as qlib_backtest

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
    "mutation_11_00": [
        ["Sum($close/Ref($close,1)-1,3)", "$high/$low-1", "$volume/Mean($volume,5)"],
        ["CUM_RET3", "RANGE", "VOL_R5"]
    ],
    "mutation_01_00": [
        ["$close/Ref($close,30)-1", "$volume/Ref($volume,20)-1", "Mean($close,10)/Mean($close,50)"],
        ["MOM30", "VOL_CHG20", "MA_RATIO"]
    ],
}

segments = {
    "train": ("2016-01-01", "2020-12-31"),
    "valid": ("2021-01-01", "2021-12-31"),
    "test":  ("2022-01-01", "2026-02-11"),
}

for name, feats in strategies.items():
    print(f"\n{'='*80}")
    print(f"STRATEGY: {name}")
    print(f"{'='*80}")

    try:
        handler = DataHandlerLP(
            start_time="2016-01-01",
            end_time="2026-02-11",
            instruments="vn100",
            data_loader={
                "class": "qlib.contrib.data.loader.QlibDataLoader",
                "kwargs": {
                    "config": {
                        "feature": feats,
                        "label": [["Ref($close, -2)/Ref($close, -1) - 1"], ["LABEL0"]],
                    }
                }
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
            start_time="2022-01-01",
            end_time="2026-02-11",
            strategy=strategy_config,
            executor=executor_config,
            account=10000000000,
            benchmark="VNINDEX",
            exchange_kwargs={
                "limit_threshold": 0.07,
                "deal_price": "open",
                "open_cost": 0,
                "close_cost": 0,
                "min_cost": 0,
            },
        )

        report = port_metric.get("1day", pd.DataFrame())

        report.index = pd.to_datetime(report.index)
        for year in sorted(report.index.year.unique()):
            yr = report[report.index.year == year]
            port = (1 + yr['return']).prod() - 1
            bench = (1 + yr['bench']).prod() - 1
            excess = port - bench
            label = f"YTD {year}" if year == 2026 else str(year)
            days = len(yr)
            print(f"  {label:>10} ({days:>3}d): Port={port*100:>+7.1f}%  Bench={bench*100:>+7.1f}%  Excess={excess*100:>+7.1f}%")

        total_port = (1 + report['return']).prod() - 1
        total_bench = (1 + report['bench']).prod() - 1
        print(f"  {'TOTAL':>10} ({len(report):>3}d): Port={total_port*100:>+7.1f}%  Bench={total_bench*100:>+7.1f}%  Excess={(total_port-total_bench)*100:>+7.1f}%")

    except Exception as e:
        import traceback
        print(f"  ERROR: {e}")
        traceback.print_exc()

print("\nDone.")
