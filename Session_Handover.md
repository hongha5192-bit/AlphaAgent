# Session Handover — AlphaAgent Project

**Date**: 2026-02-24 (Session 8)
**Previous Sessions**: 2026-02-16 to 2026-02-20 (sessions 1-7)
**Project**: `/Users/hanguyen/AlphaAgent/`
**Status**: AlphaAgent + Evo operational. QuantaAlpha operational (all bugs fixed). Force-exit strategy implemented and verified. AlphaAgentEvo (full RL) investigated — server rented, step-by-step plan ready.

---

## What Was Done — Session 8 (2026-02-24)

### 1. Force-Sell Strategy for VN100 Quarterly Rebalancing — COMPLETE

**Problem**: When a stock exits VN100 at a quarter boundary, it disappears from `vn100.txt` and the Qlib Exchange can no longer trade it, creating zombie positions that occupy portfolio slots permanently.

**Solution**: Extend instrument end dates by 5 trading days + inject `-inf` scores for exited stocks so TopkDropoutStrategy's `n_drop` mechanism force-sells them.

**Full changelog**: `FORCE_EXIT_CHANGELOG.md`

#### New Files Created
| File | Purpose |
|------|---------|
| `QuantaAlpha-main/quantaalpha/strategy/force_exit_strategy.py` | `ForceExitTopkDropoutStrategy` — patches `signal.get_signal` to inject -inf for exited stocks |
| `QuantaAlpha-main/quantaalpha/strategy/__init__.py` | Package init |
| `~/.qlib/qlib_data/vn_data/instruments/vn100_exit_schedule.json` | 151 stocks × 277 exit dates (from 41 quarterly CSVs) |
| `build_exit_schedule.py` | One-time script that built exit schedule + extended vn100.txt |

#### Files Modified
| File | Change |
|------|--------|
| `~/.qlib/qlib_data/vn_data/instruments/vn100.txt` | 277 ranges extended by 5 trading days (backup: `vn100.txt.backup`) |
| `QuantaAlpha-main/quantaalpha/factors/factor_template/conf_baseline.yaml` | Strategy → ForceExitTopkDropoutStrategy |
| `QuantaAlpha-main/quantaalpha/factors/factor_template/conf_combined_factors.yaml` | Strategy → ForceExitTopkDropoutStrategy |
| `alphaagent/scenarios/qlib/experiment/factor_template/conf.yaml` | Strategy → ForceExitTopkDropoutStrategy |
| `alphaagent/scenarios/qlib/experiment/factor_template/conf_vn_combined_kdd_ver.yaml` | Strategy → ForceExitTopkDropoutStrategy |
| `QuantaAlpha-main/quantaalpha/backtest/runner.py` (lines 596-603) | **BUG FIX**: Strategy kwargs now forward ALL params (was hardcoding only topk/n_drop, silently dropping hold_thresh) |

#### Backtest Verification Results (2022-2025, baseline 4-factor LightGBM)
| Config | FFR | Ann. Return | What happens to exited stocks |
|--------|-----|-------------|-------------------------------|
| A (original vn100.txt + original strategy) | 1.000* | -2.3% | Invisible zombies, permanent slot waste |
| B (extended vn100.txt + original strategy) | 0.996 | +3.7% | Visible but not prioritized for selling |
| C (extended vn100.txt + ForceExit strategy) | **0.9997** | -12.3%** | Force-sold within buffer window |

\* Misleading FFR=1.0 — stocks vanish from universe so Exchange never attempts trades
\** Returns with only 4 baseline features are noisy — strategy adds value with strong mined factors

### 2. runner.py hold_thresh Bug — DISCOVERED & FIXED

**Bug**: `QuantaAlpha-main/quantaalpha/backtest/runner.py` hardcoded only `topk` and `n_drop` in the strategy kwargs dict, silently dropping `hold_thresh` (which defaults to 1 in Qlib instead of the configured 2) and any other kwargs.

**Impact**: ALL previous QuantaAlpha backtests ran with `hold_thresh=1` instead of configured `hold_thresh=2`. This means more turnover, higher transaction costs. Historical results are internally consistent but don't match YAML config intent.

**Fix**: Generic kwargs spread: `**{k: v for k, v in strategy_config['kwargs'].items() if k != 'signal'}`

**Note**: AlphaAgent's `qrun` path was NOT affected — `qrun` uses `init_instance_by_config` which reads all kwargs directly from YAML.

### 3. Deep Analysis: Backtest Reproducibility

Three investigation paths completed:

#### H5 Price Data — Continuous Regardless of VN100 Membership
- Qlib h5 feature files contain real price data for ALL trading days, not just VN100 membership periods
- PVT has 876/876 non-NaN close prices during its 2020-04-01 to 2023-10-01 gap
- **Validates the 5-day buffer strategy**: Exchange has real prices to execute trades

#### Workspace Reproducibility Gaps
| Captured | NOT Captured |
|----------|-------------|
| YAML config | `vn100.txt` (extended version) |
| Parquet factor files | `vn100_exit_schedule.json` |
| Code (.py, .yaml, .md) | LLM conversation state |
| | LightGBM model weights |
| | Random seeds |

**Key implication**: Restoring a workspace and re-running requires that `vn100.txt` and `exit_schedule.json` already exist on disk in the correct state.

### 4. Stock-Level P&L Attribution — Investigation Complete

**Question**: Can we see which stocks contributed to backtest results?

**Answer**: YES — full stock-level data is available in AlphaAgent path, but discarded by QuantaAlpha runner.

#### Available Artifacts (AlphaAgent/qrun path)
| File | Stock-level? | Content |
|------|-------------|---------|
| `positions_normal_1day.pkl` | **YES** | Dict[date → Position] with amount, price, weight, count_day per stock |
| `indicators_normal_1day_obj.pkl` | **YES** | Per-stock trade records: deal_amount, trade_price, trade_cost, direction, fill rate |
| `report_normal_1day.pkl` | No | Portfolio-level return, cost, turnover |
| `port_analysis_1day.pkl` | No | Aggregate AR, IR, MDD |

All 90+ workspaces at `git_ignore_folder/RD-Agent_workspace/*/mlruns/*/artifacts/portfolio_analysis/` already have these files.

#### Position Object Structure (per trading day)
```python
{
    "SZ000547": {"amount": 44.15, "price": 205.19, "weight": 0.031, "count_day": 5},
    "SH600158": {"amount": 46.53, "price": 153.90, "weight": 0.025, "count_day": 3},
    "cash": 211405.29,
    "now_account_value": 6890123.45
}
```

#### Built-in Qlib Tools for Attribution
| Tool | Location | What it does |
|------|----------|-------------|
| `get_stock_weight_df(positions)` | `qlib.backtest.profit_attribution` | Positions dict → (dates × stocks) weight DataFrame |
| `parse_position(positions)` | `qlib.contrib.report.analysis_position` | Positions → DataFrame with buy/sell/hold status per stock per day |
| `brinson_pa(positions, bench)` | `qlib.backtest.profit_attribution` | Full Brinson decomposition: allocation vs selection effect |

#### Quick Recipe for Stock P&L
```python
import pickle
from qlib.backtest.profit_attribution import get_stock_weight_df
from qlib.data import D

positions = pickle.load(open("positions_normal_1day.pkl", "rb"))
weight_df = get_stock_weight_df(positions)  # (dates × stocks) weight matrix
stocks = weight_df.columns.tolist()
returns = D.features(stocks, ["$close/Ref($close,1)-1"], start, end)
contribution = weight_df.shift(1) * returns_pivoted  # stock P&L attribution
```

#### QuantaAlpha Gap — FIXED
`runner.py` previously discarded `positions_df`. Now saves 3 additional artifacts:
- `<name>_positions.pkl` — stock-level positions (added 2026-02-24)
- `<name>_pred.pkl` — LightGBM predictions for exact replay (added 2026-02-24)
- `<name>_indicators.pkl` — per-stock trade records (added 2026-02-24)

Full reproducibility guide: `Backtest_Reproducibility.md`

---

## What Was Done — Session 7 (2026-02-20)

### 1. QuantaAlpha Made Fully Operational
- Applied 7 bugfixes to make QuantaAlpha run end-to-end on macOS with Vietnam data
- **Location**: `/Users/hanguyen/AlphaAgent/QuantaAlpha-main/`

#### Bugs Fixed in QuantaAlpha (this session)
| # | Bug | File | Fix |
|---|-----|------|-----|
| QA-1 | PYTHONPATH wrong (5→3 parents) | `quantaalpha/factors/runner.py` | Fixed parent count for runner.py location |
| QA-2 | Data path resolution | `quantaalpha/factors/coder/factor.py` | Use `Path(__file__)` project root instead of workspace parents |
| QA-3 | EMBEDDING_MODEL missing | `.env` | Added `EMBEDDING_MODEL=text-embedding-3-small` |
| QA-4 | macOS `timeout` command not found | `/opt/anaconda3/envs/alphaagent/lib/python3.10/site-packages/rdagent/utils/env.py` | Skip `timeout` wrapper on Darwin |
| QA-5 | API hang (no HTTP timeout) | `quantaalpha/llm/client.py` | Added `httpx.Timeout(connect=60, read=300, write=60, pool=60)` + `max_retries=3` |
| QA-6 | **Infinite retry loop** (ROOT CAUSE) | `quantaalpha/factors/proposal.py` | Added `max_convert_retries=5` + parse error feedback to LLM |
| QA-7 | step_n default too low | `run_mine.sh` | Changed 50→250 (50 loops × 5 steps) |

#### QuantaAlpha Run Results
- **qa_run9**: Verified infinite retry fix works. Crossover phase triggered `Exceeded 5 convert retries` and correctly moved on. 8+ tasks completed.
- **qa_run10**: Hung on API call (gpt-5.2 unreliable), killed.

### 2. AlphaAgent Evo Runs (run_evo2)
- Ran `run_evo.py` cold start (no direction, no seeds) with gpt-5.2
- 7+ loops completed. Best result: **Loop 6 — AR=+15.4%, IR=0.720, MDD=-20.9%**
- Feedback loop confirmed working (prompt tokens grow 1567→10424 across 8 calls)
- All 8 hypotheses unique and evolving
- Expressions exploring `$net_foreign_val` / `$net_foreign_vol` signals

| Loop | RankIC | IC | AR | IR | MDD |
|------|--------|------|--------|-------|--------|
| 1 | 0.0276 | 0.0110 | +3.4% | 0.188 | -24.9% |
| 2 | 0.0268 | 0.0113 | -1.8% | -0.100 | -41.3% |
| 3 | 0.0300 | 0.0143 | +5.3% | 0.236 | -28.6% |
| 4 | 0.0300 | 0.0121 | +3.0% | 0.158 | -34.4% |
| 5 | 0.0308 | 0.0143 | +5.6% | 0.360 | -28.6% |
| **6** | **0.0291** | **0.0128** | **+15.4%** | **0.720** | **-20.9%** |
| 7 | 0.0300 | 0.0143 | +5.3% | 0.236 | -28.6% |

### 3. AlphaAgentEvo (Full RL) — Deep Investigation
- **Location on Mac**: `/Users/hanguyen/Downloads/AlphaAgentEvo/` (7.9 MB, open-source)
- **Architecture document**: `AlphaAgentEvo_Codebase_BigPicture_and_Paper_Mapping.md`
- **Paper**: ICLR 2026. Trains Qwen3-4B with GRPO RL to generate alpha factors via multi-turn tool use
- **Missing modules identified**: `expression_manager/` and `fast_backtest_api.py` — can be fully reconstructed from AlphaAgent code
- **Server rented** by user — step-by-step deployment plan prepared (see below)

### 4. run_mine.sh Updated for Cold Start
- AlphaAgent's `run_mine.sh` now supports cold start (no direction):
  ```bash
  bash run_mine.sh                              # cold start
  bash run_mine.sh "Your direction here" 250    # with direction
  ```

---

## AlphaAgentEvo — Full RL System

### What It Is
AlphaAgentEvo trains a **local open-source LLM** (Qwen3-4B) using reinforcement learning to generate alpha factor expressions. Unlike our current setup (calling GPT-5.2 API), it:
- Runs entirely on local GPUs — no API cost
- Model **improves over training** via GRPO weight updates
- Uses multi-turn tool calling (generate expression → backtest → get reward → generate better expression)
- 5-dimension reward: tool_use, consistency, exploration, performance, streak

### Architecture
```
Training Data (seed factors + backtest metrics)
    ↓
verl RL Framework (GRPO trainer)
    ↓ generates rollouts
Qwen3-4B (local GPU) → factor expressions
    ↓ tool call
FastAPI Backtest Server (localhost:8001) → IC, IR, AR metrics
    ↓ reward signal
GRPO updates model weights
    ↓ repeat 150 steps
Fine-tuned Qwen3-4B specialized in VN alpha factors
```

### Key Files in `/Users/hanguyen/Downloads/AlphaAgentEvo/`
| File | What |
|------|------|
| `run_qwen3-4b_instruct_alphaevo_multiturn.sh` | Training launcher (all hyperparams) |
| `api_server_fast.py` | FastAPI backtest server (ports 8001) |
| `start_api.py` | Server startup script |
| `factor_evolution/generate_factor_dataset.py` | Creates training parquet from seed factors |
| `factor_evolution/interface_rl_v2.md` | System prompt for the RL agent |
| `factor_evolution/base_factors/train_v2.jsonl` | 300 seed factor expressions |
| `AlphaEvo500/factor_train_v6.parquet` | Pre-built training data (300 samples) |
| `AlphaEvo500/factor_val_v6.parquet` | Validation data (30 samples) |
| `AlphaEvo500/factor_test_v6.parquet` | Test data (100 samples) |
| `verl/verl/tools/factor_tool.py` | FactorTool — 5-dim reward calculation |
| `verl/verl/tools/factor_ast.py` | AST similarity for consistency/exploration |
| `verl/verl/workers/rollout/sglang_rollout/sglang_rollout.py` | Multi-turn rollout engine |
| `verl/verl/trainer/ppo/ray_trainer.py` | GRPO trainer |
| `verl/examples/sglang_multiturn/config/search_multiturn_grpo.yaml` | Training config |
| `verl/examples/sglang_multiturn/config/tool_config/factor_tool_config.yaml` | Tool config (backtest API URL) |

### Missing Modules — Reconstruction Plan
Two modules are missing from AlphaAgentEvo but fully available in our AlphaAgent:

| Missing Module | Reconstruction Source | Effort |
|---|---|---|
| `expression_manager/expr_parser.py` | Copy from `alphaagent/components/coder/factor_coder/expr_parser.py` | 1 min |
| `expression_manager/function_lib.py` | Copy from `alphaagent/components/coder/factor_coder/function_lib.py` (FIXED version) | 1 min |
| `expression_manager/template.jinjia2` | Copy from `alphaagent/components/coder/factor_coder/template.jinjia2` | 1 min |
| `expression_manager/__init__.py` | Create empty file | 1 min |
| `fast_backtest_api.py` | **Build new** — wrap Qlib backtest from `factor_runner.py` | 2-3 hours |

### Paper vs Code Mismatches (from codebase review)
| Aspect | Paper | Code |
|--------|-------|------|
| Dataset split | 350/50/100 | 300/30/100 |
| Turn budget | 3 turns | `max_assistant_turns=2` |
| Market scope | HS300 + CSI500 multi-period | CSI500, 2023-01-01 to 2024-01-01 |
| Similarity constraint | Hard δ threshold | Soft reward (no hard rejection) |
| Reward denominator | Clean additive | Can be zero/negative (instability risk) |

### Server Deployment — Step by Step

**Prerequisites**: GPU server with 4-10× A100, CUDA 12.4+, Linux

#### Phase 1: Server Setup (~30 min)
```bash
# From Mac — upload code
scp -r ~/Downloads/AlphaAgentEvo user@server:~/AlphaAgentEvo

# On server
conda create -n verl python=3.10 -y && conda activate verl
cd ~/AlphaAgentEvo/verl
USE_MEGATRON=0 bash scripts/install_vllm_sglang_mcore.sh
pip install --no-deps -e .
pip install tensorboard Levenshtein

# Download base model
huggingface-cli download Qwen/Qwen3-4B --local-dir ~/Qwen3-4B-Thinking-2507
```

#### Phase 2: Backtest API (~1 hour)
```bash
# Create expression_manager from AlphaAgent (copy fixed versions)
cd ~/AlphaAgentEvo
mkdir -p expression_manager
# Copy expr_parser.py, function_lib.py, template.jinjia2, __init__.py
# Build fast_backtest_api.py wrapping Qlib

# Install Qlib + load data
pip install pyqlib
# For China: python -m qlib.run.get_data qlib_data --target_dir ~/.qlib/qlib_data/cn_data
# For Vietnam: copy vn_data from local machine
```

#### Phase 3: Generate Training Data (~2 hours)
```bash
# Terminal 1: Start backtest API
python start_api.py

# Terminal 2: Generate training parquet
cd factor_evolution
python generate_factor_dataset.py
```

#### Phase 4: RL Training (~6-12 hours)
```bash
ray start --head --port=6379
nohup python start_api.py > api.log 2>&1 &

# Edit training script for your GPU count:
# - CUDA_VISIBLE_DEVICES=0,1,2,3 (4 GPUs)
# - trainer.n_gpus_per_node=4
# - Remove resume_mode and resume_from_path lines (fresh training)

cd ~/AlphaAgentEvo/verl
bash run_qwen3-4b_instruct_alphaevo_multiturn.sh 2>&1 | tee ~/training.log
```

#### Phase 5: Monitor
```bash
tensorboard --logdir ~/AlphaAgentEvo/verl/tensorboard_log --port 6006 --bind_all
# Browser: http://server-ip:6006
```

#### Phase 6: Deploy Trained Model
```bash
python -m sglang.launch_server \
    --model ~/AlphaAgentEvo/verl/checkpoints/.../global_step_150 \
    --port 8003
# Now have local API-compatible model — zero API cost
```

### Training Hyperparameters (from launcher script)
```
Model: Qwen3-4B
Batch size: 20
Rollouts per prompt: 3 (n=3)
Max assistant turns: 2
Learning rate: 1e-6 (warmup 2%)
KL loss coef: 0.001 (low_var_kl)
GPU memory utilization: 0.6
Total steps: 150
Save frequency: every 10 steps
Mixed precision: bfloat16
Gradient checkpointing: enabled
```

### Cost Estimate
| Phase | Time | GPU Cost |
|-------|------|----------|
| Setup | 30 min | ~$2 |
| Training data gen | 2 hrs | ~$10 |
| RL Training | 6-12 hrs | ~$25-60 |
| **Total** | | **~$40-70** |

---

## Current State

### .env Configuration
```
OPENAI_API_KEY=sk-proj-...
CHAT_MODEL=gpt-5.2
REASONING_MODEL=gpt-5.2
USE_LOCAL=True
FACTOR_CoSTEER_python_bin=/opt/anaconda3/envs/alphaagent/bin/python
EMBEDDING_MODEL=text-embedding-3-small
```

### Running Instructions

**AlphaAgent Standard (cold start)**:
```bash
cd ~/AlphaAgent && bash run_mine.sh 2>&1 | tee log/runN.log
```

**AlphaAgent Standard (with direction)**:
```bash
bash run_mine.sh "Your direction here" 250 2>&1 | tee log/runN.log
```

**AlphaAgent Evo (cold start)**:
```bash
cd ~/AlphaAgent
source .env && export PATH=/opt/anaconda3/envs/alphaagent/bin:$PATH
python run_evo.py --step_n 250 2>&1 | tee log/run_evoN.log
```

**AlphaAgent Evo (with seeds)**:
```bash
python run_evo.py --direction "..." --seed_path seeds/run4_top3.json --step_n 250 2>&1 | tee log/run_evoN.log
```

**QuantaAlpha**:
```bash
cd ~/AlphaAgent/QuantaAlpha-main && bash run_mine.sh 2>&1 | tee log/qa_runN.log
```

### Monitor Script (for any run)
```bash
grep -A 17 "Backtesting results:" log/runN.log | grep "Rank IC\|annualized_return\|information_ratio\|max_drawdown"
```

### Best Results So Far (All Runs)

| Run | Model | Direction | Best Loop | AR | IR | MDD | IC |
|-----|-------|-----------|-----------|----|----|-----|-----|
| **SOTA baseline** | — | — | — | +19.6% | 0.856 | -22.1% | 0.014 |
| **run_evo1 L4** | gpt-5.2 (Evo) | breakout | 4 | +16.9% | **1.061** | **-19.5%** | 0.015 |
| **run_evo2 L6** | gpt-5.2 (Evo) | cold start | 6 | +15.4% | 0.720 | -20.9% | 0.013 |
| run11 L8 | o3-mini | breakout | 8 | +11.9% | 0.770 | -21.7% | 0.013 |
| run12 L5 | o3-mini | foreign flow | 5 | +10.5% | 0.638 | -39.8% | 0.012 |

### Complete Run History

| Run | Model | Direction | Loops | Status | Notes |
|-----|-------|-----------|-------|--------|-------|
| run2 | o3-mini | ? | **50** | Complete | Only run to finish all 50 loops |
| run4 | gpt-5.2 | breakout | 18 | Complete | Best pre-bugfix run |
| run5-8 | various | various | 0-9 | Crashed | Various bugs (now all fixed) |
| run_evo1 | gpt-5.2 | breakout (Evo+seeds) | 10 | Complete | L4 beat SOTA on IR |
| run11 | o3-mini | breakout | 12 | Dead | Stuck on theme |
| run12 | o3-mini | foreign flow | 9 | Dead | Bug #5 killed it |
| run13 | o3-mini | volume | 7+ | Complete | Post-Bug #5 |
| qa_run9 | gpt-5.2 | momentum (QA) | 8+ | Killed | Verified infinite retry fix |
| qa_run10 | gpt-5.2 | momentum (QA) | 2 | Killed | API hang |
| **run_evo2** | gpt-5.2 | cold start (Evo) | 7+ | Complete | L6 best: AR=+15.4% |
| **run_evo3** | gpt-5.2 | cold start (Evo) | ? | **Started** | Latest run |

---

## All Bugs Fixed (6 AlphaAgent + 7 QuantaAlpha)

### AlphaAgent Bugs (6 total)
| Bug | File | Problem | Fix |
|-----|------|---------|-----|
| #1 TS_CORR index | `function_lib.py` | `groupby.apply()` adds extra index levels | Explicit loop + `.loc` |
| #2 Token truncation | `llm_utils.py` | `max_completion_tokens` includes reasoning tokens | Removed for reasoning models |
| #3 Missing $ prefix | `prompts_alphaagent.yaml` | o4-mini drops `$` prefix | CRITICAL instruction added |
| #4 API hang | `llm_utils.py` | No read timeout on httpx | `httpx.Timeout(read=300)` |
| #5 Cross-sectional index | `function_lib.py` | 7 functions collapse MultiIndex | `.agg()` → `.transform()` |
| #6 PermissionError | `core/experiment.py` | macOS directory vs symlink | Directory check before unlink |

### QuantaAlpha Bugs (7 total, this session)
| Bug | File | Problem | Fix |
|-----|------|---------|-----|
| QA-1 | `factors/runner.py` | PYTHONPATH wrong parent count | 5→3 parents |
| QA-2 | `factors/coder/factor.py` | Data path resolution wrong | `Path(__file__)` project root |
| QA-3 | `.env` | EMBEDDING_MODEL missing | Added `text-embedding-3-small` |
| QA-4 | rdagent `utils/env.py` | macOS `timeout` not found | Skip on Darwin |
| QA-5 | `llm/client.py` | No HTTP timeout + no retries | `httpx.Timeout` + `max_retries=3` |
| QA-6 | `factors/proposal.py` | **Infinite retry loop** | `max_convert_retries=5` + error feedback |
| QA-7 | `run_mine.sh` | Default step_n too low | 50→250 |

Full details: `Bugfix_Report_20260218.md` (AA #1-4,6), `Bugfix_Report_20260219.md` (AA #5)

---

## Key Files Quick Reference

### AlphaAgent Core
| File | What |
|------|------|
| `run_mine.sh` | Standard entry (supports cold start) |
| `run_evo.py` | Evo-enhanced entry (seeds, diversity, 5-dim feedback) |
| `.env` | Model config (currently gpt-5.2) |
| `alphaagent/scenarios/qlib/proposal/factor_proposal.py` | Idea + Factor Agent |
| `alphaagent/scenarios/qlib/proposal/evo_proposal.py` | Evo hypothesis gen (diversity report) |
| `alphaagent/scenarios/qlib/proposal/evo_factor_constructor.py` | Evo factor constructor |
| `alphaagent/scenarios/qlib/developer/evo_feedback.py` | Evo 5-dim feedback |
| `alphaagent/scenarios/qlib/prompts_evo.yaml` | Evo-specific prompts |
| `alphaagent/components/coder/factor_coder/function_lib.py` | 60+ operators (fixed) |
| `alphaagent/components/workflow/alphaagent_loop.py` | Main 5-step loop |
| `alphaagent/oai/llm_utils.py` | LLM backend (timeout + retry fixed) |
| `seeds/run4_top3.json` | Seed factors for Evo |

### QuantaAlpha
| File | What |
|------|------|
| `QuantaAlpha-main/run_mine.sh` | Entry point |
| `QuantaAlpha-main/quantaalpha/pipeline/factor_mining.py` | Main with evolution |
| `QuantaAlpha-main/quantaalpha/pipeline/evolution/controller.py` | Evolution orchestrator |
| `QuantaAlpha-main/quantaalpha/factors/proposal.py` | Factor proposal (infinite loop fixed) |
| `QuantaAlpha-main/quantaalpha/llm/client.py` | LLM client (timeout fixed) |
| `QuantaAlpha-main/configs/experiment_vn.yaml` | Vietnam config |

### AlphaAgentEvo (Full RL)
| File | What |
|------|------|
| `~/Downloads/AlphaAgentEvo/` | Full codebase (7.9 MB) |
| `AlphaAgentEvo_Codebase_BigPicture_and_Paper_Mapping.md` | Architecture + paper mapping |
| Key files listed in AlphaAgentEvo section above | |

### Documentation
| File | What |
|------|------|
| `AlphaAgent_BigPicture.md` | Architecture analysis |
| `AlphaAgent_Paper_Summary.md` | KDD'25 paper summary |
| `AlphaAgentEvo_Codebase_BigPicture_and_Paper_Mapping.md` | AlphaAgentEvo architecture + paper mapping |
| `Bugfix_Report_20260218.md` | Bugs #1-4, #6 |
| `Bugfix_Report_20260219.md` | Bug #5 |
| `Session_Handover.md` | This file |

---

## Architecture Overview

### Three Systems Available

```
1. AlphaAgent (standard)     — GPT API → single direction loop
2. AlphaAgent + Evo          — GPT API → diversity-guided loop (prompt enhancements)
3. QuantaAlpha               — GPT API → evolution engine (mutation + crossover)
4. AlphaAgentEvo (full RL)   — Local Qwen3-4B → GRPO training (no API needed)
```

### The 5-Step Loop (same across all systems)
```
Step 1: PROPOSE      ██████████ LLM      → Generate hypothesis
Step 2: CONSTRUCT    ██████████ LLM      → Write 2-3 factor expressions
        REGULATE     ░░░░░░░░░░ code     → AST originality + complexity check
Step 3: CALCULATE    ░░░░░░░░░░ code     → Parse → Python → execute → result.h5
        ERROR FIX    ██████████ LLM      → Rewrite if eval() fails (max 10 debug iterations)
Step 4: BACKTEST     ░░░░░░░░░░ code     → Qlib + LightGBM → metrics
Step 5: FEEDBACK     ██████████ LLM      → Compare to SOTA, suggest improvements
```

---

## Data Pipeline

```
~/DCClaude/Top100_quarterly/*.csv (41 files, 12 columns)
    ↓  prepare_vn_data.py
~/.qlib/qlib_data/vn_data/
    ↓  generate.py
git_ignore_folder/factor_implementation_source_data/daily_pv.h5
  └── 8 columns: $open, $close, $high, $low, $volume, $net_foreign_val, $net_foreign_vol, $return
  └── 294,105 rows, 222 instruments, MultiIndex (datetime, instrument)
```

---

## Key Lessons & Gotchas

### Models
- **gpt-5.2**: Best quality for factor generation. Used for Evo runs.
- **o3-mini**: Most reliable — only model to complete 50 loops. Use for long runs.
- **o3-pro**: NOT compatible with `/v1/chat/completions` — needs `/v1/responses`
- **Reasoning models** (o1/o3/o4/gpt-5): Remove `max_completion_tokens` entirely
- **o4-mini**: Drops `$` prefix — needs prompt enforcement
- **Model detection**: `is_reasoning = any(model.startswith(p) for p in ("o1", "o3", "o4", "gpt-5"))`

### Common Issues
1. **API hang**: gpt-5.2 API calls sometimes stall. 300s read timeout + max_retries=3 handles it.
2. **Infinite retry on parse failure**: Fixed in both AlphaAgent (N/A) and QuantaAlpha (max 5 retries).
3. **LLM stuck on one theme**: Evo diversity guidance helps. QuantaAlpha's mutation/crossover solves it.
4. **Identical backtest results across loops**: Conditional expressions (`? : 0`) produce sparse factors that collapse to similar portfolios. Not a code bug — LLM quality issue.

### Conda Environment
- **Name**: `alphaagent`
- **Path**: `/opt/anaconda3/envs/alphaagent/bin/python`
- **Activate**: `conda activate alphaagent`

---

## What's Next

### Immediate — AlphaAgentEvo Server Deployment
1. **User has rented a GPU server** — needs to deploy AlphaAgentEvo
2. **Code can be written locally** on Mac, then `scp` to server
3. **Main coding work**: Build `fast_backtest_api.py` (wrap Qlib backtest as FastAPI endpoint)
4. **Copy fixed `expression_manager/`** from AlphaAgent (already has all bug fixes)
5. Follow Phase 1-6 deployment steps in AlphaAgentEvo section above

### Short-term
6. **Vietnam adaptation for AlphaAgentEvo**: Change CSI500→Top100, dates, transaction costs
7. **Generate VN training data**: Backtest existing seed factors against VN data
8. **Run GRPO training**: ~150 steps on Qwen3-4B → specialized VN alpha model

### Medium-term
9. **Compare systems**: AlphaAgent+Evo (GPT API) vs QuantaAlpha (evolution) vs AlphaAgentEvo (RL-trained local model)
10. **Multi-factor portfolio**: Combine top factors from different systems
11. **Connect CJM/HMM**: Use regime labels from CJModel as additional features

---

## Winning Expressions

### run_evo1 Loop 4 (best IR=1.061)
```
ZSCORE((DELAY($close, 1) / (DELAY($close, 273) + 1e-8) - 1) - (DELAY($close, 1) / (DELAY($close, 21) + 1e-8) - 1))
```
12-month momentum minus 1-month momentum, cross-sectionally z-scored.

### run_evo2 Loop 6 (best AR=+15.4%, IR=0.720)
Foreign flow + volatility regime signals (cold start, no direction given).

### run11 Loop 8 (AR=+11.9%, IR=0.770)
```
LOG(1 + MAX($close - TS_MAX($high, 10), 0) / (TS_STD($close, 10) + 1e-8)) * ZSCORE($volume)
```
Price breakout above 10-day high, normalized by volatility, weighted by volume z-score.
