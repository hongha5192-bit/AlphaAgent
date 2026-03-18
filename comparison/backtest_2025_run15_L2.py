#!/usr/bin/env python3
"""
Backtest run15 Loop 2 factors on 2025 only.
Train 2016-2023, Valid 2024, Test 2025.
Uses all 3 factors together (as the original loop did).
"""
import sys, os, warnings, tempfile, pickle

if __name__ == "__main__":
    sys.path.insert(0, "/Users/hanguyen/AlphaAgent")
    os.chdir("/Users/hanguyen/AlphaAgent")
    warnings.filterwarnings("ignore")

    import pandas as pd
    import numpy as np
    from alphaagent.components.coder.factor_coder.expr_parser import parse_expression, parse_symbol
    from alphaagent.components.coder.factor_coder.function_lib import *

    import qlib
    from qlib.utils import init_instance_by_config
    from qlib.workflow import R
    from qlib.workflow.record_temp import SignalRecord, SigAnaRecord, PortAnaRecord

    qlib.init(provider_uri="~/.qlib/qlib_data/vn_data", region="cn")

    FACTORS = [
        {
            "name": "Smooth_DD60_Penalized_ReturnZS_Mom20",
            "expr": '(TS_SUM($return, 20) / (SQRT(TS_SUM($return * $return, 20)) + 1e-6)) * MAX(MIN(1 - (1 - ($close / (TS_MAX($close, 60) + 1e-6))) / 0.10, 1), 0)',
        },
        {
            "name": "PositiveOnly_DD60_Penalized_ReturnZS_Mom20",
            "expr": 'TS_ZSCORE($return, 20) * MAX(MIN(1 - (1 - ($close / (TS_MAX($close, 60) + 1e-6))) / 0.10, 1), 0)',
        },
        {
            "name": "LogCumRet20_DD60_SigmoidPenalty_Tau10",
            "expr": 'TS_SUM(LOG(1 + $return), 20) * EXP(- (1 - ($close / (TS_MAX($close, 60) + 1e-6))) / 0.10)',
        },
    ]

    # Step 1: Compute all 3 factors
    print("Loading daily_pv.h5...")
    h5_path = "git_ignore_folder/factor_implementation_source_data/daily_pv.h5"
    df = pd.read_hdf(h5_path, key="data")
    print(f"  Shape: {df.shape}")

    factor_frames = []
    for f in FACTORS:
        print(f"Computing {f['name']}...")
        expr_str = f["expr"]
        expr_parsed = parse_symbol(expr_str, df.columns)
        expr_parsed = parse_expression(expr_parsed)
        for col in df.columns:
            expr_parsed = expr_parsed.replace(col[1:], f"df['{col}']")
        vals = eval(expr_parsed).astype(np.float64)
        factor_frames.append(vals.rename(f["name"]))
        print(f"  OK: {vals.notna().sum()} non-null")

    # Combine into single DataFrame with MultiIndex columns (matching factor_runner.py)
    combined = pd.concat(factor_frames, axis=1).sort_index()
    combined.columns = pd.MultiIndex.from_product([["feature"], combined.columns])

    tmpdir = tempfile.mkdtemp()
    pkl_path = os.path.join(tmpdir, "combined_factors_df.pkl")
    with open(pkl_path, "wb") as fh:
        pickle.dump(combined, fh)
    print(f"\nSaved combined factors to {pkl_path}")

    # Step 2: Backtest on 2025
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

    print("\n" + "=" * 70)
    print("Backtesting run15 Loop 2 factors on 2025")
    print("=" * 70)

    model = init_instance_by_config(task_config["model"])
    dataset = init_instance_by_config(task_config["dataset"])

    with R.start(experiment_name="run15_L2_2025"):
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

        print(f"\n{'=' * 70}")
        print(f"  2025 Results:  AR={ar:+.4f}  IR={ir:.4f}  MDD={mdd:.4f}  IC={ic:.4f}")
        print(f"  2025 Results:  AR={ar:+.1%}   IR={ir:.3f}   MDD={mdd:.1%}")
        print(f"{'=' * 70}")
        print(f"\n  Comparison:")
        print(f"  2022-2025 (original): AR=+39.9%  IR=1.290  MDD=-20.1%")
        print(f"  2025 only:            AR={ar:+.1%}   IR={ir:.3f}   MDD={mdd:.1%}")

    # Cleanup
    try:
        os.remove(pkl_path)
        os.rmdir(tmpdir)
    except:
        pass
