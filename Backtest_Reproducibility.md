# Backtest Reproducibility & Verification Guide

**Date**: 2026-02-24 (Session 8)
**Scope**: AlphaAgent (`qrun` path) and QuantaAlpha (`runner.py` path)

---

## Executive Summary

| Capability | AlphaAgent | QuantaAlpha (past runs) | QuantaAlpha (future runs) |
|---|---|---|---|
| **Verify stock-level P&L** | YES | NO — positions discarded | YES |
| **See daily holdings** | YES | NO | YES |
| **See per-stock trade records** | YES | NO | YES |
| **Replay backtest (exact)** | YES — `pred.pkl` saved | NO — predictions not saved | YES — `pred.pkl` now saved |
| **Rerun from scratch (identical)** | NO — LightGBM non-deterministic | NO | NO |

---

## 1. What Each System Saves

### AlphaAgent (`qrun` / PortAnaRecord)

Each run creates a workspace at:
```
git_ignore_folder/RD-Agent_workspace/<hash>/mlruns/<experiment_id>/<run_id>/artifacts/
```

**Saved artifacts:**

| File | Content | Stock-level? |
|------|---------|-------------|
| `portfolio_analysis/report_normal_1day.pkl` | Daily portfolio return, cost, turnover, account value, benchmark | No — aggregate |
| `portfolio_analysis/positions_normal_1day.pkl` | Dict[date → Position] with amount, price, weight, count_day per stock | **YES** |
| `portfolio_analysis/indicators_normal_1day_obj.pkl` | Per-stock trade records: deal_amount, trade_price, trade_cost, direction, fill rate | **YES** |
| `portfolio_analysis/port_analysis_1day.pkl` | Aggregate metrics (AR, IR, MDD) | No |
| `portfolio_analysis/indicators_normal_1day.pkl` | Daily trade indicators (ffr, pa, pos, deal_amount) | No |
| `portfolio_analysis/indicator_analysis_1day.pkl` | Summary stats of indicators | No |
| `sig_analysis/pred.pkl` | LightGBM predictions (Series, MultiIndex) | **YES** — enables exact replay |
| `sig_analysis/ic.pkl` | Daily IC series | No |
| `sig_analysis/ric.pkl` | Daily Rank IC series | No |

**Also captured in workspace:**
- YAML config (strategy class, kwargs, model params)
- Factor expression code (.py files)
- Factor values (parquet)

### QuantaAlpha (`runner.py`)

Each run saves to `backtest_v2_results/`:

**Before our fix (all past runs):**

| File | Content |
|------|---------|
| `<name>_cumulative_excess.csv` | Daily excess return + cumulative |
| `<name>_backtest_metrics.json` | Aggregate: IC, ICIR, Rank IC, Rank ICIR, AR, IR, MDD, Calmar |

**After our fix (future runs, 2026-02-24 onwards):**

| File | Content | New? |
|------|---------|------|
| `<name>_cumulative_excess.csv` | Daily excess return + cumulative | No |
| `<name>_backtest_metrics.json` | Aggregate metrics | No |
| `<name>_positions.pkl` | Dict[date → Position] — full stock-level positions | **NEW** |
| `<name>_pred.pkl` | LightGBM predictions (Series) — enables exact replay | **NEW** |
| `<name>_indicators.pkl` | Per-stock trade records (Indicator object) | **NEW** |

---

## 2. Verification (Can we confirm the numbers are correct?)

### AlphaAgent — Full Verification Possible

```python
import pickle
from qlib.backtest.profit_attribution import get_stock_weight_df

# Load artifacts
positions = pickle.load(open("positions_normal_1day.pkl", "rb"))
report = pickle.load(open("report_normal_1day.pkl", "rb"))

# 1) Cross-check aggregate metrics
#    port_analysis_1day.pkl should match the logged AR, IR, MDD exactly
port = pickle.load(open("port_analysis_1day.pkl", "rb"))
print(port)  # Compare with logged "Backtesting results:"

# 2) Recompute excess return from report
import numpy as np
port_ret = report['return']
bench_ret = report['bench']
cost = report['cost']
excess = port_ret - bench_ret - cost

# 3) Stock-level attribution
weight_df = get_stock_weight_df(positions)  # (dates x stocks) weight matrix
# Or use: python stock_attribution.py <path_to_positions.pkl>

# 4) Per-stock trade audit
indicators = pickle.load(open("indicators_normal_1day_obj.pkl", "rb"))
# indicators.order_indicator_his[date] has per-stock trade details
```

**Using the attribution script:**
```bash
python stock_attribution.py <path_to_positions_normal_1day.pkl> --period yearly --topn 10
python stock_attribution.py <path> --period full --export results.csv
```

### QuantaAlpha — Past Runs: Aggregate Only

```python
import json
metrics = json.load(open("<name>_backtest_metrics.json"))
# Only: IC, ICIR, Rank IC, Rank ICIR, AR, IR, MDD, Calmar
# No stock-level data available
```

### QuantaAlpha — Future Runs: Full Verification

```python
import pickle

positions = pickle.load(open("<name>_positions.pkl", "rb"))
pred = pickle.load(open("<name>_pred.pkl", "rb"))
indicators = pickle.load(open("<name>_indicators.pkl", "rb"))

# Same verification as AlphaAgent:
# python stock_attribution.py <name>_positions.pkl --period yearly
```

---

## 3. Reconstruction (Can we re-run and get the same results?)

### Method A: Exact Replay (with saved predictions)

If `pred.pkl` exists, you can replay the backtest **exactly** — same predictions in, same portfolio out:

```python
import pickle
import qlib
from qlib.backtest import backtest as qlib_backtest

qlib.init(provider_uri="~/.qlib/qlib_data/vn_data", region="cn")

pred = pickle.load(open("pred.pkl", "rb"))

portfolio_metric_dict, indicator_dict = qlib_backtest(
    executor={
        "class": "SimulatorExecutor",
        "module_path": "qlib.backtest.executor",
        "kwargs": {"time_per_step": "day", "generate_portfolio_metrics": True}
    },
    strategy={
        "class": "ForceExitTopkDropoutStrategy",
        "module_path": "quantaalpha.strategy.force_exit_strategy",
        "kwargs": {
            "signal": pred,
            "topk": 10,
            "n_drop": 2,
            "hold_thresh": 2,
            "exit_schedule_file": "~/.qlib/qlib_data/vn_data/instruments/vn100_exit_schedule.json"
        }
    },
    start_time="2022-01-01",
    end_time="2025-12-31",
    account=10_000_000_000,
    benchmark="VNINDEX",
    exchange_kwargs={
        "codes": stock_list,
        "limit_threshold": 0.07,
        "deal_price": "close",
        "open_cost": 0.0015,
        "close_cost": 0.0025,
        "min_cost": 0
    }
)
# Results should be IDENTICAL to the original run
```

**Requirements for exact replay:**
- Same `pred.pkl` (saved) — deterministic
- Same `vn100.txt` on disk — must match the version used during original run
- Same `vn100_exit_schedule.json` on disk
- Same strategy kwargs (topk, n_drop, hold_thresh)

### Method B: Rerun from Scratch

**This will NOT produce identical results** because:

| Step | Deterministic? | Why not? |
|------|---------------|----------|
| Factor expression → factor values | YES | Same expression + same h5 data = same values |
| Factor values → LightGBM training | **NO** | Random forest splits, bagging, colsample are stochastic |
| LightGBM → predictions | **NO** | Depends on model weights from training |
| Predictions → backtest | YES | Given same predictions + same strategy config |

The chain breaks at LightGBM training. Without pinning the random seed, retraining produces slightly different predictions → different portfolio → different metrics.

**To make rerun-from-scratch deterministic**, add to model config:
```yaml
model:
    kwargs:
        seed: 42
        deterministic: true
```
This is NOT currently set in any YAML config.

---

## 4. What's NOT Captured (Reproducibility Gaps)

| Artifact | Captured? | Impact |
|----------|-----------|--------|
| Factor expression (code) | YES (workspace) | Can recompute factor values |
| Factor values (parquet) | YES (workspace) | Can skip recomputation |
| LightGBM predictions | YES (`pred.pkl`) | Can replay backtest exactly |
| LightGBM model weights | NO | Cannot inspect model internals |
| LightGBM random seed | NO | Retraining is non-deterministic |
| `vn100.txt` (instrument universe) | NO | Modified 2026-02-24 (277 ranges extended) |
| `vn100_exit_schedule.json` | NO | Created 2026-02-24 |
| LLM conversation history | Partial (logs) | Cannot reproduce Idea→Factor→Eval chain |
| `.env` config (model names) | NO | Which LLM was used |

### Key Dates

- **Before 2026-02-24**: All runs used original `vn100.txt` (no force-exit, zombie positions possible)
- **After 2026-02-24**: All runs use extended `vn100.txt` + `ForceExitTopkDropoutStrategy`
- **Before 2026-02-24**: QuantaAlpha `runner.py` silently dropped `hold_thresh` (defaulted to 1 instead of configured 2)
- **After 2026-02-24**: All strategy kwargs correctly forwarded

---

## 5. Position Object Reference

Each entry in `positions_normal_1day.pkl` is a `qlib.backtest.position.Position` object:

```python
{
    "ACB": {
        "amount": 67800.0,       # shares held
        "price": 13116.37,       # close price (VND)
        "weight": 0.0901,        # portfolio weight
        "count_day": 5           # days held
    },
    "FPT": { ... },
    "cash": 102702762.60,
    "now_account_value": 9873175733.69
}
```

**Key methods:**
| Method | Returns |
|--------|---------|
| `pos.get_stock_list()` | List of held stock codes |
| `pos.get_stock_weight_dict(only_stock=True)` | {stock: weight} |
| `pos.get_stock_amount_dict()` | {stock: shares} |
| `pos.calculate_value()` | Total portfolio value |

---

## 6. Built-in Qlib Attribution Tools

| Tool | Import | What it does |
|------|--------|-------------|
| `get_stock_weight_df(positions)` | `qlib.backtest.profit_attribution` | Position dict → (dates x stocks) weight DataFrame |
| `parse_position(positions)` | `qlib.contrib.report.analysis_position` | Position dict → DataFrame with buy/sell/hold status per stock per day |
| `brinson_pa(positions, bench)` | `qlib.backtest.profit_attribution` | Full Brinson decomposition: allocation vs selection effect |

---

## 7. Quick Recipes

### See what stocks are held today
```python
positions = pickle.load(open("positions_normal_1day.pkl", "rb"))
latest = positions[max(positions.keys())]
for stock in latest.get_stock_list():
    info = latest.position[stock]
    print(f"{stock}: {info['amount']:.0f} shares, weight={info['weight']:.2%}, held {info['count_day']} days")
```

### Find all trades (buy/sell events)
```python
dates = sorted(positions.keys())
prev = set()
for d in dates:
    curr = set(positions[d].get_stock_list())
    buys = curr - prev
    sells = prev - curr
    if buys or sells:
        print(f"{d.strftime('%Y-%m-%d')}: BUY {buys or '{}'}, SELL {sells or '{}'}")
    prev = curr
```

### Cross-check: attribution P&L vs Qlib return
```python
# Attribution captures stock holding P&L only
# Qlib return includes intraday rebalancing gains
# Gap = cash drag + transaction costs + rebalancing timing
# Daily correlation should be > 0.95
# Attribution will UNDERCOUNT returns in high-turnover strategies
# because intraday rebalancing alpha is not captured in end-of-day snapshots
```

---

## 8. Summary: Verification vs Reconstruction

```
VERIFY  = "Are the reported numbers correct?"
         → Load positions + report → cross-check metrics
         → AlphaAgent: YES (always)
         → QuantaAlpha: YES (future runs only)

REPLAY  = "Can I get the exact same backtest result?"
         → Load pred.pkl → feed into qlib_backtest()
         → AlphaAgent: YES (pred.pkl saved by SignalRecord)
         → QuantaAlpha: YES (future runs, pred.pkl now saved)
         → Requires: same vn100.txt + exit_schedule.json on disk

RERUN   = "Can I retrain the model and get the same result?"
         → NO — LightGBM training is non-deterministic
         → Would need: seed=42 in model config (not currently set)
```
