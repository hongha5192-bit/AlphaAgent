# AlphaAgentEvo Codebase Review: Big Picture + Paper-to-Code Mapping

## Scope and Method
- Target folder reviewed: `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo`
- File volume:
- 800 total files
- 446 Python files (AST-parseable: 446/446)
- 154 shell scripts, 53 YAMLs, 51 Markdown files
- Python code size:
- ~89,878 LOC including tests
- ~74,173 LOC excluding `verl/tests`
- Practical focus for deep reading:
- Project-specific alpha files (`api_server_fast.py`, `factor_evolution/*`, training shell)
- Multi-turn rollout/tool/reward path in `verl`
- Config/data contracts used by training

## 1) Big Picture and Key Points

### A. What this repo actually is
- It is **two layers combined**:
- `AlphaAgentEvo` project wrapper (factor/backtest logic + run script)
- A vendored `verl` RL framework (general-purpose RLHF/GRPO engine)
- Main entrypoints:
- API server: `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/start_api.py:21`
- Backtest app: `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/api_server_fast.py:127`
- RL training launcher: `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/run_qwen3-4b_instruct_alphaevo_multiturn.sh:56`

### B. End-to-end training flow (implemented)
1. Data rows (Parquet) are loaded by `RLHFDataset` with `raw_prompt`, `tools_kwargs`, `interaction_kwargs`.
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/utils/dataset/rl_dataset.py:68`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/utils/dataset/rl_dataset.py:311`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/utils/dataset/rl_dataset.py:326`
2. PPO trainer repeats each seed prompt `rollout.n` times (group rollouts for GRPO).
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/trainer/ppo/ray_trainer.py:1196`
3. SGLang multi-turn rollout runs agent turns, parses tool calls, executes tool(s), appends tool responses, and finalizes request-level rewards.
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/sglang_rollout/sglang_rollout.py:858`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/sglang_rollout/sglang_rollout.py:875`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/sglang_rollout/sglang_rollout.py:1012`
4. Tool/observation tokens are masked out of policy loss (`response_mask` built from `loss_mask`).
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/schemas.py:421`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/schemas.py:496`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/sglang_rollout/sglang_rollout.py:1227`
5. Reward manager uses tool reward (`evaluate_factor`) as final scalar reward at response end token.
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/reward_manager/naive.py:84`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/reward_manager/naive.py:103`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/reward_manager/naive.py:113`
6. GRPO computes group-normalized advantages by shared `uid` (same seed across repeats).
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/trainer/ppo/ray_trainer.py:262`
   - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/trainer/ppo/core_algos.py:246`

### C. The factor tool is the core AlphaAgentEvo specialization
- Tool class: `FactorTool`
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/tools/factor_tool.py:20`
- Backtest call to API with fixed defaults (date window, stock pool, metric default).
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/tools/factor_tool.py:145`
- Reward terms coded in one function (`calc_reward`): tool-use, consistency, exploration, performance, streak.
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/tools/factor_tool.py:196`
- AST-based structural similarity utility used by consistency/exploration.
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/tools/factor_ast.py:385`

### D. Data format expectation (important)
- Each training row carries:
- chat `prompt`
- `extra_info.tools_kwargs.evaluate_factor.create_kwargs` with `init_factor_expr` and `init_metric`
- reward stub fields
- Schema confirms this shape in included parquet metadata.
- Data generation script that builds these fields:
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/factor_evolution/generate_factor_dataset.py:147`
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/factor_evolution/generate_factor_dataset.py:170`

### E. Backtest API layer
- FastAPI endpoint delegates CPU-intensive backtest to `ProcessPoolExecutor`.
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/api_server_fast.py:25`
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/api_server_fast.py:178`
- It supports expression testing endpoint `/test_expr` using template rendering + `exec`.
  - `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/api_server_fast.py:241`

## 2) Paper ↔ Codebase Mapping

### Mapping table

| Paper claim | Code status | Evidence |
|---|---|---|
| Multi-turn ARL with tool loop | Implemented | `.../sglang_rollout.py:858`, `.../sglang_rollout.py:875` |
| Only policy-generated tokens should train (tool outputs masked) | Implemented | `.../schemas.py:421`, `.../schemas.py:496`, `.../sglang_rollout.py:1227` |
| GRPO-style grouped advantage across same seed | Implemented | `.../ray_trainer.py:1196`, `.../ray_trainer.py:262`, `.../core_algos.py:246` |
| Hierarchical reward = tool + consistency + exploration + performance + streak | Implemented (in tool reward) | `.../factor_tool.py:196` onward |
| AST structural similarity for consistency/exploration | Implemented | `.../factor_ast.py:235`, `.../factor_ast.py:274`, `.../factor_ast.py:385` |
| Dedicated evaluate_factor tool interface | Implemented | `.../factor_tool_config.yaml:9`, `.../factor_tool.py:20` |
| Tool-reward propagated into RL reward tensor | Implemented | `.../naive.py:84`, `.../naive.py:103` |
| AlphaEvo500 benchmark in repo | Present (data files exist) | `.../AlphaEvo500/factor_train_v6.parquet`, `.../AlphaEvo500/factor_val_v6.parquet`, `.../AlphaEvo500/factor_test_v6.parquet` |
| Training uses 4B model + 150 steps + KL coef 0.001 | Implemented in launcher | `.../run_qwen3-4b_instruct_alphaevo_multiturn.sh:69`, `...:75`, `...:114` |

## 3) Key mismatches and caveats (Paper vs this snapshot)

### A. Dataset split mismatch
- Paper reports AlphaEvo500 split `350/50/100`.
- This repo snapshot contains `300/30/100` in parquet metadata and base factor files (`300/30/99`).
- Evidence:
- `.../AlphaEvo500/factor_train_v6.parquet`
- `.../AlphaEvo500/factor_val_v6.parquet`
- `.../AlphaEvo500/factor_test_v6.parquet`
- `.../factor_evolution/base_factors/train_v2.jsonl`
- `.../factor_evolution/base_factors/val_v2.jsonl`
- `.../factor_evolution/base_factors/test_v2.jsonl`

### B. Turn budget mismatch
- Paper text mentions up to 3-turn trajectories.
- Main launcher sets `max_assistant_turns=2`.
- Evidence: `.../run_qwen3-4b_instruct_alphaevo_multiturn.sh:92`

### C. Market/eval scope mismatch in this code snapshot
- Paper evaluates across multiple regimes/periods and HS300+CSI500.
- Tool backtest defaults are fixed to `2023-01-01 -> 2024-01-01` and `CSI500` in `FactorTool`.
- One standalone script even uses `CSI1000` (`evo_factor.py`).
- Evidence:
- `.../factor_tool.py:151`
- `.../factor_tool.py:156`
- `.../factor_evolution/evo_factor.py:125`

### D. Hard similarity constraint in paper vs soft reward in code
- Paper formalism includes constrained neighborhood (`sim(f, seed) <= δ`).
- Code does not enforce a hard constraint; it uses soft consistency/exploration rewards.
- Evidence: `.../factor_tool.py:213` and `.../factor_tool.py:221`

### E. Reward formula implementation differs from clean additive cap expression
- Code computes:
- `total_reward = (exploration + consistency) / base_reward + performance * streak`
- `base_reward = 0.1*tool_calls - 0.2*failures` (capped only above by 1)
- This can become zero or negative, creating instability or divide-by-zero behavior.
- Evidence:
- `.../factor_tool.py:209`
- `.../factor_tool.py:242`

### F. Backtest/API code dependencies not bundled here
- `api_server_fast.py` imports `expression_manager.*` and `fast_backtest_api`, but those modules are not inside this folder snapshot.
- Evidence:
- `.../api_server_fast.py:14`
- `.../api_server_fast.py:20`

### G. README staleness / path drift
- README references `backtest_api/` directory and a run script name that do not match current folder contents.
- Evidence:
- `.../README.md:7`
- `.../README.md:80`

## 4) Practical module map (what to read first)

### If you want to understand AlphaAgentEvo behavior quickly
1. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/run_qwen3-4b_instruct_alphaevo_multiturn.sh`
2. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/examples/sglang_multiturn/config/tool_config/factor_tool_config.yaml`
3. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/tools/factor_tool.py`
4. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/rollout/sglang_rollout/sglang_rollout.py`
5. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/trainer/ppo/ray_trainer.py`
6. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/verl/verl/workers/reward_manager/naive.py`
7. `git_ignore_folder/RD-Agent_workspace/fe370dd42a734caa864185af74c2d62f/Users/hanguyen/AlphaAgent/AlphaAgentEvo/api_server_fast.py`

## 5) Bottom line
- The codebase **does implement** the core AlphaAgentEvo idea as a multi-turn GRPO tool-using agent with AST-aware reward shaping.
- The strongest paper-aligned parts are:
- multi-turn tool rollout with masked observation tokens,
- grouped GRPO advantages,
- explicit consistency/exploration/performance/streak reward terms in `FactorTool`.
- Main differences in this snapshot are dataset/config/version drift and a few implementation-risk points (notably reward denominator behavior and stale docs/paths).
