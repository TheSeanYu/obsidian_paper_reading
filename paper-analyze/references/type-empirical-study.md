# Experimental and Empirical Study Adapter

Use this adapter when the primary contribution is controlled evidence, a comparative study, ablation-driven engineering analysis, user study, observational analysis, or case study rather than one new method.

## Recommended narrative

Choose only applicable subsections, normally in this order:

- 研究问题与假设
- 样本、变量与实验设计
- 干预、对照与测量
- 分析方法与证据链
- 主要发现与交互效应
- 因果边界与外部有效性

## Explain

- State the research questions or hypotheses before describing the implementation platform.
- Define the sampling unit, population, inclusion criteria, sample size, conditions, independent and dependent variables, and controls.
- Explain which factors are manipulated, held constant, randomized, blocked, paired, or only observed.
- Describe measurements, repeated trials, random seeds, statistical models, uncertainty, significance, effect size, and multiple-comparison handling when reported.
- Connect each finding to the comparison that supports it; report null or mixed results carefully.
- Distinguish correlation, controlled causal evidence, mechanism hypothesis, and author interpretation.
- Assess confounders, implementation coupling, platform dependence, reproducibility, and external validity.

## Evidence priorities

Prioritize matched budgets, repeated runs, uncertainty, effect sizes, robustness checks, and fixed evaluation sets. For engineering studies, verify that a one-factor change isolates the claimed choice.

## Avoid

- Do not force a novel-model narrative because the paper provides a reference implementation.
- Do not report point estimates without available variance or trial counts.
- Do not generalize from one robot, dataset, demographic, or environment without the boundary.
