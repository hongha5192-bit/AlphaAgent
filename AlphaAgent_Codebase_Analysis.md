# AlphaAgent Codebase Analysis

**Repo**: `/Users/hanguyen/AlphaAgent/`
**Origin**: Fork of [RD-Agent](https://github.com/microsoft/RD-Agent) (Microsoft), adapted for the KDD'25 paper
**Backtesting**: [Qlib](https://github.com/microsoft/qlib) (Microsoft's quant platform)
**LLM Backend**: OpenAI-compatible API (GPT-3.5-turbo default, supports reasoning models)

---

## 1. Paper → Code Mapping

| Paper Concept | Code Location | Class/Function |
|---|---|---|
| **Idea Agent** | `scenarios/qlib/proposal/factor_proposal.py` | `AlphaAgentHypothesisGen` |
| **Factor Agent** | `scenarios/qlib/proposal/factor_proposal.py` | `AlphaAgentHypothesis2FactorExpression` |
| **Eval Agent** | `scenarios/qlib/developer/feedback.py` | `AlphaAgentQlibFactorHypothesisExperiment2Feedback` |
| **AST Originality** | `components/coder/factor_coder/factor_ast.py` | `find_largest_common_subtree()`, `match_alphazoo()` |
| **Complexity Control** | `scenarios/qlib/regulator/factor_regulator.py` | `FactorRegulator.is_expression_acceptable()` |
| **Hypothesis Alignment** | `scenarios/qlib/prompts_alphaagent.yaml` | LLM prompt constraints |
| **Operator Library O** | `components/coder/factor_coder/function_lib.py` | 60+ functions |
| **Expression Parser G** | `components/coder/factor_coder/expr_parser.py` | `parse_expression()` |
| **Closed-loop Framework** | `components/workflow/alphaagent_loop.py` | `AlphaAgentLoop` |

---

## 2. Main Loop (`AlphaAgentLoop`)

Located in `components/workflow/alphaagent_loop.py`. Five sequential steps per iteration:

```
factor_propose ──→ factor_construct ──→ factor_calculate ──→ factor_backtest ──→ feedback
   (Idea Agent)     (Factor Agent)       (Code Gen/Debug)     (Qlib Backtest)    (Eval Agent)
```

### Step 1: `factor_propose` — Idea Agent
- Class: `AlphaAgentHypothesisGen`
- Input: Previous trace (hypothesis + feedback history), or initial `potential_direction` from user
- Output: `AlphaAgentHypothesis` with 5 fields:
  - `hypothesis`: The market hypothesis text
  - `concise_observation`: Data/market observation
  - `concise_knowledge`: Transferable financial knowledge
  - `concise_justification`: Theoretical justification
  - `concise_specification`: Scope, constraints, testability
- Uses `REASONING_MODEL` (e.g., o3-mini) for generation

### Step 2: `factor_construct` — Factor Agent
- Class: `AlphaAgentHypothesis2FactorExpression`
- Input: Hypothesis + trace
- Output: `QlibFactorExperiment` containing 2-3 `FactorTask` objects
- Each `FactorTask` has: `factor_name`, `factor_description`, `factor_formulation`, `factor_expression`, `variables`
- **Originality loop**: After LLM generates expressions, `FactorRegulator` checks each:
  1. Parse the expression into AST
  2. Match against alpha zoo via subtree isomorphism
  3. Check complexity constraints (free-arg ratio, unique-var ratio)
  4. If rejected → feed duplication info back to LLM → regenerate

### Step 3: `factor_calculate` — Code Generation
- Class: `QlibFactorParser` (wraps `FactorParsingStrategy`)
- First attempt: Renders expression directly into code template (no LLM needed)
- On error: LLM rewrites the expression based on error feedback
- Expression parsed by `expr_parser.py` → converts to pandas/numpy code
- Executed as subprocess → outputs `result.h5` (factor values DataFrame)

### Step 4: `factor_backtest` — Backtesting
- Class: `QlibFactorRunner`
- Combines new factors with SOTA base factors
- Feeds combined factor DataFrame to Qlib's LightGBM pipeline
- Supports local execution (`USE_LOCAL=True`) or Docker
- Returns metrics: IC, ICIR, AR, IR, MDD

### Step 5: `feedback` — Eval Agent
- Class: `AlphaAgentQlibFactorHypothesisExperiment2Feedback`
- Compares current results vs SOTA on key metrics
- LLM generates structured feedback:
  - `observations`: What happened
  - `hypothesis_evaluation`: Did hypothesis hold?
  - `new_hypothesis`: Suggested next direction
  - `reason`: Reasoning
  - `decision`: Replace SOTA? (yes/no)
- Feedback appended to `Trace.hist` for next iteration

---

## 3. Core Abstractions (from `core/`)

### `Hypothesis` → `AlphaAgentHypothesis`
```
core/proposal.py:Hypothesis
  └── scenarios/qlib/proposal/factor_proposal.py:AlphaAgentHypothesis
      (adds concise_specification field)
```

### `Experiment` → `QlibFactorExperiment`
```
core/experiment.py:Experiment[Task, Workspace, SubWorkspace]
  └── components/coder/factor_coder/factor.py:FactorExperiment
      └── scenarios/qlib/experiment/factor_experiment.py:QlibFactorExperiment
```

### `Trace`
- Maintains full history: `list[tuple[Hypothesis, Experiment, HypothesisFeedback]]`
- Tracks SOTA via `get_sota_hypothesis_and_experiment()`

### `Scenario` → `QlibAlphaAgentScenario`
- Provides background, source data description, interface, output format
- Fed into LLM prompts as context

---

## 4. AST-Based Originality Enforcement

### File: `components/coder/factor_coder/factor_ast.py`

**AST Node Types:**
- `VarNode` — Variables like `$close`, `$volume`
- `NumberNode` — Numeric constants like `14`, `1e-8`
- `FunctionNode` — Operators like `TS_MIN(...)`, `RANK(...)`
- `BinaryOpNode` — Arithmetic/logical ops: `+`, `-`, `*`, `/`, `>`, `&&`
- `ConditionalNode` — Ternary: `(C) ? (A) : (B)`

**Key Functions:**
- `parse_expression(text)` → Parses expression string into AST tree
- `find_largest_common_subtree(root1, root2)` → Pairwise subtree isomorphism (handles commutative ops)
- `match_alphazoo(expr, factor_df)` → Finds max common subtree size against alpha zoo CSV
- `count_free_args(expr)` → Counts numeric constants (parameter count PC)
- `count_unique_vars(expr)` → Counts unique `$`-prefixed variables
- `count_all_nodes(expr)` → Total AST node count (symbolic length SL)

**Similarity Metric (Eq. 5 in paper):**
```python
s(fi, fj) = max over subtree pairs { |t| : t_i ≅ t_j }
```
Implemented via brute-force enumeration of all subtree pairs.

---

## 5. Complexity Control (FactorRegulator)

### File: `scenarios/qlib/regulator/factor_regulator.py`

**`is_expression_acceptable(eval_dict)` checks 3 conditions:**

1. **Duplication threshold**: `duplicated_subtree_size <= threshold` (default 8 nodes)
2. **Free-arg ratio**: `-log(1 - num_free_args/num_all_nodes) < 0.693` → ratio < 50%
3. **Unique-var ratio**: `-log(1 - num_unique_vars/num_all_nodes) < 0.693` → ratio < 50%

The `-log(1-x)` transformation penalizes higher ratios increasingly (maps to paper's R_g regularization).

**Workflow in `AlphaAgentHypothesis2FactorExpression.convert()`:**
1. LLM generates factor expressions
2. For each expression:
   - Check parsability
   - Evaluate against alpha zoo
   - If unacceptable → build `expression_duplication` prompt → re-query LLM
3. Loop until all expressions pass or max attempts reached
4. Add accepted factors to regulator's internal zoo

---

## 6. Operator Library (Function Library O)

### File: `components/coder/factor_coder/function_lib.py`

**Cross-sectional (groupby datetime):**
`RANK`, `ZSCORE`, `MEAN`, `STD`, `SKEW`, `KURT`, `MAX`, `MIN`, `MEDIAN`, `SCALE`

**Time-series (groupby instrument, rolling):**
`DELTA`, `DELAY`, `TS_MEAN`, `TS_SUM`, `TS_RANK`, `TS_MIN`, `TS_MAX`, `TS_ARGMAX`, `TS_ARGMIN`, `TS_STD`, `TS_VAR`, `TS_MEDIAN`, `TS_ZSCORE`, `TS_MAD`, `TS_QUANTILE`, `TS_PCTCHANGE`, `TS_CORR`, `TS_COVARIANCE`

**Moving averages:**
`SMA`, `EMA`, `WMA`, `DECAYLINEAR`

**Math:**
`ABS`, `SIGN`, `LOG`, `EXP`, `SQRT`, `POW`, `INV`, `FLOOR`, `ADD`, `SUBTRACT`, `MULTIPLY`, `DIVIDE`

**Conditional/logical:**
`COUNT`, `SUMIF`, `FILTER`, `AND`, `OR`

**Regression:**
`REGBETA`, `REGRESI`, `SEQUENCE`

**Technical indicators:**
`RSI`, `MACD`, `BB_UPPER`, `BB_MIDDLE`, `BB_LOWER`

**Special:**
`HIGHDAY`, `LOWDAY`, `SUMAC`, `PROD`, `PERCENTILE`

All functions use a `@datatype_adapter` decorator that auto-converts between numpy arrays and DataFrames. Time-series functions operate per-instrument via `.groupby('instrument').transform()`.

---

## 7. Expression Parser

### File: `components/coder/factor_coder/expr_parser.py`

Converts symbolic factor expressions into executable Python code:

```
Input:  "RANK(DELTA($close, 1) - DELTA($open, 1)) / (1e-8 + 1)"
Output: "RANK(SUBTRACT(DELTA(close,1),DELTA(open,1)))/(1e-8+1)"
```

**Key transformations:**
- `$close` → `close` (strip dollar sign)
- `A + B` (both DataFrames) → `ADD(A, B)` (uses numpy for alignment)
- `A - B` → `SUBTRACT(A, B)`
- `A * B` → `MULTIPLY(A, B)`
- `A / B` → `DIVIDE(A, B)`
- `C1 && C2` → `AND(C1, C2)`
- `C1 || C2` → `OR(C1, C2)`
- `C ? A : B` → `pd.Series(np.where(C, A, B), index=(C).index)`
- Number operands preserved as-is (e.g., `A + 1` stays `A+1`)

Uses pyparsing with packrat caching for performance. Recursion limit set to 5000.

---

## 8. Configuration & Entry Points

### CLI Entry
```bash
alphaagent mine --potential_direction "your hypothesis"   # Main mining loop
alphaagent backtest --factor_path "factors.csv"           # Backtest existing factors
alphaagent ui --port 19899 --log_dir log/                 # Streamlit log viewer
```

### Environment Variables (`.env` file)
```
OPENAI_API_KEY=...
OPENAI_BASE_URL=...
REASONING_MODEL=o3-mini          # For Idea Agent & Factor Agent
CHAT_MODEL=gpt-3.5-turbo        # For debugging & feedback
USE_LOCAL=True                   # Local vs Docker backtesting
```

### Config Chain
```
AlphaAgentFactorBasePropSetting (conf.py)
  ├── scen: QlibAlphaAgentScenario
  ├── hypothesis_gen: AlphaAgentHypothesisGen
  ├── hypothesis2experiment: AlphaAgentHypothesis2FactorExpression
  ├── coder: QlibFactorParser
  ├── runner: QlibFactorRunner
  ├── summarizer: AlphaAgentQlibFactorHypothesisExperiment2Feedback
  └── evolving_n: 5
```

### Backtest Config
- Template: `scenarios/qlib/experiment/factor_template/conf_cn_combined_kdd_ver.yaml`
- Data periods defined in Table 1 of paper
- LightGBM with max_depth=4, top-k dropout strategy

---

## 9. Data Pipeline

```
baostock (CN) / Yahoo Finance (US)
  ↓ prepare_cn_data.py
~/.qlib/qlib_data/cn_data/ (Qlib binary format)
  ↓ QlibFactorRunner.process_factor_data()
OHLCV DataFrame (datetime × instrument multi-index)
  ↓ expr_parser + function_lib
Factor values DataFrame
  ↓ combined_factors_df.pkl
Qlib backtest (LightGBM → top-k strategy)
  ↓ mlflow results
Metrics: IC, ICIR, AR, IR, MDD
```

---

## 10. File Structure Summary

```
AlphaAgent/
├── alphaagent/
│   ├── core/                          # Abstract base classes
│   │   ├── proposal.py                # Hypothesis, Trace, HypothesisGen
│   │   ├── experiment.py              # Task, Workspace, Experiment
│   │   ├── evaluation.py              # Evaluator, Feedback
│   │   ├── developer.py               # Developer base
│   │   ├── scenario.py                # Scenario base
│   │   ├── evolving_agent.py          # RAGEvoAgent (multi-step evolution)
│   │   ├── evolving_framework.py      # EvolvingStrategy, RAGStrategy
│   │   └── conf.py                    # RDAgentSettings (pydantic)
│   │
│   ├── components/
│   │   ├── workflow/
│   │   │   ├── alphaagent_loop.py     # AlphaAgentLoop (main loop)
│   │   │   └── conf.py               # BaseFacSetting
│   │   ├── coder/
│   │   │   ├── factor_coder/
│   │   │   │   ├── factor_ast.py      # AST nodes, subtree matching
│   │   │   │   ├── expr_parser.py     # Expression → Python code
│   │   │   │   ├── function_lib.py    # 60+ operator functions
│   │   │   │   ├── factor.py          # FactorTask, FactorFBWorkspace
│   │   │   │   ├── evolving_strategy.py # FactorParsingStrategy
│   │   │   │   ├── config.py          # FactorCoSTEERSettings
│   │   │   │   └── prompts_alphaagent.yaml
│   │   │   └── CoSTEER/              # Base evolving strategy
│   │   └── proposal/                  # Base proposal classes
│   │
│   ├── scenarios/qlib/
│   │   ├── proposal/
│   │   │   ├── factor_proposal.py     # AlphaAgentHypothesisGen, AlphaAgentHypothesis2FactorExpression
│   │   │   └── prompts_alphaagent.yaml # Hypothesis generation prompts
│   │   ├── developer/
│   │   │   ├── factor_coder.py        # QlibFactorParser alias
│   │   │   ├── factor_runner.py       # QlibFactorRunner (backtest execution)
│   │   │   └── feedback.py            # AlphaAgentQlibFactorHypothesisExperiment2Feedback
│   │   ├── regulator/
│   │   │   └── factor_regulator.py    # FactorRegulator (originality + complexity)
│   │   ├── experiment/
│   │   │   ├── factor_experiment.py   # QlibFactorExperiment, QlibAlphaAgentScenario
│   │   │   └── factor_template/       # Qlib YAML configs
│   │   └── prompts_alphaagent.yaml    # Factor construction & feedback prompts
│   │
│   ├── app/
│   │   ├── cli.py                     # CLI entry (mine, backtest, ui)
│   │   └── qlib_rd_loop/
│   │       ├── conf.py                # ALPHA_AGENT_FACTOR_PROP_SETTING
│   │       ├── factor_mining.py       # Main mining entry point
│   │       └── factor_backtest.py     # Backtest-only entry point
│   │
│   ├── oai/
│   │   ├── llm_conf.py               # LLMSettings (API keys, models)
│   │   └── llm_utils.py              # APIBackend (OpenAI wrapper)
│   │
│   └── utils/                         # Workflow, env, agent utilities
│
├── prepare_cn_data.py                 # Chinese stock data downloader (baostock)
├── pyproject.toml                     # Package config
├── requirements.txt                   # Dependencies
└── Makefile                           # Dev commands
```
