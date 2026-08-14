# Benchmark and Evaluation Protocol Adapter

Use this adapter when the primary artifact is a method-agnostic benchmark, challenge, task suite, evaluation protocol, or standardized metric.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- Benchmark 要测量什么
- 能力拆分与任务构造
- 评测协议与适配接口
- 指标、聚合与排名解释
- Baseline 与公平性控制
- 有效性、稳定性与污染风险

## Explain

- Define the target capability and the failure of existing evaluations that motivated the benchmark.
- Explain how the capability becomes tasks, environments, samples, difficulty levels, and outcome categories.
- State allowed inputs, tools, intervention, adaptation, checkpoints, compute budgets, and retry rules.
- Define metrics, normalization, weighting, aggregation, uncertainty, exclusions, and tie handling.
- Explain adapters or shared execution kernels and which method-specific differences remain uncontrolled.
- Separate benchmark construction from a new method in the same paper; use a secondary adapter for that method.
- Assess construct validity, discriminative power, repeatability, realism, contamination, and sensitivity to scale or infrastructure.

## Evidence priorities

Prioritize controlled comparisons, repeated runs, noise tests, inter-metric agreement, rank stability, held-out tasks, and evidence that scores track the intended capability. Explain what a ranking change supports and cannot establish.

## Avoid

- Do not present the authors' method as the benchmark definition.
- Do not compare headline scores when protocols, checkpoints, tools, or compute differ materially.
- Do not infer general capability from a narrow probe without stating its coverage boundary.
