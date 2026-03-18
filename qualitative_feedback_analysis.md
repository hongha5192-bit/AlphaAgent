# Qualitative Feedback Analysis: Does the LLM Learn?

**Date**: 2026-02-22
**Data**: AlphaAgent run18 (31 loops) + QuantaAlpha qa_run15 (54 loops) = 85 total feedback traces

---

## The Short Answer

**Yes, the LLM recognizes problems. No, it can't fix them.** There's a fundamental gap between *diagnosis* (excellent) and *execution* (broken).

---

## Part 1: Evidence of Problem Recognition

Both systems show the LLM is brutally honest and diagnostically sharp.

### AlphaAgent (31 loops, run18)

| Loop | IR | Diagnosis |
|------|------|-----------|
| 2 | -0.666 | "dynamic weights based on absolute z-score are overly sensitive to short-term volatility" |
| 6 | -0.627 | "binary decision and static window might be too rigid" |
| 10 | -0.464 | "current parameter settings may be causing either over-smoothing or overreaction" |
| 13 | -0.256 | "overcorrecting for noise, possibly leading to signal attenuation" |
| 16 | 0.002 | "over-adjust the momentum signal...amplified negative bias during high volatility" |
| 20 | -0.047 | "combined sensitivity from these dynamic elements may be introducing excessive noise" |
| 25 | -0.591 | "too reactive to noise or overfitting short-term volatility data" |

### QuantaAlpha (54 loops, qa_run15)

| Loop | IR | Diagnosis |
|------|------|-----------|
| 2 | 0.091 | "All three factors are pure price-momentum constructions and omit the core variable of interest" |
| 16 | -0.007 | "The proxies used do not faithfully capture the intended fund-flow components" |
| 25 | -0.053 | "binary regime switch too coarse...overweighting mean reversion in volatile regimes likely exacerbated losses" |
| 32 | 0.394 | "The two implemented factors only capture stock price momentum, not the original exposures" |
| 42 | -0.440 | "results outright refute the hypothesis — stocks in top decile of 5-day kurtosis did not mean-revert" |
| 49 | -0.038 | "only 2 of the 7 proposed signals were implemented" |

**The LLM never hallucinates success.** In all 85 loops across both systems, whenever a factor fails, the evaluation text explicitly says so.

---

## Part 2: Three Structural Failures That Prevent Learning

### Failure 1: "Stuck in a Rut" (AlphaAgent)

AlphaAgent's best factor was Loop 1 — simple 10D/20D momentum (IR=1.717). Every subsequent loop tried to "improve" it with adaptive logistic mappings, dual-volatility weighting, and asymmetry parameters.

| Metric | Result |
|---|---|
| Loops 2-31 | 30 attempts |
| Times any beat Loop 1 | **0** |
| Times LLM suggested returning to simple version | **0** |

The LLM's feedback from Loop 5 is nearly identical to Loop 25 — always "re-calibrate logistic parameters" and "try different smoothing windows." It never once suggests going back to the simple version that worked. It's stuck in a local optimum of *idea space*, endlessly tweaking parameters on a fundamentally worse approach.

**AlphaAgent fixated on "decoupled momentum with adaptive logistic asymmetry mapping" for 29 straight loops** and never pivoted to a fundamentally different factor type (mean-reversion, volume-based, value, liquidity, etc.).

### Failure 2: "Hypothesis-Implementation Gap" (QuantaAlpha)

QuantaAlpha's LLM proposes increasingly sophisticated concepts as rounds progress:

| Phase | Example Concepts | Implementable? |
|---|---|---|
| Early (Loops 1-10) | Volume surges + momentum | YES (OHLCV data) |
| Middle (Loops 15-30) | PMI surprise betas, EPS revisions, accrual quality | NO |
| Late (Loops 35-54) | Network centrality, ESG scores, satellite data | FANTASY |

The LLM correctly diagnoses "only 2 of 7 proposed signals were implemented" (Loop 49) but never draws the meta-conclusion: **"I keep proposing factors the system cannot build."** It escalates hypothesis complexity while the Factor Agent can only use 8 columns ($open, $close, $high, $low, $volume, $net_foreign_val, $net_foreign_vol, $return).

### Failure 3: Circular Suggestions

Both systems recycle the same fix categories across all loops:

| Fix Category | Times Proposed | Times It Worked |
|---|---|---|
| "Adaptive/dynamic weighting" | 25+ loops | Occasionally |
| "Shorten lookback windows" | 15+ loops | No clear improvement |
| "Exponential decay/EWMA" | 12+ loops | No clear improvement |
| "Cross-sectional z-score" | 10+ loops | No clear improvement |
| "Add missing signals" | 20+ loops | Cannot implement |

---

## Part 3: Local Diagnosis vs. Global Diagnosis

| Capability | AlphaAgent | QuantaAlpha | Assessment |
|---|---|---|---|
| **Identifies THIS loop failed** | YES (31/31) | YES (54/54) | Excellent |
| **Explains WHY it failed** | YES (plausible) | YES (plausible) | Good |
| **Proposes reasonable next step** | YES (locally) | YES (locally) | Decent |
| **Detects it's been stuck for 10+ loops** | **NO** | **NO** | **Missing** |
| **Knows which idea class works best** | **NO** | **NO** | **Missing** |
| **Returns to simpler proven approach** | **NO** | **NO** | **Missing** |
| **Recognizes data limitations** | **NO** | **NO** | **Missing** |

The LLM is an excellent **local critic** (evaluating one loop) but a terrible **global strategist** (steering the search across many loops).

---

## Part 4: Comparison — AlphaAgent vs QuantaAlpha Feedback Patterns

| Dimension | AlphaAgent | QuantaAlpha |
|---|---|---|
| **Idea diversity** | LOW — same "logistic momentum" theme for 30 loops | HIGHER — crossover/mutation forces topic shifts |
| **Self-awareness** | Never notices oscillation pattern | Never notices data limitation |
| **Core blind spot** | "Simple was best" — never revisits | "I can't build what I propose" — never simplifies |
| **Best mechanism** | None (sequential refinement is broken) | Crossover (top 4 are all crossovers) |
| **Meta-learning** | Zero — Loop 31 feedback ≈ Loop 3 feedback | Zero — Loop 54 feedback ≈ Loop 5 feedback |

---

## Part 5: Is Alpha Mining Just Random/Luck?

### Not entirely. Here's the nuanced answer:

1. **The first few loops aren't random** — they leverage the LLM's pre-trained knowledge of finance to propose sensible starting hypotheses (momentum, volume, regime-switching). This is better than purely random search.

2. **But the feedback-driven evolution IS effectively random** — after the first ~5 loops, subsequent performance shows no correlation with loop number, no trend, and no autocorrelation. The LLM *tries* to improve but the parameter tweaks are essentially random walks in a noisy landscape.

3. **Crossover provides real value** — in QuantaAlpha, the top 4 strategies are all crossovers. Recombining parts of two decent strategies is a more effective search strategy than the LLM's single-point refinements. This is the one mechanism that genuinely outperforms random.

4. **The honest takeaway**: The LLM's value is in the *initial hypothesis generation* (using financial knowledge to propose plausible factor families) and *honest evaluation* (never hallucinating success). But the iterative refinement loop adds negligible value beyond what you'd get from running 30 random factor hypotheses in parallel.

---

## Part 6: What Would Actually Fix This?

Based on the failure patterns observed:

1. **Diversity enforcement**: Force the LLM to explore fundamentally different factor families after N consecutive failures (e.g., if momentum fails 5x, mandate switching to mean-reversion or volume)

2. **Memory of what worked**: Maintain a ranked "hall of fame" of best factors and their properties, so the LLM can pattern-match toward successful approaches rather than endlessly refining failures

3. **Data-awareness**: Explicitly tell the LLM what columns/data are available and prohibit hypotheses requiring unavailable data (satellite, ESG, fundamental accounting, etc.)

4. **Simplicity bias**: Add a regularization that penalizes complexity — if a 2-variable factor beats a 7-variable factor, the system should prefer simpler approaches

5. **Stuck detection**: After K loops with no improvement over the current best, trigger a hard reset to a completely new hypothesis family

6. **Cross-pollination**: The best QuantaAlpha strategy (Loop 37, IR=1.108) was a crossover that blended momentum + mean-reversion + regime-adaptive weighting. More aggressive crossover between successful factors from DIFFERENT runs could be powerful.

---

## Raw Data Files

- AlphaAgent feedback: `/Users/hanguyen/AlphaAgent/run18_feedback_full.txt`
- QuantaAlpha feedback: Extracted from `QuantaAlpha-main/log/2026-02-22_04-10-57-522830/*/ef/feedback/*/*.pkl`
- Full tool output: see saved pkl extraction results
