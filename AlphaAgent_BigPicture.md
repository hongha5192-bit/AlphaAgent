# AlphaAgent — Big Picture & Architecture Deep Dive

## What It Is

An **LLM-driven alpha factor mining system** (KDD'25 paper, arXiv:2502.16789v2). It uses LLM agents to automatically discover trading signals ("alpha factors") for quantitative investing, then backtests them on real Vietnam stock data (Top 100 stocks, 2016-2026).

---

## The 3 Agents

| Agent | Role | Model | Output |
|-------|------|-------|--------|
| **Idea Agent** | Generate market hypothesis | REASONING_MODEL | "Momentum term-structure predicts returns because..." |
| **Factor Agent** | Convert hypothesis → math expression | REASONING_MODEL + CHAT_MODEL | `ZSCORE(DELAY($close,1) / DELAY($close,273) - 1)` |
| **Eval Agent** | Judge backtest results, suggest next direction | REASONING_MODEL | "Beat SOTA on IR but not AR, try adding vol gate..." |

---

## The 5-Step Loop

```
User provides direction: "Price and volume breakout is a key factor"
    │
    ▼  ─────────── repeats N times (target: 50 loops) ───────────
    │
    │  Step 1: PROPOSE  ─── Idea Agent generates hypothesis
    │      │                 (uses feedback history from prior loops)
    │      ▼
    │  Step 2: CONSTRUCT ── Factor Agent writes 2-3 expressions
    │      │                 + AST originality check (no duplicates)
    │      │                 + complexity control
    │      ▼
    │  Step 3: CALCULATE ── Parse expression → Python → execute on h5 data
    │      │                 (294K rows × 222 stocks × 8 columns)
    │      ▼
    │  Step 4: BACKTEST ─── Qlib + LightGBM model
    │      │                 Train 2016-2020 / Valid 2021 / Test 2022-2025
    │      │                 → AR, IR, MDD, IC metrics
    │      ▼
    │  Step 5: FEEDBACK ─── Eval Agent compares to SOTA
    │      │                 → suggestion for next round
    │      ▼
    │  ─── trace updated, loop repeats ───
```

---

## The 3 Regularizations (What Makes It Smart)

1. **AST Originality** — Every new expression is checked against an "alpha zoo" of all previous expressions using subtree isomorphism. Duplicates are rejected.
2. **Complexity Control** — Expressions can't be too similar to existing ones: `-log(1 - overlap_ratio) < 0.693`
3. **Hypothesis Alignment** — The LLM must justify why its factor works economically, not just generate random math.

---

## Step 2 Deep Dive: CONSTRUCT (Factor Agent + Regulator)

### Factor Agent (`AlphaAgentHypothesis2FactorExpression`)

**Phase A: LLM generates expressions**
1. Build prompts from hypothesis + function library (60+ operators) + feedback history
2. Call REASONING_MODEL → LLM returns JSON with 2-3 factor expressions
3. Each factor has: name, description, formulation, expression, variables

**Phase B: Regulator checks each expression (3 gates)**

| Gate | What | How | Threshold |
|------|------|-----|-----------|
| **Parsable?** | Can expression be parsed into AST? | `parse_expression()` | Must succeed |
| **Cond 1: Originality** | Largest common subtree with any existing factor | `match_alphazoo()` — subtree isomorphism | `≤ 8` nodes |
| **Cond 2: Complexity** | Not too many numeric constants | `free_args / total_nodes` ratio | `< 50%` |
| **Cond 3: Complexity** | Not too many unique variables | `unique_vars / total_nodes` ratio | `< 50%` |

**Phase C: Reject → re-prompt loop**
- If any expression fails → build duplication alert → re-send to LLM → loop until all pass

### AST Node Types

Every expression is parsed into a tree of nodes:

| Node Type | What | Example |
|-----------|------|---------|
| `VarNode` | Data variables | `$close`, `$volume` |
| `NumberNode` | Numeric constants | `14`, `1e-8`, `273` |
| `FunctionNode` | Operators | `TS_STD(...)`, `RANK(...)`, `DELAY(...)` |
| `BinaryOpNode` | Arithmetic/logical | `+`, `-`, `*`, `/`, `>`, `&&` |
| `ConditionalNode` | Ternary | `(C) ? (A) : (B)` |

### AST Example

```
TS_CORR($close / DELAY($close, 1) - 1, $volume, 20)

FUNC(TS_CORR)                  ← 1 node (function)
├── OP(-)                      ← 1 node (operator)
│   ├── OP(/)                  ← 1 node (operator)
│   │   ├── VAR($close)        ← 1 node  ★ unique var #1
│   │   └── FUNC(DELAY)        ← 1 node (function)
│   │       ├── VAR($close)    ← 1 node  (same as #1, not counted again)
│   │       └── NUM(1.0)       ← 1 node  ★ free arg #1
│   └── NUM(1.0)               ← 1 node  ★ free arg #2
├── VAR($volume)               ← 1 node  ★ unique var #2
└── NUM(20.0)                  ← 1 node  ★ free arg #3
                                  ──────
Total nodes: 10 | Free args: 3 | Unique vars: 2
Free ratio:  3/10 = 30% → PASS (<50%)
Var ratio:   2/10 = 20% → PASS (<50%)
```

### Regulator Examples

| Expression | Gate | Reason | Verdict |
|---|---|---|---|
| `RANK(TS_STD($close / DELAY($close,1) - 1, 20))` | Cond1 | 9-node subtree matches existing factor (just a RANK wrapper) | **REJECT** |
| `$close + $open + $high + $low + $volume + $net_foreign_val` | Cond3 | 6 vars / 11 nodes = 55% (too many raw variables, no transformation) | **REJECT** |
| `ZSCORE(TS_CORR($volume, $net_foreign_val, 20) * SIGN(...))` | All 3 | Dup=3 (ok), free=28% (ok), var=17% (ok) | **ACCEPT** |

---

## Step 3 Deep Dive: CALCULATE (Expression → Execution)

### Pipeline: Expression → Result

```
"ZSCORE(DELAY($close, 1) / (DELAY($close, 273) + 1e-8) - 1)"
    │
    │  ① template.jinjia2 renders expression into Python script
    ▼
┌─────────────────────────────────────────────────────────┐
│  def calculate_factor(expr, name):                      │
│      df = pd.read_hdf('./daily_pv.h5', key='data')     │
│      expr = parse_symbol(expr, df.columns)   ← step ②  │
│      expr = parse_expression(expr)           ← step ③  │
│      for col in df.columns:                             │
│          expr = expr.replace(col, f"df['{col}']")       │  ← step ④
│      df[name] = eval(expr)                   ← step ⑤  │
│      result.to_hdf('result.h5', key='data')             │
└─────────────────────────────────────────────────────────┘
```

### The 5 Sub-Steps

**② `parse_symbol()`** — Variable name cleanup
- `$close → close`, `TRUE → True`, `NaN → np.nan`

**③ `parse_expression()`** — Rewrites expression into Python-executable form:
- If both operands are pandas: `A + B` → `ADD(A, B)`, `A * B` → `MULTIPLY(A, B)`
- If one operand is a number: `A + 1e-8` stays as-is
- Logical: `A && B` → `AND(A, B)`
- Conditional: `A ? B : C` → `pd.Series(np.where(A, B, C), index=(A).index)`

**④ Column replacement** — `close → df['$close']`

**⑤ `eval(expr)`** — Execute. All functions (`ZSCORE`, `DELAY`, `ADD`, `TS_CORR`, etc.) imported from `function_lib.py` via `from function_lib import *`.

### Error Recovery (`FactorParsingStrategy`)

1. **First attempt**: Direct template rendering (no LLM)
2. **On error**: Feed error message + examples to CHAT_MODEL → LLM rewrites expression
3. Up to 10 retries with shrinking prompts

---

## LLM vs Deterministic: What Depends on What

```
Step 1: PROPOSE      ██████████ 100% LLM
Step 2: CONSTRUCT    ██████████ 100% LLM (expression generation)
        REGULATE     ░░░░░░░░░░ 100% deterministic (AST check)
Step 3: CALCULATE    ░░░░░░░░░░ 100% deterministic (first try)
        ERROR FIX    ██████████ 100% LLM (only on failure)
Step 4: BACKTEST     ░░░░░░░░░░ 100% deterministic (Qlib + LightGBM)
Step 5: FEEDBACK     ██████████ 100% LLM

█ = LLM-dependent    ░ = deterministic/adjustable
```

### Fully LLM-Dependent (3 calls per loop)

| Step | What LLM Does | Risk |
|------|---------------|------|
| **Step 1** | Generate hypothesis from feedback history | Weak hypothesis → weak factor, no recovery |
| **Step 2** | Convert hypothesis → 2-3 math expressions | LLM stuck in one "family" of ideas (seen in run_evo1 loops 5-9) |
| **Step 5** | Evaluate results, decide "replace SOTA?", suggest next direction | LLM might reject a good factor or keep a bad one |

### Optional LLM (called only on error)

| Step | When | What LLM Does |
|------|------|---------------|
| **Step 3** | Expression fails to parse/execute | CHAT_MODEL rewrites the expression based on error message |

---

## What We Can Adjust (No LLM Dependency)

### Data Layer

| What | Where | What to change |
|------|-------|---------------|
| Stock universe | `prepare_vn_data.py`, `instruments/vn100.txt` | Add/remove tickers, Top100 → Top50 |
| Features in h5 | `generate.py` | Add columns (sector, PE, market cap) |
| Time splits | `conf_vn_combined_kdd_ver.yaml` | Train/valid/test periods |
| Data frequency | h5 file | Daily → weekly aggregation |

### Backtest Config (Step 4)

| What | Where | What to change |
|------|-------|---------------|
| ML model | YAML config | LightGBM → XGBoost, linear, neural net |
| Model hyperparams | YAML config | `max_depth`, `num_leaves`, `learning_rate` |
| Portfolio construction | YAML config | `topk` (10→20→50), long-only vs long-short |
| Transaction costs | YAML config | `limit_threshold=0.07`, cost rates |
| Benchmark | YAML config | Equal-weight, VNINDEX, etc. |

### Regulator (Step 2 Gatekeeper)

| What | Where | What to change |
|------|-------|---------------|
| Duplication threshold | `factor_regulator.py:17` | Default 8 nodes — increase = allow more overlap |
| Complexity threshold | `factor_regulator.py:137-140` | `0.693` → higher = allow more constants/variables |
| Alpha zoo seed | `factor_zoo_path` CSV | Pre-load known factors to block from the start |

### Operator Library (Step 3)

| What | Where | What to change |
|------|-------|---------------|
| Available functions | `function_lib.py` | Add new operators (e.g., `VWAP`, `OBV`, `ATR`) |
| Function behavior | `function_lib.py` | Change rolling defaults, min_periods |
| Parser rules | `expr_parser.py` | Support new syntax |

### Loop Control

| What | Where | What to change |
|------|-------|---------------|
| Number of loops | `conf.py` → `evolving_n` | Default 5 → 50, 100 |
| Factors per loop | Prompt template | LLM asked for 2-3, could be 1 or 5 |
| SOTA replacement | `feedback.py` | LLM decision → deterministic metric-based rule |

---

## Highest-Impact Changes (No LLM Needed)

1. **Backtest config** — topk, costs, time splits directly affect AR/IR/MDD
2. **Operator library** — adding domain-specific functions gives LLM better building blocks
3. **Regulator thresholds** — loosening allows more exploration, tightening forces more novelty
4. **SOTA decision** — switching from LLM judgment to metric-based rule removes randomness

## Highest-Risk LLM Dependencies

1. **Hypothesis quality** — garbage hypothesis → garbage factor, no recovery path
2. **Expression creativity** — LLM can get stuck in one "family" of ideas
3. **Replace decision** — LLM might reject a good factor or keep a bad one

---

## Run History & Model Configs

| Run | CHAT_MODEL | REASONING_MODEL | Loops | Notes |
|-----|-----------|----------------|-------|-------|
| **run2** | o3-mini | o3-mini | **50 (full!)** | Only run to complete all 50 loops |
| run3 | o3-mini | o3-mini | 5 | |
| run4 | gpt-5.2 | gpt-5.2 | 18 | Best pre-bugfix run |
| run5-6 | o3-mini | o3-mini | 0-4 | Crashed: API hang + token truncation |
| run7-8 | o4-mini | o4-mini | 3 | Crashed: TS_CORR bug + missing $ prefix |
| run9 | o4-mini | o4-mini | 3+ | After all bugfixes, ran smooth |
| run10 | gpt-5.2 | gpt-5.2 | 3+ | Smooth but poor results |
| run_evo1 | gpt-5.2 | gpt-5.2 | 10+ | Evo-enhanced, Loop 4 beat SOTA IR |

### Best Results

| Run | Best Loop | AR | IR | MDD | IC |
|-----|-----------|----|----|-----|-----|
| **SOTA baseline** | — | +19.6% | 0.856 | -22.1% | 0.014 |
| **run_evo1 Loop 4** | 4 | +16.9% | **1.061** | **-19.5%** | **0.015** |

Winning expression: `ZSCORE((DELAY($close, 1) / (DELAY($close, 273) + 1e-8) - 1) - (DELAY($close, 1) / (DELAY($close, 21) + 1e-8) - 1))`
Meaning: **12-month momentum minus 1-month momentum, cross-sectionally z-scored**

---

## Evo Enhancement Architecture

Standard AlphaAgent + 5 prompt-level improvements borrowed from AlphaAgentEvo (ICLR 2026):

| Feature | Standard | Evo-Enhanced |
|---------|----------|-------------|
| Starting point | Vague text direction | **Seed factors** from previous best runs |
| Feedback | Text comparison to SOTA | **5-dimension scores** (tool-use, consistency, exploration, performance, streak) |
| Duplication | Hard AST reject → infinite retry | **Soft diversity guidance** (LLM clusters saturated areas) |
| History | Basic hypothesis trail | **Streak tracking** + strategic suggestions |
| Factor construction | No awareness of past attempts | **Expression carry-forward** (sees recent expressions) |

```
run_evo.py  →  sets QLIB_FACTOR_* env vars  →  AlphaAgentLoop uses import_class()
                                                    ↓
                                        EvoHypothesisGen.gen()
                                          - seed factors from JSON
                                          - diversity report from LLM (after 3+ rounds)
                                                    ↓
                                        EvoFactorConstructor.convert()
                                          - diversity hint (recent expressions list)
                                          - existing regulator unchanged
                                                    ↓
                                        (unchanged: coder, runner)
                                                    ↓
                                        EvoFeedback.generate_feedback()
                                          - 5-dimension scores
                                          - streak tracking
                                          - strategic suggestion
                                                    ↓
                                        trace.hist.append(...)  →  next round sees scores
```

---

## Key Files Quick Reference

| File | Purpose |
|------|---------|
| `run_mine.sh` | Standard entry point |
| `run_evo.py` | Evo-enhanced entry point |
| `.env` | Model config |
| `scenarios/qlib/proposal/factor_proposal.py` | Idea Agent + Factor Agent |
| `scenarios/qlib/developer/feedback.py` | Eval Agent |
| `scenarios/qlib/regulator/factor_regulator.py` | 3-gate originality + complexity check |
| `components/coder/factor_coder/factor_ast.py` | AST parser + subtree isomorphism |
| `components/coder/factor_coder/expr_parser.py` | Expression → Python parser |
| `components/coder/factor_coder/function_lib.py` | 60+ operators |
| `components/coder/factor_coder/template.jinjia2` | Expression → executable script |
| `components/workflow/alphaagent_loop.py` | Main 5-step loop |
| `oai/llm_utils.py` | LLM backend |
| `oai/llm_conf.py` | LLM defaults |
| `Bugfix_Report_20260218.md` | 5 critical fixes documented |
| `Session_Handover.md` | Full session knowledge transfer |
