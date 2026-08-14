# Algorithm, Optimization, Planning, and Control Adapter

Use this adapter when the primary contribution is an algorithm, optimizer, planner, controller, retargeter, estimator, or numerical procedure.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- 核心直觉
- 相比已有方法改了什么
- 问题形式化
- 决策变量、目标与约束
- 求解或控制流程
- 在线、离线与真实执行
- 保证与适用条件

## Explain

- Define the system state, measured inputs, parameters, decision variables, control variables, outputs, and horizon.
- State the objective and why each innovation-critical term exists. Group routine regularizers instead of listing every weight.
- Separate hard constraints, soft penalties, initialization heuristics, learned priors, simulator quantities, and real execution signals.
- Walk through one iteration or control cycle: what is observed, optimized, simulated, updated, emitted, and repeated.
- Identify the role of dynamics models, simulators, numerical solvers, contact models, or learned components.
- Separate offline preprocessing or trajectory optimization from online control and hardware execution.
- State convergence, feasibility, stability, safety, complexity, or optimality guarantees exactly as proved; otherwise describe empirical behavior.

## Evidence priorities

Prioritize constraint satisfaction, solution quality, convergence, runtime, initialization sensitivity, and downstream control performance. For robotics, distinguish simulation metrics from real-robot evidence and report control frequency or offline cost when available.

## Avoid

- Do not rename optimization as model training or hardware execution as inference.
- Do not treat an optimization variable, desired reference, simulated force, estimated state, and measured signal as interchangeable.
- Do not imply a global optimum, stability proof, or safety guarantee from empirical success alone.
