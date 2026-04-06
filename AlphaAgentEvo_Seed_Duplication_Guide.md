# AlphaAgentEvo — Seed Duplication Guide

## Objective

Duplicate the paper's 300 training seeds for Vietnam market. The paper (AlphaAgentEvo) uses 300 expert-curated seed factors with specific architectural patterns that are critical for RL training. This guide explains what data we need, what seeds we can duplicate directly, and how to fill the gaps.

---

## 1. Current State

### What we have now
- **PuLam's 193 VN seeds** (`vn_base_factors.jsonl`) — mostly simple `RANK(signal)` patterns
- **Data**: `$open, $close, $high, $low, $volume, $return, $net_foreign_val, $net_foreign_vol`

### What the paper has
- **300 training seeds** with 3-layer conditional architecture
- **41 variables** including benchmark, industry, chip distribution, money flow by lot size
- **62 unique operators**

### Gap Analysis

| Paper's seeds | Count | Can we duplicate? | What's needed |
|---------------|-------|-------------------|---------------|
| Use only OHLCV + return | **108** | YES — ready now | Nothing |
| Need `$amount` | **2** | YES — derive as `$volume * $close` | Trivial |
| Need VNINDEX benchmark | **46** | YES — add 2 columns | `$bench_close, $bench_return` |
| Need industry label | **47** | YES — add 1 column | `$industry` (static per stock) |
| Need $net_mf → swap to $net_foreign | **68** | YES — variable swap | Already have the data |
| Need missing operators | **53** | YES — implement in function_lib | SLOPE, ZIGZAG, ATR |
| Need chip distribution | **30** | NO — skip, replace with VN-specific | See Section 5 |

**Result: 270/300 (90%) duplicated. 30 replaced with VN-specific seeds.**

---

## 2. Data Additions Required

### 2.1 VNINDEX Benchmark Data (unlocks 46 seeds)

Add two columns to `daily_pv.h5`:

| Column | Description | Source | Example |
|--------|-------------|--------|---------|
| `$bench_close` | VNINDEX closing price | VCI, SSI, or any VN data provider | 1245.67 |
| `$bench_return` | VNINDEX daily return | Compute: `$bench_close / DELAY($bench_close, 1) - 1` | 0.0123 |

These are **market-wide values** — same value for all stocks on the same date.

**Why needed**: 46 seeds use benchmark conditions like:
```
IF ($bench_return < 0) && ($return > 0):    ← "stock resists market drop"
    RANK(signal)
ELSE: nan
```

### 2.2 Industry Label (unlocks 47 seeds)

Add one column to `daily_pv.h5`:

| Column | Description | Source | Example |
|--------|-------------|--------|---------|
| `$industry` | HOSE sector classification | HOSE website, VCI, SSI | "Banking" |

This is a **static label per stock** — does not change daily. Just a lookup table:

```
VNM  → Food_Beverage
VCB  → Banking
VHM  → Real_Estate
HPG  → Steel
FPT  → Technology
MWG  → Retail
VIC  → Real_Estate
...
```

Approximately 15-20 sectors for ~195 stocks.

**Why needed**: 47 seeds use `INDUSTRY_NEUTRALIZE(signal, $industry)` which:
1. Groups stocks by sector
2. Subtracts the sector mean from each stock's signal
3. Result = sector-relative signal (removes sector-wide effects)

Without `$industry`, the RL model cannot learn sector-relative thinking — a key pattern in 16% of seeds.

### 2.3 Derive $amount (unlocks 2 seeds)

```python
$amount = $volume * $close
```

Add as a column or compute on-the-fly in the expression manager.

---

## 3. Operator Implementations Required (unlocks 53 seeds)

These operators exist in the paper's seeds but are missing from our `function_lib.py`:

| Operator | Seeds using it | Implementation notes |
|----------|---------------|---------------------|
| `SLOPE(var, window)` | 17 | Linear regression slope over window. `= REGBETA(var, SEQUENCE(window), window)` |
| `ZIGZAG_TOP(var, n)` | 17 | Price of nth most recent zigzag peak. Needs zigzag detection algorithm |
| `ZIGZAG_BOTTOM(var, n)` | 18 | Price of nth most recent zigzag trough |
| `ZIGZAG_TOP_DAYS(var, n)` | 6 | Days since nth zigzag peak |
| `ZIGZAG_BOTTOM_DAYS(var, n)` | 5 | Days since nth zigzag trough |
| `ATR(high, low, close, window)` | 4 | Average True Range = `TS_MEAN(MAX(high-low, ABS(high-DELAY(close,1)), ABS(low-DELAY(close,1))), window)` |
| `BARSLAST(condition)` | 2 | Days since condition was last true |
| `R_SQUARE(var, window)` | 2 | R² of linear regression. Can skip (only 2 seeds) |
| `CCI(high, low, close, window)` | 1 | Commodity Channel Index. Can skip (only 1 seed) |

**Priority**: SLOPE (17 seeds), ZIGZAG family (18 seeds), ATR (4 seeds). These three cover 39 of the 53.

**SLOPE shortcut**: If REGBETA and SEQUENCE exist, SLOPE can be defined as:
```python
def SLOPE(var, window):
    return REGBETA(var, SEQUENCE(window), window)
```

---

## 4. Variable Swap: $net_mf → $net_foreign (68 seeds)

The paper uses China's money flow data (`$net_mf_amount`, `$net_mf_vol`, `$buy_elg_vol`, `$sell_sm_vol`, etc.). Vietnam doesn't have lot-size breakdown, but we have aggregate foreign flow.

### Swap rules

| Paper variable | VN replacement | Rationale |
|----------------|---------------|-----------|
| `$net_mf_amount` | `$net_foreign_val` | Net institutional flow (value) |
| `$net_mf_vol` | `$net_foreign_vol` | Net institutional flow (volume) |
| `$buy_elg_amount` | `MAX($net_foreign_val, 0)` | Foreign buying (positive flow) |
| `$sell_elg_amount` | `ABS(MIN($net_foreign_val, 0))` | Foreign selling (negative flow) |
| `$buy_elg_vol` | `MAX($net_foreign_vol, 0)` | Foreign buy volume |
| `$sell_elg_vol` | `ABS(MIN($net_foreign_vol, 0))` | Foreign sell volume |
| `$buy_sm_vol - $sell_sm_vol` | `$net_foreign_vol` | Net flow (simplified) |
| `$buy_lg_amount` | `MAX($net_foreign_val, 0)` | Same as elg (no size breakdown) |

### Rationale
In Vietnam, **foreign investors are the smart money**. The paper separates big orders (informed) from small orders (retail). In VN, this maps to foreign (informed) vs domestic (retail). The aggregate foreign flow captures the same concept.

### Example transformation

```
Paper seed:
  IF (TS_SUM($net_mf_amount, 5) > 0) && ($return > 0) && ($amount > PERCENTILE($amount, 0.3)):
      RANK(INDUSTRY_NEUTRALIZE(TS_SUM($net_mf_amount, 5) / (ATR + ε), $industry))
  ELSE: nan

VN seed:
  IF (TS_SUM($net_foreign_val, 5) > 0) && ($return > 0) && ($amount > PERCENTILE($amount, 0.3)):
      RANK(INDUSTRY_NEUTRALIZE(TS_SUM($net_foreign_val, 5) / (ATR + ε), $industry))
  ELSE: nan
```

Almost identical — just the variable name changes.

---

## 5. Replacing 30 Chip Distribution Seeds

The paper uses China-specific chip distribution data (`$cost_5pct`, `$cost_50pct`, `$cost_95pct`, `$weight_avg`, `$winner_rate`, `$chip_conct_90`). We don't have this for Vietnam. **Skip these 30 seeds** and replace with VN-specific seeds.

### 30 replacement seeds using `$net_foreign_val` + conditional architecture

Create seeds that follow the paper's 3-layer pattern but use Vietnam's unique data:

**Template A — Foreign flow regime filtering (10 seeds)**
```
IF (TS_SUM($net_foreign_val, {W}) > 0) && (price_condition) && (liquidity_filter):
    RANK(INDUSTRY_NEUTRALIZE(foreign_signal, $industry))
ELSE: nan

Vary W = 3, 5, 10, 20
Vary price_condition = momentum, breakout, mean_reversion
```

**Template B — Foreign flow smart money detection (10 seeds)**
```
IF ($net_foreign_val > {K} * TS_MEAN($net_foreign_val, 20)) && ($return condition):
    RANK(signal)
ELSE: nan

Idea: foreign buying surge (>1.5x, >2x average) as trigger
Vary K = 1.5, 2.0, 3.0
Combine with momentum / mean-reversion / breakout signals
```

**Template C — Foreign flow divergence (10 seeds)**
```
IF ($bench_return < 0) && ($net_foreign_val > 0) && (TS_SUM($net_foreign_val, 5) > 0):
    RANK($return - $bench_return)
ELSE: nan

Idea: foreigners buying while market drops = strong conviction
Vary windows and add volatility / volume conditions
```

---

## 6. Paper's Seed Architecture — What to Match

### The Universal Pattern (71% of paper's seeds)

```
IF (quality_filter && direction_filter && signal_trigger):
    RANK(INDUSTRY_NEUTRALIZE(alpha_signal, $industry))
ELSE:
    nan
```

### Three condition layers

| Layer | Purpose | Examples |
|-------|---------|---------|
| **Quality filter** | Remove untradeable stocks | `$amount > PERCENTILE($amount, 0.3)`, `$volume > TS_MEAN($volume, 20)` |
| **Direction filter** | Only trade when environment supports signal | `$return > 0`, `TS_PCTCHANGE($close, 10) > 0`, `$bench_return < 0` |
| **Signal trigger** | The specific alpha event | `$close > TS_MAX(DELAY($close,1), 20)`, `TS_SUM($net_foreign_val, 5) > 0` |

### Condition complexity distribution (match this)

| Sub-conditions | Paper % | Target |
|---------------|---------|--------|
| 1 condition | 13% | ~40 seeds |
| 2 conditions | 54% | ~160 seeds |
| 3 conditions | 31% | ~90 seeds |
| 4 conditions | 2% | ~10 seeds |

### ELSE branch distribution (match this)

| ELSE value | Paper % | Target |
|------------|---------|--------|
| `nan` (no position) | 71% | ~210 seeds |
| Negative/flipped signal | 6% | ~20 seeds |
| Different calculation | 23% | ~70 seeds |

### Non-conditional seeds (29% of paper)

Also include ~86 non-conditional seeds. These use **soft conditioning** via multiplication:

```
signal_A * SIGN(signal_B) * magnitude_C
```

This is equivalent to `IF (signal_B > 0) ? signal_A * magnitude_C : -signal_A * magnitude_C` but continuous.

### IR distribution (match this)

| IR range | Paper % | Meaning |
|----------|---------|---------|
| IR < -1.0 | 40% | Very hard seeds |
| -1.0 < IR < 0 | 42% | Hard seeds |
| IR > 0 | 18% | Easy seeds |
| **Mean IR** | **-0.93** | Seeds are intentionally difficult |

**Important**: Seeds should be mostly negative IR. This forces the model to learn deep transformations, not trivial tweaks.

---

## 7. Step-by-Step Implementation Plan

### Step 1: Data preparation
- [ ] Add `$bench_close` and `$bench_return` (VNINDEX) to `daily_pv.h5`
- [ ] Add `$industry` column (HOSE sector labels, ~15-20 sectors)
- [ ] Add `$amount = $volume * $close` column
- [ ] Verify: all 8+3 = 11 variables present in data

### Step 2: Operator implementation
- [ ] Implement `SLOPE(var, window)` in `function_lib.py`
- [ ] Implement `ZIGZAG_TOP/BOTTOM(var, n)` and `ZIGZAG_TOP_DAYS/BOTTOM_DAYS(var, n)`
- [ ] Implement `ATR(high, low, close, window)`
- [ ] Implement `BARSLAST(condition)`
- [ ] Implement `INDUSTRY_NEUTRALIZE(signal, $industry)` or `IND_NEUTRALIZE`
- [ ] Implement `PERCENTILE(var, pct)` (cross-sectional percentile)
- [ ] Implement `SUMIF(var, window, condition)`
- [ ] Test all new operators on VN data

### Step 3: Seed conversion (270 seeds)
- [ ] Take paper's 300 seeds from `train_v2.jsonl`
- [ ] Remove 30 chip-distribution seeds
- [ ] Swap `$net_mf_amount` → `$net_foreign_val` in all expressions
- [ ] Swap `$net_mf_vol` → `$net_foreign_vol`
- [ ] Swap `$buy_elg_*` → `MAX($net_foreign_val, 0)` / `MAX($net_foreign_vol, 0)`
- [ ] Swap `$sell_elg_*` → `ABS(MIN($net_foreign_val, 0))` / `ABS(MIN($net_foreign_vol, 0))`
- [ ] Swap `$buy_sm_*` / `$sell_sm_*` similarly
- [ ] Keep `$industry`, `$bench_return`, `$bench_close` as-is (now in data)
- [ ] Validate all 270 expressions parse correctly

### Step 4: Create 30 VN-specific replacement seeds
- [ ] 10 seeds: Foreign flow regime filtering (Template A)
- [ ] 10 seeds: Foreign flow smart money detection (Template B)
- [ ] 10 seeds: Foreign flow divergence (Template C)
- [ ] All should follow paper's 3-layer conditional architecture
- [ ] All should have ELSE: nan

### Step 5: Evaluate all 300 seeds on VN backtest
- [ ] Run each seed through backtest API
- [ ] Record IR for each
- [ ] Verify IR distribution: mean should be negative (ideally around -0.5 to -1.0)
- [ ] If too many IR > 0, seeds are too easy — model won't learn deep transformations
- [ ] Split: 250 train / 25 val / 25 test (or adjust ratio as needed)

### Step 6: Save final dataset
- [ ] Save as `vn_train_v1.parquet` with columns: `seed_name`, `seed_expr`, `seed_ir`, `prompt`
- [ ] Save val and test splits similarly
- [ ] Backup `vn_base_factors.jsonl` as `vn_base_factors_original_193.jsonl`

---

## 8. Verification Checklist

Before starting RL training, verify:

- [ ] All 300 seed expressions parse without errors
- [ ] All 300 seeds execute successfully on VN backtest API
- [ ] IR distribution is mostly negative (mean < -0.5)
- [ ] ~70% of seeds are conditional (IF/THEN/ELSE)
- [ ] ~85% of conditional seeds have 2-3 sub-conditions
- [ ] ~70% of conditional seeds have ELSE = nan
- [ ] Unique operators >= 40
- [ ] Unique variables >= 10
- [ ] No seed returns all-nan (completely empty factor)
- [ ] No seed returns constant value for all stocks

---

## 9. Files Reference

| File | Location | Description |
|------|----------|-------------|
| Paper's original seeds | `AlphaAgentEvo/factor_evolution/base_factors/train_v2.jsonl` | 300 China seeds |
| Paper's Alpha158 | `AlphaAgentEvo/factor_evolution/base_factors/alpha158.jsonl` | 160 Qlib factors |
| PuLam's current seeds | `archive/runtime/research/factor_evolution/base_factors/vn_base_factors.jsonl` | 193 VN seeds |
| AlphaAgent run seeds | `archive/runtime/research/factor_evolution/base_factors/vn_alphaagent_seeds.jsonl` | 944 from GPT runs |
| Claude run seeds | `archive/runtime/research/factor_evolution/base_factors/vn_claude3_seeds.jsonl` | 179 from Claude run |
| New combined 300 | To be created: `vn_base_factors_v2_300.jsonl` | Final 300 VN seeds |
