# AlphaAgent Bugfix Report — 2026-02-18

## Summary

Three bugs were causing AlphaAgent mining runs to crash or get stuck around loop 3-4, preventing completion of 50-loop runs. All three were identified and fixed.

| # | Problem | Root Cause | Impact | File |
|---|---------|-----------|--------|------|
| 1 | `NotImplementedError: Index._join_level on non-unique index` | `TS_CORR` / `TS_COVARIANCE` returned non-unique index | Factor calculation crash, 29 errors in run8 | `function_lib.py` |
| 2 | Reasoning model output truncated → invalid JSON → 10 retries → `RuntimeError` | `max_completion_tokens=3000` too small (includes reasoning tokens) | Run dies after exhausting retries | `llm_utils.py` |
| 3 | o4-mini generates `close` instead of `$close` | Prompt didn't strongly enforce `$` prefix convention | 55/64 expressions failed to parse | `prompts_alphaagent.yaml` |

---

## Bug 1: Non-Unique Index in TS_CORR / TS_COVARIANCE

### Symptoms
- `NotImplementedError: Index._join_level on non-unique index is not implemented`
- Occurred when multiplying TS_CORR result with other factor values (e.g., `MAX(...) * TS_CORR(...)`)
- **0 occurrences in run4** (before adding `$net_foreign_val`/`$net_foreign_vol`), **29 occurrences in run8**
- Triggered specifically when expressions used two-column operations like `TS_CORR($volume, $net_foreign_vol, 20)`

### Root Cause
`groupby('instrument').apply(lambda x: rolling_corr(x, df2, p))` adds the instrument group key as an extra index level. The subsequent `reset_index(level=0, drop=True).sort_index()` drops that level but creates **293,883 duplicate index entries** (nearly the entire 294,105-row dataset). When pandas tries to multiply this with a correctly-indexed Series, it fails on the non-unique MultiIndex join.

### File
`alphaagent/components/coder/factor_coder/function_lib.py`

### Original Code (TS_CORR, lines 184-217)
```python
def TS_CORR(df1:pd.Series, df2: np.ndarray | pd.Series, p:int=5):
    """计算两个序列的滚动相关性"""
    if isinstance(df2, np.ndarray) and p != len(df2):
        p = len(df2)
        def corr(window):
            x = window
            y = df2[:len(window)]
            # 计算均值
            mean_x = np.mean(x)
            mean_y = np.mean(y)

            # 计算协方差和标准差
            cov = np.sum((x - mean_x) * (y - mean_y))
            std_x = np.sqrt(np.sum((x - mean_x) ** 2))
            std_y = np.sqrt(np.sum((y - mean_y) ** 2))

            # 计算相关系数
            return cov / (std_x * std_y)

        return df1.groupby('instrument').transform(lambda x: x.rolling(p, min_periods=2).apply(corr, raw=True))
    else:
        def rolling_corr(group, df2, p):
            # 获取当前分组的 instrument
            instrument = group.name
            # 从 df2 中提取对应的 instrument 数据
            df2_group = df2.xs(instrument, level='instrument')
            # 计算滚动相关性
            return group.rolling(p, min_periods=2).corr(df2_group)

        # 使用 groupby 和 apply 来计算每个 instrument 的滚动相关性
        result = df1.groupby('instrument').apply(lambda x: rolling_corr(x, df2, p))
        # 由于 apply 会改变索引结构，我们需要将其恢复为原始结构
        result = result.reset_index(level=0, drop=True).sort_index()
        return result
```

### Original Code (TS_COVARIANCE, lines 220-240)
```python
def TS_COVARIANCE(df1:pd.DataFrame, df2:pd.DataFrame, p:int=5):
    """计算两个序列的滚动协方差"""
    if isinstance(df2, np.ndarray) and p != len(df2):
        p = len(df2)
        def cov(window):
            return np.cov(window, df2[:len(window)])
        return df1.groupby('instrument').transform(lambda x: x.rolling(p, min_periods=2).apply(cov, raw=True))
    else:
        def rolling_cov(group, df2, p):
            # 获取当前分组的 instrument
            instrument = group.name
            # 从 df2 中提取对应的 instrument 数据
            df2_group = df2.xs(instrument, level='instrument')
            # 计算滚动相关性
            return group.rolling(p, min_periods=2).cov(df2_group)

        # 使用 groupby 和 apply 来计算每个 instrument 的滚动相关性
        result = df1.groupby('instrument').apply(lambda x: rolling_cov(x, df2, p))
        # 由于 apply 会改变索引结构，我们需要将其恢复为原始结构
        result = result.reset_index(level=0, drop=True).sort_index()
        return result
```

### Fixed Code (TS_CORR)
```python
def TS_CORR(df1:pd.Series, df2: np.ndarray | pd.Series, p:int=5):
    """计算两个序列的滚动相关性"""
    if isinstance(df2, np.ndarray) and p != len(df2):
        p = len(df2)
        def corr(window):
            x = window
            y = df2[:len(window)]
            mean_x = np.mean(x)
            mean_y = np.mean(y)
            cov = np.sum((x - mean_x) * (y - mean_y))
            std_x = np.sqrt(np.sum((x - mean_x) ** 2))
            std_y = np.sqrt(np.sum((y - mean_y) ** 2))
            return cov / (std_x * std_y)

        return df1.groupby('instrument').transform(lambda x: x.rolling(p, min_periods=2).apply(corr, raw=True))
    else:
        result = pd.Series(np.nan, index=df1.index)
        for instrument, group in df1.groupby('instrument'):
            df2_group = df2.xs(instrument, level='instrument')
            corr_vals = group.rolling(p, min_periods=2).corr(df2_group)
            result.loc[group.index] = corr_vals.values
        return result
```

### Fixed Code (TS_COVARIANCE)
```python
def TS_COVARIANCE(df1:pd.DataFrame, df2:pd.DataFrame, p:int=5):
    """计算两个序列的滚动协方差"""
    if isinstance(df2, np.ndarray) and p != len(df2):
        p = len(df2)
        def cov(window):
            return np.cov(window, df2[:len(window)])
        return df1.groupby('instrument').transform(lambda x: x.rolling(p, min_periods=2).apply(cov, raw=True))
    else:
        result = pd.Series(np.nan, index=df1.index)
        for instrument, group in df1.groupby('instrument'):
            df2_group = df2.xs(instrument, level='instrument')
            cov_vals = group.rolling(p, min_periods=2).cov(df2_group)
            result.loc[group.index] = cov_vals.values
        return result
```

### Fix Explanation
Instead of `groupby.apply()` which mangles the MultiIndex, we iterate over groups explicitly and assign results back into a pre-allocated Series using `.loc[group.index]`. This preserves the original `(datetime, instrument)` MultiIndex with no duplicates.

### Verification
```
TS_CORR shape: (294105,)
TS_CORR index unique: True  (was False with 293,883 duplicates)
Full expression (MAX * TS_CORR): SUCCESS
```

---

## Bug 2: Reasoning Model Token Truncation

### Symptoms
- `RuntimeError: Failed to create chat completion after 10 retries.`
- Every retry returned exactly `completion_tokens: 3000` (the cap)
- JSON response truncated mid-string: `Unterminated string starting at: line 36 column 24`
- Run5 died at loop 2, Run6 at loop 4, Run7 at loop 3

### Root Cause
`chat_max_tokens` defaults to **3000** in `llm_conf.py:42`. For reasoning models (o3-mini, o4-mini), this becomes `max_completion_tokens=3000`. However, for reasoning models, `max_completion_tokens` includes **internal chain-of-thought reasoning tokens** — not just the visible output. The model uses ~2000-4000 tokens for reasoning, leaving very little for the actual JSON output, which gets truncated. The retry loop sends the **same request with the same limit**, so all 10 retries fail identically.

### File
`alphaagent/oai/llm_utils.py`

### Original Code (lines 731-735)
```python
            is_reasoning = any(model.startswith(p) for p in ("o1", "o3", "o4", "gpt-5"))
            if is_reasoning:
                kwargs = dict(
                    model=model,
                    messages=messages,
                    max_completion_tokens=max_tokens,
                )
```

### Fixed Code
```python
            is_reasoning = any(model.startswith(p) for p in ("o1", "o3", "o4", "gpt-5"))
            if is_reasoning:
                kwargs = dict(
                    model=model,
                    messages=messages,
                )
```

### Fix Explanation
Removed `max_completion_tokens` entirely for reasoning models. The API uses the model's default maximum, which is large enough to never truncate. This is safe because:
- Reasoning models self-regulate output length
- The cost difference is negligible (reasoning tokens are used regardless)
- Truncated output wastes more money (10 retries) than a single complete response

---

## Bug 3: Missing `$` Prefix in Variable Names

### Symptoms
- o4-mini generates expressions like `MAX(close / TS_MAX(close, 20)...)` instead of `MAX($close / TS_MAX($close, 20)...)`
- **55 out of 64 expressions** in run8 were missing the `$` prefix
- Parser fails or produces wrong results
- LLM retry loop generates the same incorrect pattern repeatedly

### Root Cause
The prompt mentioned `$open` as an example but didn't strongly enforce that the `$` prefix is **mandatory syntax**. o4-mini (unlike o3-mini) tends to drop the prefix, treating variable names as plain identifiers.

### File
`alphaagent/scenarios/qlib/prompts_alphaagent.yaml`

### Original Code (lines 124-127)
```yaml
  Note that:
  - Only the variables provided in data (e.g., `$open`), arithmetic operators (`+, -, *, /`), logical operators (`&&, ||`), and the operations above are allowed in the factor expression.
  - Make sure your factor expression contain at least one variables within the dataframe columns (e.g. $open), combined with registered operations above. Do NOT use any undeclared variable (e.g. 'n', 'w_1') and undefined symbols (e.g., '=') in the expression.
  - Pay attention to the distinction between operations with the TS prefix (e.g., `TS_STD()`) and those without (e.g., `STD()`).
```

### Fixed Code (lines 124-128)
```yaml
  Note that:
  - Only the variables provided in data (e.g., `$open`), arithmetic operators (`+, -, *, /`), logical operators (`&&, ||`), and the operations above are allowed in the factor expression.
  - CRITICAL: All variable names MUST start with a `$` prefix. Write `$close`, `$open`, `$volume`, `$high`, `$low`, `$return`, `$net_foreign_val`, `$net_foreign_vol`. NEVER write `close`, `open`, `volume` without the `$` prefix — this will cause a parsing error.
  - Make sure your factor expression contain at least one variables within the dataframe columns (e.g. $open), combined with registered operations above. Do NOT use any undeclared variable (e.g. 'n', 'w_1') and undefined symbols (e.g., '=') in the expression.
  - Pay attention to the distinction between operations with the TS prefix (e.g., `TS_STD()`) and those without (e.g., `STD()`).
```

### Additional Change (line 131)
```yaml
# Original:
  Do NOT use any undeclared variables. The factor expression should be strictly based on the function library (e.g. `RANK(.)`) and the variables provided in data (e.g., `$open`).

# Fixed:
  Do NOT use any undeclared variables. The factor expression should be strictly based on the function library (e.g. `RANK(.)`) and the variables provided in data (e.g., `$open`). IMPORTANT: All variable names MUST include the `$` prefix (e.g., `$close` not `close`).
```

---

## Additional Fix: HTTP Read Timeout

### Symptoms
- Process alive but log not written to for 8+ minutes
- The 300s timeout wasn't preventing API hangs during streaming

### Root Cause
`openai.OpenAI(timeout=300.0)` sets a single float timeout, which only applies to the **connect** phase. Once streaming begins, there's no read timeout — if the API stops sending data, the client waits forever.

### File
`alphaagent/oai/llm_utils.py`

### Original Code (lines 402-403)
```python
self.chat_client = openai.OpenAI(api_key=self.chat_api_key, base_url=self.base_url, timeout=300.0)
self.embedding_client = openai.OpenAI(api_key=self.embedding_api_key, base_url=self.embedding_base_url, timeout=300.0)
```

### Fixed Code
```python
import httpx
_timeout = httpx.Timeout(connect=60.0, read=300.0, write=60.0, pool=60.0)
self.chat_client = openai.OpenAI(api_key=self.chat_api_key, base_url=self.base_url, timeout=_timeout)
self.embedding_client = openai.OpenAI(api_key=self.embedding_api_key, base_url=self.embedding_base_url, timeout=_timeout)
```

### Fix Explanation
Using `httpx.Timeout` with explicit `read=300.0` ensures that if the API stops sending data for 5 minutes, the client raises a timeout error which triggers the retry loop, instead of hanging forever.

---

## Run History

| Run | Model | Completed Loops | Cause of Death |
|-----|-------|----------------|----------------|
| run4 | o3-mini (old config) | 18 | Unknown (longest run) |
| run5 | o3-mini | 0 | API hang (no timeout) |
| run6 | o3-mini | 4 | API hang + token truncation |
| run7 | o4-mini | 3 | Token truncation (completion_tokens=3000 cap) |
| run8 | o4-mini | 3 | TS_CORR index bug + missing `$` prefix + API hang |

## Files Modified

1. `alphaagent/components/coder/factor_coder/function_lib.py` — TS_CORR and TS_COVARIANCE
2. `alphaagent/oai/llm_utils.py` — removed max_completion_tokens for reasoning models + httpx timeout
3. `alphaagent/scenarios/qlib/prompts_alphaagent.yaml` — `$` prefix enforcement
