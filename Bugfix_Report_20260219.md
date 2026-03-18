# AlphaAgent Bugfix Report — 2026-02-19

## Bug #5: Cross-Sectional Functions Return Wrong Index

### Symptoms
- `ValueError: Can only compare identically-labeled Series objects`
- Triggered in run12 Loop 9 by expression: `(WMA($net_foreign_val, 10) / ...) > MEDIAN(...) ? (...) : 0`
- Error recovery (CHAT_MODEL) retried 3+ times with same error, eventually killed run12

### Root Cause
Seven cross-sectional functions used `groupby('datetime').agg()` which **collapses** the `(datetime, instrument)` MultiIndex to `(datetime)` only:

```python
# OLD — returns (datetime) index, loses instrument level
df.groupby('datetime').median()   # shape: (T,)
df.groupby('datetime').mean()     # shape: (T,)
```

When the result is used in comparisons (`>`, `<`) or multiplication (`*`), pandas requires both sides to have identical indexes. Subtraction (`-`) happens to broadcast automatically, which is why `ZSCORE` (which uses `df - mean`) worked, but `A > MEDIAN(A)` crashed.

### Affected Functions (7 total)

| Function | Line | Used For |
|----------|------|----------|
| `MEAN()` | 47-49 | Cross-sectional average |
| `STD()` | 51-54 | Cross-sectional std dev |
| `SKEW()` | 56-59 | Cross-sectional skewness |
| `KURT()` | 61-64 | Cross-sectional kurtosis |
| `MAX()` | 66-69 | Cross-sectional max |
| `MIN()` | 71-74 | Cross-sectional min |
| `MEDIAN()` | 76-79 | Cross-sectional median |

**Not affected**: `RANK()` (already uses `.rank()` which preserves index), `ZSCORE()` (uses subtraction which auto-broadcasts)

### File
`alphaagent/components/coder/factor_coder/function_lib.py`

### Fix
Changed all 7 functions from `.agg()` to `.transform()`:

```python
# OLD — collapses index
return df.groupby('datetime').median()      # shape: (T,)

# NEW — preserves (datetime, instrument) index
return df.groupby('datetime').transform('median')  # shape: (T × N,)
```

`.transform()` broadcasts the group result back to every row in the group, preserving the original MultiIndex.

### Verification
```python
# OLD: CRASH
df > df.groupby('datetime').median()
# ValueError: Can only compare identically-labeled Series objects

# NEW: OK
df > df.groupby('datetime').transform('median')
# Returns boolean Series with (datetime, instrument) index
```

### Why This Bug Appeared Now
- Before adding `$net_foreign_val`/`$net_foreign_vol`, the LLM mostly generated simple expressions using `ZSCORE()`, `RANK()`, and `TS_*` functions — all of which preserve the index
- The "foreign flow" direction encouraged the LLM to write **conditional expressions** like "if foreign buying > median, then use momentum, else 0"
- These conditionals use `MEDIAN()` with `>` comparison — triggering the index mismatch
- Any direction encouraging filtering/conditional logic would trigger the same bug

### Relation to Bug #1 (TS_CORR)
Same class of bug — functions that break the `(datetime, instrument)` MultiIndex contract. Bug #1 was `groupby.apply()` adding extra index levels. Bug #5 is `groupby.agg()` removing index levels. Both fixed by ensuring output preserves the input's MultiIndex.

### Impact
This fix unblocks all conditional/filtering expressions that use cross-sectional statistics, e.g.:
- `$volume > MEDIAN($volume) ? RANK($return) : 0`
- `($close - MEAN($close)) / (STD($close) + 1e-8)`
- `MAX($volume) - MIN($volume)`
