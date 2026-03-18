#!/usr/bin/env python3
"""
Backtest run15 Loop 2 factors: yearly breakdown 2022-2025.
Train 2016-2020, Valid 2021, Test 2022-2025.
Shows: Portfolio Return, Benchmark Return, Excess Return, IR, MDD per year.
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

    # Step 1: Compute factors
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

    combined = pd.concat(factor_frames, axis=1).sort_index()
    combined.columns = pd.MultiIndex.from_product([["feature"], combined.columns])

    tmpdir = tempfile.mkdtemp()
    pkl_path = os.path.join(tmpdir, "combined_factors_df.pkl")
    with open(pkl_path, "wb") as fh:
        pickle.dump(combined, fh)

    # Step 2: Backtest 2022-2025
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
                    "train": ["2016-01-01", "2020-12-31"],
                    "valid": ["2021-01-01", "2021-12-31"],
                    "test": ["2022-01-01", "2025-12-31"],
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
            "start_time": "2022-01-01",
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
    print("Backtesting run15 Loop 2: 2022-2025 with yearly breakdown")
    print("=" * 70)

    model = init_instance_by_config(task_config["model"])
    dataset = init_instance_by_config(task_config["dataset"])

    with R.start(experiment_name="run15_L2_yearly"):
        model.fit(dataset)
        rec = R.get_recorder()
        sr = SignalRecord(model=model, dataset=dataset, recorder=rec)
        sr.generate()
        sar = SigAnaRecord(recorder=rec, ana_long_short=False, ann_scaler=252)
        sar.generate()
        par = PortAnaRecord(recorder=rec, config=port_analysis_config)
        par.generate()

        # Load daily report
        report = rec.load_object("portfolio_analysis/report_normal_1day.pkl")

        # Overall metrics
        metrics = rec.list_metrics()
        print(f"\n  Overall 2022-2025:")
        print(f"  AR={metrics.get('1day.excess_return_without_cost.annualized_return'):+.4f}")
        print(f"  IR={metrics.get('1day.excess_return_without_cost.information_ratio'):.4f}")
        print(f"  MDD={metrics.get('1day.excess_return_without_cost.max_drawdown'):.4f}")
        print(f"  IC={metrics.get('IC'):.4f}")

    # Yearly breakdown from daily report
    # report has columns: 'return' (portfolio), 'bench' (benchmark), 'excess_return_without_cost', etc.
    print(f"\n{'=' * 95}")
    print(f"  YEARLY BREAKDOWN — Run15 Loop 2 (Drawdown-Penalized Momentum)")
    print(f"{'=' * 95}")
    print(f"{'Year':>6} {'Port Return':>13} {'Bench Return':>13} {'Excess Return':>14} {'Excess IR':>10} {'Excess MDD':>11}")
    print("-" * 95)

    years = [2022, 2023, 2024, 2025]
    yearly_results = []

    for year in years:
        mask = report.index.year == year
        yr_data = report.loc[mask]

        if yr_data.empty:
            print(f"{year:>6}    {'N/A':>10}    {'N/A':>10}    {'N/A':>10}    {'N/A':>10}    {'N/A':>10}")
            continue

        # Portfolio cumulative return
        port_ret = yr_data["return"]
        port_cum = (1 + port_ret).prod() - 1

        # Benchmark cumulative return
        bench_ret = yr_data["bench"]
        bench_cum = (1 + bench_ret).prod() - 1

        # Excess return = portfolio - benchmark
        excess_ret = port_ret - bench_ret
        excess_cum = (1 + excess_ret).prod() - 1
        excess_ir = excess_ret.mean() / (excess_ret.std() + 1e-12) * np.sqrt(252)

        # Excess MDD
        excess_cum_series = (1 + excess_ret).cumprod()
        excess_peak = excess_cum_series.cummax()
        excess_dd = (excess_cum_series - excess_peak) / excess_peak
        excess_mdd = excess_dd.min()

        yearly_results.append({
            "year": year,
            "port_ret": port_cum,
            "bench_ret": bench_cum,
            "excess_ret": excess_cum,
            "excess_ir": excess_ir,
            "excess_mdd": excess_mdd,
        })

        print(f"{year:>6} {port_cum:>+12.1%} {bench_cum:>+12.1%} {excess_cum:>+13.1%} {excess_ir:>10.3f} {excess_mdd:>10.1%}")

    # Total row
    port_total = (1 + report["return"]).prod() - 1
    bench_total = (1 + report["bench"]).prod() - 1
    excess_total_ret = report["return"] - report["bench"]
    excess_total = (1 + excess_total_ret).prod() - 1
    excess_total_ir = excess_total_ret.mean() / (excess_total_ret.std() + 1e-12) * np.sqrt(252)
    excess_cum_all = (1 + excess_total_ret).cumprod()
    excess_peak_all = excess_cum_all.cummax()
    excess_dd_all = (excess_cum_all - excess_peak_all) / excess_peak_all
    excess_mdd_all = excess_dd_all.min()

    print("-" * 95)
    print(f"{'Total':>6} {port_total:>+12.1%} {bench_total:>+12.1%} {excess_total:>+13.1%} {excess_total_ir:>10.3f} {excess_mdd_all:>10.1%}")
    print("=" * 95)

    # Cleanup
    try:
        os.remove(pkl_path)
        os.rmdir(tmpdir)
    except:
        pass
