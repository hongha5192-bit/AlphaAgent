#!/usr/bin/env python3
"""
Backtest top 5 AlphaAgent factors on 2025 only.
Uses AlphaAgent's function_lib to compute factors, then Qlib for backtest.
Train 2016-2023, Valid 2024, Test 2025.
"""
import sys
import os
import warnings
import tempfile

sys.path.insert(0, "/Users/hanguyen/AlphaAgent")
os.chdir("/Users/hanguyen/AlphaAgent")
warnings.filterwarnings("ignore")

import pandas as pd
import numpy as np

# AlphaAgent's expression engine
from alphaagent.components.coder.factor_coder.expr_parser import parse_expression, parse_symbol
from alphaagent.components.coder.factor_coder.function_lib import *

# Qlib
import qlib
from qlib.utils import init_instance_by_config
from qlib.workflow import R
from qlib.workflow.record_temp import SignalRecord, SigAnaRecord, PortAnaRecord

qlib.init(provider_uri="~/.qlib/qlib_data/vn_data", region="cn")

TOP5 = [
    {
        "name": "F1_Drawdown_Rejection",
        "source": "run4 L7  | 2022-25: AR=+30.0% IR=1.267 MDD=-16.8%",
        "expr": '((MIN(MAX(1 - ($close / (TS_MAX($high, 20) + 1e-12)), 0), 0.20) / 0.20) * (($close - $open) / (MAX($high - $low, 1e-12)))) / (MIN(MAX(TS_STD($return, 20), 0.01), 0.10) + 1e-12)',
    },
    {
        "name": "F2_Reversal_VolNorm",
        "source": "run2 L33 | 2022-25: AR=+24.2% IR=1.202 MDD=-25.5%",
        "expr": '-(DELTA($close, 5)) / (((ABS($high - $low)) + TS_STD($return, 7) + TS_STD($close, 7)) / 3 + 1e-8)',
    },
    {
        "name": "F3_MeanRev_MultiVol",
        "source": "run2 L25 | 2022-25: AR=+19.7% IR=1.102 MDD=-24.4%",
        "expr": '- TS_MEAN($return, 5) * ((TS_STD($close, 5) + TS_MEAN($high - $low, 5) + TS_MEAN(ABS($close - $open), 5)) / 3)',
    },
    {
        "name": "F4_EMA_Cross_VolDamp",
        "source": "run2 L41 | 2022-25: AR=+18.7% IR=1.085 MDD=-28.5%",
        "expr": '(EMA($close,7) - EMA($close,21)) * EXP(-SQRT(TS_STD($return,5)*TS_STD($return,10))/(TS_MEAN($high-$low,5)+1e-8))',
    },
    {
        "name": "F5_Reversal_RSI",
        "source": "run2 L14 | 2022-25: AR=+16.6% IR=1.079 MDD=-24.7%",
        "expr": '-TS_SUM($return, 5) * (1 - EXP(-((TS_STD($close, 5) + ABS(RSI($close, 5) - 50)) / 2)))',
    },
]

# Step 1: Compute all 5 factors using AlphaAgent's engine
print("Loading daily_pv.h5...")
h5_path = "git_ignore_folder/factor_implementation_source_data/daily_pv.h5"
df = pd.read_hdf(h5_path, key="data")
print(f"  Shape: {df.shape}, instruments: {df.index.get_level_values(0).nunique()}")

factor_results = {}
for i, factor in enumerate(TOP5):
    fname = f"ALPHA_{i+1}"
    print(f"\nComputing {factor['name']}...")
    try:
        expr_str = factor["expr"]
        expr_parsed = parse_symbol(expr_str, df.columns)
        expr_parsed = parse_expression(expr_parsed)
        for col in df.columns:
            expr_parsed = expr_parsed.replace(col[1:], f"df['{col}']")
        vals = eval(expr_parsed)
        factor_results[fname] = vals.astype(np.float64)
        n_valid = vals.notna().sum()
        print(f"  OK: {n_valid} non-null values")
    except Exception as e:
        print(f"  FAILED: {e}")
        factor_results[fname] = pd.Series(np.nan, index=df.index)

# Step 2: Backtest each factor individually on 2025
results_all = []

for i, factor in enumerate(TOP5):
    fname = f"ALPHA_{i+1}"
    print(f"\n{'='*70}")
    print(f"[{i+1}/5] Backtesting {factor['name']} on 2025")
    print(f"  {factor['source']}")
    print(f"{'='*70}")

    vals = factor_results[fname]
    if vals.isna().all():
        print("  Skipped (all NaN)")
        results_all.append({"name": factor["name"], "AR": None, "IR": None, "MDD": None, "IC": None})
        continue

    # Save as pkl for StaticDataLoader — must use MultiIndex columns like ("feature", name)
    tmpdir = tempfile.mkdtemp()
    pkl_path = os.path.join(tmpdir, "combined_factors_df.pkl")
    factor_df = vals.to_frame(fname)
    factor_df = factor_df.sort_index()
    factor_df.columns = pd.MultiIndex.from_product([["feature"], factor_df.columns])
    import pickle
    with open(pkl_path, "wb") as f:
        pickle.dump(factor_df, f)

    task_config = {
        "model": {
            "class": "LGBModel",
            "module_path": "qlib.contrib.model.gbdt",
            "kwargs": {
                "loss": "mse",
                "colsample_bytree": 0.8879,
                "learning_rate": 0.1,
                "subsample": 0.8789,
                "lambda_l1": 205.6999,
                "lambda_l2": 580.9768,
                "max_depth": 4,
                "num_leaves": 210,
                "num_threads": 20,
            },
        },
        "dataset": {
            "class": "DatasetH",
            "module_path": "qlib.data.dataset",
            "kwargs": {
                "handler": {
                    "class": "DataHandlerLP",
                    "module_path": "qlib.contrib.data.handler",
                    "kwargs": {
                        "start_time": "2016-01-01",
                        "end_time": "2025-12-31",
                        "instruments": "vn100",
                        "data_loader": {
                            "class": "NestedDataLoader",
                            "kwargs": {
                                "dataloader_l": [
                                    {
                                        "class": "QlibDataLoader",
                                        "module_path": "qlib.contrib.data.loader",
                                        "kwargs": {
                                            "config": {
                                                "feature": [
                                                    [
                                                        "($close - $open) / $open",
                                                        "$close / Ref($close, 1) - 1",
                                                        "$volume / Mean($volume, 20)",
                                                        "($high - $low) / Ref($close, 1)",
                                                    ],
                                                    ["OPEN_RET", "CLOSE_RET", "VOL_RATIO", "RANGE_RET"],
                                                ],
                                                "label": [
                                                    ["Ref($close, -2)/Ref($close, -1) - 1"],
                                                    ["LABEL0"],
                                                ],
                                            },
                                        },
                                    },
                                    {
                                        "class": "StaticDataLoader",
                                        "module_path": "qlib.data.dataset.loader",
                                        "kwargs": {"config": pkl_path},
                                    },
                                ],
                            },
                        },
                        "learn_processors": [
                            {"class": "Fillna", "kwargs": {"fields_group": "feature"}},
                            {"class": "DropnaLabel"},
                            {"class": "CSZScoreNorm", "kwargs": {"fields_group": "feature"}},
                            {"class": "CSZScoreNorm", "kwargs": {"fields_group": "label"}},
                        ],
                        "infer_processors": [
                            {"class": "Fillna", "kwargs": {"fields_group": "feature"}},
                            {"class": "CSZScoreNorm", "kwargs": {"fields_group": "feature"}},
                            {"class": "CSZScoreNorm", "kwargs": {"fields_group": "label"}},
                        ],
                    },
                },
                "segments": {
                    "train": ["2016-01-01", "2023-12-31"],
                    "valid": ["2024-01-01", "2024-12-31"],
                    "test": ["2025-01-01", "2025-12-31"],
                },
            },
        },
    }

    port_analysis_config = {
        "strategy": {
            "class": "TopkDropoutStrategy",
            "module_path": "qlib.contrib.strategy",
            "kwargs": {"signal": "<PRED>", "topk": 10, "n_drop": 2, "hold_thresh": 2},
        },
        "backtest": {
            "start_time": "2025-01-01",
            "end_time": "2025-12-31",
            "account": 10_000_000_000,
            "benchmark": "VNINDEX",
            "exchange_kwargs": {
                "limit_threshold": 0.07,
                "deal_price": "open",
                "open_cost": 0,
                "close_cost": 0,
                "min_cost": 0,
            },
        },
    }

    try:
        model = init_instance_by_config(task_config["model"])
        dataset = init_instance_by_config(task_config["dataset"])

        with R.start(experiment_name=f"top5_2025_{i+1}"):
            model.fit(dataset)
            rec = R.get_recorder()
            sr = SignalRecord(model=model, dataset=dataset, recorder=rec)
            sr.generate()
            sar = SigAnaRecord(recorder=rec, ana_long_short=False, ann_scaler=252)
            sar.generate()
            par = PortAnaRecord(recorder=rec, config=port_analysis_config)
            par.generate()

            metrics = rec.list_metrics()
            ar = metrics.get("1day.excess_return_without_cost.annualized_return")
            ir = metrics.get("1day.excess_return_without_cost.information_ratio")
            mdd = metrics.get("1day.excess_return_without_cost.max_drawdown")
            ic = metrics.get("IC")

            print(f"\n  2025 Results:  AR={ar:+.4f}  IR={ir:.4f}  MDD={mdd:.4f}  IC={ic:.4f}")
            results_all.append({"name": factor["name"], "AR": ar, "IR": ir, "MDD": mdd, "IC": ic})
    except Exception as e:
        print(f"  ERROR: {e}")
        import traceback; traceback.print_exc()
        results_all.append({"name": factor["name"], "AR": None, "IR": None, "MDD": None, "IC": None})

    # Cleanup
    try:
        os.remove(pkl_path)
        os.rmdir(tmpdir)
    except:
        pass

# Summary
print(f"\n\n{'='*85}")
print("SUMMARY — Top 5 Factors: 2025 Performance vs 2022-2025")
print(f"{'='*85}")
print(f"{'Factor':<30} {'2025 AR':>10} {'2025 IR':>10} {'2025 MDD':>10} {'2025 IC':>10}")
print("-" * 85)
for r in results_all:
    ar_s = f"{r['AR']:+.1%}" if r["AR"] is not None else "ERR"
    ir_s = f"{r['IR']:.3f}" if r["IR"] is not None else "ERR"
    mdd_s = f"{r['MDD']:.1%}" if r["MDD"] is not None else "ERR"
    ic_s = f"{r['IC']:.4f}" if r["IC"] is not None else "ERR"
    print(f"{r['name']:<30} {ar_s:>10} {ir_s:>10} {mdd_s:>10} {ic_s:>10}")
print("=" * 85)

valid = [r for r in results_all if r["IR"] is not None]
if valid:
    best = max(valid, key=lambda x: x["IR"])
    print(f"\nBest in 2025: {best['name']}  AR={best['AR']:+.1%}  IR={best['IR']:.3f}  MDD={best['MDD']:.1%}")
