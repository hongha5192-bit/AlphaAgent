"""
AlphaAgent-Evo: Enhanced alpha mining with seed factors, diversity guidance, and 5-dimension scoring.

Borrows 3 key ideas from AlphaAgentEvo (ICLR 2026) as prompt-level improvements:
1. Multi-dimension scored feedback (tool_use, consistency, exploration, performance, streak)
2. Seed alpha expressions from previous runs
3. Soft diversity guidance instead of hard AST rejection loops

Usage:
    python run_evo.py --direction "Momentum and mean-reversion patterns" --seed_path seeds/run4_top3.json
    python run_evo.py --direction "Volume-price divergence signals" --seed_path seeds/run4_top3.json --step_n 3
"""

import os
import sys
import signal
import threading

from dotenv import load_dotenv
load_dotenv(".env")

import fire

# Set env vars BEFORE importing config (Pydantic reads env at class instantiation)
os.environ["QLIB_FACTOR_hypothesis_gen"] = (
    "alphaagent.scenarios.qlib.proposal.evo_proposal.EvoHypothesisGen"
)
os.environ["QLIB_FACTOR_summarizer"] = (
    "alphaagent.scenarios.qlib.developer.evo_feedback.EvoFeedback"
)
os.environ["QLIB_FACTOR_hypothesis2experiment"] = (
    "alphaagent.scenarios.qlib.proposal.evo_factor_constructor.EvoFactorConstructor"
)

from alphaagent.app.qlib_rd_loop.conf import AlphaAgentFactorBasePropSetting
from alphaagent.components.workflow.alphaagent_loop import AlphaAgentLoop
from alphaagent.log import logger


def main(direction=None, seed_path=None, step_n=None, path=None):
    """
    Run AlphaAgent with Evo enhancements.

    Args:
        direction: Initial research direction for hypothesis generation.
        seed_path: Path to JSON file with seed factors from previous runs.
        step_n: Number of steps to run (None = run until completion/error).
        path: Path to resume a previous session.
    """
    if seed_path:
        os.environ["EVO_SEED_FACTORS_PATH"] = seed_path
        logger.info(f"Evo seed factors: {seed_path}")

    # Create fresh settings (picks up env vars)
    prop_setting = AlphaAgentFactorBasePropSetting()

    logger.info(f"Evo hypothesis_gen: {prop_setting.hypothesis_gen}")
    logger.info(f"Evo summarizer: {prop_setting.summarizer}")
    logger.info(f"Evo hypothesis2experiment: {prop_setting.hypothesis2experiment}")

    use_local = os.getenv("USE_LOCAL", "True").lower() in ("true", "1")
    stop_event = threading.Event()

    try:
        if path is None:
            loop = AlphaAgentLoop(
                prop_setting,
                potential_direction=direction,
                stop_event=stop_event,
                use_local=use_local,
            )
        else:
            loop = AlphaAgentLoop.load(path, use_local=use_local)

        loop.run(step_n=step_n, stop_event=stop_event)
    except KeyboardInterrupt:
        logger.info("Evo mining interrupted by user.")
    except Exception as e:
        logger.error(f"Evo mining error: {e}")
        raise
    finally:
        logger.info("Evo mining session complete.")


if __name__ == "__main__":
    fire.Fire(main)
