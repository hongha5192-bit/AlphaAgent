import json
from pathlib import Path

import pandas as pd
from jinja2 import Environment, StrictUndefined

from alphaagent.core.experiment import Experiment
from alphaagent.core.prompts import Prompts
from alphaagent.core.proposal import (
    Hypothesis,
    HypothesisExperiment2Feedback,
    HypothesisFeedback,
    Trace,
)
from alphaagent.log import logger
from alphaagent.oai.llm_utils import APIBackend
from alphaagent.scenarios.qlib.developer.feedback import process_results
from alphaagent.utils import convert2bool


evo_prompts = Prompts(file_path=Path(__file__).parent.parent / "prompts_evo.yaml")


class EvoHypothesisFeedback(HypothesisFeedback):
    """Extended feedback with 5-dimension scores and strategic suggestion."""

    def __init__(
        self,
        observations: str,
        hypothesis_evaluation: str,
        new_hypothesis: str,
        reason: str,
        decision: bool,
        scores: dict = None,
        composite_score: float = 0.0,
        strategic_suggestion: str = "",
    ) -> None:
        super().__init__(observations, hypothesis_evaluation, new_hypothesis, reason, decision)
        self.scores = scores or {}
        self.composite_score = composite_score
        self.strategic_suggestion = strategic_suggestion

    def __str__(self) -> str:
        base = super().__str__()
        score_str = ", ".join(f"{k}={v}" for k, v in self.scores.items()) if self.scores else "N/A"
        return (
            f"{base}\n"
            f"Evo Scores: [{score_str}] Composite={self.composite_score:.2f}\n"
            f"Strategic Suggestion: {self.strategic_suggestion}"
        )


class EvoFeedback(HypothesisExperiment2Feedback):
    """Enhanced feedback with 5-dimension scoring, streak tracking, and strategic suggestions."""

    def generate_feedback(self, exp: Experiment, hypothesis: Hypothesis, trace: Trace) -> EvoHypothesisFeedback:
        logger.info("Generating evo feedback with 5-dimension scoring...")

        hypothesis_text = hypothesis.hypothesis
        current_result = exp.result
        tasks_factors = [task.get_task_information_and_implementation_result() for task in exp.sub_tasks]
        sota_result = exp.based_experiments[-1].result

        combined_result = process_results(current_result, sota_result)

        # Build streak info from recent history
        streak_info = []
        for h, e, fb in trace.hist[-10:]:
            streak_info.append({
                "round": len(streak_info) + 1,
                "decision": fb.decision,
                "hypothesis_summary": h.hypothesis[:100] if hasattr(h, "hypothesis") else str(h)[:100],
            })

        sys_prompt = (
            Environment(undefined=StrictUndefined)
            .from_string(evo_prompts["evo_feedback_generation"]["system"])
            .render(scenario=self.scen.get_scenario_all_desc())
        )

        usr_prompt = (
            Environment(undefined=StrictUndefined)
            .from_string(evo_prompts["evo_feedback_generation"]["user"])
            .render(
                hypothesis_text=hypothesis_text,
                task_details=tasks_factors,
                combined_result=combined_result,
                streak_info=streak_info if streak_info else None,
            )
        )

        response = APIBackend().build_messages_and_create_chat_completion(
            user_prompt=usr_prompt,
            system_prompt=sys_prompt,
            json_mode=True,
        )

        response_json = json.loads(response)

        observations = response_json.get("Observations", "No observations provided")
        hypothesis_evaluation = response_json.get("Feedback for Hypothesis", "No feedback provided")
        new_hypothesis = response_json.get("New Hypothesis", "No new hypothesis provided")
        reason = response_json.get("Reasoning", "No reasoning provided")
        decision = convert2bool(response_json.get("Replace Best Result", "no"))
        scores = response_json.get("scores", {})
        composite_score = float(response_json.get("composite_score", 0.0))
        strategic_suggestion = response_json.get("strategic_suggestion", "")

        return EvoHypothesisFeedback(
            observations=observations,
            hypothesis_evaluation=hypothesis_evaluation,
            new_hypothesis=new_hypothesis,
            reason=reason,
            decision=decision,
            scores=scores,
            composite_score=composite_score,
            strategic_suggestion=strategic_suggestion,
        )
