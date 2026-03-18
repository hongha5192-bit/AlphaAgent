import json
import os
from pathlib import Path
from typing import Tuple

from jinja2 import Environment, StrictUndefined

from alphaagent.core.prompts import Prompts
from alphaagent.core.proposal import Hypothesis, Scenario, Trace
from alphaagent.oai.llm_utils import APIBackend
from alphaagent.log import logger
from alphaagent.scenarios.qlib.proposal.factor_proposal import (
    AlphaAgentHypothesis,
    AlphaAgentHypothesisGen,
    alphaagent_prompt_dict,
)

evo_prompt_dict = Prompts(file_path=Path(__file__).parent.parent / "prompts_evo.yaml")


def _load_seed_factors():
    """Load seed factors from JSON file specified by EVO_SEED_FACTORS_PATH env var."""
    seed_path = os.environ.get("EVO_SEED_FACTORS_PATH")
    if seed_path and os.path.exists(seed_path):
        with open(seed_path, "r") as f:
            seeds = json.load(f)
        logger.info(f"Loaded {len(seeds)} seed factors from {seed_path}")
        return seeds
    return []


def _build_diversity_report(trace: Trace) -> str:
    """Run a lightweight LLM call to cluster previous attempts into saturated/underexplored areas."""
    if len(trace.hist) < 3:
        return ""

    history = []
    for h, e, fb in trace.hist:
        expressions = []
        for task in e.sub_tasks:
            expr = getattr(task, "factor_expression", "")
            if expr:
                expressions.append(expr)
        history.append({
            "hypothesis": h.hypothesis if hasattr(h, "hypothesis") else str(h),
            "expressions": expressions,
            "decision": fb.decision,
        })

    prompt = (
        Environment(undefined=StrictUndefined)
        .from_string(evo_prompt_dict["diversity_analysis"])
        .render(history=history)
    )

    try:
        response = APIBackend().build_messages_and_create_chat_completion(
            user_prompt=prompt,
            system_prompt="You are a quantitative research analyst. Respond only in JSON.",
            json_mode=True,
        )
        result = json.loads(response)
        saturated = result.get("saturated_themes", [])
        underexplored = result.get("underexplored_areas", [])
        suggestion = result.get("suggestion", "")

        lines = []
        if saturated:
            lines.append(f"Saturated themes (avoid): {', '.join(saturated)}")
        if underexplored:
            lines.append(f"Underexplored areas (prioritize): {', '.join(underexplored)}")
        if suggestion:
            lines.append(f"Suggested direction: {suggestion}")
        return "\n".join(lines)
    except Exception as e:
        logger.warning(f"Diversity analysis failed: {e}")
        return ""


class EvoHypothesisGen(AlphaAgentHypothesisGen):
    """Enhanced hypothesis generation with seed factor injection and diversity guidance."""

    def __init__(self, scen: Scenario, potential_direction: str = None) -> Tuple[dict, bool]:
        super().__init__(scen, potential_direction)
        self.seed_factors = _load_seed_factors()

    def prepare_context(self, trace: Trace) -> Tuple[dict, bool]:
        if len(trace.hist) > 0:
            hypothesis_and_feedback = (
                Environment(undefined=StrictUndefined)
                .from_string(alphaagent_prompt_dict["hypothesis_and_feedback"])
                .render(trace=trace)
            )
        elif self.potential_direction is not None:
            hypothesis_and_feedback = (
                Environment(undefined=StrictUndefined)
                .from_string(evo_prompt_dict["evo_potential_direction_transformation"])
                .render(
                    potential_direction=self.potential_direction,
                    seed_factors=self.seed_factors,
                )
            )
        else:
            hypothesis_and_feedback = "No previous hypothesis and feedback available since it's the first round. You are encouraged to propose an innovative hypothesis that diverges significantly from existing perspectives."

        context_dict = {
            "hypothesis_and_feedback": hypothesis_and_feedback,
            "RAG": None,
            "hypothesis_output_format": alphaagent_prompt_dict["hypothesis_output_format"],
            "hypothesis_specification": alphaagent_prompt_dict["factor_hypothesis_specification"],
        }
        return context_dict, True

    def gen(self, trace: Trace) -> AlphaAgentHypothesis:
        context_dict, json_flag = self.prepare_context(trace)

        # Build diversity report if enough history
        diversity_report = _build_diversity_report(trace)

        system_prompt = (
            Environment(undefined=StrictUndefined)
            .from_string(evo_prompt_dict["evo_hypothesis_gen"]["system_prompt"])
            .render(
                targets=self.targets,
                scenario=self.scen.get_scenario_all_desc(filtered_tag="hypothesis_and_experiment"),
                hypothesis_output_format=context_dict["hypothesis_output_format"],
                hypothesis_specification=context_dict["hypothesis_specification"],
                seed_factors=self.seed_factors,
                diversity_report=diversity_report,
            )
        )
        user_prompt = (
            Environment(undefined=StrictUndefined)
            .from_string(evo_prompt_dict["evo_hypothesis_gen"]["user_prompt"])
            .render(
                targets=self.targets,
                hypothesis_and_feedback=context_dict["hypothesis_and_feedback"],
                RAG=context_dict["RAG"],
                round=len(trace.hist),
            )
        )

        resp = APIBackend().build_messages_and_create_chat_completion(
            user_prompt, system_prompt, json_mode=json_flag
        )

        hypothesis = self.convert_response(resp)
        return hypothesis
