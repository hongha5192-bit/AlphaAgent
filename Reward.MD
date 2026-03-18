Based on the paper, here is a detailed explanation of the Hierarchical Reward Function and the Backtesting Constraints used in the experiments.

1. Hierarchical Reward Function

To address the noisy feedback and vast search space of alpha mining, AlphaAgentEvo utilizes a hierarchical reward function. This function transforms sparse financial signals into dense feedback, guiding the agent from basic validity to advanced performance.

The total reward R(τ) for a trajectory is calculated as a sum of capped components, with a specific multiplicative term for performance and sustained improvement:
+2

R(τ)=min(R 
cons
​	
 ,C 
cons
​	
 )+min(R 
expl
​	
 ,C 
expl
​	
 )−min(R 
tool
​	
 ,C 
tool
​	
 )+min(R 
perf
​	
 ,C 
perf
​	
 )⋅min(R 
streak
​	
 ,C 
streak
​	
 )
(Note: The tool-use term is treated as a cost in the text description to prevent brute-force search, though the formula in the paper presents it as a component to be balanced. The explicit formula combines these terms to balance constraints and objectives).

Detailed Components:

1. Tool Call Reward (R 
tool
​	
 )

Purpose: Ensures the agent generates syntactically valid code that can actually run.

Formula: R 
tool
​	
 (τ)=α 
succ
​	
 ⋅N 
succ
​	
 −α 
fail
​	
 ⋅N 
fail
​	
 .

Mechanism: It rewards successful executions (N 
succ
​	
 ) and penalizes failed attempts (N 
fail
​	
 ), teaching the agent basic compliance with the coding environment.

2. Consistency Reward (R 
cons
​	
 )

Purpose: Maintains interpretability and prevents the agent from drifting too far from the original investment logic (the "seed" alpha).

Formula: R 
cons
​	
 (τ)=∑α 
cons
​	
 ⋅I[sim(f 
i
​	
 ,f 
seed
​	
 )>h 
low
​	
 ].

Mechanism: This acts as a soft constraint. It rewards alphas that maintain a structural similarity (measured by AST overlap) above a threshold (h 
low
​	
 =0.1) to the seed alpha.

3. Exploration Reward (R 
expl
​	
 )

Purpose: Encourages diversity and prevents the agent from getting stuck in local optima or repeating the same ideas.

Formula: R 
expl
​	
 (τ)=∑α 
exp
​	
 ⋅(1−max 
f 
j
​	
 ∈F 
<i
​	
 
​	
 sim(f 
i
​	
 ,f 
j
​	
 )).

Mechanism: It rewards new alphas that are structurally distinct from all previously proposed alphas in the current trajectory.

4. Performance Reward (R 
perf
​	
 )

Purpose: Incentivizes actual financial profitability.

Formula: R 
perf
​	
 =α 
perf
​	
 ⋅log(1+exp(s(f 
∗
 )−max(0,s(f 
seed
​	
 )))).

Mechanism: It uses a logarithmic scale of the improvement in the scoring metric (Information Ratio) over the seed alpha.

5. Streak Reward (R 
streak
​	
 )

Purpose: Promotes sustained evolution and continuous refinement across multiple turns.

Formula: α 
streak
​	
 ⋅N 
streak
​	
 .

Mechanism: It provides a bonus based on the length of the longest sequence of progressive performance improvements (N 
streak
​	
 ), acting as a "booster" for efficient evolution.

Interaction: This term is multiplied by the performance reward, creating a strong incentive for trajectories that consistently improve rather than just getting lucky once.
+1

2. Experimental Backtesting Constraints

The experiments were conducted under strict constraints to ensure the discovered alphas were robust and not just result of overfitting or data leakage.

Market Universe: The alphas were tested on the HS300 (top 300 stocks) and CS1500 (broad market) indices in the Chinese stock market.

Time Horizons:

Training Period: 2023-01-01 to 2024-01-01 (used to train the agent).

Evaluation Periods:

Bearish Market: 2023-01-01 to 2024-01-01.

Bullish Market: 2024-01-01 to 2025-01-01.

Trading Strategy:

Position: Long-only (buying stocks).

Selection: Buying the top 10% of stocks ranked by the alpha signal.

Rebalancing Frequency: The portfolio is adjusted every 5 trading days.

Blind Evaluation: To prevent data leakage, no market data or time range information was disclosed to the agent via the prompt or the tool. The agent had to rely solely on the feedback (performance metrics) provided by the tool.

Metric: The primary metric for success was the Information Ratio (IR), which measures risk-adjusted excess return. The default evaluation tool also accounted for transaction costs (Information_Ratio_with_cost).