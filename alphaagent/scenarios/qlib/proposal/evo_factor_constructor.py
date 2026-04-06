from typing import List, Tuple

from jinja2 import Environment, StrictUndefined

from alphaagent.components.coder.factor_coder.factor import FactorExperiment
from alphaagent.core.proposal import Hypothesis, Trace
from alphaagent.scenarios.qlib.proposal.factor_proposal import (
    AlphaAgentHypothesis2FactorExpression,
    alphaagent_prompt_dict,
)


class EvoFactorConstructor(AlphaAgentHypothesis2FactorExpression):
    """Enhanced factor constructor with soft diversity hints from recent expressions."""

    def prepare_context(self, hypothesis: Hypothesis, trace: Trace) -> Tuple[dict, bool]:
        context, json_flag = super().prepare_context(hypothesis, trace)

        # Collect recent expressions as diversity hints
        recent_expressions = []
        for h, exp, fb in trace.hist[-10:]:
            for task in exp.sub_tasks:
                expr = getattr(task, "factor_expression", "")
                if expr:
                    recent_expressions.append(expr)

        if recent_expressions:
            hint_lines = ["Recent factor expressions (aim for diversity, avoid similar structures):"]
            for i, expr in enumerate(recent_expressions[-10:], 1):
                hint_lines.append(f"  {i}. {expr}")
            context["diversity_hint"] = "\n".join(hint_lines)
        else:
            context["diversity_hint"] = None

        return context, json_flag

    def convert(self, hypothesis: Hypothesis, trace: Trace):
        context, json_flag = self.prepare_context(hypothesis, trace)

        base_user_template = alphaagent_prompt_dict["hypothesis2experiment"]["user_prompt"]

        # Append diversity hint to user prompt if available
        if context.get("diversity_hint"):
            diversity_suffix = (
                "\n\n**Diversity Guidance:**\n{{ diversity_hint }}\n"
                "Generate factors that explore different operator combinations and variable transformations "
                "compared to the expressions listed above."
            )
            user_template = base_user_template + diversity_suffix
        else:
            user_template = base_user_template

        system_prompt = (
            Environment(undefined=StrictUndefined)
            .from_string(alphaagent_prompt_dict["hypothesis2experiment"]["system_prompt"])
            .render(
                targets=self.targets,
                scenario=trace.scen.background,
                experiment_output_format=context["experiment_output_format"],
            )
        )
        user_prompt = (
            Environment(undefined=StrictUndefined)
            .from_string(user_template)
            .render(
                targets=self.targets,
                target_hypothesis=context["target_hypothesis"],
                hypothesis_and_feedback=context["hypothesis_and_feedback"],
                function_lib_description=context["function_lib_description"],
                target_list=context["target_list"],
                RAG=context["RAG"],
                expression_duplication=None,
                diversity_hint=context.get("diversity_hint", ""),
            )
        )

        # Reuse parent's duplication-checking loop
        return self._regulator_loop(context, system_prompt, user_prompt, json_flag, trace)

    def _regulator_loop(self, context, system_prompt, user_prompt, json_flag, trace):
        """Duplication-checking loop, extracted from parent's convert() for reuse."""
        import json as _json
        from alphaagent.oai.llm_utils import APIBackend
        from alphaagent.log import logger

        flag = False
        expression_duplication_prompt = None
        while True:
            if flag:
                break

            resp = APIBackend().build_messages_and_create_chat_completion(
                user_prompt, system_prompt, json_mode=json_flag
            )
            response_dict = _json.loads(resp)
            proposed_names = []
            proposed_exprs = []

            for i, factor_name in enumerate(response_dict):
                expr = response_dict[factor_name]["expression"]

                if not self.factor_regulator.is_parsable(expr):
                    logger.info(f"Failed to parse expr: {expr}, retrying...")
                    break

                success, eval_dict = self.factor_regulator.evaluate(expr)
                if not success:
                    break

                if not self.factor_regulator.is_expression_acceptable(eval_dict):
                    dup_text = (
                        Environment(undefined=StrictUndefined)
                        .from_string(alphaagent_prompt_dict["expression_duplication"])
                        .render(
                            prev_expression=expr,
                            duplicated_subtree_size=eval_dict["duplicated_subtree_size"],
                            duplicated_subtree=eval_dict["duplicated_subtree"],
                        )
                    )
                    if expression_duplication_prompt is not None:
                        expression_duplication_prompt = "\n\n".join(
                            [expression_duplication_prompt, dup_text]
                        )
                    else:
                        expression_duplication_prompt = dup_text

                    base_template = alphaagent_prompt_dict["hypothesis2experiment"]["user_prompt"]
                    if context.get("diversity_hint"):
                        base_template += (
                            "\n\n**Diversity Guidance:**\n{{ diversity_hint }}\n"
                            "Generate factors that explore different operator combinations."
                        )

                    user_prompt = (
                        Environment(undefined=StrictUndefined)
                        .from_string(base_template)
                        .render(
                            targets=self.targets,
                            target_hypothesis=context["target_hypothesis"],
                            hypothesis_and_feedback=context["hypothesis_and_feedback"],
                            function_lib_description=context["function_lib_description"],
                            target_list=context["target_list"],
                            RAG=context["RAG"],
                            expression_duplication=expression_duplication_prompt,
                            diversity_hint=context.get("diversity_hint", ""),
                        )
                    )
                    break
                else:
                    proposed_names.append(factor_name)
                    proposed_exprs.append(expr)
                    if i == len(response_dict) - 1:
                        flag = True
                    else:
                        continue

        self.factor_regulator.add_factor(proposed_names, proposed_exprs)
        return self.convert_response(resp, trace)
