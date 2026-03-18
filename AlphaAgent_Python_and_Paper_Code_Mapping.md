# AlphaAgent: Python Codebase + Paper-to-Code Synthesis

Date: 2026-02-17

## Scope of this read
- Read all Python files in repo (`115` files, ~`19.9k` LOC).
- Read `AlphaAgent_Codebase_Analysis.md`.
- Read `AlphaAgent_Paper_Summary.md`.
- Focused synthesis target: `paper claims -> concrete Python implementation`.

## Executive summary
AlphaAgent is implemented as an RD-Agent-derived closed loop with explicit stage wiring:
`Idea Agent -> Factor Agent -> Factor Code/Run -> Backtest -> Eval Agent -> Trace feedback`.

Core paper mechanisms are present in code, but with important caveats:
- Originality + complexity control exist (`FactorRegulator` + AST matcher), but default runtime does **not** load an external alpha zoo file, so novelty is mostly checked against in-session factors unless configured.
- Hypothesis-driven generation is implemented (structured hypothesis object + prompt templates), but alignment regularization is mostly prompt-driven, not a standalone scored module.
- Closed-loop optimization is operational via `Trace.hist` and iterative loop orchestration.

## End-to-end execution path (actual code)
1. CLI entry
- `alphaagent/app/cli.py`
- Commands: `mine`, `backtest`, `ui`, `health_check`, `collect_info`.

2. Main alpha mining loop startup
- `alphaagent/app/qlib_rd_loop/factor_mining.py:main`
- Instantiates `AlphaAgentLoop` using `ALPHA_AGENT_FACTOR_PROP_SETTING`.

3. Component wiring (class-path based)
- `alphaagent/app/qlib_rd_loop/conf.py`
- `AlphaAgentFactorBasePropSetting` binds:
  - Scenario: `QlibAlphaAgentScenario`
  - Idea Agent: `AlphaAgentHypothesisGen`
  - Factor Agent: `AlphaAgentHypothesis2FactorExpression`
  - Coder: `QlibFactorParser`
  - Runner: `QlibFactorRunner`
  - Eval Agent: `AlphaAgentQlibFactorHypothesisExperiment2Feedback`

4. Iterative stage execution
- `alphaagent/components/workflow/alphaagent_loop.py`
- Steps executed in order:
  - `factor_propose`
  - `factor_construct`
  - `factor_calculate`
  - `factor_backtest`
  - `feedback`
- Results are accumulated in `Trace.hist` for next rounds.

## Paper-to-code mapping (verified)

### 1) Idea Agent (hypothesis generation)
Paper role: generate structured market hypothesis.

Implemented in:
- `alphaagent/scenarios/qlib/proposal/factor_proposal.py`
  - `AlphaAgentHypothesis`
  - `AlphaAgentHypothesisGen`

Key behavior:
- First round can use `potential_direction` as seed.
- Outputs structured fields:
  - `hypothesis`
  - `concise_observation`
  - `concise_knowledge`
  - `concise_justification`
  - `concise_specification`

### 2) Factor Agent (hypothesis -> expressions)
Paper role: convert hypothesis into executable factor expressions under constraints.

Implemented in:
- `alphaagent/scenarios/qlib/proposal/factor_proposal.py`
  - `AlphaAgentHypothesis2FactorExpression`

Key behavior:
- LLM proposes factor JSON with `description/formulation/expression/variables`.
- For each expression:
  - parse check
  - originality/complexity evaluation
  - if rejected, builds duplication prompt and regenerates.

### 3) AST originality enforcement
Paper role: subtree-level similarity against alpha zoo.

Implemented in:
- `alphaagent/components/coder/factor_coder/factor_ast.py`
  - expression parser to typed AST nodes
  - `find_largest_common_subtree`
  - `match_alphazoo`

Used by:
- `alphaagent/scenarios/qlib/regulator/factor_regulator.py`

### 4) Complexity control
Paper role: penalize complex/over-parameterized expressions.

Implemented in:
- `alphaagent/scenarios/qlib/regulator/factor_regulator.py`
  - `is_expression_acceptable`

Logic in code:
- `duplicated_subtree_size <= threshold` (`8` default)
- `-log(1 - free_arg_ratio) < 0.693`
- `-log(1 - unique_var_ratio) < 0.693`

### 5) Symbolic assembly / operator library
Paper role: expression assembly over fixed operator set.

Implemented in:
- `alphaagent/components/coder/factor_coder/function_lib.py`
- `alphaagent/components/coder/factor_coder/expr_parser.py`

Key behavior:
- expression parser rewrites infix into functional operators (`ADD`, `SUBTRACT`, `DIVIDE`, `AND`, `OR`...)
- factor code rendered from template (`FactorParsingStrategy`) and executed in `FactorFBWorkspace`.

### 6) Eval Agent + loop feedback
Paper role: evaluate outputs and provide iterative feedback.

Implemented in:
- `alphaagent/scenarios/qlib/developer/feedback.py`
  - `AlphaAgentQlibFactorHypothesisExperiment2Feedback`

Key behavior:
- compares current vs baseline metrics
- LLM emits structured hypothesis feedback and replace decision
- appended into `Trace.hist`.

## Factor runtime and backtest plumbing
- Factor execution workspace:
  - `alphaagent/components/coder/factor_coder/factor.py` (`FactorFBWorkspace.execute`)
- Parsing/debugging strategies:
  - `alphaagent/components/coder/factor_coder/evolving_strategy.py`
- Backtest runner:
  - `alphaagent/scenarios/qlib/developer/factor_runner.py`
  - executes factor workspaces, combines factors, writes `combined_factors_df.pkl`, then runs Qlib config.
- Qlib experiment workspace:
  - `alphaagent/scenarios/qlib/experiment/workspace.py`

## Core abstractions that drive the system
- `alphaagent/core/proposal.py`: `Hypothesis`, `HypothesisFeedback`, `Trace`.
- `alphaagent/core/experiment.py`: `Task`, `Workspace`, `Experiment`, `FBWorkspace`.
- `alphaagent/core/scenario.py`: scenario contracts for prompts and runtime interfaces.
- `alphaagent/utils/workflow.py`: `LoopMeta` + `LoopBase` step orchestration, session persistence.

## Supporting systems (read + relevant)
- LLM backend and caching: `alphaagent/oai/llm_utils.py`, `alphaagent/oai/llm_conf.py`
- CoSTEER evolving framework and knowledge graph retrieval:
  - `alphaagent/components/coder/CoSTEER/*`
  - `alphaagent/components/knowledge_management/*`
- Logging/UI stack:
  - `alphaagent/log/*`
  - Streamlit app: `alphaagent/log/ui/app.py`
- Bench/CI tooling:
  - `alphaagent/components/benchmark/*`
  - `alphaagent/app/benchmark/*`
  - `alphaagent/app/CI/run.py`

## Implementation gaps and notable code-level risks
1. Originality check default scope is narrower than paper intent.
- `AlphaAgentHypothesis2FactorExpression` constructs `FactorRegulator()` without `factor_zoo_path`.
- Result: no preloaded external zoo by default.

2. `function_lib.py` has duplicated definitions for `MAX` and `MIN`.
- Earlier cross-sectional versions are overwritten later by binary versions.

3. Duplicate-task filtering likely ineffective in several proposal converters.
- Code assigns `exp.tasks = unique_tasks`, but experiment uses `sub_tasks`.

4. `FactorParsingStrategy` assumes non-empty similar-success knowledge when recovering from failure.
- Direct indexing can fail when list is empty.

5. Token-limit checks in LLM utility are effectively disabled.
- `calculate_token_from_messages` returns `0` immediately.

6. Model feedback path has a likely name bug.
- `QlibModelHypothesisExperiment2Feedback` references `feedback_prompts` (undefined in file).

7. `factor_from_report.py` imports missing module.
- `from alphaagent.app.qlib_rd_loop.factor import FactorRDLoop` but no `factor.py` exists in that package.

8. Backtest dedup stage is explicitly disabled.
- In `QlibFactorRunner.develop`, path guarded by `if False`.

## Paper-vs-code status snapshot
- Closed-loop multi-agent workflow: **implemented**.
- Hypothesis generation with structured fields: **implemented**.
- Hypothesis->expression conversion with regeneration: **implemented**.
- AST subtree similarity checking: **implemented**.
- Complexity ratio constraints: **implemented**.
- External alpha zoo novelty enforcement by default runtime: **partial** (config-dependent, currently off by default pathing).
- Explicit standalone hypothesis-alignment scorer module: **partial/prompt-level**.
- Full objective `L - lambda*R_g` as explicit optimizer object: **not explicit in code structure** (realized implicitly through loop feedback and filtering).

## Appendix A: Complete Python File Inventory (115 files)

- `alphaagent/app/CI/run.py` (818 lines) | classes: CIError, CIFeedback, FixRecord, CodeFile... | top-level funcs: None
- `alphaagent/app/benchmark/factor/analysis.py` (226 lines) | classes: BenchmarkAnalyzer, Plotter | top-level funcs: main
- `alphaagent/app/benchmark/factor/eval.py` (36 lines) | classes: None | top-level funcs: None
- `alphaagent/app/benchmark/model/eval.py` (43 lines) | classes: None | top-level funcs: None
- `alphaagent/app/cli.py` (50 lines) | classes: None | top-level funcs: ui, app
- `alphaagent/app/qlib_rd_loop/conf.py` (129 lines) | classes: ModelBasePropSetting, FactorBasePropSetting, AlphaAgentFactorBasePropSetting, FactorBackTestBasePropSetting... | top-level funcs: None
- `alphaagent/app/qlib_rd_loop/factor_backtest.py` (30 lines) | classes: None | top-level funcs: main
- `alphaagent/app/qlib_rd_loop/factor_from_report.py` (173 lines) | classes: FactorReportLoop | top-level funcs: generate_hypothesis, extract_hypothesis_and_exp_from_reports, main
- `alphaagent/app/qlib_rd_loop/factor_mining.py` (84 lines) | classes: None | top-level funcs: force_timeout, main
- `alphaagent/app/utils/health_check.py` (50 lines) | classes: None | top-level funcs: check_docker, is_port_in_use, check_and_list_free_ports, health_check
- `alphaagent/app/utils/info.py` (58 lines) | classes: None | top-level funcs: sys_info, python_info, docker_info, collect_info
- `alphaagent/components/benchmark/conf.py` (34 lines) | classes: BenchmarkSettings | top-level funcs: None
- `alphaagent/components/benchmark/eval_method.py` (223 lines) | classes: TestCase, TestCases, BaseEval, FactorImplementEval | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/__init__.py` (109 lines) | classes: CoSTEER | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/config.py` (40 lines) | classes: CoSTEERSettings | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/evaluators.py` (113 lines) | classes: CoSTEERSingleFeedback, CoSTEERMultiFeedback, CoSTEEREvaluator, CoSTEERMultiEvaluator | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/evolvable_subjects.py` (35 lines) | classes: EvolvingItem | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/evolving_agent.py` (19 lines) | classes: FilterFailedRAGEvoAgent | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/evolving_strategy.py` (102 lines) | classes: MultiProcessEvolvingStrategy | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/knowledge_management.py` (917 lines) | classes: CoSTEERKnowledge, CoSTEERQueriedKnowledge, CoSTEERKnowledgeBaseV1, CoSTEERQueriedKnowledgeV1... | top-level funcs: None
- `alphaagent/components/coder/CoSTEER/scheduler.py` (26 lines) | classes: None | top-level funcs: random_select
- `alphaagent/components/coder/CoSTEER/task.py` (8 lines) | classes: CoSTEERTask | top-level funcs: None
- `alphaagent/components/coder/data_science/ensemble/__init__.py` (20 lines) | classes: None | top-level funcs: None
- `alphaagent/components/coder/data_science/feature_process/__init__.py` (20 lines) | classes: None | top-level funcs: None
- `alphaagent/components/coder/data_science/model/__init__.py` (20 lines) | classes: None | top-level funcs: None
- `alphaagent/components/coder/data_science/raw_data_loader/__init__.py` (20 lines) | classes: None | top-level funcs: None
- `alphaagent/components/coder/data_science/workflow/__init__.py` (20 lines) | classes: None | top-level funcs: None
- `alphaagent/components/coder/factor_coder/__init__.py` (52 lines) | classes: FactorCoSTEER, FactorParser, FactorCoder | top-level funcs: None
- `alphaagent/components/coder/factor_coder/config.py` (28 lines) | classes: FactorCoSTEERSettings | top-level funcs: None
- `alphaagent/components/coder/factor_coder/eva_utils.py` (586 lines) | classes: FactorEvaluator, FactorCodeEvaluator, FactorInfEvaluator, FactorSingleColumnEvaluator... | top-level funcs: None
- `alphaagent/components/coder/factor_coder/evaluators.py` (132 lines) | classes: FactorEvaluatorForCoder | top-level funcs: shorten_prompt
- `alphaagent/components/coder/factor_coder/evolving_strategy.py` (438 lines) | classes: FactorMultiProcessEvolvingStrategy, FactorParsingStrategy, FactorRunningStrategy | top-level funcs: None
- `alphaagent/components/coder/factor_coder/expr_parser.py` (314 lines) | classes: None | top-level funcs: is_number, flatten_nested_tokens, parse_arith_op, parse_conditional_expression, parse_logical_expression, parse_function_call...
- `alphaagent/components/coder/factor_coder/factor.py` (226 lines) | classes: FactorTask, FactorFBWorkspace | top-level funcs: None
- `alphaagent/components/coder/factor_coder/factor_ast.py` (506 lines) | classes: Node, VarNode, NumberNode, FunctionNode... | top-level funcs: create_var_node, create_number_node, create_function_node, create_binary_op_node, create_conditional_node, parse_expression...
- `alphaagent/components/coder/factor_coder/function_lib.py` (983 lines) | classes: None | top-level funcs: datatype_adapter, DELTA, RANK, MEAN, STD, SKEW...
- `alphaagent/components/coder/factor_coder/test.py` (16 lines) | classes: None | top-level funcs: None
- `alphaagent/components/coder/model_coder/__init__.py` (22 lines) | classes: ModelCoSTEER | top-level funcs: None
- `alphaagent/components/coder/model_coder/benchmark/eval.py` (72 lines) | classes: ModelImpValEval | top-level funcs: get_data_conf
- `alphaagent/components/coder/model_coder/benchmark/gt_code/A-DGN.py` (135 lines) | classes: AntiSymmetricConv | top-level funcs: None
- `alphaagent/components/coder/model_coder/benchmark/gt_code/dirgnn.py` (90 lines) | classes: DirGNNConv | top-level funcs: None
- `alphaagent/components/coder/model_coder/benchmark/gt_code/gpsconv.py` (199 lines) | classes: GPSConv | top-level funcs: None
- `alphaagent/components/coder/model_coder/benchmark/gt_code/linkx.py` (188 lines) | classes: SparseLinear, LINKX | top-level funcs: None
- `alphaagent/components/coder/model_coder/benchmark/gt_code/pmlp.py` (119 lines) | classes: PMLP | top-level funcs: None
- `alphaagent/components/coder/model_coder/benchmark/gt_code/visnet.py` (1192 lines) | classes: CosineCutoff, ExpNormalSmearing, Sphere, VecLayerNorm... | top-level funcs: None
- `alphaagent/components/coder/model_coder/eva_utils.py` (189 lines) | classes: ModelCodeEvaluator, ModelFinalEvaluator | top-level funcs: shape_evaluator, value_evaluator
- `alphaagent/components/coder/model_coder/evaluators.py` (105 lines) | classes: ModelCoSTEEREvaluator | top-level funcs: None
- `alphaagent/components/coder/model_coder/evolving_strategy.py` (107 lines) | classes: ModelMultiProcessEvolvingStrategy | top-level funcs: None
- `alphaagent/components/coder/model_coder/gt_code.py` (137 lines) | classes: AntiSymmetricConv | top-level funcs: None
- `alphaagent/components/coder/model_coder/model.py` (143 lines) | classes: ModelTask, ModelFBWorkspace | top-level funcs: None
- `alphaagent/components/coder/model_coder/one_shot/__init__.py` (42 lines) | classes: ModelCodeWriter | top-level funcs: None
- `alphaagent/components/coder/model_coder/task_loader.py` (127 lines) | classes: ModelExperimentLoaderFromDict, ModelExperimentLoaderFromPDFfiles | top-level funcs: extract_model_from_doc, merge_file_to_model_dict_to_model_dict, extract_model_from_docs
- `alphaagent/components/document_reader/document_reader.py` (122 lines) | classes: None | top-level funcs: load_documents_by_langchain, process_documents_by_langchain, load_and_process_pdfs_by_langchain, load_and_process_one_pdf_by_azure_document_intelligence, load_and_process_pdfs_by_azure_document_intelligence, extract_first_page_screenshot_from_pdf
- `alphaagent/components/knowledge_management/graph.py` (482 lines) | classes: UndirectedNode, Graph, UndirectedGraph | top-level funcs: graph_to_edges, assign_random_coordinate_to_node, assign_isometric_coordinate_to_node, curly_node_coordinate
- `alphaagent/components/knowledge_management/vector_base.py` (184 lines) | classes: KnowledgeMetaData, VectorBase, PDVectorBase | top-level funcs: contents_to_documents
- `alphaagent/components/loader/experiment_loader.py` (11 lines) | classes: FactorExperimentLoader, ModelExperimentLoader | top-level funcs: None
- `alphaagent/components/loader/task_loader.py` (95 lines) | classes: FactorTaskLoader, ModelTaskLoader, ModelTaskLoaderJson, ModelWsLoader | top-level funcs: None
- `alphaagent/components/proposal/__init__.py` (129 lines) | classes: LLMHypothesisGen, FactorHypothesisGen, ModelHypothesisGen, FactorAndModelHypothesisGen... | top-level funcs: None
- `alphaagent/components/runner/__init__.py` (26 lines) | classes: CachedRunner | top-level funcs: None
- `alphaagent/components/workflow/alphaagent_loop.py` (230 lines) | classes: AlphaAgentLoop, BacktestLoop | top-level funcs: stop_event_check
- `alphaagent/components/workflow/conf.py` (40 lines) | classes: BasePropSetting, BaseFacSetting | top-level funcs: None
- `alphaagent/components/workflow/rd_loop.py` (80 lines) | classes: RDLoop | top-level funcs: None
- `alphaagent/core/conf.py` (87 lines) | classes: ExtendedEnvSettingsSource, ExtendedSettingsConfigDict, ExtendedBaseSettings, RDAgentSettings | top-level funcs: None
- `alphaagent/core/developer.py` (27 lines) | classes: Developer | top-level funcs: None
- `alphaagent/core/evaluation.py` (27 lines) | classes: Feedback, Evaluator | top-level funcs: None
- `alphaagent/core/evolving_agent.py` (132 lines) | classes: EvoAgent, RAGEvoAgent | top-level funcs: None
- `alphaagent/core/evolving_framework.py` (107 lines) | classes: Knowledge, QueriedKnowledge, EvolvingKnowledgeBase, EvolvableSubjects... | top-level funcs: None
- `alphaagent/core/exception.py` (51 lines) | classes: CoderError, CodeFormatError, CustomRuntimeError, NoOutputError... | top-level funcs: None
- `alphaagent/core/experiment.py` (227 lines) | classes: Task, Workspace, WsLoader, FBWorkspace... | top-level funcs: None
- `alphaagent/core/knowledge_base.py` (28 lines) | classes: KnowledgeBase | top-level funcs: None
- `alphaagent/core/prompts.py` (20 lines) | classes: Prompts | top-level funcs: None
- `alphaagent/core/proposal.py` (160 lines) | classes: Hypothesis, HypothesisFeedback, Trace, HypothesisGen... | top-level funcs: None
- `alphaagent/core/scenario.py` (65 lines) | classes: Scenario | top-level funcs: None
- `alphaagent/core/template.py` (25 lines) | classes: CodeTemplate | top-level funcs: None
- `alphaagent/core/utils.py` (202 lines) | classes: RDAgentException, SingletonBaseClass, CacheSeedGen | top-level funcs: parse_json, similarity, import_class, _subprocess_wrapper, multiprocessing_wrapper, cache_with_pickle
- `alphaagent/log/__init__.py` (5 lines) | classes: None | top-level funcs: None
- `alphaagent/log/base.py` (99 lines) | classes: Message, Storage, View | top-level funcs: None
- `alphaagent/log/logger.py` (167 lines) | classes: AgentLog | top-level funcs: None
- `alphaagent/log/storage.py` (149 lines) | classes: FileStorage | top-level funcs: None
- `alphaagent/log/time.py` (20 lines) | classes: None | top-level funcs: measure_time
- `alphaagent/log/ui/__init__.py` (8 lines) | classes: None | top-level funcs: None
- `alphaagent/log/ui/app.py` (1305 lines) | classes: None | top-level funcs: filter_log_folders, should_display, get_msgs_until, refresh, evolving_feedback_window, display_hypotheses...
- `alphaagent/log/ui/qlib_report_figure.py` (446 lines) | classes: BaseGraph, SubplotsGraph | top-level funcs: _calculate_maximum, _calculate_mdd, _calculate_report_data, report_figure
- `alphaagent/log/ui/st_fixed_container.py` (127 lines) | classes: None | top-level funcs: st_fixed_container
- `alphaagent/log/ui/web.py` (638 lines) | classes: WebView, StWindow, LLMWindow, ProgressTabsWindow... | top-level funcs: mock_msg
- `alphaagent/log/utils.py` (78 lines) | classes: LogColors, CallerInfo | top-level funcs: get_caller_info
- `alphaagent/oai/llm_conf.py` (102 lines) | classes: LLMSettings | top-level funcs: None
- `alphaagent/oai/llm_utils.py` (854 lines) | classes: ConvManager, SQliteLazyCache, SessionChatHistoryCache, ChatSession... | top-level funcs: md5_hash, calculate_embedding_distance_between_str_list
- `alphaagent/scenarios/qlib/developer/factor_coder.py` (5 lines) | classes: None | top-level funcs: None
- `alphaagent/scenarios/qlib/developer/factor_runner.py` (167 lines) | classes: QlibFactorRunner | top-level funcs: None
- `alphaagent/scenarios/qlib/developer/feedback.py` (240 lines) | classes: QlibFactorHypothesisExperiment2Feedback, AlphaAgentQlibFactorHypothesisExperiment2Feedback, QlibModelHypothesisExperiment2Feedback | top-level funcs: process_results
- `alphaagent/scenarios/qlib/developer/model_coder.py` (4 lines) | classes: None | top-level funcs: None
- `alphaagent/scenarios/qlib/developer/model_runner.py` (39 lines) | classes: QlibModelRunner | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/factor_data_template/generate.py` (34 lines) | classes: None | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/factor_experiment.py` (139 lines) | classes: QlibFactorExperiment, QlibFactorScenario, QlibAlphaAgentScenario | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/factor_from_report_experiment.py` (25 lines) | classes: QlibFactorFromReportScenario | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/factor_template/read_exp_res.py` (49 lines) | classes: None | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/model_experiment.py` (73 lines) | classes: QlibModelExperiment, QlibModelScenario | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/model_template/read_exp_res.py` (49 lines) | classes: None | top-level funcs: None
- `alphaagent/scenarios/qlib/experiment/utils.py` (172 lines) | classes: None | top-level funcs: generate_data_folder_from_qlib, get_file_desc, get_data_folder_intro
- `alphaagent/scenarios/qlib/experiment/workspace.py` (54 lines) | classes: QlibFBWorkspace | top-level funcs: None
- `alphaagent/scenarios/qlib/factor_experiment_loader/json_loader.py` (64 lines) | classes: FactorExperimentLoaderFromDict, FactorExperimentLoaderFromJsonFile, FactorExperimentLoaderFromJsonString, FactorTestCaseLoaderFromJsonFile | top-level funcs: None
- `alphaagent/scenarios/qlib/factor_experiment_loader/pdf_loader.py` (600 lines) | classes: FactorExperimentLoaderFromPDFfiles | top-level funcs: classify_report_from_dict, __extract_factors_name_and_desc_from_content, __extract_factors_formulation_from_content, __extract_factor_and_formulation_from_one_report, extract_factors_from_report_dict, merge_file_to_factor_dict_to_factor_dict...
- `alphaagent/scenarios/qlib/proposal/factor_proposal.py` (490 lines) | classes: AlphaAgentHypothesis, QlibFactorHypothesisGen, QlibFactorHypothesis2Experiment, AlphaAgentHypothesisGen... | top-level funcs: None
- `alphaagent/scenarios/qlib/proposal/model_proposal.py` (107 lines) | classes: QlibModelHypothesisGen, QlibModelHypothesis2Experiment | top-level funcs: None
- `alphaagent/scenarios/qlib/regulator/factor_regulator.py` (185 lines) | classes: FactorRegulator | top-level funcs: None
- `alphaagent/utils/__init__.py` (56 lines) | classes: None | top-level funcs: get_module_by_module_path, convert2bool
- `alphaagent/utils/agent/__init__.py` (1 lines) | classes: None | top-level funcs: None
- `alphaagent/utils/agent/ret.py` (35 lines) | classes: AgentOut, PythonAgentOut | top-level funcs: None
- `alphaagent/utils/agent/tpl.py` (70 lines) | classes: RDAT | top-level funcs: None
- `alphaagent/utils/env.py` (526 lines) | classes: Env, LocalConf, LocalEnv, QlibLocalEnv... | top-level funcs: None
- `alphaagent/utils/repo/repo_utils.py` (162 lines) | classes: RepoAnalyzer | top-level funcs: None
- `alphaagent/utils/workflow.py` (162 lines) | classes: LoopMeta, LoopTrace, LoopBase | top-level funcs: None
- `docs/conf.py` (73 lines) | classes: None | top-level funcs: None
- `prepare_cn_data.py` (179 lines) | classes: None | top-level funcs: get_all_stocks_in_period, download_stock_data, download_oneday_stock_data_