# AlphaAgent Run22 — Top 2 Results

**Run Date**: 2026-02-24
**Direction**: Momentum patterns in Vietnam stock market
**Model**: o4-mini (reasoning) + gpt-4.1-mini (chat)
**Total Loops**: 61 completed backtests (68 loops total, some failed)
**Config**: topk=10, n_drop=2, hold_thresh=2, ForceExitTopkDropoutStrategy
**Costs**: open_cost=0.13%, close_cost=0.13%, deal_price=close
**Test Period**: 2022-01-01 to 2025-12-31 (extended to 2026-02-11 for YTD)

---

## Top 2 by Annualized Return

| Rank | Loop | AR (w/cost) | IR | MDD | IC |
|------|------|------------|-----|------|-----|
| 1 | **Loop 13** | **+23.3%** | **0.928** | -43.1% | 0.0153 |
| 2 | **Loop 15** | **+18.9%** | **0.859** | **-28.9%** | **0.0174** |

### Full Metrics

| Metric | Loop 13 | Loop 15 |
|--------|---------|---------|
| AR (w/ cost) | +23.3% | +18.9% |
| AR (no cost) | +29.1% | +25.3% |
| IR (w/ cost) | 0.928 | 0.859 |
| IR (no cost) | 1.162 | 1.152 |
| MDD (w/ cost) | -43.1% | -28.9% |
| MDD (no cost) | -37.7% | -25.1% |
| IC | 0.0153 | 0.0174 |
| ICIR | 0.099 | 0.107 |
| Rank IC | 0.025 | 0.027 |
| FFR | 0.997 | 0.999 |

---

## Yearly Performance (with cost)

### Absolute Portfolio Returns

| Year | Loop 13 | Loop 15 | Benchmark |
|------|---------|---------|-----------|
| 2022 | -21.6% | -13.1% | -32.8% |
| 2023 | +26.9% | +44.0% | +12.2% |
| 2024 | +100.1% | +48.9% | +12.1% |
| 2025 | +35.7% | +31.3% | +40.9% |
| 2026 YTD | -1.1% | +15.5% | +0.7% |

### Excess Returns vs Benchmark

| Year | Loop 13 | Loop 15 | Beat? (L13/L15) |
|------|---------|---------|-----------------|
| 2022 | +11.2% | +19.7% | YES / YES |
| 2023 | +14.7% | +31.9% | YES / YES |
| 2024 | +88.0% | +36.7% | YES / YES |
| 2025 | -5.2% | -9.5% | NO / NO |
| 2026 YTD | -1.7% | +14.8% | NO / YES |

- **Loop 13**: Beat benchmark 3/4 test years (missed 2025)
- **Loop 15**: Beat benchmark 3/4 test years (missed 2025), strong 2026 YTD

---

## Top Holdings by Year (Average Weight)

### Loop 13

**2024** (avg cash: 1.7%):
| Stock | Avg Weight |
|-------|-----------|
| HCM | 28.3% |
| DGW | 27.7% |
| FOX | 27.6% |
| SBT | 27.4% |
| BAB | 26.1% |

**2025** (avg cash: 0.6%):
| Stock | Avg Weight |
|-------|-----------|
| KBC | 67.5% |
| SNZ | 59.6% |
| KSF | 53.5% |
| VEF | 44.2% |
| NVL | 20.6% |

**2026 YTD** (avg cash: 3.2%):
| Stock | Avg Weight |
|-------|-----------|
| VIX | 65.6% |
| VRE | 33.2% |
| HVN | 31.4% |
| GVR | 30.7% |
| HUT | 29.4% |

### Loop 15

**2024** (avg cash: 4.0%):
| Stock | Avg Weight |
|-------|-----------|
| VPB | 62.4% |
| ACV | 61.9% |
| VEA | 61.4% |
| VCI | 55.1% |
| PDR | 47.1% |

**2025** (avg cash: 2.7%):
| Stock | Avg Weight |
|-------|-----------|
| DBC | 66.9% |
| SJS | 62.4% |
| NVB | 61.8% |
| TPB | 59.7% |
| SHS | 53.6% |

**2026 YTD** (avg cash: 1.6%):
| Stock | Avg Weight |
|-------|-----------|
| VEF | 45.3% |
| TAL | 45.1% |
| HUT | 41.1% |
| VHM | 25.8% |
| VGI | 18.8% |

---

## Current Holdings (2026-02-11)

### Loop 13
| Stock | Weight |
|-------|--------|
| HUT | 30.0% |
| VGC | 26.9% |
| DGW | 15.4% |
| BSR | 13.3% |
| MVN | 3.5% |
| SSH | 3.1% |
| KBC | 2.8% |
| DNH | 2.1% |
| FOX | 0.8% |
| VHC | 0.7% |
| KSV | 0.6% |
| CASH | 0.7% |

### Loop 15
| Stock | Weight |
|-------|--------|
| VGI | 44.7% |
| KSV | 18.4% |
| VGC | 15.7% |
| FOX | 10.6% |
| SJS | 2.3% |
| VHC | 2.1% |
| SSH | 2.1% |
| SJG | 1.2% |
| VJC | 0.2% |
| DNH | 0.2% |
| PDR | 0.1% |
| CASH | 2.3% |

---

## Factor Expressions

### Loop 13 — EMA Crossover Momentum x Foreign Volume Filter

**Hypothesis**: Combining 5-20 day EMA crossover momentum signals with above-average net foreign volume filters yields stronger 5-day ahead return predictions.

```
Factor 1: ZSCORE((($net_foreign_vol / (TS_MEAN($net_foreign_vol,20) + 1e-8)) > 1
           ? (EMA($close,5) - EMA($close,20)) / (TS_STD($close,5) + 1e-8) : 0))

Factor 2: RANK(DECAYLINEAR(EMA($close,5) - EMA($close,20), 3)
           * TS_PCTCHANGE($net_foreign_vol, 5))

Factor 3: ZSCORE(((EMA($close,5) - EMA($close,20)) / (TS_STD($close,5) + 1e-8))
           * RANK($net_foreign_vol / (TS_MEAN($net_foreign_vol,10) + 1e-8)))
```

**Theme**: Short-term EMA crossover (5 vs 20 day) gated by foreign institutional volume surge. Only enters when net foreign volume exceeds its 20-day average.

### Loop 15 — Volatility-Scaled Momentum x Foreign Flow Surprise

**Hypothesis**: Weight 5-day risk-adjusted momentum by a volatility-scaled net foreign flow surprise (deviation from 20-day median divided by 14-day ATR) to boost 5-day ahead return predictions.

```
Factor 1: ZSCORE((TS_SUM($return,5) / (TS_STD($return,5)+1e-8))
           * (($net_foreign_val - TS_MEDIAN($net_foreign_val,20))
              / (EMA(TS_MEAN(MAX(MAX($high-$low, ABS($high-$close)),
                 ABS($low-$close)),14),7) + 1e-8)))

Factor 2: ZSCORE(TS_ZSCORE(TS_SUM($return,5),5)
           * (($net_foreign_val - TS_MEDIAN($net_foreign_val,20))
              / (TS_MEAN(MAX(MAX($high-$low, ABS($high-$close)),
                 ABS($low-$close)),14) + 1e-8)))

Factor 3: RANK((EMA($close,5)/EMA($close,10) - 1)
           * TS_ZSCORE(LOG(1 + ($net_foreign_val - TS_MEDIAN($net_foreign_val,20))
              / (TS_STD($net_foreign_val,20) + 1e-8)), 10))

Factor 4: ZSCORE(TS_RANK(TS_PCTCHANGE($close,5),5)
           * (DECAYLINEAR($net_foreign_val - DELAY($net_foreign_val,1),10)
              / (TS_STD($return,14) + 1e-8)))
```

**Theme**: 5-day momentum (risk-adjusted by vol) multiplied by foreign flow surprise (net foreign value deviation from median, scaled by ATR). Uses tanh-style gating via flow deviation.

---

## Run22 Top 10 Leaderboard

| Rank | Loop | AR (w/cost) | IR | MDD |
|------|------|------------|-----|------|
| 1 | **13** | **+23.3%** | **0.928** | -43.1% |
| 2 | **15** | **+18.9%** | **0.859** | -28.9% |
| 3 | 45 | +8.0% | 0.384 | -55.6% |
| 4 | 2 | +7.6% | 0.383 | -26.6% |
| 5 | 21 | +5.7% | 0.280 | -40.4% |
| 6 | 9 | +4.3% | 0.202 | -49.6% |
| 7 | 54 | +4.1% | 0.168 | -39.5% |
| 8 | 23 | +3.8% | 0.181 | -21.2% |
| 9 | 5 | +3.6% | 0.184 | -45.7% |
| 10 | 33 | +3.3% | 0.167 | -28.0% |

---

## Key Observations

1. **Both top strategies use foreign flow signals** — net_foreign_vol and net_foreign_val are critical differentiators vs simple momentum
2. **Loop 13 has higher AR (+23.3%) but worse MDD (-43.1%)** — driven by concentration in KBC (67.5%) and SNZ (59.6%) in 2025
3. **Loop 15 is better risk-adjusted: lower MDD (-28.9%), higher IC (0.0174)** — more diversified holdings
4. **Both missed 2025** — the only year benchmark (VNINDEX +40.9%) outperformed both strategies
5. **2024 was the star year for Loop 13** — portfolio doubled (+100.1%) vs benchmark (+12.1%)
6. **Loop 15 holds up better in 2026 YTD** — +15.5% vs Loop 13's -1.1%
7. **Common 2026 holdings**: HUT, VGC, FOX, SSH, DNH appear in both portfolios
8. **Sharp drop-off after top 2**: #3 is only +8.0% AR — large quality gap

---

## Workspace References

| Loop | Workspace ID | Extended (2026) |
|------|-------------|-----------------|
| 13 | `a55d3023244645c2aa5025bee761a1ca` | `a55d3023244645c2aa5025bee761a1ca_2026test` |
| 15 | `055883ebebc34a16b6f7e6bf50f4704f` | `055883ebebc34a16b6f7e6bf50f4704f_2026test` |
