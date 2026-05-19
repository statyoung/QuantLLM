# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

QuantaAlpha is an LLM-driven self-evolving framework for quantitative alpha factor mining. It uses AI agents to autonomously discover, evaluate, and evolve alpha factors through iterative trajectory-based exploration with mutation and crossover operators.

## Environment Setup

```bash
# Create conda environment and install
SETUPTOOLS_SCM_PRETEND_VERSION=0.1.0 pip install -e .
pip install -r requirements.txt

# Copy and fill environment variables
cp configs/.env.example .env
```

Required `.env` variables:
- `QLIB_DATA_DIR` → path to Qlib market data (calendars/, features/, instruments/)
- `DATA_RESULTS_DIR` → output directory for logs, cache, results
- `FACTOR_CoSTEER_DATA_FOLDER` → path to `daily_pv.h5`
- `OPENAI_API_KEY`, `OPENAI_BASE_URL` → LLM API credentials
- `CHAT_MODEL`, `REASONING_MODEL` → e.g. `deepseek-v3`, `gpt-4`

## Commands

### Running Factor Mining

```bash
# Via shell script (recommended – validates Qlib data, sets env)
./run.sh "Price-Volume Factor Mining"
./run.sh "Momentum Reversal" "exp_momentum"

# Via Python launcher
python launcher.py mine --direction "price-volume factor mining" --config configs/experiment.yaml
python launcher.py backtest --factor-source alpha158_20
python launcher.py health_check

# Via installed CLI
quantaalpha mine --direction "..." --config_path configs/experiment.yaml
quantaalpha backtest --config configs/backtest.yaml --factor-source custom --factor-json factors.json
quantaalpha health_check
```

### Frontend & Backend

```bash
cd frontend-v2
npm install
npm run dev          # React dev server on :3000
npm run build
npm run lint         # ESLint
bash start.sh        # One-click: starts both frontend and FastAPI backend

# Backend only
python frontend-v2/backend/app.py   # FastAPI on :8000
```

## Architecture

### Pipeline Flow

```
User direction
  → Planning: generate N parallel directions
  → For each direction, AlphaAgentLoop runs:
      propose → construct → calculate → backtest → feedback
  → EvolutionController applies:
      Round 0: original exploration
      Round 1+: mutation (orthogonal perturbations)
      Round 2+: crossover (combine top trajectories)
  → FactorLibraryManager saves factors to all_factors_library*.json
  → Independent backtest on hold-out test set
```

### Key Modules

| Path | Role |
|------|------|
| `quantaalpha/pipeline/factor_mining.py` | Top-level orchestrator; manages evolution phases and parallel directions |
| `quantaalpha/pipeline/loop.py` | `AlphaAgentLoop`: single-direction propose→construct→calculate→backtest→feedback lifecycle |
| `quantaalpha/coder/costeer/` | CoSTEER agent: LLM-driven code mutation and crossover of factor expressions |
| `quantaalpha/factors/` | Factor code generation, AST parsing, quality validation, library storage |
| `quantaalpha/backtest/` | Standalone Qlib backtesting on hold-out test set |
| `quantaalpha/llm/` | Unified LLM client (OpenAI-compatible: OpenAI, DashScope, Deepseek) |
| `quantaalpha/core/` | Abstract base types: Scenario, Experiment, Feedback, Hypothesis, Task |
| `quantaalpha/cli.py` | `fire.Fire()` CLI: routes `mine`, `backtest`, `health_check`, `collect_info` |
| `frontend-v2/backend/app.py` | FastAPI REST + WebSocket API for web dashboard |
| `frontend-v2/src/` | React 18 + TypeScript UI (React Query, Zustand, Recharts, Tailwind) |

### Data Time Splits

- **Training**: 2016–2020
- **Validation**: 2021 (used during mining loop backtest)
- **Test**: 2022–2025 (hold-out, only used in independent backtest)

### Configuration

- `configs/experiment.yaml` → planning, evolution rounds, quality gates
- `configs/backtest.yaml` → backtest parameters
- `configs/.env.example` → all environment variables with descriptions

### Output Artifacts

- `all_factors_library*.json` → discovered factors with performance metrics
- `log/` → experiment logs and traces
- `git_ignore_folder/pickle_cache/` → intermediate results and data cache

## Key Dependencies

- **rdagent==0.8.0** → R&D agent framework underlying CoSTEER code evolution
- **pyqlib** → Microsoft Qlib for backtesting
- **openai** → LLM API calls
- **pydantic-settings** → environment variable configuration
- **fire** → CLI routing
- **loguru** → logging

## Notes

- The `QlibAlphaAgentScenario` wraps RD-Agent's scenario abstraction with local execution support.
- Factor quality gates (consistency, complexity, redundancy) are checked before factors enter the library.
- Base factors used as building blocks during mining: `OPEN_RET`, `VOL_RATIO`, `RANGE_RET`, `CLOSE_RET`.
- Docker is optional and used only for remote backtesting mode.
