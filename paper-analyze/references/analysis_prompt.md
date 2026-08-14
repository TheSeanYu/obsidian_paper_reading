# Paper Analysis Prompt

Use this after `scripts/paper_analyze.py` creates a note. Read the parsed Markdown asset, image index, and recorded metadata first. Fill the note in Chinese unless config language is `en`. Use only the paper/source content and verified first-party metadata.

## Route by contribution type

Before writing, identify one primary contribution type and, only when it adds material analysis dimensions, one secondary type. The primary type controls the narrative and subsection order. Merge only relevant questions from the secondary type; do not duplicate sections. Do not print type labels in a normal paper note unless the user asks for them.

Load the matching references:

- Learned model or ML method: [type-learned-model.md](type-learned-model.md)
- Algorithm, optimization, planning, or control: [type-algorithm-control.md](type-algorithm-control.md)
- Robot/software system or hardware: [type-system-hardware.md](type-system-hardware.md)
- Dataset or data resource: [type-dataset.md](type-dataset.md)
- Benchmark or evaluation protocol: [type-benchmark.md](type-benchmark.md)
- Theory or formal result: [type-theory.md](type-theory.md)
- Experimental or empirical study: [type-empirical-study.md](type-empirical-study.md)
- Survey, taxonomy, or position paper: [type-survey.md](type-survey.md)

If no type is clearly dominant, use the generic contract below without inventing a category.

## Required top-level structure

Preserve frontmatter, the source callout, user-authored content, and `## 我的笔记`. Use these top-level sections:

1. `## 摘要与核心要点`: original abstract, Chinese overview, and 3-5 core points.
2. `## 研究背景与问题`: direct bottleneck, research question, and why it matters.
3. `## 核心方案与研究设计`: explain how the paper turns its question into a model, algorithm, system, resource, benchmark, theorem, experiment, or synthesis.
4. `## 关键图表与结构`: embed and explain only high-value figures or tables.
5. `## 验证方式与证据`: organize the evidence according to the contribution type.
6. `## 深度分析`: contributions, advantages, limitations, assumptions, risks, and applicability.
7. `## 相关工作与技术路线`: add verified Obsidian wiki-links; prefer related papers in the vault and topic notes under `学习/Machine Learning`.
8. `## 综合评价`: score innovation, technical quality, evidence sufficiency, and practicality with reasons.

## Core explanation contract

Start `核心方案与研究设计` with a 2-5 sentence mental model. Explain, in this order when applicable:

1. What the central research artifact or conclusion is.
2. Which direct limitation motivated it.
3. What the paper adds, removes, or changes relative to the closest baseline or prior paradigm.
4. Why that change could address the limitation.
5. How the key modules, variables, data, physical components, or logical steps interact.
6. What output, capability, resource, or knowledge results.
7. Which assumptions and operating conditions the claim depends on.

Do not mechanically follow the paper's Method section. Prefer causal explanations over component lists. Explain standard backbones, optimizers, sensors, statistics, or solvers in at most 1-3 sentences unless the paper changes them materially.

Use a compact ASCII information-flow, control-flow, construction-flow, or proof-dependency diagram when it clarifies relationships better than prose. Match the diagram to the paper type.

## Unknown, omission, and evidence

- If a factual value should exist but cannot be confirmed, use `--`.
- If a subsection or dimension does not apply, omit it instead of writing `--` or creating an empty heading.
- Do not invent numbers, datasets, baselines, links, code repositories, claims, or causal explanations.
- Distinguish author claims, directly observed results, and agent inference.
- State parsing limitations when the source is incomplete, uses a PDF fallback, or image extraction failed.

## Figures and tables

Select 1-5 high-value visual elements when available; zero is acceptable. A useful element may be a system diagram, algorithm flow, data pipeline, taxonomy, benchmark definition, apparatus, theorem illustration, main result table, or ablation plot.

For every element, explain what question it answers and what relationship or conclusion the reader should notice. Do not merely translate the caption. Do not select the first extracted images by default.

Keep embeds as `![[assets/images/name.png|800]]` for normal archive notes. When writing an evaluation note elsewhere in the vault, use a vault-relative link to the original paper asset.

## Formulas, definitions, and theorems

Keep 0-3 indispensable formula, definition, or theorem groups by default. Before each one, explain the problem it expresses and why it is needed. After it, explain the real meaning of the variables or conditions and how the relation affects the method or conclusion. Do not use formulas in place of intuition or reproduce a full derivation.

Use Obsidian/MathJax delimiters only: `$...$` inline and `$$ ... $$` for display math. Put display math on its own lines with blank lines around the block. Do not use `\(...\)` or `\[...\]`, and do not place display math in tables, indented blocks, or nested callouts/lists.

## Link metadata

Preserve `github_url`, `project_url`, and `blog_url` frontmatter fields. Add a verified first-party link discovered in the source to its canonical property; otherwise keep the property as an empty string. Never promote a cited paper's link as the current paper's link.
