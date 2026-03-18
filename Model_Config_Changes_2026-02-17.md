# Model Config Changes (2026-02-17)

This file records the model configuration edits made in this session and how to revert them.

## Summary

Switched project model settings to `gpt-5.2` for both chat and reasoning.

## Files Changed

1. `.env`
2. `alphaagent/oai/llm_conf.py`

## Exact Changes

### 1) `.env`

- `CHAT_MODEL`:
  - before: `gpt-4o`
  - after: `gpt-5.2`
- `REASONING_MODEL`:
  - before: `o3-mini`
  - after: `gpt-5.2`

### 2) `alphaagent/oai/llm_conf.py`

- `chat_model`:
  - before: `"gpt-4-turbo"`
  - after: `"gpt-5.2"`
- `reasoning_model`:
  - before: `""`
  - after: `"gpt-5.2"`

## Restore to Original (Reset)

Run from repo root:

```bash
perl -i -pe 's/^CHAT_MODEL=.*/CHAT_MODEL=gpt-4o/' .env
perl -i -pe 's/^REASONING_MODEL=.*/REASONING_MODEL=o3-mini/' .env
perl -i -pe 's/chat_model: str = \"gpt-5\\.2\"/chat_model: str = \"gpt-4-turbo\"/' alphaagent/oai/llm_conf.py
perl -i -pe 's/reasoning_model: str = \"gpt-5\\.2\"/reasoning_model: str = \"\"/' alphaagent/oai/llm_conf.py
```

## Verify Current Values

```bash
rg -n "^(CHAT_MODEL|REASONING_MODEL)=" .env
rg -n "chat_model: str|reasoning_model: str" alphaagent/oai/llm_conf.py
```

