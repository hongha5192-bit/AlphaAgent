# AlphaAgent: LLM-Driven Alpha Mining with Regularized Exploration to Counteract Alpha Decay

**Paper**: KDD '25 (August 3-7, 2025, Toronto, Canada)
**Authors**: Ziyi Tang, Zechuan Chen, Jiarui Yang, Jiayao Mai, Yongsen Zheng, Keze Wang*, Jinrui Chen, Liang Lin
**Affiliations**: Sun Yat-sen University, UNSW, NTU Singapore, CUHK Shenzhen
**Code**: https://github.com/RndmVariableQ/AlphaAgent

---

## Problem: Alpha Decay

- **Alpha factors** are quantifiable characteristics that predict asset returns
- **Alpha decay** = factors lose predictive power over time due to:
  1. **Overfitting** ("p-hacking") — spurious factors that backtest well but fail live
  2. **Factor crowding** — too many investors adopt similar strategies, eroding returns
- Traditional methods (Genetic Programming, RL) overfit to historical metrics
- Existing LLM approaches lack regularization against factor homogenization, leading to crowded signals

## Solution: AlphaAgent Framework

A closed-loop multi-agent system with **three specialized agents** and **three regularization mechanisms**.

### Three Agents

| Agent | Role |
|-------|------|
| **Idea Agent** | Generates market hypotheses by integrating human knowledge, research reports, and market insights. Produces structured hypotheses with: observations, knowledge, justification, specification |
| **Factor Agent** | Translates hypotheses into executable factor expressions using an operator library and ASTs. Applies complexity, novelty, and alignment constraints |
| **Eval Agent** | Backtests factors on historical data, evaluates predictive/return/risk metrics, feeds performance analysis back to the Idea Agent |

### Three Regularization Mechanisms

1. **Originality Enforcement** — AST-based similarity metric comparing new factors against an "alpha zoo" (e.g., Alpha101). Pairwise subtree isomorphism detects duplicates. Novel factors score low on similarity.

2. **Hypothesis Alignment** — LLM evaluates semantic consistency between:
   - Market hypothesis ↔ factor description (is it a valid implementation?)
   - Factor description ↔ mathematical expression (does code match description?)
   - Filters out factors where claimed logic doesn't match actual implementation

3. **Complexity Control** — Penalizes overly complex syntax trees and excessive free parameters via regularization term: `R_g(f,h) = α₁·SL(f) + α₂·PC(f) + α₃·ER(f,h)`
   - SL = symbolic length, PC = parameter count, ER = originality + alignment score

### Factor Generation via ASTs

- **Operator Library** `O`: standardized mathematical/financial operations (moving averages, rolling min/max, conditional checks)
- Factors are parsed into **Abstract Syntax Trees** for structured representation
- Enables systematic complexity measurement and originality comparison

## Optimization Objective

```
f* = arg max  L(f(X), y) - λ R_g(f, h)
```
- `L` = predictive effectiveness (IC, IR, etc.)
- `R_g` = regularization (complexity + alignment + novelty)
- `λ` = trade-off parameter
- Alternating optimization between L and R_g

## Experimental Setup

| | S&P 500 | CSI 500 |
|---|---|---|
| **Training** | 2015-01 to 2019-12 | 2015-01 to 2019-12 |
| **Validation** | 2020-01 to 2020-12 | 2020-01 to 2020-12 |
| **Testing** | 2021-01 to 2025-01 | 2021-01 to 2025-01 |

- Raw data: OHLCV only
- Base LLM: GPT-3.5-turbo
- Backtesting: Qlib framework, LightGBM (depth=4) for next-day return prediction
- Top-k dropout strategy: long top 50, short bottom 5

## Key Results

### Overall Performance (2021-2024, Table 2)

| Metric | CSI 500 | S&P 500 |
|--------|---------|---------|
| **IC** | **0.0212** (best) | **0.0056** (best) |
| **ICIR** | **0.1938** (best) | **0.0552** (best) |
| **AR** | **11.00%** (best) | **8.74%** (best) |
| **IR** | **1.488** (best) | **1.0545** (best) |
| **MDD** | -9.36% | **-9.10%** (best) |

- Outperforms all baselines: LSTM, Transformer, LightGBM, TRA, StockMixer, AlphaForge, RD-Agent, DeepSeek-R1, OpenAI-o1
- Second-best AR: LSTM 4.96% (CSI), DeepSeek-R1 2.75% (S&P) — AlphaAgent more than doubles these

### Alpha Decay Resistance (Figure 4)

- Traditional factors (GP, RSI, Alpha158) show IC declining from ~0.035 to near 0 over 2020-2024
- **AlphaAgent maintains IC ≈ 0.02 and RankIC ≈ 0.025 consistently** across all years
- Demonstrates superior sustainability vs. traditional approaches

### Mining Efficiency (Figure 6 — Ablation)

| Metric | AlphaAgent | w/o constraints |
|--------|-----------|----------------|
| **Hit ratio** | 0.29 | 0.16 |
| **Dev success rate** | 0.83 | 0.75 |
| **Token efficiency** | 1.00 | 0.81 |

- Factor modeling constraints yield **81% improvement** in hit ratio
- Symbolic assembly improves dev success rate by 11%
- 23% improvement in token efficiency

### Statistical Significance

- Student's t-test confirms AlphaAgent's improvements over RD-Agent across all base LLMs (p < 0.05)
- Works with GPT-3.5-turbo, Qwen-Plus, DeepSeek-R1 as base models
- DeepSeek-R1 as base yields best single-factor quality (highest ICIR, lowest MDD)

## Key Takeaways

1. **Regularization is essential** for LLM-based alpha mining — without it, LLMs generate crowded, decaying factors
2. **AST-based originality checking** against existing alpha libraries prevents rediscovery of known factors
3. **Hypothesis alignment** ensures generated factors have genuine economic rationale, not just statistical fit
4. **Complexity control** prevents overfitting through parsimonious factor design
5. **Closed-loop feedback** between agents enables continuous improvement and adaptation to market evolution
6. The framework is **model-agnostic** — works with different base LLMs, with stronger reasoning models producing better individual factors
